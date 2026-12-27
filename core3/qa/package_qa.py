"""Run portable package qualification inside Windows Sandbox or WSL."""
import argparse
import hashlib
import json
import socket
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path


def extract(path,destination):
    if path.suffix==".zip":
        with zipfile.ZipFile(path) as archive:
            for member in archive.infolist():
                if not (destination/member.filename).resolve().is_relative_to(destination.resolve()):
                    raise ValueError("Unexpected archive path")
            archive.extractall(destination)
    else:
        with tarfile.open(path) as archive:
            for member in archive.getmembers():
                if not member.isfile() or not (destination/member.name).resolve().is_relative_to(destination.resolve()):
                    raise ValueError("Unexpected archive entry")
                target=destination/member.name
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(archive.extractfile(member).read())
                target.chmod(member.mode)
    app=destination/"paiesta-3.0.0"
    manifest=json.loads((app/"MANIFEST.json").read_text(encoding="utf-8"))
    for relative,expected in manifest["files"].items():
        content=(app/relative).read_bytes()
        if hashlib.sha256(content).hexdigest()!=expected:
            raise ValueError("Package checksum mismatch: "+relative)
    return app,len(manifest["files"])


def port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1",0))
        return listener.getsockname()[1]


def run(archive):
    with tempfile.TemporaryDirectory(prefix="paiesta-qa-") as folder:
        destination=Path(folder)
        app,count=extract(archive,destination)
        print(f"Manifest verified: {count} files",flush=True)
        subprocess.run([sys.executable,"-m","unittest","discover","-s","tests","-v"],cwd=app,check=True)
        data=destination/"test-state"
        subprocess.run([sys.executable,"-c",
            "from team.core import Team; from team.runtime import Runtime; from pathlib import Path; import sys; "
            "Team(Path(sys.argv[1]),Runtime(),recover=False).create_account('qa-user','fixture-only-password')",
            str(data)],cwd=app,check=True)
        api_port=port()
        inference_port=port()
        args=[sys.executable,"-m","team.server","serve","--data",str(data),
              "--port",str(api_port),"--inference-port",str(inference_port)]
        process=subprocess.Popen(args,cwd=app)
        try:
            base=f"http://127.0.0.1:{api_port}"
            for attempt in range(40):
                try:
                    with urllib.request.urlopen(base+"/health",timeout=1) as response:
                        assert json.load(response)["version"]=="3.0.0"
                    break
                except (OSError,urllib.error.URLError):
                    if process.poll() is not None:
                        raise RuntimeError("Package server exited")
                    time.sleep(.25)
            else:
                raise RuntimeError("Package server did not start")
            with urllib.request.urlopen(base+"/",timeout=3) as response:
                assert b"Paiesta" in response.read()
            with urllib.request.urlopen(urllib.request.Request(base+"/api/login",
                    data=json.dumps({"username":"qa-user","password":"fixture-only-password"}).encode(),
                    headers={"Content-Type":"application/json"}),timeout=5) as response:
                token=json.load(response)["token"]
            with urllib.request.urlopen(urllib.request.Request(base+"/api/workspaces",
                    headers={"Authorization":"Bearer "+token}),timeout=3) as response:
                assert len(json.load(response)["workspaces"])==1
            print("Packaged CLI server, HTML and first-account sign-in passed.",flush=True)
        finally:
            process.terminate()
            process.wait(timeout=10)
        subprocess.run([sys.executable,"scripts/core_api.py","--help"],cwd=app/"local-core",check=True)
        print("Local Core CLI imports passed.",flush=True)
        print("PACKAGE QA PASS",flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    run(parser.parse_args().archive.resolve())
