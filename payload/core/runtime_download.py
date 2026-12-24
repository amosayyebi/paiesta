"""Verified downloads for Paiesta Core. Never mixes runtime builds."""
import hashlib, json, os, re, shutil, subprocess, sys, tempfile, urllib.request, zipfile
from pathlib import Path
TAG='b12708'
CANDIDATE_CUDA_SHA='83fd7dffdd782cb88fc5e456bede9e65a45ecee97ff2eb19cb4d056c0d57ee7d'
REPO='bartowski/DeepSeek-R1-Distill-Qwen-1.5B-GGUF'
MODEL='DeepSeek-R1-Distill-Qwen-1.5B-Q4_K_M.gguf'
MODEL_ID='DeepSeek-R1-Distill-Qwen-1.5B'
def api(url):
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Paiesta-Core/0.1'}),timeout=60) as f: return json.load(f)
def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def download(url,dest,digest):
    if not re.fullmatch(r'[a-fA-F0-9]{64}',digest or ''): raise ValueError('Missing upstream SHA256')
    dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.exists() and sha(dest)==digest.lower(): return dest
    part=dest.with_suffix(dest.suffix+'.partial')
    # Progress goes to stderr only: model_ops.py reserves stdout for its single
    # JSON result, so anything printed here would make the result unparseable.
    print('Downloading',dest.name,file=sys.stderr,flush=True)
    # curl resumes partial transfers; mismatch never becomes a valid cached file.
    subprocess.run(['curl.exe','--fail','--location','--retry','3','--continue-at','-','--output',str(part),url],check=True,stdout=sys.stderr)
    if sha(part)!=digest.lower():
        part.unlink(); raise RuntimeError('SHA256 mismatch: '+dest.name)
    os.replace(part,dest); return dest
def backend(choice):
    if choice=='cuda':
        try:
            p=subprocess.run(['nvidia-smi','--query-gpu=driver_version','--format=csv,noheader'],capture_output=True,text=True,timeout=10)
            if p.returncode==0 and p.stdout.strip(): return 'cuda'
        except (OSError,subprocess.TimeoutExpired): pass
        return 'cpu'
    if choice!='auto': return choice
    try:
        p=subprocess.run(['nvidia-smi','--query-gpu=driver_version','--format=csv,noheader'],capture_output=True,text=True,timeout=10)
        if p.returncode==0 and p.stdout.strip(): return 'cuda'
    except (OSError,subprocess.TimeoutExpired): pass
    return 'cpu' # Vulkan can be selected explicitly; no unsupported GPU assumption.
def unpack(archive,dest):
    with zipfile.ZipFile(archive) as z:
        for i in z.infolist():
            p=dest/i.filename
            if not p.resolve().is_relative_to(dest.resolve()) or ':' in i.filename or '\\' in i.filename: raise ValueError('Unsafe archive path')
            if not i.is_dir():
                p.parent.mkdir(parents=True,exist_ok=True)
                with z.open(i) as src,p.open('wb') as out: shutil.copyfileobj(src,out)
def runtime(kind,cache,tag=TAG):
    if not re.fullmatch(r'b\d+',tag): raise ValueError('Expected llama.cpp build tag')
    rel=api('https://api.github.com/repos/ggml-org/llama.cpp/releases/tags/'+tag)
    if rel['tag_name']!=tag: raise RuntimeError('Release mismatch')
    names={'cuda':[f'llama-{tag}-bin-win-cuda-12.4-x64.zip','cudart-llama-bin-win-cuda-12.4-x64.zip'],'cpu':[f'llama-{tag}-bin-win-cpu-x64.zip'],'vulkan':[f'llama-{tag}-bin-win-vulkan-x64.zip']}[kind]
    assets={a['name']:a for a in rel['assets']}
    target=cache/tag/kind
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        stage=Path(tmp)
        for name in names:
            a=assets.get(name)
            if not a: raise RuntimeError('Release asset missing: '+name)
            digest=a.get('digest') or ''
            if not digest.startswith('sha256:'): raise RuntimeError('No upstream digest for '+name)
            if tag==TAG and kind=='cuda' and name==names[0] and digest[7:].lower()!=CANDIDATE_CUDA_SHA:
                raise RuntimeError('CUDA archive digest differs from the selected upstream attestation')
            f=download(a['browser_download_url'],cache/'archives'/tag/name,digest[7:]); unpack(f,stage)
        server=list(stage.rglob('llama-server.exe'))
        if len(server)!=1: raise RuntimeError('Expected one llama-server.exe')
        if target.exists(): shutil.rmtree(target)
        target.mkdir(parents=True)
        for f in stage.rglob('*'):
            if f.is_file() and f.suffix.lower() in ('.exe','.dll'):
                dst=target/f.name
                if dst.exists() and sha(dst)!=sha(f): raise RuntimeError('Conflicting runtime files: '+f.name)
                shutil.copy2(f,dst)
        for f in stage.rglob('*'):
            if f.is_file() and f.name.lower().startswith(('license','notice')): shutil.copy2(f,target/f.name)
    return target

