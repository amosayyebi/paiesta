"""Hardware detection and model sizing for Paiesta Core 0.1."""
from pathlib import Path
import json, os, re, shutil, subprocess

GIB = 1024 ** 3

# Small single-file GGUF builds. Sizes are the upstream file sizes and are used
# only for planning; the installer verifies the HuggingFace LFS SHA256.
# Recommendations follow the Paiesta agent benchmark (30 tasks, tasks-v2.3):
# Ternary-Bonsai-2-4B-Q2_0 scored 24/30 (80%), the best of every model tested,
# while fitting in ~1.2 GiB. Bonsai is therefore the default recommendation.
MODELS = {
    'ultralight': {
        'id': 'bonsai-2-2b',
        'repo': 'prism-ml/Ternary-Bonsai-2-2B-gguf',
        'file': 'Ternary-Bonsai-2-2B-Q2_0.gguf',
        'size': 546689504,
        'max_ctx': 32768,
    },
    'light': {
        'id': 'bonsai-2',
        'repo': 'prism-ml/Ternary-Bonsai-2-4B-gguf',
        'file': 'Ternary-Bonsai-2-4B-Q2_0.gguf',
        'size': 1212103520,
        'max_ctx': 32768,
    },
    'balanced': {
        'id': 'bonsai-2',
        'repo': 'prism-ml/Ternary-Bonsai-2-4B-gguf',
        'file': 'Ternary-Bonsai-2-4B-Q2_0.gguf',
        'size': 1212103520,
        'max_ctx': 32768,
    },
    'large': {
        'id': 'bonsai-2-9b',
        'repo': 'prism-ml/Ternary-Bonsai-2-9B-gguf',
        'file': 'Ternary-Bonsai-2-9B-Q2_0.gguf',
        'size': 2556640128,
        'max_ctx': 32768,
    },
}


def _clean(value, default=None):
    value = (value or '').strip()
    return value or default


