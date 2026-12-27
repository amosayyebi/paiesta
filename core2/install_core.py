"""Paiesta Core 0.1 installer. Windows/Python 3.14 x64, no elevation required."""
from pathlib import Path
import argparse, configparser, datetime, json, os, shutil, subprocess, sys, re, secrets, sqlite3, hashlib

# Use the canonical PyPI index unless the caller explicitly supplied another one.
# Export both pip-compatible and uv-native settings so every child process inherits them.
_default_index = os.environ.get('PIP_INDEX_URL') or os.environ.get('UV_DEFAULT_INDEX') or 'https://pypi.org/simple'
os.environ.setdefault('PIP_INDEX_URL', _default_index)
os.environ.setdefault('UV_DEFAULT_INDEX', _default_index)
os.environ.setdefault('PIP_DEFAULT_TIMEOUT', '120')
os.environ.setdefault('UV_HTTP_TIMEOUT', '120')
os.environ.setdefault('UV_HTTP_CONNECT_TIMEOUT', '30')
os.environ.setdefault('UV_HTTP_RETRIES', '5')

import hardware
PACKAGE = Path(__file__).resolve().parent
PAYLOAD = PACKAGE / 'payload'
# runtime_download.py has one source of truth: payload/core/runtime_download.py.
# The installed copy is that same file, so the installer and the installed app
# can never drift apart.
sys.path.append(str(PAYLOAD / 'core'))
from runtime_download import runtime, TAG, download_model
import search_install
import ocr_install
HOME = Path.home().resolve()
TEXT = {'.py','.ps1','.bat','.cmd','.md','.txt','.json','.ini','.yml','.yaml'}


def build_matches(text, build):
    # Handles both "build 12189" and the legacy "version: 12189 (...)" output.
    return bool(re.search(r'\b(?:build\s*[:=]?\s*|version:\s*)'+re.escape(str(build))+r'\b',text,re.I))


def expected_build(downloaded, tag, source):
    """Build number the copied llama-server.exe must report."""
    if downloaded: return tag[1:]
    match = re.search(r'\bb(\d{4,})\b', str(source))
    return match.group(1) if match else '12189'


def version():
    try: return (PAYLOAD/'core'/'VERSION').read_text(encoding='utf-8-sig').strip() or '0.1.0'
    except OSError: return '2.1.1'