REPO_RE = re.compile(r'^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$')
SHARD_RE = re.compile(r'-\d{5}-of-\d{5}\.gguf$', re.I)


def validate_repo(repo):
    """A HuggingFace repo id is exactly ``owner/name``; nothing else is a path."""
    if not isinstance(repo, str) or not REPO_RE.fullmatch(repo) or '..' in repo.split('/'):
        raise ValueError('Invalid HuggingFace repository id: ' + str(repo))
    return repo


def model_file_kind(name):
    """Classify a GGUF sibling: complete model, shard of a set, or auxiliary."""
    base = name.rsplit('/', 1)[-1].lower()
    if SHARD_RE.search(base):
        return 'shard'
    if base.startswith('mmproj') or 'mmproj' in base:
        return 'auxiliary'
    return 'model'


def list_model_files(repo):
    """List GGUF files available in a HuggingFace repo.

    Returns (revision, files). Each file is {file, bytes, sha256, kind}, where
    kind is 'model' (a loadable single-file GGUF), 'shard' (one part of a
    multi-part set; not loadable on its own) or 'auxiliary' (e.g. mmproj).
    Complete single-file models come first, largest first.
    """
    validate_repo(repo)
    info = api('https://huggingface.co/api/models/' + repo + '?blobs=true')
    rev = info.get('sha')
    if not rev:
        raise RuntimeError('HuggingFace repository has no revision: ' + repo)
    out = []
    for item in info.get('siblings', []):
        name = item.get('rfilename') or ''
        if not name.lower().endswith('.gguf'):
            continue
        lfs = item.get('lfs') or {}
        out.append({
            'file': name,
            'bytes': lfs.get('size') or item.get('size') or 0,
            'sha256': lfs.get('sha256'),
            'kind': model_file_kind(name),
        })
    order = {'model': 0, 'shard': 1, 'auxiliary': 2}
    out.sort(key=lambda x: (order[x['kind']], -x['bytes'], x['file']))
    return rev, out


def find_mmproj_files(repo):
    """Return (revision, auxiliary mmproj files) for a HuggingFace repo."""
    revision, files = list_model_files(repo)
    return revision, [f for f in files if f['kind'] == 'auxiliary']


def download_model(cache, repo, filename, revision=None, size=None, digest=None):
    """Fetch one GGUF file from HuggingFace and verify it before publishing.

    Binds repository + revision + relative path + size + digest together: the
    caller passes what it listed, and any drift (branch moved, file changed,
    wrong size/digest) is rejected instead of silently downloading something
    else. Returns (path, metadata).
    """
    validate_repo(repo)
    if (not isinstance(filename, str) or not filename or filename.startswith(('/', '\\'))
            or ':' in filename or '..' in filename.replace('\\', '/').split('/')):
        raise ValueError('Invalid model file path: ' + str(filename))
    if not filename.lower().endswith('.gguf'):
        raise ValueError('Not a GGUF file: ' + filename)
    if model_file_kind(filename) == 'shard':
        raise RuntimeError('Multi-part shard sets are not supported; choose a single-file GGUF: ' + filename)
    info = api('https://huggingface.co/api/models/' + repo + '?blobs=true')
    rev = info.get('sha')
    if not rev:
        raise RuntimeError('HuggingFace repository has no revision: ' + repo)
    if revision and revision != rev:
        raise RuntimeError('Repository revision changed; reselect the file.')
    item = next((x for x in info.get('siblings', []) if x.get('rfilename') == filename), None)
    if not item:
        raise RuntimeError('Model file not found in ' + repo + ': ' + filename)
    upstream = (item.get('lfs') or {}).get('sha256')
    if not upstream:
        raise RuntimeError('No upstream SHA256 for ' + filename)
    if digest and digest.lower() != upstream.lower():
        raise RuntimeError('Upstream SHA256 changed; reselect the file.')
    expected = upstream.lower()
    total = (item.get('lfs') or {}).get('size') or item.get('size') or 0
    if size is not None and int(size) != int(total):
        raise RuntimeError('Upstream file size changed; reselect the file.')
    cache = Path(cache).resolve()
    dest = (cache / filename).resolve()
    if not dest.is_relative_to(cache):
        raise ValueError('Model destination escapes the approved library: ' + filename)
    cache.mkdir(parents=True, exist_ok=True)
    if total:
        free = shutil.disk_usage(cache).free
        if free < total:
            raise RuntimeError('Not enough free disk space for ' + filename + ': need %d bytes, have %d' % (total, free))
    p = download('https://huggingface.co/' + repo + '/resolve/' + rev + '/' + filename, dest, expected)
    if total and p.stat().st_size != int(total):
        p.unlink(missing_ok=True)
        raise RuntimeError('Downloaded size mismatch: ' + filename)
    with p.open('rb') as f:
        if f.read(4) != b'GGUF':
            raise RuntimeError('Not a GGUF file: ' + filename)
    return p, {'repository': repo, 'revision': rev, 'sha256': expected, 'file': filename,
               'bytes': p.stat().st_size, 'kind': model_file_kind(filename)}


def model(cache):
    return download_model(cache,REPO,MODEL)
