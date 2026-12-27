"""Install the community-maintained native Windows SearXNG deployment.

SearXNG upstream primarily documents Linux/container deployments. This installer
uses the separately licensed Kerberos255/searxng-windows deployment scripts and
keeps the service bound to loopback. Docker is not used.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import urllib.error
import urllib.request
import zipfile

SEARCH_URL = "http://127.0.0.1:8888"
WINDOWS_DEPLOYMENT_TAG = "v0.2.7"
SEARXNG_SOURCE_COMMIT = "41017942909eb759cf3f0ed820d7b8001582ef0a"
UPSTREAM_MOVING_URL = "https://github.com/searxng/searxng/archive/refs/heads/master.zip"
WINDOWS_DEPLOYMENT_URL = (
    "https://codeload.github.com/Kerberos255/searxng-windows/zip/refs/tags/"
    + WINDOWS_DEPLOYMENT_TAG
)


def ready() -> bool:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        request = urllib.request.Request(
            SEARCH_URL + "/search?q=paiesta&format=json&engines=none",
            headers={"User-Agent": "Paiesta-Installer/0.1"},
        )
        with opener.open(request, timeout=2) as response:
            payload = json.load(response)
        return isinstance(payload.get("results"), list)
    except (OSError, ValueError, AttributeError, urllib.error.URLError):
        return False


def _port_busy() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", 8888), timeout=1):
            return True
    except OSError:
        return False


def _python312() -> Path:
    launcher = shutil.which("py.exe") or shutil.which("py")
    if launcher:
        probe = subprocess.run(
            [launcher, "-3.12", "-c", "import sys; print(sys.executable)"],
            capture_output=True, text=True, timeout=20,
        )
        if probe.returncode == 0:
            candidate = Path(probe.stdout.strip().splitlines()[-1]).resolve()
            check = subprocess.run(
                [str(candidate), "-c", "import sys; assert sys.version_info[:2] == (3,12); assert sys.maxsize > 2**32"],
                capture_output=True, text=True, timeout=20,
            )
            if check.returncode == 0:
                return candidate

    winget = shutil.which("winget.exe") or shutil.which("winget")
    if not winget:
        raise RuntimeError(
            "Native SearXNG needs Python 3.12 x64. Python 3.14 is used by Paiesta Core, "
            "but the Windows SearXNG deployment currently documents Python 3.11/3.12. "
            "Install Python 3.12 x64 (or install winget) and retry; Docker is not required."
        )
    print("Installing the separate Python 3.12 runtime required by native SearXNG...", flush=True)
    subprocess.run([
        winget, "install", "--id", "Python.Python.3.12", "--exact", "--silent",
        "--accept-package-agreements", "--accept-source-agreements",
    ], check=True, timeout=900)
    if launcher:
        probe = subprocess.run(
            [launcher, "-3.12", "-c", "import sys; print(sys.executable)"],
            capture_output=True, text=True, timeout=20,
        )
        if probe.returncode == 0:
            candidate = Path(probe.stdout.strip().splitlines()[-1]).resolve()
            check = subprocess.run(
                [str(candidate), "-c", "import sys; assert sys.version_info[:2] == (3,12); assert sys.maxsize > 2**32"],
                capture_output=True, text=True, timeout=20,
            )
            if check.returncode == 0:
                return candidate
    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Python" / "Python312" / "python.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Python312" / "python.exe",
    ]
    for candidate in candidates:
        if candidate.is_file():
            check = subprocess.run(
                [str(candidate), "-c", "import sys; assert sys.version_info[:2] == (3,12); assert sys.maxsize > 2**32"],
                capture_output=True, text=True, timeout=20,
            )
            if check.returncode == 0:
                return candidate.resolve()
    raise RuntimeError("Python 3.12 installation completed but Python 3.12 x64 could not be located. Restart the terminal and retry.")


def _download_deployment_source(destination: Path) -> Path:
    destination.mkdir(parents=True, exist_ok=True)
    archive = destination / f"searxng-windows-{WINDOWS_DEPLOYMENT_TAG}.zip"
    request = urllib.request.Request(
        WINDOWS_DEPLOYMENT_URL,
        headers={"User-Agent": "Paiesta-Installer/0.1", "Accept": "application/zip"},
    )
    with urllib.request.urlopen(request, timeout=60) as response, archive.open("wb") as output:
        total = 0
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > 80 * 1024 * 1024:
                raise RuntimeError("SearXNG Windows deployment archive exceeded the 80 MiB safety limit")
            output.write(chunk)
    if total < 1024:
        raise RuntimeError("Downloaded SearXNG Windows deployment archive is unexpectedly small")
    extracted = destination / "deployment-source"
    if extracted.exists():
        shutil.rmtree(extracted)
    extracted.mkdir()
    with zipfile.ZipFile(archive) as zf:
        for member in zf.infolist():
            target = (extracted / member.filename).resolve()
            if extracted.resolve() not in target.parents and target != extracted.resolve():
                raise RuntimeError("Unsafe path in SearXNG deployment archive")
        zf.extractall(extracted)
    roots = [p for p in extracted.iterdir() if p.is_dir()]
    if len(roots) != 1:
        raise RuntimeError("Unexpected SearXNG Windows deployment archive layout")
    source = roots[0]
    required = [
        source / "scripts" / "install.ps1",
        source / "scripts" / "extract-source.py",
        source / "scripts" / "apply-windows-patch.ps1",
        source / "scripts" / "run.ps1",
        source / "scripts" / "run_broker.ps1",
        source / "scripts" / "api-pool.ps1",
        source / "scripts" / "start.ps1",
        source / "scripts" / "stop.ps1",
        source / "scripts" / "check.ps1",
        source / "api_pool" / "app.py",
        source / "api_pool" / "requirements.txt",
        source / "patches" / "api_pool.py",
        source / "config" / "settings.example.yml",
        source / "LICENSE",
        source / "README.md",
    ]
    missing = [str(p.relative_to(source)) for p in required if not p.is_file()]
    if missing:
        raise RuntimeError("SearXNG Windows deployment archive is incomplete: " + ", ".join(missing))
    return source


def _pin_upstream_source(installer: Path) -> None:
    """Replace the community installer’s moving upstream branch with a reviewed commit."""
    text = installer.read_text(encoding="utf-8-sig")
    pinned_url = f"https://github.com/searxng/searxng/archive/{SEARXNG_SOURCE_COMMIT}.zip"
    if UPSTREAM_MOVING_URL not in text:
        raise RuntimeError("Unexpected SearXNG installer source URL; refusing an unreviewed deployment script")
    installer.write_text(text.replace(UPSTREAM_MOVING_URL, pinned_url), encoding="utf-8-sig")


def _validate_settings(settings_path: Path) -> None:
    text = settings_path.read_text(encoding="utf-8-sig")
    checks = {
        "loopback binding": r"(?m)^\s*bind_address:\s*[\"']?127\.0\.0\.1[\"']?\s*$",
        "local search port": r"(?m)^\s*port:\s*8888\s*$",
        "JSON output format": r"(?m)^\s*-\s*json\s*$",
    }
    missing = [label for label, pattern in checks.items() if not re.search(pattern, text)]
    if missing:
        raise RuntimeError("SearXNG config is not safe/compatible for Paiesta: missing " + ", ".join(missing))


def provision(root: Path) -> str:
    root = Path(root).resolve()
    destination = root / "searxng-windows"
    if destination.exists():
        raise RuntimeError("SearXNG target folder already exists; refusing to overwrite: " + str(destination))
    if ready():
        (root / "search-mode.json").write_text(
            json.dumps({"mode": "external", "url": SEARCH_URL}, indent=2) + "\n",
            encoding="utf-8",
        )
        print("Using an already-running local SearXNG service; it will remain externally managed.", flush=True)
        return "existing"
    if _port_busy():
        raise RuntimeError(
            "Port 8888 is already occupied, but it did not answer as a JSON-enabled SearXNG instance. "
            "Stop the other service or enable SearXNG's JSON format before installing Paiesta search."
        )

    python = _python312()
    with tempfile.TemporaryDirectory(prefix="paiesta-searxng-") as temp:
        source = _download_deployment_source(Path(temp))
        installer = source / "scripts" / "install.ps1"
        # Pin the upstream source instead of following a moving master branch.
        _pin_upstream_source(installer)
        powershell = shutil.which("powershell.exe") or shutil.which("powershell")
        if not powershell:
            raise RuntimeError("Windows PowerShell was not found; cannot install native SearXNG")
        print(
            f"Installing native SearXNG {WINDOWS_DEPLOYMENT_TAG} with Python 3.12; Docker is not used...",
            flush=True,
        )
        subprocess.run([
            powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(installer),
            "-Root", str(destination), "-RuntimePython", str(python),
        ], check=True, timeout=1800)
        shutil.copy2(source / "LICENSE", destination / "LICENSE-searxng-windows-MIT.txt")

    required = [
        destination / ".venv" / "Scripts" / "python.exe",
        destination / "searxng" / "searx" / "webapp.py",
        destination / "api_pool" / "app.py",
        destination / "config" / "settings.yml",
    ]
    missing = [str(p) for p in required if not p.is_file()]
    if missing:
        raise RuntimeError("Native SearXNG installation did not create required files: " + "; ".join(missing))
    _validate_settings(destination / "config" / "settings.yml")
    (root / "search-mode.json").write_text(
        json.dumps({"mode": "managed-native", "url": SEARCH_URL, "deployment": WINDOWS_DEPLOYMENT_TAG, "searxng_commit": SEARXNG_SOURCE_COMMIT}, indent=2) + "\n",
        encoding="utf-8",
    )
    print("Native SearXNG installed. It will be started by Paiesta Control Center.", flush=True)
    return "native"
