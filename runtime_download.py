"""Verified downloads for Payesta Core. Never mixes runtime builds."""
import hashlib, json, os, re, shutil, subprocess, tempfile, urllib.request, zipfile
from pathlib import Path
TAG='b12708'
CANDIDATE_CUDA_SHA='83fd7dffdd782cb88fc5e456bede9e65a45ecee97ff2eb19cb4d056c0d57ee7d'
REPO='bartowski/DeepSeek-R1-Distill-Qwen-1.5B-GGUF'
MODEL='DeepSeek-R1-Distill-Qwen-1.5B-Q4_K_M.gguf'
MODEL_ID='DeepSeek-R1-Distill-Qwen-1.5B'
def api(url):
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Payesta-Core/0.1'}),timeout=60) as f: return json.load(f)
def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def download(url,dest,digest):
    if not re.fullmatch(r'[a-fA-F0-9]{64}',digest or ''): raise ValueError('Missing upstream SHA256')
    dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.exists() and sha(dest)==digest.lower(): return dest
    part=dest.with_suffix(dest.suffix+'.partial')
    print('Downloading',dest.name,flush=True)
    # curl resumes partial transfers; mismatch never becomes a valid cached file.
    subprocess.run(['curl.exe','--fail','--location','--retry','3','--continue-at','-','--output',str(part),url],check=True)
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

def download_model(cache, repo, filename):
    """Fetch one GGUF file from HuggingFace and verify the LFS SHA256.

    Returns (path, metadata). The repository revision is pinned to the commit
    reported by the API so a later branch move cannot swap the file under us.
    """
    info=api('https://huggingface.co/api/models/'+repo+'?blobs=true')
    rev=info.get('sha')
    if not rev: raise RuntimeError('HuggingFace repository has no revision: '+repo)
    item=next((x for x in info.get('siblings',[]) if x.get('rfilename')==filename),None)
    if not item: raise RuntimeError('Model file not found in '+repo+': '+filename)
    digest=(item.get('lfs') or {}).get('sha256')
    if not digest: raise RuntimeError('No upstream SHA256 for '+filename)
    p=download('https://huggingface.co/'+repo+'/resolve/'+rev+'/'+filename,cache/filename,digest)
    with p.open('rb') as f:
        if f.read(4)!=b'GGUF': raise RuntimeError('Not a GGUF file: '+filename)
    return p,{'repository':repo,'revision':rev,'sha256':digest,'file':filename,'bytes':p.stat().st_size}


def model(cache):
    return download_model(cache,REPO,MODEL)
