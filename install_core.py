"""Payesta Core installer. Windows/Python 3.14.10, no elevation required."""
from pathlib import Path
import argparse, configparser, datetime, json, os, shutil, subprocess, sys, re, secrets, sqlite3, hashlib
from runtime_download import runtime, backend, model, MODEL_ID, TAG
PACKAGE = Path(__file__).resolve().parent
PAYLOAD = PACKAGE / 'payload'
HOME = Path.home().resolve()
TEXT = {'.py','.ps1','.bat','.cmd','.md','.txt','.json','.ini','.yml','.yaml'}


def build_matches(text, build):
    # Handles both "build 12189" and the legacy "version: 12189 (...)" output.
    return bool(re.search(r'\b(?:build\s*[:=]?\s*|version:\s*)'+re.escape(str(build))+r'\b',text,re.I))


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
        if file.suffix.lower() in TEXT:
            try: text = file.read_text(encoding='utf-8-sig')
            except UnicodeError: shutil.copy2(file,target); continue
            updated = rebase_text(text,root,models)
            if updated != text:
                # Windows PowerShell 5.1 needs a BOM when source contains non-ASCII.
                target.write_text(updated,encoding='utf-8-sig' if target.suffix.lower()=='.ps1' else 'utf-8')
                continue
        shutil.copy2(file,target)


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
    catalog=cfg['providers']['payesta-local']['models']
    available=[]
    for name in ini.sections():
        if name=='*' or not ini.has_option(name,'model'): continue
        exists=Path(ini.get(name,'model')).is_file()
        if ini.has_option(name,'mmproj'): exists=exists and Path(ini.get(name,'mmproj')).is_file()
        if exists and name in catalog: available.append(name)
        else: print('MODEL FILE MISSING:',name)
    if available and cfg['model'].split('/',1)[-1] not in available:
        cfg['model']='payesta-local/'+available[0]
    if available:
        cfg['providers']['payesta-local']['models']={k:v for k,v in catalog.items() if k in available}
        ini_path=root/'models'/'models.ini'
        shutil.copy2(ini_path,root/'models'/'models.all.ini')
        for name in list(ini.sections()):
            if name!='*' and name not in available: ini.remove_section(name)
        if not any(ini.getint(n,'load-on-startup',fallback=0) for n in available):
            selected=cfg['model'].split('/',1)[-1];ini.set(selected,'load-on-startup','1')
        with ini_path.open('w',encoding='utf-8') as stream: ini.write(stream,space_around_delimiters=True)
    for name in available:
        cfg['providers']['payesta-local']['models'][name]['limit']['context']=min(cfg['providers']['payesta-local']['models'][name]['limit']['context'],ini.getint(name,'ctx-size',fallback=4096))
    for name, server in cfg['mcp']['servers'].items():
        env=server.setdefault('environment',{})
        env.update(PAYESTA_ROOT=str(root),PAYESTA_QAD_DB=str(root/'data'/'qad.sqlite'),PYTHONUTF8='1',PYTHONIOENCODING='utf-8')
        if name=='searxng-search': env['PAYESTA_SEARXNG_URL']='http://127.0.0.1:8888'
        if name=='mizito': server['disabled']=not enable_mizito
    dump_json(root/'opencode.json',cfg)
    # The local config is canonical. Preserve the source template separately for maintenance.
    (root/'.opencode'/'opencode.json').unlink()
    return cfg, available


def init_db(root):
    data=root/'data';data.mkdir(exist_ok=True)
    # The original tool creates registry tables lazily. Initialize the two base databases without importing private data.
    with sqlite3.connect(data/'qad.sqlite') as c:
        c.execute('CREATE TABLE IF NOT EXISTS memories (id INTEGER PRIMARY KEY, subject TEXT NOT NULL, content TEXT NOT NULL, source TEXT, created_utc TEXT NOT NULL, updated_utc TEXT NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS job_runs (id INTEGER PRIMARY KEY, job_name TEXT, status TEXT, details TEXT, started_utc TEXT, completed_utc TEXT)')
    with sqlite3.connect(data/'mizito-buffer.sqlite') as c:
        c.execute('CREATE TABLE IF NOT EXISTS responses (id TEXT PRIMARY KEY, time TEXT NOT NULL, tool TEXT NOT NULL, length INTEGER NOT NULL, sha256 TEXT NOT NULL, payload TEXT NOT NULL)')


