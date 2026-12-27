"""Paiesta Core: process supervisor.

Owns every managed subprocess handle (llama.cpp, SearXNG, Search API
broker, Scheduler Service, the OpenCode agent) for its whole lifetime, plus
resource telemetry and model management. Exposes a small loopback
JSON/HTTP API (see supervisor-api-v0.1.md) so a GUI client never touches a
process table, a port, or GPU telemetry directly, and never blocks its own
UI thread waiting on any of this.

This replaces logic that used to live in Control.ps1 / Manager.ps1 /
Resources.ps1 / Open-Agent.ps1. Each ported function says which PowerShell
function it replaces, for anyone diffing behaviour against the old code.
"""
import argparse, base64, contextlib, datetime as dt, json, os, pathlib, platform, re
import secrets, shutil, socket, subprocess, sys, threading, time
import urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn

import psutil

ROOT = pathlib.Path(__file__).resolve().parents[1]
PORT = 8892
LOGS = ROOT / 'logs'
CONTROL_DIR = ROOT / 'control'
OWNER_PATH = LOGS / 'agent-owner.json'
AGENT_MODE_PATH = CONTROL_DIR / 'agent-mode.txt'
MODEL_LIMIT_PATH = CONTROL_DIR / 'model-limit.txt'
MODELS_INI = ROOT / 'models' / 'models.ini'
OPENCODE_CONFIG = ROOT / 'opencode.json'
IS_WINDOWS = platform.system() == 'Windows'

_log_lock = threading.Lock()


def utc(ts=None):
    return dt.datetime.fromtimestamp(time.time() if ts is None else ts, dt.timezone.utc).isoformat()


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'), sort_keys=True)


def log(msg):
    line = '{0}  {1}'.format(dt.datetime.now().strftime('%H:%M:%S'), msg)
    with _log_lock:
        try:
            LOGS.mkdir(parents=True, exist_ok=True)
            with open(LOGS / 'supervisor.log', 'a', encoding='utf-8') as f:
                f.write(line + '\n')
        except OSError:
            pass


class SupervisorError(Exception):
    """A deliberate, user-facing failure - mirrors the PowerShell `throw`
    strings so existing logs/screenshots/habits stay meaningful. status is
    the HTTP status to answer with."""
    def __init__(self, message, status=409):
        super().__init__(message)
        self.status = status


# --- platform path helpers --------------------------------------------------

def venv_python(venv_dir: pathlib.Path) -> pathlib.Path:
    return venv_dir / ('Scripts/python.exe' if IS_WINDOWS else 'bin/python')


def llama_server_exe() -> pathlib.Path:
    return ROOT / ('llama-server.exe' if IS_WINDOWS else 'llama-server')


def popen_kwargs():
    """Hidden/no-window child process, matching -WindowStyle Hidden. A no-op
    on Linux/macOS, where there is no console window to hide."""
    if IS_WINDOWS:
        return {'creationflags': subprocess.CREATE_NO_WINDOW}
    return {}


# --- process / network primitives -------------------------------------------
# These four replace Control.ps1's PortBusy / Healthy / Tree / EndpointOwned.
# Tree() in particular used to re-run a full, unfiltered Win32_Process
# enumeration (every process on the machine) on every call; psutil.Process
# .children(recursive=True) only walks the one process's own descendants, on
# every OS, via each OS's native process-snapshot API rather than WMI - so
# this is not just moved off the UI thread, it is a fundamentally cheaper
# operation than what it replaces.

def port_busy(port, timeout=0.2):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        try:
            s.connect(('127.0.0.1', port))
            return True
        except OSError:
            return False