def link_or_copy(src, dest):
    """Prefer a hard link so a downloaded model is not stored twice."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and dest.stat().st_size == src.stat().st_size: return dest
    if dest.exists(): dest.unlink()
    try: os.link(src, dest)
    except OSError:
        partial = dest.with_name(dest.name + '.partial')
        shutil.copy2(src, partial)
        partial.replace(dest)
    return dest


def copy_model_file(source, target):
    """Copy one GGUF atomically so an interruption never leaves a half file registered."""
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file() and target.stat().st_size == source.stat().st_size:
        return target
    partial = target.with_name(target.name + '.partial')
    if partial.exists(): partial.unlink()
    with source.open('rb') as original, partial.open('xb') as copy:
        shutil.copyfileobj(original, copy, length=1024**2)
    partial.replace(target)
    return target


def apply_preset(preset, name, model_path, options):
    """Make one model section the single auto-loaded router entry."""
    if not preset.has_section(name): preset.add_section(name)
    preset.set(name, 'model', str(model_path))
    # Never recompute a value the shipped preset already authored.
    if not preset.has_option(name, 'ctx-size'): preset.set(name, 'ctx-size', str(options['ctx_size']))
    if not preset.has_option(name, 'ngl'): preset.set(name, 'ngl', str(options['ngl']))
    if not preset.has_option(name, 'threads'): preset.set(name, 'threads', str(options['threads']))
    for section in preset.sections():
        if section != '*' and preset.has_option(section, 'load-on-startup'):
            preset.remove_option(section, 'load-on-startup')
    preset.set(name, 'load-on-startup', '1')


def apply_hardware(preset, options):
    """Fill hardware sizing only into preset sections that do not state their own."""
    for section in preset.sections():
        if section == '*': continue
        if not preset.has_option(section, 'ngl'): preset.set(section, 'ngl', str(options['ngl']))
        if not preset.has_option(section, 'threads'): preset.set(section, 'threads', str(options['threads']))
        if not preset.has_option(section, 'ctx-size'): preset.set(section, 'ctx-size', str(options['ctx_size']))


def model_files(source):
    if not source.is_dir():
        raise ValueError('Model folder does not exist: '+str(source))
    files = []
    for candidate in sorted(source.rglob('*')):
        if candidate.suffix.lower() != '.gguf' or not candidate.is_file():
            continue
        if not candidate.resolve().is_relative_to(source):
            raise ValueError('Model points outside the selected folder: '+str(candidate))
        with candidate.open('rb') as stream:
            if stream.read(4) != b'GGUF':
                raise ValueError('Invalid GGUF header: '+str(candidate))
        files.append(candidate)
    if not any(is_model_file(candidate) for candidate in files):
        raise ValueError('No loadable GGUF model found in '+str(source))
    return files


def is_model_file(path):
    shard = re.search(r'-(\d{5})-of-\d{5}$', path.stem)
    return 'mmproj' not in path.name.lower() and (not shard or shard[1] == '00001')


def import_models(source, files, models, preset, config, options):
    catalog = config['providers']['paiesta-local']['models']
    imported = []
    for candidate in files:
        target = models / candidate.relative_to(source)
        copy_model_file(candidate, target)
        if not is_model_file(candidate):
            continue
        name = next((section for section in preset.sections()
                     if Path(preset.get(section, 'model', fallback='')).name.casefold()
                     == candidate.name.casefold() and section not in imported), None)
        if name is None:
            base = re.sub(r'[^A-Za-z0-9._-]+', '-', candidate.stem).strip('-') or 'local-model'
            name = base
            index = 2
            while name in catalog or preset.has_section(name):
                name = f'{base}-{index}'
                index += 1
            preset.add_section(name)
        # A preset section can exist without a matching provider catalog entry.
        # Register every imported model, otherwise configure() silently filters it out.
        catalog.setdefault(name, {'name': candidate.stem, 'capabilities': {
            'tools': False, 'input': ['text'], 'output': ['text']},
            'limit': {'context': options['ctx_size'], 'output': min(2048, options['ctx_size']//2)}})
        if preset.has_option(name, 'mmproj'):
            projector = candidate.with_name(Path(preset.get(name, 'mmproj')).name)
            if projector in files:
                preset.set(name, 'mmproj', str(target.with_name(projector.name)))
            else:
                preset.remove_option(name, 'mmproj')
                catalog[name]['capabilities']['input'] = ['text']
        preset.set(name, 'model', str(target))
        imported.append(name)
    selected = config['model'].split('/', 1)[-1]
    if selected not in imported:
        selected = imported[0]
    apply_preset(preset, selected, Path(preset.get(selected, 'model')), options)
    config['model'] = 'paiesta-local/'+selected
    print(f'Discovered {len(files)} GGUF file(s); registered {len(imported)} loadable model(s): ' + ', '.join(imported), flush=True)
    print(f'Only {selected} is marked load-on-startup; llama-server is configured with --models-max 1.', flush=True)
    return selected, Path(preset.get(selected, 'model'))


def choose_model_source(profile, source, interactive):
    if source is not None or profile != 'auto':
        return profile, source
    if not interactive:
        return 'skip', None
    while True:
        print('How do you want to set up a local model?', flush=True)
        print('  1) Use my model folder', flush=True)
        print('  2) Recommend a model for this computer', flush=True)
        print('  3) Set up later', flush=True)
        choice = input('Choose 1, 2, or 3 [3]: ').strip().strip('"')
        if not choice or choice == '3':
            return 'skip', None
        if choice == '2' or choice.lower() == ':download':
            return 'auto', None
        if choice == '1':
            while True:
                folder = input('Path to your GGUF model folder (Enter to go back): ').strip().strip('"')
                if not folder:
                    break
                candidate = Path(folder).expanduser().resolve()
                try:
                    model_files(candidate)
                except ValueError as error:
                    print(error, flush=True)
                else:
                    return 'existing', candidate
            continue
        # Backward-compatible: accept a folder path typed at the menu.
        candidate = Path(choice).expanduser().resolve()
        try:
            model_files(candidate)
        except ValueError as error:
            print(error, flush=True)
        else:
            return 'existing', candidate


def provision_optional(label, provision, root):
    """Run an optional provisioner; a failure never aborts the Core install."""
    try:
        provision(root)
        return True, None
    except Exception as error:
        message = str(error)
        print(f'{label} setup skipped (optional): {message}', flush=True)
        print(f'{label} repair: rerun the installer for this root, or install the dependency manually and retry.', flush=True)
        return False, message


def print_install_plan(root, model_profile, requested, local_files, hw, backend_kind, skip_ocr, skip_search):
    print('Installation plan:', flush=True)
    print(f'  Destination: {root}', flush=True)
    if local_files:
        total = sum(f.stat().st_size for f in local_files)
        print(f'  Model: use your folder {requested} ({len(local_files)} GGUF file(s), {total/1024**3:.2f} GiB; no download)', flush=True)
    elif model_profile in ('auto', 'ultralight', 'light', 'balanced', 'large'):
        if model_profile == 'auto':
            tier, spec, reason = hardware.select_model(hw, backend_kind)
        else:
            tier, spec, reason = model_profile, hardware.MODELS[model_profile], 'requested profile'
        print(f'  Model: recommend {spec["id"]} ({spec["file"]}, {spec["size"]/1024**3:.2f} GiB download; {reason})', flush=True)
    else:
        print('  Model: set up later (no download; add a model from Models before chatting)', flush=True)
    if skip_ocr:
        print('  OCR: skipped', flush=True)
    elif ocr_install.locate_tesseract():
        print('  OCR: Tesseract found; Persian and English data will be verified', flush=True)
    else:
        print('  OCR: Tesseract not found; installer will try winget (optional; Core installs without it)', flush=True)
    if skip_search:
        print('  Search: skipped', flush=True)
    elif search_install.ready():
        print('  Search: existing SearXNG detected on http://127.0.0.1:8888; it will be reused', flush=True)
    elif search_install._port_busy():
        print('  Search: port 8888 is occupied by another service; native SearXNG will be skipped', flush=True)
    else:
        print('  Search: native SearXNG will be installed (optional)', flush=True)


def choose_backend(hw, choice, interactive):
    backend_kind = hardware.select_backend(hw, choice)
    if (choice == 'auto' and backend_kind == 'cpu' and interactive
            and any(not gpu['discrete'] and gpu['vendor'] != 'none' for gpu in hw['gpus'])):
        print('Integrated GPU:', ', '.join(gpu['name'] for gpu in hw['gpus'] if not gpu['discrete']))
        if not hw['vulkan_available']:
            print('Vulkan loader not detected; Vulkan requires a compatible graphics driver.')
        while True:
            answer = input('Use integrated GPU via Vulkan or CPU only? [vulkan/cpu, default cpu]: ').strip().lower()
            if answer in ('vulkan', 'cpu', ''):
                return answer or 'cpu'
    return backend_kind


def write_launcher(root, options, backend_kind):
    args = ['--models-preset', '".\\models\\models.ini"', '--models-max', '1', '--jinja',
            '--host', '127.0.0.1', '--port', '9931',
            '--threads', str(options['threads']), '--threads-batch', str(options['threads_batch']),
            '--flash-attn', options['flash_attn']]
    lines = [
        '@echo off',
        'cd /d "%~dp0"',
        'if exist INSTALL-INCOMPLETE (echo Installation incomplete & exit /b 1)',
        'if not exist llama-server.exe (echo Missing llama.cpp runtime & exit /b 1)',
        'if exist ".venv-mcp1\\Scripts\\python.exe" if exist "scripts\\model_folder.py" ".venv-mcp1\\Scripts\\python.exe" "scripts\\model_folder.py" --root "%CD%" >nul 2>nul',
        'llama-server.exe ' + ' '.join(args),
        'pause',
        '',
    ]
    (root/'llama-start.bat').write_text('\r\n'.join(lines), encoding='ascii')


def inside(path, base):
    return path == base or base in path.parents


def run(*args, cwd=None, env=None):
    print('>', ' '.join(str(x) for x in args), flush=True)
    subprocess.run([str(x) for x in args], check=True, cwd=cwd, env=env)


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def dump_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


def rebase_text(text, root, models, home=HOME):
    # Template markers in source are deliberately not Windows drive paths.
    replacements = {'__PAYESTA_ROOT__': str(root), '__PAYESTA_MODELS__': str(models), '__PAYESTA_HOME__': str(home)}
    # JSON source strings contain escaped backslashes; marker is in plain text.
    return text if not any(k in text for k in replacements) else _replace_paths(text, replacements)


def _replace_paths(text, replacements):
    for marker, value in replacements.items():
        # Marker suffix identifies the original encoding context.
        text = text.replace(marker+'_JSON', value.replace('\\','\\\\'))
        text = text.replace(marker, value)
    return text


def copy_tree(src, dest, root, models):
    for file in sorted(src.rglob('*')):
        if not file.is_file(): continue
        relative = file.relative_to(src)
        target = dest / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists(): raise FileExistsError(f'Refusing to overwrite {target}')
        partial = target.with_name(target.name + '.paiesta-tmp')
        if partial.exists(): partial.unlink()
        if file.suffix.lower() in TEXT:
            try: text = file.read_text(encoding='utf-8-sig')
            except UnicodeError:
                shutil.copy2(file, partial); partial.replace(target); continue
            updated = rebase_text(text,root,models)
            if updated != text:
                # Windows PowerShell 5.1 needs a BOM when source contains non-ASCII.
                partial.write_text(updated,encoding='utf-8-sig' if target.suffix.lower()=='.ps1' else 'utf-8')
                partial.replace(target)
                continue
        shutil.copy2(file, partial)
        partial.replace(target)

def deploy_qt_control(root):
    """Copy the compiled Qt Control Center (exe, Qt DLLs, plugins) into the install root."""
    src = PACKAGE / 'qt-control'
    if not (src / 'paiesta-control.exe').is_file():
        return 0
    dest = root / 'qt-control'
    dest.mkdir(parents=True, exist_ok=True)
    copied = 0
    for f in sorted(src.iterdir()):
        if f.is_file() and (f.name.lower() == 'paiesta-control.exe' or (f.name.lower().startswith('qt6') and f.suffix.lower() == '.dll')):
            shutil.copy2(f, dest / f.name); copied += 1
    for name in ('generic', 'iconengines', 'imageformats', 'networkinformation', 'platforms', 'styles', 'tls'):
        plugin_dir = src / name
        if not plugin_dir.is_dir():
            continue
        for f in sorted(plugin_dir.iterdir()):
            if f.is_file():
                target = dest / name / f.name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, target); copied += 1
    return copied


def venv(root, requirements):
    run(sys.executable,'-m','venv',root)
    py = root/'Scripts'/'python.exe'
    constraints=requirements.with_name('constraints-mcp1.txt' if requirements.name=='requirements-mcp1.txt' else 'constraints-mcp2.txt')
    run(py,'-m','pip','install','--disable-pip-version-check','pip==26.3')
    run(py,'-m','pip','install','--disable-pip-version-check','-c',constraints,'-r',requirements)
    run(py,'-m','pip','check')
    return py


def configure(root, models, enable_mizito=False):
    cfg=read_json(root/'.opencode'/'opencode.json')
    ini=configparser.ConfigParser(interpolation=None,inline_comment_prefixes=(';', '#'))
    ini.read(root/'models'/'models.ini',encoding='utf-8-sig')
    catalog=cfg['providers']['paiesta-local']['models']
    available=[]
    for name in ini.sections():
        if name=='*' or not ini.has_option(name,'model'): continue
        exists=Path(ini.get(name,'model')).is_file()
        if ini.has_option(name,'mmproj'): exists=exists and Path(ini.get(name,'mmproj')).is_file()
        if exists and name in catalog: available.append(name)
        else: print('MODEL FILE MISSING:',name)
    if available:
        # A client shell can only reach Paiesta's tools through a tool-capable
        # model; never default to a model whose capabilities.tools is false.
        current=cfg['model'].split('/',1)[-1]
        capable=[n for n in available if catalog.get(n,{}).get('capabilities',{}).get('tools')]
        if current not in available or (not catalog.get(current,{}).get('capabilities',{}).get('tools') and capable):
            cfg['model']='paiesta-local/'+(capable[0] if capable else (available[0] if current not in available else current))
    if available:
        cfg['providers']['paiesta-local']['models']={k:v for k,v in catalog.items() if k in available}
        ini_path=root/'models'/'models.ini'
        shutil.copy2(ini_path,root/'models'/'models.all.ini')
        for name in list(ini.sections()):
            if name!='*' and name not in available: ini.remove_section(name)
        if not any(ini.getint(n,'load-on-startup',fallback=0) for n in available):
            selected=cfg['model'].split('/',1)[-1];ini.set(selected,'load-on-startup','1')
        with ini_path.open('w',encoding='utf-8') as stream: ini.write(stream,space_around_delimiters=True)
    for name in available:
        cfg['providers']['paiesta-local']['models'][name]['limit']['context']=min(cfg['providers']['paiesta-local']['models'][name]['limit']['context'],ini.getint(name,'ctx-size',fallback=4096))
    for name, server in cfg['mcp']['servers'].items():
        env=server.setdefault('environment',{})
        env.update(PAYESTA_ROOT=str(root),PAYESTA_QAD_DB=str(root/'data'/'qad.sqlite'),PYTHONUTF8='1',PYTHONIOENCODING='utf-8')
        # Shell connection: Code Mode hides Paiesta's tools behind a search/execute
        # surface, and an unfiltered catalog is too large for a local model. Expose
        # the tools directly and keep each server within the shell session profile.
        server['codemode']=False
        env.setdefault('PAIESTA_TOOL_PROFILE','shell')
        if name=='searxng-search': env['PAYESTA_SEARXNG_URL']='http://127.0.0.1:8888'
        if name=='mizito': server['disabled']=not enable_mizito
    dump_json(root/'opencode.json',cfg)
    # The local config is canonical. Preserve the source template separately for maintenance.
    (root/'.opencode'/'opencode.json').unlink()
    return cfg, available


def init_db(root, python=None):
    data=root/'data';data.mkdir(exist_ok=True)
    # Paiesta Mind: qad.sqlite (schema 2), chronicle.sqlite and skillbook.sqlite via the versioned migration.
    # Run the migration inside the MCP 1.x environment: qad.py imports mcp.server,
    # which is installed in .venv-mcp1, not in the system Python running this installer.
    if python is not None:
        run(python, root/'scripts'/'mind_migrate.py', '--root', root, '--apply', cwd=root)
    else:
        scripts=str(root/'scripts')
        if scripts not in sys.path: sys.path.insert(0,scripts)
        import mind_migrate
        mind_migrate.migrate(root,apply=True)
    connection=sqlite3.connect(data/'mizito-buffer.sqlite')
    try:
        connection.execute('CREATE TABLE IF NOT EXISTS responses (id TEXT PRIMARY KEY, time TEXT NOT NULL, tool TEXT NOT NULL, length INTEGER NOT NULL, sha256 TEXT NOT NULL, payload TEXT NOT NULL)')
        connection.commit()
    finally:
        connection.close()


def global_config(root, cfg):
    dest=HOME/'.config'/'opencode'; dest.mkdir(parents=True,exist_ok=True)
    stamp=datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'); backup=dest/('paiesta-core-backup-'+stamp)
    current=read_json(dest/'opencode.json') if (dest/'opencode.json').exists() else {'$schema':cfg['$schema']}
    if not isinstance(current.get('mcp',{}),dict): raise ValueError('Unsupported global MCP format')
    # Never switch an existing global model/agent; project configuration selects Paiesta.
    current.setdefault('providers',{})['paiesta-local']=cfg['providers']['paiesta-local']
    current.setdefault('mcp',{}).setdefault('servers',{}).update(cfg['mcp']['servers'])
    current.setdefault('model',cfg['model']);current.setdefault('default_agent',cfg['default_agent'])
    if (dest/'opencode.json').exists():
        backup.mkdir(parents=True,exist_ok=True);shutil.copy2(dest/'opencode.json',backup/'opencode.json')
    for dirname in ('agents','skills'):
        src=root/'.opencode'/dirname
        for f in src.rglob('*'):
            if not f.is_file(): continue
            rel=Path(dirname)/f.relative_to(src); target=dest/rel
            if target.exists():
                b=backup/rel;b.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(target,b)
            target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(f,target)
    dump_json(dest/'opencode.json',current)
    print('Global OpenCode backup:',backup if backup.exists() else '(new configuration)')


def main():
    ap=argparse.ArgumentParser(description='Install Paiesta Core 0.1 with hardware-sized local inference.')
    ap.add_argument('--root',type=Path,default=HOME/'Paiesta')
    ap.add_argument('--runtime-source',type=Path,default=None)
    ap.add_argument('--models-source',type=Path,default=None)
    ap.add_argument('--skip-search',action='store_true')
    ap.add_argument('--skip-ocr',action='store_true')
    ap.add_argument('--install-search',action='store_true')
    ap.add_argument('--skip-mizito',action='store_true')
    ap.add_argument('--configure-global',action='store_true')
    ap.add_argument('--runtime-kind',choices=('auto','cuda','cpu','vulkan','none'),default='auto')
    ap.add_argument('--download-runtime',action='store_true')
    ap.add_argument('--non-interactive',action='store_true')
    ap.add_argument('--cache-dir',type=Path,default=None)
    ap.add_argument('--model-profile',choices=('auto','existing','light','balanced','large','ultralight','skip'),default='auto')
    ap.add_argument('--llama-tag',default=TAG)
    a=ap.parse_args()
    if os.name!='nt': raise RuntimeError('Paiesta Core targets 64-bit Windows')
    if sys.version_info[:2]!=(3,14): raise RuntimeError('Python 3.14 x64 is required (found %d.%d)'%sys.version_info[:2])
    if sys.version_info[2]!=10: print('WARNING: Python 3.14.%d found; 3.14.10 is the tested build.'%sys.version_info[2],flush=True)
    if sys.maxsize<=2**32: raise RuntimeError('64-bit Python required')
    if not re.fullmatch(r'b\d+',a.llama_tag): raise ValueError('--llama-tag must look like b12708')
    root=a.root.expanduser().resolve()
    if not inside(root,HOME) or root==HOME: raise ValueError('Install root must be a subfolder of the current user profile')
    if root.exists() and any(root.iterdir()):
        if (root/'INSTALL-INCOMPLETE').is_file():
            raise FileExistsError('An incomplete installation exists at '+str(root)+'. It was not modified. Retry into a new empty folder, or remove that folder yourself and run the installer again.')
        raise FileExistsError('Use a new empty install folder. Existing installation will not be overwritten: '+str(root))
    if inside(root,PACKAGE) or inside(PACKAGE,root): raise ValueError('Install into a directory separate from the extracted package')
    interactive=sys.stdin.isatty() and not a.non_interactive
    if a.skip_search and a.install_search:
        raise ValueError('--skip-search and --install-search cannot be combined')
    search_requested = not a.skip_search and (a.install_search or search_install.ready())
    if not (a.skip_search or search_requested) and interactive:
        search_requested = input('Install native Windows SearXNG (no Docker; requires internet and Python 3.12)? [y/N]: ').strip().lower() in ('y','yes')
    a.skip_search = not search_requested
    a.model_profile, requested=choose_model_source(a.model_profile,a.models_source,interactive)
    requested=requested.expanduser().resolve() if requested else None
    if requested and a.model_profile not in ('auto','existing'):
        raise ValueError('--models-source requires model profile auto or existing')
    if requested and inside(requested, root):
        raise ValueError('Select a model folder outside the installation root')
    if a.model_profile=='existing' and not requested:
        raise ValueError('Model profile existing requires --models-source')
    local_files=model_files(requested) if requested else []
    models=root/'models'
    cache=a.cache_dir.expanduser().resolve() if a.cache_dir else HOME/'.cache'/'paiesta-core'
    hw=hardware.detect()
    if a.runtime_kind=='none':
        runtime_kind='none';backend_kind='cpu'
    else:
        backend_kind=choose_backend(hw,a.runtime_kind,interactive);runtime_kind=backend_kind
    print_install_plan(root,a.model_profile,requested,local_files,hw,backend_kind,a.skip_ocr,a.skip_search)
    source=a.runtime_source.expanduser().resolve() if a.runtime_source else None
    downloaded=False
    if runtime_kind!='none':
        required=['llama-server.exe','llama.dll','ggml.dll','ggml-base.dll']
        if runtime_kind=='cuda': required+=['ggml-cuda.dll','cublas64_12.dll','cublasLt64_12.dll','cudart64_12.dll']
        if runtime_kind=='vulkan': required+=['ggml-vulkan.dll']
        missing=[f for f in required if source is None or not (source/f).is_file()]
        if missing or a.download_runtime:
            if missing: print('Local runtime incomplete (%s); downloading %s for %s.'%(', '.join(missing),a.llama_tag,runtime_kind),flush=True)
            cache.mkdir(parents=True,exist_ok=True)
            source=runtime(runtime_kind,cache,a.llama_tag);downloaded=True
            missing=[f for f in required if not (source/f).is_file()]
        if missing: raise FileNotFoundError('Incomplete llama.cpp runtime: '+', '.join(missing))
    reused_runtime = runtime_kind!='none' and not downloaded
    if reused_runtime:
        known=read_json(PACKAGE/'tested-runtime-sha256.json')
        candidates=[f for f in source.iterdir() if f.is_file() and f.suffix.lower() in ('.dll','.exe') and (f.suffix.lower()=='.dll' or f.name.lower().startswith(('llama','ggml','mtmd')))]
        for f in candidates:
            with f.open('rb') as stream: digest=hashlib.file_digest(stream,'sha256').hexdigest()
            if known.get(f.name)!=digest: raise RuntimeError('Reused runtime file not in tested inventory: '+f.name+'; use -DownloadRuntime to fetch an upstream archive')
    root.mkdir(parents=True,exist_ok=True)
    (root/'INSTALL-INCOMPLETE').write_text('Installation has not completed.\n',encoding='utf-8')
    copy_tree(PAYLOAD/'core',root,root,models)
    copy_tree(PAYLOAD/'opencode',root/'.opencode',root,models)
    qt_files=deploy_qt_control(root)
    if qt_files: print('Qt Control Center deployed: %d files'%qt_files,flush=True)
    for folder in ('outputs','data','logs','temp'):(root/folder).mkdir(exist_ok=True)
    ocr_installed=False;ocr_error=None
    if not a.skip_ocr:
        ocr_installed,ocr_error=provision_optional('OCR',ocr_install.provision,root)
    # Never copy user data or other programs from the old installation; only runtime files.
    if runtime_kind!='none':
        for f in source.iterdir():
            if f.is_file() and f.suffix.lower() in ('.dll','.exe') and (f.suffix.lower()=='.dll' or f.name.lower().startswith(('llama','ggml','mtmd'))):
                shutil.copy2(f,root/f.name)
    if runtime_kind!='none':
        proc=subprocess.run([str(root/'llama-server.exe'),'--version'],cwd=root,capture_output=True,text=True,errors='replace',timeout=30)
        version_output=proc.stdout+'\n'+proc.stderr
        (root/'logs'/'runtime-version.txt').write_text(version_output,encoding='utf-8')
        expected=expected_build(downloaded,a.llama_tag,source)
        if proc.returncode or not build_matches(version_output,expected):
            raise RuntimeError('Runtime build verification failed; expected '+expected+'; see logs/runtime-version.txt')
        if backend_kind=='vulkan':
            devices=subprocess.run([str(root/'llama-server.exe'),'--list-devices'],cwd=root,capture_output=True,text=True,errors='replace',timeout=120)
            device_output=devices.stdout+'\n'+devices.stderr
            (root/'logs'/'runtime-devices.txt').write_text(device_output,encoding='utf-8')
            if devices.returncode or not re.search(r'(?m)^\s*Vulkan\d+:',device_output):
                raise RuntimeError('No Vulkan GPU detected by llama.cpp; update the graphics driver or install with --runtime-kind cpu')
        print('Verified runtime build:',expected)
    # Model selection: reuse trusted GGUFs when present, otherwise size one to the hardware.
    ini_path=root/'models'/'models.ini'
    template=ini_path.read_text(encoding='utf-8-sig') if ini_path.exists() else ''
    (root/'models'/'models.source.ini').write_text(template,encoding='utf-8') if template else None
    preset=configparser.ConfigParser(interpolation=None,inline_comment_prefixes=(';', '#'))
    preset.read_string(template)
    tier=None;spec=None;model_origin=None;model_path=None
    selected_id=None
    if local_files:
        options=hardware.llama_options(hw,backend_kind,hardware.MODELS['light'])
        config_path=root/'.opencode'/'opencode.json'
        config=read_json(config_path)
        selected_id,model_path=import_models(requested,local_files,models,preset,config,options)
        dump_json(config_path,config)
        model_origin={'type':'local','folder':str(requested)}
    elif a.model_profile in ('auto','ultralight','light','balanced','large'):
        if a.model_profile=='auto':
            tier,spec,reason=hardware.select_model(hw,backend_kind)
            print('Selected model: %s (%s)'%(tier,reason),flush=True)
        else:
            tier=a.model_profile;spec=hardware.MODELS[tier]
        options=hardware.llama_options(hw,backend_kind,spec)
        cached,model_origin=download_model(cache/'models',spec['repo'],spec['file'])
        model_path=link_or_copy(cached,root/'models'/spec['id']/spec['file'])
        apply_preset(preset,spec['id'],model_path,options)
        config_path=root/'.opencode'/'opencode.json';config=read_json(config_path)
        config['providers']['paiesta-local']['models'][spec['id']]={'name':spec['id'],'capabilities':{'tools':True,'input':['text'],'output':['text']},'limit':{'context':options['ctx_size'],'output':min(2048,max(256,options['ctx_size']//2))}}
        config['model']='paiesta-local/'+spec['id'];dump_json(config_path,config)
        selected_id=spec['id']
    else:
        options=hardware.llama_options(hw,backend_kind,spec or hardware.MODELS['light'])
    apply_hardware(preset,options)
    with ini_path.open('w',encoding='utf-8') as f: preset.write(f)
    hardware.write_json(root,hw,backend_kind,spec or {'id':'existing','size':0},options,model_origin)
    print(hardware.describe(hw,backend_kind,spec,options),flush=True)
    if model_path: print('Model file:',model_path,flush=True)
    py1=venv(root/'.venv-mcp1',root/'mcp'/'requirements-mcp1.txt')
    py2=venv(root/'.venv',root/'mcp'/'requirements-runtime.txt')
    run(py1,'-c','import importlib.metadata as m; import docx,openpyxl,pptx,pypdfium2,reportlab; assert m.version("mcp").split(".")[0]=="1"; print("MCP 1:",m.version("mcp"))')
    run(py2,'-c','import importlib.metadata as m; assert m.version("mcp").split(".")[0]=="2"; print("MCP 2:",m.version("mcp"))')
    con=root/'mcp'/'mizito-connector'; shutil.copy2(con/'.env.example',con/'.env')
    if not a.skip_mizito:
        uv=root/'.venv'/'Scripts'/'uv.exe'
        run(uv,'--directory',con,'lock','--python',sys.executable)
        run(uv,'--directory',con,'sync','--locked','--python',sys.executable)
        run(uv,'pip','check','--python',con/'.venv'/'Scripts'/'python.exe')
    search_installed=False;search_error=None
    if not a.skip_search:
        search_installed,search_error=provision_optional('Search',search_install.provision,root)
    environments=[py1,py2]
    if not a.skip_mizito: environments.append(con/'.venv'/'Scripts'/'python.exe')
    probe='import sys; assert sys.version_info[:3]==(%d,%d,%d),sys.version; assert sys.maxsize>2**32; print(sys.version)'%sys.version_info[:3]
    for interpreter in environments:
        run(interpreter,'-c',probe)
        run(interpreter,'-m','pip','check') if interpreter!=con/'.venv'/'Scripts'/'python.exe' else None
    init_db(root, py1)
    cfg,available=configure(root,models)
    if not search_installed:
        cfg['mcp']['servers']['searxng-search']['disabled']=True;dump_json(root/'opencode.json',cfg)
    run(py1,root/'scripts'/'core_smoke.py',cwd=root)
    run(py1,root/'scripts'/'VERIFY-OFFICE-RTL.py',cwd=root)
    if selected_id and selected_id not in available:
        raise RuntimeError('Selected model is not registered in models.ini: '+selected_id)
    write_launcher(root,options,backend_kind)
    if a.configure_global: global_config(root,cfg)
    report={'version':version(),'python':sys.version.split()[0],'runtime_phase':('none' if runtime_kind=='none' else 'downloaded' if downloaded else 'reused'),'model_origin':model_origin,'model':{'tier':tier,'id':selected_id,'path':str(model_path) if model_path else None},'backend':backend_kind,'hardware':hw,'llama':options,'llama_tag_requested':a.llama_tag,'root':str(root),'runtime_kind':runtime_kind,'runtime_source':str(source) if runtime_kind!='none' else '', 'models_source':str(requested) if requested else None,'available_models':available,'search_installed':search_installed,'search_error':search_error,'ocr_installed':ocr_installed,'ocr_error':ocr_error,'mizito_dependencies_installed':not a.skip_mizito,'mizito_enabled':False,'global_configured':a.configure_global,'status':'installation checks passed; interactive services not yet tested'}
    dump_json(root/'installation.json',report)
    (root/'INSTALL-INCOMPLETE').unlink()
    print('Control Center: OPEN-CONTROL.vbs'+(' (Qt Control Center)' if qt_files else ' (WinForms fallback)'))
    print('\nCore files and Python environments installed. Start services and run TEST-CORE.ps1 and TEST-SCHEDULER.ps1 before use.')
    if not available: print('No configured GGUF model files found; edit models/models.ini and add models before starting llama.cpp.')

if __name__=='__main__':
    try:main()
    except Exception as e:
        print('INSTALL FAILED:',e,file=sys.stderr);sys.exit(1)