def global_config(root, cfg):
    dest=HOME/'.config'/'opencode'; dest.mkdir(parents=True,exist_ok=True)
    stamp=datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'); backup=dest/('payesta-core-backup-'+stamp)
    current=read_json(dest/'opencode.json') if (dest/'opencode.json').exists() else {'$schema':cfg['$schema']}
    if not isinstance(current.get('mcp',{}),dict): raise ValueError('Unsupported global MCP format')
    # Never switch an existing global model/agent; project configuration selects Payesta.
    current.setdefault('providers',{})['payesta-local']=cfg['providers']['payesta-local']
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
    ap=argparse.ArgumentParser()
    ap.add_argument('--root',type=Path,default=HOME/'Payesta-Core-RC26-PythonTest')
    ap.add_argument('--runtime-source',type=Path,default=HOME/'Payesta-Core-RC25-Test')
    ap.add_argument('--models-source',type=Path,default=None)
    ap.add_argument('--skip-search',action='store_true')
    ap.add_argument('--skip-mizito',action='store_true')
    ap.add_argument('--configure-global',action='store_true')
    ap.add_argument('--runtime-kind',choices=('auto','cuda','cpu','vulkan','none'),default='auto')
    ap.add_argument('--download-runtime',action='store_true')
    ap.add_argument('--model-profile',choices=('auto','existing','ultralight','skip'),default='auto')
    ap.add_argument('--llama-tag',default=TAG)
    a=ap.parse_args()
    if os.name!='nt' or sys.version_info[:3]!=(3,14,10): raise RuntimeError('RC2.6 requires the exact candidate Python 3.14.10 on Windows')
    if a.configure_global: raise ValueError('Global configuration disabled for RC2.6 private tests')
    if a.model_profile!='existing': raise ValueError('RC2.6 preview requires existing trusted GGUF models')
    if a.runtime_kind!='cuda': raise ValueError('RC2.6 GTX 1080 Ti test requires explicit CUDA 12.4 mode')
    if a.llama_tag!=TAG: raise ValueError('RC2.6 preview permits only the selected llama.cpp tag')
    if sys.maxsize<=2**32: raise RuntimeError('64-bit Python required')
    root=a.root.expanduser().resolve()
    if not inside(root,HOME) or root==HOME: raise ValueError('Install root must be a subfolder of the current user profile')
    if root.exists() and any(root.iterdir()): raise FileExistsError('Use a new empty install folder. Existing installation will not be overwritten: '+str(root))
    if inside(root,PACKAGE) or inside(PACKAGE,root): raise ValueError('Install into a directory separate from the extracted package')
    source=a.runtime_source.expanduser().resolve()
    models=(a.models_source or ((source/'models') if (source/'models').is_dir() else root/'models')).expanduser().resolve()
    a.runtime_kind=backend(a.runtime_kind)
    cache=HOME/'.cache'/'payesta-core';cache.mkdir(parents=True,exist_ok=True)
    if a.runtime_kind!='none':
        required=['llama-server.exe','llama.dll','ggml.dll','ggml-base.dll']
        if a.runtime_kind=='cuda': required+=['ggml-cuda.dll','cublas64_12.dll','cublasLt64_12.dll','cudart64_12.dll']
        if a.runtime_kind=='vulkan': required+=['ggml-vulkan.dll']
        missing=[f for f in required if not (source/f).is_file()]
        if missing and not a.download_runtime: raise FileNotFoundError('Phase A requires the complete tested RC2.5 runtime; missing: '+', '.join(missing))
        if a.download_runtime:
            source=runtime(a.runtime_kind,cache,a.llama_tag)
            missing=[f for f in required if not (source/f).is_file()]
        if missing: raise FileNotFoundError('Incomplete llama.cpp runtime: '+', '.join(missing))
    reused_runtime = a.runtime_kind!='none' and source==a.runtime_source.expanduser().resolve()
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
    for folder in ('outputs','data','logs','temp'):(root/folder).mkdir(exist_ok=True)
    # Never copy user data or other programs from the old installation; only runtime files.
    if a.runtime_kind!='none':
        for f in source.iterdir():
            if f.is_file() and f.suffix.lower() in ('.dll','.exe') and (f.suffix.lower()=='.dll' or f.name.lower().startswith(('llama','ggml','mtmd'))):
                shutil.copy2(f,root/f.name)
    if a.runtime_kind!='none':
        proc=subprocess.run([str(root/'llama-server.exe'),'--version'],cwd=root,capture_output=True,text=True,errors='replace',timeout=30)
        version_output=proc.stdout+'\n'+proc.stderr
        (root/'logs'/'runtime-version.txt').write_text(version_output,encoding='utf-8')
        expected_build=TAG[1:] if a.download_runtime else '12189'
        if proc.returncode or not build_matches(version_output,expected_build):
            raise RuntimeError('Runtime build verification failed; expected '+expected_build+'; see logs/runtime-version.txt')
        print('Verified runtime build:',expected_build)
    # Existing trusted models only in RC2.6 preview.
    ini_path=root/'models'/'models.ini'
    preset=configparser.ConfigParser(interpolation=None,inline_comment_prefixes=(';', '#'));preset.read(ini_path,encoding='utf-8-sig')
    existing=any(preset.has_option(n,'model') and Path(preset.get(n,'model')).is_file() and (not preset.has_option(n,'mmproj') or Path(preset.get(n,'mmproj')).is_file()) for n in preset.sections() if n!='*')
    model_origin=None
    if a.model_profile=='ultralight' or (a.model_profile=='auto' and not existing):
        model_path,model_origin=model(cache/'models')
        preset[MODEL_ID]={'model':str(model_path),'ctx-size':'4096','ngl':'0' if a.runtime_kind in ('cpu','none') else '999','load-on-startup':'1'}
        config_path=root/'.opencode'/'opencode.json'; config=read_json(config_path)
        config['providers']['payesta-local']['models'][MODEL_ID]={'name':MODEL_ID,'capabilities':{'tools':False,'input':['text'],'output':['text']},'limit':{'context':4096,'output':2048}}
        config['model']='payesta-local/'+MODEL_ID;dump_json(config_path,config)
        for n in preset.sections():
            if n not in ('*',MODEL_ID): preset.remove_option(n,'load-on-startup')
    for n in preset.sections():
        if n=='*': continue
        if a.runtime_kind=='cpu': preset.set(n,'ngl','0');preset.set(n,'ctx-size',str(min(4096,preset.getint(n,'ctx-size',fallback=4096))))
    with ini_path.open('w',encoding='utf-8') as f: preset.write(f)
    if a.model_profile=='existing' and not existing: raise RuntimeError('No existing configured model found')
    py1=venv(root/'.venv-mcp1',root/'mcp'/'requirements-mcp1.txt')
    py2=venv(root/'.venv',root/'mcp'/'requirements-runtime.txt')
    run(py1,'-c','import importlib.metadata as m; import docx,openpyxl,pptx,fitz; assert m.version("mcp").split(".")[0]=="1"; print("MCP 1:",m.version("mcp"))')
    run(py2,'-c','import importlib.metadata as m; assert m.version("mcp").split(".")[0]=="2"; print("MCP 2:",m.version("mcp"))')
    con=root/'mcp'/'mizito-connector'; shutil.copy2(con/'.env.example',con/'.env')
    if not a.skip_mizito:
        uv=root/'.venv'/'Scripts'/'uv.exe'
        run(uv,'--directory',con,'lock','--python',sys.executable)
        run(uv,'--directory',con,'sync','--locked','--python',sys.executable)
        run(uv,'pip','check','--python',con/'.venv'/'Scripts'/'python.exe')
    # Search uses its own independent environment; no service startup here.
    if not a.skip_search:
        sr=root/'searxng-windows';copy_tree(PAYLOAD/'searxng',sr,root,models)
        run('powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',sr/'scripts'/'install.ps1','-Root',sr,'-RuntimePython',sys.executable)
    environments=[py1,py2]
    if not a.skip_search: environments.append(root/'searxng-windows'/'.venv'/'Scripts'/'python.exe')
    if not a.skip_mizito: environments.append(con/'.venv'/'Scripts'/'python.exe')
    for interpreter in environments:
        run(interpreter,'-c','import sys; assert sys.version_info[:3]==(3,14,10),sys.version; assert sys.maxsize>2**32; print(sys.version)')
        run(interpreter,'-m','pip','check') if interpreter!=con/'.venv'/'Scripts'/'python.exe' else None
    init_db(root)
    cfg,available=configure(root,models)
    if a.skip_search:
        cfg['mcp']['servers']['searxng-search']['disabled']=True;dump_json(root/'opencode.json',cfg)
    run(py1,root/'scripts'/'core_smoke.py',cwd=root)
    run(py1,root/'scripts'/'VERIFY-OFFICE-RTL.py',cwd=root)
    if a.configure_global: global_config(root,cfg)
    report={'version':'1.0.0-rc.2.6-preview','python':sys.version.split()[0],'runtime_phase':'llama-upgrade' if a.download_runtime else 'python-upgrade','model_origin':model_origin,'llama_tag_requested':a.llama_tag,'root':str(root),'runtime_kind':a.runtime_kind,'runtime_source':str(source),'models_source':str(models),'available_models':available,'search_installed':not a.skip_search,'mizito_dependencies_installed':not a.skip_mizito,'mizito_enabled':False,'global_configured':a.configure_global,'status':'installation checks passed; interactive services not yet tested'}
    dump_json(root/'installation.json',report)
    (root/'INSTALL-INCOMPLETE').unlink()
    print('Control Center: OPEN-CONTROL.vbs')
    print('\nCore files and Python environments installed. Start services and run TEST-CORE.ps1 and TEST-SCHEDULER.ps1 before use.')
    if not available: print('No configured GGUF model files found; edit models/models.ini and add models before starting llama.cpp.')

if __name__=='__main__':
    try:main()
    except Exception as e:
        print('INSTALL FAILED:',e,file=sys.stderr);sys.exit(1)