def healthy(port, path, timeout=1.0):
    try:
        with urllib.request.urlopen('http://127.0.0.1:%d%s' % (port, path), timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def process_tree_pids(root_pid):
    """All pids in the process tree rooted at root_pid, root included."""
    try:
        root = psutil.Process(root_pid)
    except psutil.NoSuchProcess:
        return set()
    pids = {root_pid}
    try:
        for child in root.children(recursive=True):
            pids.add(child.pid)
    except psutil.NoSuchProcess:
        pass
    return pids


def endpoint_owned(port, owned_pids):
    """True if every listener on `port` is inside owned_pids, False if some
    foreign process holds it, or None if ownership could not be determined
    on this OS (e.g. unprivileged psutil.net_connections() on macOS) - the
    caller treats None the same as the old 'Port ownership unverified'
    state, never as a silent pass."""
    try:
        conns = psutil.net_connections(kind='tcp')
    except (psutil.AccessDenied, PermissionError):
        return None
    owners = {c.pid for c in conns
              if c.pid and c.status == psutil.CONN_LISTEN and c.laddr and c.laddr.port == port}
    if not owners:
        return False
    return owners.issubset(owned_pids)


def process_matches(pid, created, exe):
    """Verifies identity by PID *and* creation time (and, where available,
    executable path) - the same double-check Control.ps1's ProcessMatches
    does, so a reused PID can never be mistaken for the process we started."""
    try:
        p = psutil.Process(pid)
        if abs(p.create_time() - created) > 0.5:
            return False
        if exe:
            try:
                if p.exe() and p.exe() != exe:
                    return False
            except (psutil.AccessDenied, psutil.ZombieProcess):
                pass
        return True
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return False


def kill_tree(pid, timeout=8):
    """SIGTERM the whole tree, then SIGKILL whatever is left - the
    cross-platform equivalent of `taskkill /PID x /T /F`."""
    try:
        root = psutil.Process(pid)
    except psutil.NoSuchProcess:
        return
    procs = root.children(recursive=True) + [root]
    for p in procs:
        try:
            p.terminate()
        except psutil.NoSuchProcess:
            pass
    _gone, alive = psutil.wait_procs(procs, timeout=timeout)
    for p in alive:
        try:
            p.kill()
        except psutil.NoSuchProcess:
            pass


# --- model limit (Manager.ps1: GetModelLimit) -------------------------------

def get_model_limit():
    try:
        v = int(MODEL_LIMIT_PATH.read_text(encoding='utf-8').strip())
        if 1 <= v <= 3:
            return v
    except (OSError, ValueError):
        pass
    return 1


def read_api_pool_enabled(settings_yml: pathlib.Path):
    """Same tiny hand-rolled YAML scan Control.ps1 did - looking for the
    `- name: api pool` block's `disabled:` flag - rather than adding a YAML
    dependency for one boolean."""
    if not settings_yml.is_file():
        return False
    inside = False
    for raw in settings_yml.read_text(encoding='utf-8', errors='ignore').splitlines():
        norm = raw.strip().replace('"', '').replace("'", '')
        if norm == '- name: api pool':
            inside = True
            continue
        if inside and norm.startswith('- name:'):
            break
        if inside:
            m = __import__('re').match(r'^disabled:\s*(true|false)\s*$', norm)
            if m:
                return m.group(1).lower() == 'false'
    return False


# --- managed services (Control.ps1: $services, StartService, StopService) --

class ManagedService:
    def __init__(self, spec):
        self.spec = spec
        self.lock = threading.RLock()
        self.process = None          # subprocess.Popen, once owned
        self.out_f = self.err_f = None
        self.started = None          # epoch seconds
        self.ready_logged = False
        self.restart_pending = False

    @property
    def name(self):
        return self.spec['name']

    @property
    def port(self):
        return self.spec['port']

    @property
    def disabled(self):
        return bool(self.spec.get('disabled', False))

    def exe(self):
        return self.spec['exe']()

    def owned(self):
        return self.process is not None and self.process.poll() is None


def build_services():
    sr = ROOT / 'searxng-windows'
    sp = str(venv_python(sr / '.venv'))
    broker_disabled = not read_api_pool_enabled(sr / 'config' / 'settings.yml')
    specs = [
        {
            'name': 'llama.cpp',
            'exe': lambda: str(llama_server_exe()),
            'args': lambda: ['--models-preset', str(MODELS_INI), '--models-max', str(get_model_limit()),
                              '--jinja', '--host', '127.0.0.1', '--port', '9931'],
            'cwd': str(ROOT), 'port': 9931, 'health': '/health', 'env': {},
            'required': True, 'disabled': False,
        },
        {
            'name': 'SearXNG',
            'exe': lambda: sp,
            'args': lambda: [str(sr / 'searxng' / 'searx' / 'webapp.py')],
            'cwd': str(sr / 'searxng'), 'port': 8888, 'health': '/',
            'env': {'SEARXNG_SETTINGS_PATH': str(sr / 'config' / 'settings.yml'), 'PYTHONUTF8': '1'},
            'required': True, 'disabled': False,
        },
        {
            'name': 'Search API broker',
            'exe': lambda: sp,
            'args': lambda: [str(sr / 'api_pool' / 'app.py')],
            'cwd': str(sr), 'port': 8890, 'health': '/health',
            'env': {'API_POOL_ENV_FILE': str(sr / 'config' / 'api-pool.env'), 'PYTHONUTF8': '1'},
            'required': False, 'disabled': broker_disabled,
        },
        {
            'name': 'Scheduler Service',
            'exe': lambda: str(venv_python(ROOT / '.venv-mcp1')),
            'args': lambda: [str(ROOT / 'scheduler' / 'engine.py'), 'serve'],
            'cwd': str(ROOT), 'port': 8891, 'health': '/health',
            'env': {'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8'},
            'required': True, 'disabled': False,
        },
    ]
    return {s['name']: ManagedService(s) for s in specs}


SERVICES = build_services()


def llama_model_state_label():
    """Only called when the router itself is reachable; a failure here just
    falls back to the generic label rather than raising."""
    try:
        models = read_models()
    except Exception:
        return 'Router ready / model unverified'
    if not models:
        return 'Router ready / no model loaded'
    statuses = {model_status(m) for m in models}
    if 'loading' in statuses:
        return 'Model loading'
    if 'loaded' in statuses:
        return 'Healthy'
    return 'Router ready / no model loaded'


def service_state(svc: ManagedService):
    owned = svc.owned()
    busy = port_busy(svc.port)
    exe_installed = pathlib.Path(svc.exe()).exists()
    state, pid, started_utc, uptime = 'Stopped', None, None, None
    if svc.disabled:
        state = 'Disabled'
    elif owned:
        pid = svc.process.pid
        started_utc = utc(svc.started)
        elapsed = time.time() - svc.started
        uptime = elapsed
        owned_pids = process_tree_pids(pid)
        eo = endpoint_owned(svc.port, owned_pids) if busy else False
        ok = healthy(svc.port, svc.spec['health']) if (busy and eo) else False
        if ok:
            state = llama_model_state_label() if svc.name == 'llama.cpp' else 'Healthy'
        elif busy and eo is False:
            state = 'Port ownership unverified'
        elif busy and eo is None:
            state = 'Port ownership unknown (unprivileged on this OS)'
        elif elapsed < 120:
            state = 'Starting'
        else:
            state = 'Unhealthy'
        if svc.restart_pending and state in ('Starting', 'Model loading'):
            state = 'Restarting'
        if state in ('Healthy', 'Router ready / no model loaded') and not svc.ready_logged:
            svc.ready_logged = True
            log('Ready: %s, PID %s, startup %.1fs' % (svc.name, pid, elapsed))
    elif busy:
        state = 'External / port busy'
    elif svc.process is not None:
        state = 'Exited'
    elif not exe_installed:
        state = 'Not installed'
    return {
        'name': svc.name, 'port': svc.port, 'required': bool(svc.spec.get('required', False)),
        'disabled': svc.disabled, 'installed': exe_installed, 'owned': owned, 'pid': pid,
        'started_utc': started_utc, 'uptime_seconds': uptime, 'port_busy': busy, 'state': state,
    }


def start_service(svc: ManagedService):
    with svc.lock:
        if svc.owned():
            return service_state(svc)
        if svc.disabled:
            raise SupervisorError('%s is disabled' % svc.name, status=503)
        exe = svc.exe()
        if not pathlib.Path(exe).exists():
            raise SupervisorError('%s executable not installed' % svc.name, status=503)
        if port_busy(svc.port):
            raise SupervisorError('%s: port already in use; will not adopt or stop foreign process' % svc.name)
        args = svc.spec['args']()
        env = dict(os.environ)
        env.update(svc.spec.get('env', {}))
        LOGS.mkdir(parents=True, exist_ok=True)
        tag = ''.join(ch if ch.isalnum() else '_' for ch in svc.name)
        stamp = time.strftime('%Y%m%d-%H%M%S')
        out_f = open(LOGS / ('%s-%s.log' % (tag, stamp)), 'wb')
        err_f = open(LOGS / ('%s-%s.err.log' % (tag, stamp)), 'wb')
        try:
            proc = subprocess.Popen([exe, *args], cwd=svc.spec['cwd'], env=env,
                                     stdout=out_f, stderr=err_f, **popen_kwargs())
        except OSError as e:
            out_f.close(); err_f.close()
            raise SupervisorError('%s failed to start: %s' % (svc.name, e), status=500)
        svc.process, svc.out_f, svc.err_f = proc, out_f, err_f
        svc.started, svc.ready_logged = time.time(), False
        log('Started %s, PID %d; awaiting health check' % (svc.name, proc.pid))
        return service_state(svc)


def stop_service(svc: ManagedService):
    with svc.lock:
        if not svc.owned():
            if port_busy(svc.port):
                raise SupervisorError('External port owner: %s' % svc.name)
            return service_state(svc)
        pid = svc.process.pid
        log('Stopping %s, PID %d' % (svc.name, pid))
        kill_tree(pid)
        deadline = time.time() + 12
        verified = False
        while time.time() < deadline:
            if svc.process.poll() is not None and not port_busy(svc.port):
                verified = True
                break
            time.sleep(0.25)
        if not verified:
            raise SupervisorError('Stop not verified: %s' % svc.name)
        for f in (svc.out_f, svc.err_f):
            try:
                f and f.close()
            except OSError:
                pass
        log('Stop verified: %s, previous PID %d exited and port free' % (svc.name, pid))
        svc.process = svc.out_f = svc.err_f = svc.started = None
        svc.ready_logged = False
        return service_state(svc)


def restart_service(svc: ManagedService):
    with svc.lock:
        if not svc.owned():
            raise SupervisorError('Restart requires an owned running server; use Start')
        old_pid = svc.process.pid
        svc.restart_pending = True
        try:
            stop_service(svc)
            result = start_service(svc)
        finally:
            svc.restart_pending = False
        if result['pid'] == old_pid:
            raise SupervisorError('New PID is identical; restart not verified', status=500)
        return result





def _router_post(path, body, timeout):
    data = json.dumps(body).encode('utf-8')
    req = urllib.request.Request('http://127.0.0.1:9931' + path, data=data,
                                  headers={'Content-Type': 'application/json'}, method='POST')
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8'))


def _router_get(path, timeout):
    with urllib.request.urlopen('http://127.0.0.1:9931' + path, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8'))


def model_status(m):
    status = m.get('status')
    if isinstance(status, str):
        return status
    if isinstance(status, dict):
        if status.get('failed'):
            return 'failed'
        if status.get('value'):
            return str(status['value'])
    return 'unknown'


def read_models():
    """Manager.ps1: ReadModels."""
    router_guard()
    try:
        r = _router_get('/models', timeout=3)
    except Exception as e:
        raise SupervisorError('Router request failed: %s' % e, status=502)
    data = r.get('data')
    if data is None:
        raise SupervisorError('Router did not return model data', status=502)
    return [m for m in data if m]


def model_action(verb, name):
    """Manager.ps1: ModelAction. verb is 'load' or 'unload'."""
    router_guard()
    try:
        r = _router_post('/models/' + verb, {'model': name}, timeout=8)
    except Exception as e:
        raise SupervisorError('Router request failed: %s' % e, status=502)
    if r.get('success') is not True:
        raise SupervisorError('Router did not confirm %s for %s' % (verb, name), status=502)
    log('Router accepted %s for %s; refresh status to verify.' % (verb, name))


def preset_sections():
    """Manager.ps1: PresetSections - [name] -> ctx-size, skipping the [*]
    defaults section."""
    out = []
    section = ''
    for line in MODELS_INI.read_text(encoding='utf-8').splitlines():
        m = re.match(r'^\s*\[([^\]]+)\]', line)
        if m:
            section = m.group(1)
            continue
        if section and section != '*':
            m = re.match(r'^\s*ctx-size\s*=\s*(\d+)', line)
            if m:
                out.append({'name': section, 'context': int(m.group(1))})
    return out


def save_context(name, size):
    """Manager.ps1: SaveContext - validates both files fully before writing
    either, backs both up, writes via temp file + atomic os.replace, and
    rolls back from the backup on any failure partway through."""
    svc = SERVICES['llama.cpp']
    if svc.owned() or port_busy(svc.port):
        raise SupervisorError('Stop llama Router before changing context settings.')
    if not (1024 <= size <= 262144):
        raise SupervisorError('Context must be between 1024 and 262144.', status=400)
    if not MODELS_INI.is_file():
        raise SupervisorError('models.ini not found.', status=503)
    if not OPENCODE_CONFIG.is_file():
        raise SupervisorError('Paiesta opencode.json not found.', status=503)

    lines = MODELS_INI.read_text(encoding='utf-8').splitlines()
    section, count = '', 0
    for i, line in enumerate(lines):
        m = re.match(r'^\s*\[([^\]]+)\]', line)
        if m:
            section = m.group(1)
            continue
        if section == name and re.match(r'^\s*ctx-size\s*=', line):
            lines[i] = 'ctx-size = %d' % size
            count += 1
    if count != 1:
        raise SupervisorError('Expected exactly one context setting in models.ini; no change made.', status=409)

    cfg = json.loads(OPENCODE_CONFIG.read_text(encoding='utf-8'))
    providers = cfg.get('providers') or {}
    local = providers.get('paiesta-local') or {}
    models = local.get('models')
    if not models:
        raise SupervisorError('Paiesta local model provider is missing from opencode.json.', status=409)
    model_entry = models.get(name)
    if not model_entry:
        raise SupervisorError("Model '%s' is missing from opencode.json; no change made." % name, status=404)
    if not model_entry.get('limit'):
        raise SupervisorError("Model '%s' has no limit configuration in opencode.json; no change made." % name, status=409)
    model_entry['limit']['context'] = size

    stamp = time.strftime('%Y%m%d-%H%M%S-') + ('%03d' % (time.time() % 1 * 1000))
    ini_backup = MODELS_INI.with_name(MODELS_INI.name + '.backup-%s.bak' % stamp)
    json_backup = OPENCODE_CONFIG.with_name(OPENCODE_CONFIG.name + '.backup-%s.bak' % stamp)
    ini_tmp = MODELS_INI.with_name(MODELS_INI.name + '.tmp-%s' % stamp)
    json_tmp = OPENCODE_CONFIG.with_name(OPENCODE_CONFIG.name + '.tmp-%s' % stamp)
    shutil.copyfile(MODELS_INI, ini_backup)
    shutil.copyfile(OPENCODE_CONFIG, json_backup)
    ini_replaced = json_replaced = False
    try:
        ini_tmp.write_text('\n'.join(lines) + '\n', encoding='utf-8')
        json_tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
        os.replace(ini_tmp, MODELS_INI); ini_replaced = True
        os.replace(json_tmp, OPENCODE_CONFIG); json_replaced = True
    except OSError as e:
        if ini_replaced:
            shutil.copyfile(ini_backup, MODELS_INI)
        if json_replaced:
            shutil.copyfile(json_backup, OPENCODE_CONFIG)
        raise SupervisorError('Context update failed; original configuration was restored where necessary. %s' % e, status=500)
    finally:
        for t in (ini_tmp, json_tmp):
            with contextlib.suppress(OSError):
                t.unlink()
    log('Context saved in models.ini and opencode.json: %s = %d. Restart Router and Agent; backups: %s ; %s'
        % (name, size, ini_backup, json_backup))


# --- resources (Resources.ps1) ----------------------------------------------
# CPU/RAM use psutil directly - cross-platform from day one, and simpler
# than the original's Win32_Processor/Win32_OperatingSystem WMI queries.
# GPU/VRAM still shells out to nvidia-smi (same as before; it works on
# Linux too) and is None when unavailable (no NVIDIA GPU - e.g. Apple
# Silicon, or no driver) rather than raising.

psutil.cpu_percent(interval=None)  # primes psutil's internal sample window


def read_resources():
    cpu = {'percent': psutil.cpu_percent(interval=None), 'logical_processors': psutil.cpu_count(logical=True)}
    vm = psutil.virtual_memory()
    ram = {'percent': vm.percent, 'used_mib': round((vm.total - vm.available) / 1048576, 1),
           'total_mib': round(vm.total / 1048576, 1)}
    gpu = vram = None
    nvidia_smi = shutil.which('nvidia-smi.exe' if IS_WINDOWS else 'nvidia-smi')
    if nvidia_smi:
        try:
            out = subprocess.run(
                [nvidia_smi, '--query-gpu=name,memory.used,memory.total,utilization.gpu,temperature.gpu',
                 '--format=csv,noheader,nounits'],
                capture_output=True, text=True, timeout=3, **popen_kwargs()).stdout
            name, used, total, util, temp = [p.strip() for p in out.strip().splitlines()[0].split(',')]
            used, total = float(used), float(total)
            if total > 0:
                gpu = {'percent': float(util), 'name': name, 'temp_c': float(temp)}
                vram = {'percent': round(100 * used / total, 1), 'used_mib': used, 'total_mib': total}
        except (subprocess.TimeoutExpired, OSError, ValueError, IndexError):
            pass  # GPU telemetry unavailable; gpu/vram stay None, same as the old "unavailable" fallback
    return {'cpu': cpu, 'ram': ram, 'gpu': gpu, 'vram': vram}


# --- settings ----------------------------------------------------------------

def get_agent_mode():
    try:
        v = AGENT_MODE_PATH.read_text(encoding='utf-8').strip()
        if v in ('Auto', 'Desktop', 'Web'):
            return v
    except OSError:
        pass
    return 'Auto'


def set_agent_mode(mode):
    if mode not in ('Auto', 'Desktop', 'Web'):
        raise SupervisorError("mode must be 'Auto', 'Desktop', or 'Web'", status=400)
    CONTROL_DIR.mkdir(parents=True, exist_ok=True)
    AGENT_MODE_PATH.write_text(mode, encoding='utf-8')


def router_guard():
    """Manager.ps1: RouterGuard - llama.cpp must be owned and verified
    before any model-management call is allowed to touch it."""
    svc = SERVICES['llama.cpp']
    owned_pids = process_tree_pids(svc.process.pid) if svc.owned() else set()
    if not svc.owned() or not endpoint_owned(svc.port, owned_pids):
        raise SupervisorError('Start the owned Paiesta llama Router first. External servers are not controlled.', status=409)


# --- agent lifecycle (Manager.ps1: AgentRecord/UpdateAgentTree/StopAgent;  -
#      Open-Agent.ps1: Start-DesktopAgent/Start-WebAgent)                  -
#
# NOTE ON PLATFORM COVERAGE: the Windows install paths below are a direct,
# faithful port of Open-Agent.ps1's Get-DesktopPath/Get-CliPath and have the
# same behaviour as today. The macOS/Linux candidate paths are my best
# placeholder guess at where a packaged OpenCode build would land on those
# OSes - they have NOT been verified against a real install, because this
# sandbox has neither OS available to test against. Treat them as a TODO to
# confirm once OpenCode is actually installed on a Mac/Linux box, same as
# any other unverified assumption in a cross-platform port.

_agent_lock = threading.Lock()


def agent_record():
    if OWNER_PATH.is_file():
        try:
            return json.loads(OWNER_PATH.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return None
    return None


def write_agent_record(record):
    LOGS.mkdir(parents=True, exist_ok=True)
    OWNER_PATH.write_text(dump(record), encoding='utf-8')


def find_desktop_exe():
    if IS_WINDOWS:
        local = os.environ.get('LOCALAPPDATA', '')
        pf = os.environ.get('ProgramFiles', '')
        pf86 = os.environ.get('ProgramFiles(x86)')
        candidates = [
            pathlib.Path(local) / 'Programs' / 'ai.opencode.desktop' / 'OpenCode.exe',
            pathlib.Path(pf) / 'ai.opencode.desktop' / 'OpenCode.exe',
            pathlib.Path(pf) / 'OpenCode' / 'OpenCode.exe',
        ]
        if pf86:
            candidates.append(pathlib.Path(pf86) / 'OpenCode' / 'OpenCode.exe')
    elif platform.system() == 'Darwin':
        # PLACEHOLDER - unverified; confirm the real bundle path/name once tested.
        candidates = [pathlib.Path('/Applications/OpenCode.app/Contents/MacOS/OpenCode')]
    else:
        # PLACEHOLDER - unverified; confirm the real install path once tested.
        candidates = [
            pathlib.Path.home() / '.local/share/ai.opencode.desktop/OpenCode',
            pathlib.Path('/opt/OpenCode/OpenCode'),
        ]
    for c in candidates:
        if c.is_file():
            return c
    return None


def find_cli_exe():
    name = 'opencode.exe' if IS_WINDOWS else 'opencode'
    if IS_WINDOWS:
        candidates = [
            pathlib.Path(os.environ.get('LOCALAPPDATA', '')) / 'Programs' / 'OpenCode' / 'opencode.exe',
            pathlib.Path(os.environ.get('LOCALAPPDATA', '')) / 'Programs' / 'opencode' / 'opencode.exe',
            pathlib.Path(os.environ.get('USERPROFILE', '')) / 'scoop' / 'shims' / 'opencode.exe',
        ]
        for c in candidates:
            if c.is_file():
                return c
    found = shutil.which(name)
    return pathlib.Path(found) if found else None


def free_loopback_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def xdg_env(profile_dir: pathlib.Path):
    sub = {'XDG_CONFIG_HOME': 'config', 'XDG_DATA_HOME': 'data',
           'XDG_CACHE_HOME': 'cache', 'XDG_STATE_HOME': 'state'}
    env = {}
    for key, leaf in sub.items():
        d = profile_dir / leaf
        d.mkdir(parents=True, exist_ok=True)
        env[key] = str(d)
    return env


def agent_base_env(config_path, profile_dir):
    env = dict(os.environ)
    env.update(xdg_env(profile_dir))
    env['OPENCODE_CONFIG'] = str(config_path)
    env['OPENCODE_CONFIG_DIR'] = str(ROOT / '.opencode')
    return env


def start_desktop_agent(exe, config_path, profile_dir):
    env = agent_base_env(config_path, profile_dir)
    started = time.time()
    proc = subprocess.Popen([str(exe)], cwd=str(ROOT), env=env)
    time.sleep(0.9)
    if proc.poll() is not None:
        still = [p for p in psutil.process_iter(['name']) if p.info['name'] in ('OpenCode.exe', 'OpenCode')]
        if not still:
            raise SupervisorError('OpenCode Desktop exited during startup.', status=500)
    created, resolved_exe = started, str(exe)
    try:
        p = psutil.Process(proc.pid)
        created, resolved_exe = p.create_time(), (_safe_exe(p) or str(exe))
    except psutil.NoSuchProcess:
        pass
    return {'pid': proc.pid, 'created': created, 'exe': resolved_exe, 'process_name': exe.name,
            'mode': 'Desktop', 'launch_utc': utc(started), 'children': [],
            'url': None, 'password': None, 'port': None}


def start_web_agent(exe, config_path, profile_dir):
    env = agent_base_env(config_path, profile_dir)
    port = free_loopback_port()
    password = secrets.token_urlsafe(32)
    env['OPENCODE_PASSWORD'] = password
    LOGS.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime('%Y%m%d-%H%M%S')
    err_path = LOGS / ('OpenCode-Web-%s.err.log' % stamp)
    err_f = open(err_path, 'wb')
    started = time.time()
    proc = subprocess.Popen([str(exe), 'serve', '--hostname', '127.0.0.1', '--port', str(port)],
                             cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL, stderr=err_f,
                             **popen_kwargs())
    deadline = time.time() + 20
    ready = False
    while time.time() < deadline:
        time.sleep(0.35)
        if proc.poll() is not None:
            err_f.close()
            detail = err_path.read_text(encoding='utf-8', errors='ignore') if err_path.exists() else ''
            raise SupervisorError('OpenCode CLI server exited during startup. %s' % detail, status=500)
        if port_busy(port):
            ready = True
            break
    if not ready:
        raise SupervisorError('OpenCode CLI did not listen on 127.0.0.1:%d within 20 seconds.' % port, status=500)
    created, resolved_exe = started, str(exe)
    try:
        p = psutil.Process(proc.pid)
        created, resolved_exe = p.create_time(), (_safe_exe(p) or str(exe))
    except psutil.NoSuchProcess:
        pass
    time.sleep(0.3)
    return {'pid': proc.pid, 'created': created, 'exe': resolved_exe, 'process_name': exe.name,
            'mode': 'Web', 'launch_utc': utc(started), 'children': [],
            'url': 'http://127.0.0.1:%d/' % port, 'password': password, 'port': port,
            'stderr': str(err_path)}


def agent_start(mode='Auto'):
    with _agent_lock:
        existing = agent_record()
        if existing and process_matches(existing['pid'], existing['created'], existing.get('exe')):
            raise SupervisorError('OpenCode %s is already running under Paiesta control.' % existing['mode'])
        config = OPENCODE_CONFIG
        if not config.is_file():
            raise SupervisorError('Paiesta opencode.json not found.', status=503)
        profile = ROOT / 'opencode-profile'
        desktop, cli = find_desktop_exe(), find_cli_exe()
        selected = mode
        if selected == 'Auto':
            selected = 'Desktop' if desktop else 'Web'
        record = None
        if selected == 'Desktop':
            if not desktop:
                if mode == 'Auto' and cli:
                    selected = 'Web'
                else:
                    raise SupervisorError('OpenCode Desktop is not installed.', status=503)
            else:
                try:
                    record = start_desktop_agent(desktop, config, profile)
                except SupervisorError:
                    if mode == 'Auto' and cli:
                        log('Desktop startup failed; falling back to CLI Web.')
                        selected = 'Web'
                    else:
                        raise
        if selected == 'Web' and record is None:
            if not cli:
                raise SupervisorError('OpenCode CLI not found. Install the standalone CLI or select Desktop mode.', status=503)
            record = start_web_agent(cli, config, profile)
        write_agent_record(record)
        log('OpenCode %s launch complete, PID %d' % (record['mode'], record['pid']))
        return record


def update_agent_tree():
    """Refreshes and persists the recorded agent's descendants, using psutil
    instead of a fresh WMI scan. Each child is stored as its own
    {pid, created, exe} - not a bare pid - so a later kill can re-verify
    identity instead of trusting a pid number that may since have been
    reused by something unrelated.

    Desktop mode's own launcher process can exit right after handing off to
    the real GUI process (same as Manager.ps1's comment describes); when the
    recorded root pid is gone, we look for a single direct child of that
    root, with the recorded exe, created within a short window after the
    recorded launch time, and adopt it as the live root to keep walking
    from - exactly the recovery Manager.ps1 performs.
    """
    record = agent_record()
    if not record:
        return None
    root_pid = record['pid']
    root_alive = process_matches(root_pid, record['created'], record.get('exe'))
    if not root_alive and record.get('mode') == 'Desktop' and record.get('launch_utc'):
        launch_ts = dt.datetime.fromisoformat(record['launch_utc']).timestamp()
        # Pass 1: direct child of the (now-exited) launcher. This is the
        # Windows case - WMI/psutil there keeps ParentProcessId pointing at
        # the dead launcher's pid indefinitely, so this alone is enough.
        # Pass 2 (no ppid check): on Linux/macOS, once the launcher actually
        # exits, the orphan is reparented to PID 1 (or a subreaper), so its
        # ppid no longer matches - fall back to exe + a narrow creation-time
        # window, which is specific enough given it's the exact OpenCode
        # binary launched in roughly the last 30 seconds.
        for require_ppid in (True, False):
            candidates = []
            for p in psutil.process_iter(['pid', 'ppid', 'exe', 'create_time']):
                try:
                    if require_ppid and p.info['ppid'] != root_pid:
                        continue
                    if (p.info['exe'] == record.get('exe')
                            and launch_ts - 1 <= p.info['create_time'] <= launch_ts + 30):
                        candidates.append(p.info['pid'])
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
            if len(candidates) == 1:
                root_pid, root_alive = candidates[0], True
                break
            if len(candidates) > 1:
                # Without ppid to disambiguate (the POSIX-reparenting pass),
                # more than one process sharing the same exe within the
                # window is genuinely ambiguous - e.g. the agent was
                # launched twice in quick succession, or (as a real sandbox
                # test for this code caught) the exe is a generic
                # interpreter shared by unrelated processes. Refuse to
                # guess: better to report the agent as not running than to
                # adopt - and later possibly kill - the wrong process.
                log('Agent handoff recovery: %d ambiguous candidates for exe %s, refusing to adopt any.'
                    % (len(candidates), record.get('exe')))
                break
    if not root_alive:
        return record  # genuinely gone; GET /agent reports it as not running
    pids = process_tree_pids(root_pid)
    children = []
    for pid in pids:
        if pid == record['pid']:
            continue
        try:
            p = psutil.Process(pid)
            children.append({'pid': pid, 'created': p.create_time(), 'exe': _safe_exe(p)})
        except psutil.NoSuchProcess:
            continue
    if root_pid != record['pid']:
        try:
            p = psutil.Process(root_pid)
            children.append({'pid': root_pid, 'created': p.create_time(), 'exe': _safe_exe(p)})
        except psutil.NoSuchProcess:
            pass
    record['children'] = children
    write_agent_record(record)
    return record


def _safe_exe(p):
    try:
        return p.exe()
    except (psutil.AccessDenied, psutil.ZombieProcess):
        return None


def _agent_live_root(record):
    """The pid to treat as 'currently running' for this record: the
    recorded root if it still matches, else the recovered handoff child
    found by update_agent_tree (present in record['children'])."""
    if process_matches(record['pid'], record['created'], record.get('exe')):
        return record['pid']
    for c in record.get('children', []):
        if c['pid'] != record['pid'] and process_matches(c['pid'], c['created'], c.get('exe')):
            return c['pid']
    return None


def agent_state():
    record = update_agent_tree()
    if not record:
        return {'mode': None, 'state': 'Stopped / not owned', 'pid': None, 'endpoint': 'On demand', 'owned': False}
    live_pid = _agent_live_root(record)
    if live_pid is None:
        return {'mode': record['mode'], 'state': 'Root exited / check backend', 'pid': None,
                'endpoint': record.get('url') or 'On demand', 'owned': False}
    state = 'Web process running' if record['mode'] == 'Web' else 'Desktop running'
    if record['mode'] == 'Web' and record.get('port'):
        state = 'Web ready' if healthy(record['port'], '/api/info', timeout=2) else 'Web process running / API not verified'
    return {'mode': record['mode'], 'state': state, 'pid': live_pid,
            'endpoint': record.get('url') or 'On demand', 'owned': True}


def agent_stop():
    with _agent_lock:
        record = update_agent_tree()
        if not record:
            leftover = [p for p in psutil.process_iter(['name'])
                        if p.info['name'] in ('OpenCode.exe', 'OpenCode', 'opencode.exe', 'opencode')]
            if leftover:
                raise SupervisorError('Unowned OpenCode is running. Close it manually; no foreign process was stopped.')
            return
        known = [{'pid': record['pid'], 'created': record['created'], 'exe': record.get('exe')}]
        known += record.get('children', [])
        for k in known:
            if process_matches(k['pid'], k['created'], k.get('exe')):
                kill_tree(k['pid'])
        deadline = time.time() + 10
        while time.time() < deadline:
            alive = [k['pid'] for k in known if process_matches(k['pid'], k['created'], k.get('exe'))]
            if not alive:
                break
            time.sleep(0.25)
        else:
            raise SupervisorError('Agent stop not verified: %s' % [k['pid'] for k in known])
        others = [p for p in psutil.process_iter(['name'])
                  if p.info['name'] in ('OpenCode.exe', 'OpenCode', 'opencode.exe', 'opencode')]
        if others:
            raise SupervisorError('An unowned or detached OpenCode remains; close it manually.')
        try:
            OWNER_PATH.unlink()
        except OSError:
            pass
        log('Owned OpenCode agent process tree stopped and verified.')


# --- HTTP layer --------------------------------------------------------
# Placed last, deliberately: everything above this point is plain Python
# that unit tests (and a future different transport) can call directly
# with no server involved. Only this section turns it into the contract
# in supervisor-api-v0.1.md.

class ThreadingHTTPServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True


class Handler(BaseHTTPRequestHandler):
    server_version = 'PaiestaSupervisor/0.1'

    def log_message(self, fmt, *args):
        pass  # routine request logging goes to supervisor.log via log(), not stderr

    def _reply(self, obj, status=200):
        body = dump(obj).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        with contextlib.suppress(BrokenPipeError, ConnectionResetError):
            self.wfile.write(body)

    def _ok(self, extra=None, status=200):
        self._reply(dict({'ok': True}, **(extra or {})), status)

    def _error(self, message, status=409):
        self._reply({'ok': False, 'error': message}, status)

    def _body_json(self):
        length = int(self.headers.get('Content-Length') or 0)
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode('utf-8') or '{}')
        except ValueError:
            raise SupervisorError('Malformed JSON body', status=400)

    def _dispatch(self, handler, *args):
        try:
            result = handler(*args)
            self._ok(result if isinstance(result, dict) else {})
        except SupervisorError as e:
            self._error(str(e), e.status)
        except Exception as e:
            log('Unhandled error on %s %s: %r' % (self.command, self.path, e))
            self._error('Internal error: %s' % e, status=500)

    def do_GET(self):
        parts = [p for p in self.path.split('?', 1)[0].split('/') if p]
        if parts == ['health']:
            self._dispatch(lambda: {'service': 'paiesta-supervisor', 'root': str(ROOT)})
        elif parts == ['services']:
            self._dispatch(lambda: {'services': [service_state(s) for s in SERVICES.values()]})
        elif parts == ['agent']:
            self._dispatch(agent_state)
        elif parts == ['models']:
            self._dispatch(lambda: {'limit': get_model_limit(), **_models_view()})
        elif parts == ['resources']:
            self._dispatch(read_resources)
        elif parts == ['settings', 'agent-mode']:
            self._dispatch(lambda: {'mode': get_agent_mode()})
        else:
            self._error('Unknown path: %s' % self.path, status=404)

    def do_POST(self):
        parts = [p for p in self.path.split('?', 1)[0].split('/') if p]
        try:
            body = self._body_json()
        except SupervisorError as e:
            self._error(str(e), e.status)
            return
        if len(parts) == 3 and parts[0] == 'services' and parts[2] in ('start', 'stop', 'restart'):
            svc = SERVICES.get(parts[1])
            if not svc:
                self._error('Unknown service: %s' % parts[1], status=404)
                return
            action = {'start': start_service, 'stop': stop_service, 'restart': restart_service}[parts[2]]
            self._dispatch(action, svc)
        elif parts == ['agent', 'start']:
            self._dispatch(lambda: dict(agent_start(body.get('mode', 'Auto')), launching=True))
        elif parts == ['agent', 'stop']:
            self._dispatch(agent_stop)
        elif len(parts) == 3 and parts[0] == 'models' and parts[2] in ('load', 'unload'):
            self._dispatch(lambda: model_action(parts[2], parts[1]))
        elif parts == ['models', 'limit']:
            self._dispatch(lambda: _set_model_limit(body.get('value')))
        elif len(parts) == 3 and parts[0] == 'models' and parts[2] == 'context':
            self._dispatch(lambda: save_context(parts[1], int(body.get('size', 0))))
        elif parts == ['settings', 'agent-mode']:
            self._dispatch(lambda: set_agent_mode(body.get('mode')))
        else:
            self._error('Unknown path: %s' % self.path, status=404)


def _models_view():
    preset = preset_sections()
    try:
        live = {m['id']: m for m in read_models()}
        note = None
    except SupervisorError as e:
        live, note = {}, str(e)
    out = []
    for p in preset:
        m = live.get(p['name'])
        out.append({'name': p['name'], 'state': model_status(m) if m else 'Unavailable / router offline',
                    'context': p['context']})
    for name, m in live.items():
        if name not in {p['name'] for p in preset}:
            out.append({'name': name, 'state': model_status(m), 'context': None})
    return {'models': out, 'note': note} if note else {'models': out}


def _set_model_limit(value):
    try:
        value = int(value)
    except (TypeError, ValueError):
        raise SupervisorError('value must be an integer 1-3', status=400)
    if not (1 <= value <= 3):
        raise SupervisorError('value must be between 1 and 3', status=400)
    CONTROL_DIR.mkdir(parents=True, exist_ok=True)
    MODEL_LIMIT_PATH.write_text(str(value), encoding='utf-8')
    return {'limit': value}


def serve(port=PORT):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            probe.bind(('127.0.0.1', port))
        except OSError:
            print('Port %d is already in use; another supervisor instance may be running.' % port, file=sys.stderr)
            sys.exit(1)
    httpd = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    log('Paiesta Supervisor listening on 127.0.0.1:%d' % port)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


def main():
    parser = argparse.ArgumentParser(description='Paiesta Core process supervisor')
    sub = parser.add_subparsers(dest='cmd', required=True)
    serve_p = sub.add_parser('serve', help='run the supervisor HTTP server (foreground)')
    serve_p.add_argument('--port', type=int, default=PORT)
    args = parser.parse_args()
    if args.cmd == 'serve':
        serve(args.port)


if __name__ == '__main__':
    main()
