"""Build and verify portable Paiesta 3 archives from explicit release inputs."""
import argparse
import hashlib
import io
import json
import tarfile
import zipfile
from pathlib import Path
from update_manager import release_file, package_files

ROOT=Path(__file__).resolve().parent
VERSION=(ROOT/"VERSION").read_text(encoding="utf-8").strip()
PREFIX="paiesta-"+VERSION
DIST=ROOT/"dist"


def digest(content):
    return hashlib.sha256(content).hexdigest()


def collect():
    paths=[ROOT/name for name in (
        "VERSION","README.md","LICENSE.md","LICENSING-POLICY.md","THIRD-PARTY-NOTICES.md",
        "START-PAIESTA.ps1","START-PAIESTA.sh","ADD-ACCOUNT.sh","PACK-RELEASE.py",
        "STAGE-LOCAL-CORE.py","SMOKE-TEAM.py","RELEASE-TEST-PLAN.md","UI-STATE-AUDIT.md",
        "update_manager.py","INSTALL-PAIESTA.ps1","INSTALL-PAIESTA.sh","UPDATE-GUIDE.md")]
    for directory in ("team","tests","deploy","web","local-core","workspace/src","third-party-licenses"):
        paths.extend(path for path in (ROOT/directory).rglob("*") if path.is_file()
                     and not any(part.startswith(".") or part in {"__pycache__","data","backups","outputs","node_modules","logs"}
                                 for part in path.relative_to(ROOT).parts)
                     and path.suffix.lower() not in {".pyc",".sqlite",".db",".gguf",".log",".key",".pem",".exe",".dll",".zip",".gz"})
    paths.extend(ROOT/"workspace"/name for name in ("package.json","package-lock.json","tsconfig.json","vite.config.ts","index.html"))
    files={}
    for path in sorted(set(paths)):
        if not path.is_file() or not path.resolve().is_relative_to(ROOT) or path.is_symlink():
            raise RuntimeError(f"Missing or invalid release input: {path}")
        name=path.relative_to(ROOT).as_posix()
        if not release_file(name):
            raise RuntimeError(f"Unexpected release input: {name}")
        files[name]=path.read_bytes()
    if "web/index.html" not in files or "local-core/workspace-ui/index.html" not in files:
        raise RuntimeError("Build both Workspace profiles before packaging")
    files["MANIFEST.json"]=json.dumps({"version":VERSION,"edition":"collaboration-preview",
        "files":{name:digest(content) for name,content in files.items()}},indent=2).encode()
    return files


def build(files, channel="preview", signing_key=None):
    DIST.mkdir(exist_ok=True)
    windows=DIST/f"{PREFIX}-{channel}-windows.zip"
    linux=DIST/f"{PREFIX}-{channel}-linux.tar.gz"
    with zipfile.ZipFile(windows,"w",zipfile.ZIP_DEFLATED,compresslevel=8) as archive:
        for name,content in files.items():
            archive.writestr(f"{PREFIX}/{name}",content)
    with tarfile.open(linux,"w:gz",compresslevel=8) as archive:
        for name,content in files.items():
            info=tarfile.TarInfo(f"{PREFIX}/{name}")
            info.size=len(content)
            info.mode=0o755 if name.endswith(".sh") else 0o644
            archive.addfile(info,io.BytesIO(content))
    with zipfile.ZipFile(windows) as archive:
        if archive.testzip() or set(archive.namelist())!={f"{PREFIX}/{name}" for name in files}:
            raise RuntimeError("Invalid Windows archive")
        for name,content in files.items():
            if archive.read(f"{PREFIX}/{name}")!=content:
                raise RuntimeError(f"ZIP content mismatch: {name}")
    with tarfile.open(linux) as archive:
        if set(archive.getnames())!={f"{PREFIX}/{name}" for name in files}:
            raise RuntimeError("Invalid Linux archive")
        for name,content in files.items():
            member=archive.getmember(f"{PREFIX}/{name}")
            if not member.isfile() or archive.extractfile(member).read()!=content:
                raise RuntimeError(f"TAR content mismatch: {name}")
    (DIST/"SHA256SUMS.txt").write_text("".join(f"{digest(path.read_bytes())}  {path.name}\n" for path in (windows,linux)),encoding="utf-8")
    index={"version":VERSION,"channel":channel,"manifest_sha256":digest(files["MANIFEST.json"]),
           "packages":[{"name":path.name,"sha256":digest(path.read_bytes()),"size":path.stat().st_size} for path in (windows,linux)]}
    payload=json.dumps(index,indent=2).encode("utf-8")
    index_path=DIST/f"release-index-{channel}.json"
    signature_path=DIST/f"release-index-{channel}.sig"
    index_path.write_bytes(payload)
    if signing_key:
        signature_path.write_bytes(signing_key.sign(payload))
    elif signature_path.exists():
        signature_path.unlink()
    for path in (windows,linux):
        package_files(path,digest(path.read_bytes()))
        print(f"{path.name}: {path.stat().st_size:,} bytes; {len(files)} verified files")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel",choices=("preview","stable"),default="preview")
    parser.add_argument("--sign-key",type=Path,help="Publisher's external Ed25519 private PEM key")
    args=parser.parse_args()
    key=None
    if args.sign_key:
        from cryptography.hazmat.primitives.serialization import load_pem_private_key
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        key=load_pem_private_key(args.sign_key.read_bytes(),password=None)
        if not isinstance(key,Ed25519PrivateKey):
            parser.error("Expected an Ed25519 private key")
    if args.channel=="stable" and key is None:
        parser.error("Stable release requires a publisher signing key")
    build(collect(),args.channel,key)