def _run(command, timeout=15):
    try:
        done = subprocess.run(command, capture_output=True, text=True, errors='replace', timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


def _powershell(script, timeout=30):
    shell = shutil.which('powershell.exe') or shutil.which('powershell')
    if not shell:
        return None
    raw = _run([shell, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command',
                '$ErrorActionPreference="Stop";' + script + '|ConvertTo-Json -Compress -Depth 4'], timeout)
    try:
        return json.loads(raw) if raw else None
    except ValueError:
        return None


def _cpu_and_ram():
    data = _powershell(
        '$c=@(Get-CimInstance Win32_Processor);'
        '$o=Get-CimInstance Win32_OperatingSystem;'
        '@{name=($c|Select-Object -First 1).Name;'
        'physical=[int](($c|Measure-Object NumberOfCores -Sum).Sum);'
        'logical=[int](($c|Measure-Object NumberOfLogicalProcessors -Sum).Sum);'
        'total_kb=[double]$o.TotalVisibleMemorySize;'
        'free_kb=[double]$o.FreePhysicalMemory}')
    if not isinstance(data, dict):
        logical = os.cpu_count() or 4
        return {'name': os.environ.get('PROCESSOR_IDENTIFIER', 'unknown'),
                'physical': max(1, logical // 2), 'logical': logical,
                'ram_gib': 8.0, 'ram_free_gib': 4.0}
    total = float(data.get('total_kb') or 0) / 1024 / 1024
    free = float(data.get('free_kb') or 0) / 1024 / 1024
    return {
        'name': _clean(data.get('name'), 'unknown'),
        'physical': int(data.get('physical') or 0) or max(1, int(data.get('logical') or 4) // 2),
        'logical': int(data.get('logical') or 0) or (os.cpu_count() or 4),
        'ram_gib': round(total, 2) or 8.0,
        'ram_free_gib': round(free, 2),
    }


def _nvidia_gpus():
    raw = _run(['nvidia-smi', '--query-gpu=name,memory.total,driver_version',
                '--format=csv,noheader,nounits'], timeout=10)
    gpus = []
    for line in (raw or '').splitlines():
        parts = [p.strip() for p in line.split(',')]
        if len(parts) < 2:
            continue
        try:
            vram = float(parts[1]) / 1024
        except ValueError:
            vram = 0.0
        gpus.append({'name': parts[0], 'vendor': 'nvidia', 'vram_gib': round(vram, 2),
                     'driver': parts[2] if len(parts) > 2 else '', 'discrete': True})
    return gpus


def _registry_gpus():
    """Read Windows display adapters, using the exact 64-bit VRAM value."""
    if os.name != 'nt':
        return []
    try:
        import winreg
    except ImportError:
        return []
    base = r'SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}'
    gpus = []
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base)
    except OSError:
        return []
    with root:
        index = 0
        while True:
            try:
                name = winreg.EnumKey(root, index)
            except OSError:
                break
            index += 1
            if not re.fullmatch(r'\d{4}', name):
                continue
            try:
                with winreg.OpenKey(root, name) as key:
                    desc = str(winreg.QueryValueEx(key, 'DriverDesc')[0])
                    vram = 0
                    try:
                        vram = int(winreg.QueryValueEx(key, 'HardwareInformation.qwMemorySize')[0])
                    except OSError:
                        pass
            except OSError:
                continue
            low = desc.lower()
            if 'basic display' in low or 'remote' in low or 'virtual' in low:
                continue
            vendor = 'nvidia' if 'nvidia' in low else 'amd' if ('amd' in low or 'radeon' in low) else 'intel' if 'intel' in low else 'other'
            integrated = any(token in low for token in (' uhd ', ' iris', ' graphics', 'vega', 'radeon(tm) graphics'))
            if 'arc' in low or 'radeon rx' in low or 'nvidia' in low:
                integrated = False
            gpus.append({'name': desc, 'vendor': vendor, 'vram_gib': round(vram / GIB, 2),
                         'driver': '', 'discrete': not integrated})
    return gpus


def detect():
    cpu = _cpu_and_ram()
    gpus = _nvidia_gpus() or _registry_gpus()
    if not gpus:
        gpus = [{'name': 'none detected', 'vendor': 'none', 'vram_gib': 0.0, 'driver': '', 'discrete': False}]
    root = Path(os.environ.get('SystemRoot', r'C:\Windows'))
    return {
        'cpu': cpu['name'],
        'physical_cores': cpu['physical'],
        'logical_cores': cpu['logical'],
        'ram_gib': cpu['ram_gib'],
        'ram_free_gib': cpu['ram_free_gib'],
        'gpus': gpus,
        'vram_gib': max(g['vram_gib'] for g in gpus),
        'vulkan_available': (root / 'System32' / 'vulkan-1.dll').is_file(),
        'disk_free_gib': round(shutil.disk_usage(Path.home()).free / GIB, 2),
    }


def select_backend(hw, choice='auto'):
    """Return a backend this machine can actually run."""
    if choice != 'auto':
        if choice == 'cuda' and not any(g.get('vendor') == 'nvidia' and float(g.get('vram_gib') or 0) >= 2 for g in hw.get('gpus', [])):
            # CUDA is optional: explicit CUDA requests on non-NVIDIA/low-VRAM systems degrade safely.
            return 'cpu'
        return choice
    if any(g['vendor'] == 'nvidia' and g['vram_gib'] >= 2 for g in hw.get('gpus', [])):
        return 'cuda'
    if hw.get('vulkan_available') and any(
            g['vendor'] in ('amd', 'intel') and g['discrete'] and g['vram_gib'] >= 4
            for g in hw.get('gpus', [])):
        return 'vulkan'
    return 'cpu'


def usable_memory_gib(hw, backend):
    """Memory the model may claim without starving Windows."""
    if backend in ('cuda', 'vulkan'):
        vram = float(hw.get('vram_gib') or 0)
        if vram > 0:
            return vram * 0.85
    return float(hw.get('ram_gib') or 8.0) * 0.45


def select_model(hw, backend):
    """Return (tier, spec, reason) sized for the detected memory."""
    usable = usable_memory_gib(hw, backend)
    disk = float(hw.get('disk_free_gib') or 0)
    if usable >= 9:
        tier = 'large'
    elif usable >= 4:
        tier = 'balanced'
    elif usable >= 1.8:
        tier = 'light'
    else:
        tier = 'ultralight'
    order = ['large', 'balanced', 'light', 'ultralight']
    while tier != 'ultralight':
        spec = MODELS[tier]
        if disk == 0 or disk >= spec['size'] / GIB * 1.6:
            break
        tier = order[order.index(tier) + 1]
    spec = MODELS[tier]
    source = 'VRAM' if backend in ('cuda', 'vulkan') and float(hw.get('vram_gib') or 0) > 0 else 'RAM'
    reason = f'{usable:.1f} GiB usable {source}; {spec["size"] / GIB:.1f} GiB download'
    return tier, spec, reason


def context_size(hw, spec):
    usable = float(hw.get('ram_gib') or 8.0)
    # Paiesta defaults to a practical 64K context on workstations with
    # at least 24 GiB RAM, while keeping smaller systems within safer limits.
    if usable >= 24:
        ctx = 65536
    elif usable >= 12:
        ctx = 32768
    else:
        ctx = 16384
    return int(min(ctx, spec['max_ctx']))


def llama_options(hw, backend, spec):
    physical = int(hw.get('physical_cores') or 0) or max(1, int(hw.get('logical_cores') or 4) - 1)
    threads = max(1, min(physical, 16))
    return {
        'threads': threads,
        'threads_batch': threads,
        'ctx_size': context_size(hw, spec),
        'ngl': 999 if backend in ('cuda', 'vulkan') else 0,
        'flash_attn': 'auto',
    }


def describe(hw, backend, spec=None, options=None):
    lines = [
        f"CPU: {hw['cpu']} ({hw['physical_cores']} cores / {hw['logical_cores']} threads)",
        f"RAM: {hw['ram_gib']:.1f} GiB ({hw['ram_free_gib']:.1f} GiB free)",
    ]
    for gpu in hw.get('gpus', []):
        if gpu['vendor'] != 'none':
            lines.append(f"GPU: {gpu['name']} ({gpu['vram_gib']:.1f} GiB VRAM)")
    lines.append(f"Backend: {backend}")
    if spec:
        lines.append(f"Model: {spec['id']} ({spec['size'] / GIB:.2f} GiB)")
    if options:
        lines.append(f"llama.cpp: ngl={options['ngl']}, threads={options['threads']}, ctx={options['ctx_size']}")
    return '\n'.join(lines)


def write_json(root, hw, backend, spec, options, origin=None):
    path = root / 'models' / 'hardware.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        'detected': hw,
        'backend': backend,
        'model': spec,
        'llama': options,
        'model_origin': origin,
    }, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return path
