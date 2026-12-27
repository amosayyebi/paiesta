"""Install the standalone Paiesta Core 2.2 Workspace and CPU runtime."""
from __future__ import annotations

import argparse
import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
TAG = "b12708"
RUNTIMES = {
    ("Windows", "x86_64"): ("win-cpu-x64.zip", "254cd841e581e43b2c0020d35af5658ec73019de8f3cc1a77c2ecd04763b2c2c", 25219131),
    ("Linux", "x86_64"): ("ubuntu-x64.tar.gz", "b5d6b0b05a264a876ec7e176caf1b040fa9eea9a57ba99670e29d5049cce13c8", 23380666),
    ("Linux", "aarch64"): ("ubuntu-arm64.tar.gz", "ebebdde2b7956004085f3f6a94e59cff0d8392dfe14f71c8a941f7ae1a04a72e", 18931120),
}
MODEL_REPO = "prism-ml/Ternary-Bonsai-2-2B-gguf"
MODEL_FILE = "Ternary-Bonsai-2-2B-Q2_0.gguf"
MODEL_REV = "a6032a5089ac27e96be3a80c7b42d1ad0bd89887"
MODEL_SHA = "c2893fa6f951daee8b7263d5f49b455e57989ef56417a22125b03566dc560650"
MODEL_SIZE = 546689504


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def download(url, target, expected, size):
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        if target.is_file() and target.stat().st_size == size and sha(target) == expected:
            return target
        raise ValueError(f"Existing file failed verification: {target}")
    partial = target.with_name(target.name + ".partial")
    if not partial.exists() or partial.stat().st_size != size:
        subprocess.run(["curl", "--fail", "--location", "--proto", "=https", "--proto-redir", "=https",
                        "--retry", "3", "--continue-at", "-", "--output", str(partial), url], check=True)
    if partial.stat().st_size != size or sha(partial) != expected:
        raise ValueError(f"Download failed SHA-256 or size verification: {partial}")
    partial.replace(target)
    return target


def runtime(root, cache):
    machine = {"amd64": "x86_64", "arm64": "aarch64"}.get(platform.machine().lower(), platform.machine().lower())
    suffix, digest, size = RUNTIMES[(platform.system(), machine)]
    name = f"llama-{TAG}-bin-{suffix}"
    executable = "llama-server.exe" if os.name == "nt" else "llama-server"
    destination = root / "runtime"
    if not destination.exists():
        archive = download(f"https://github.com/ggml-org/llama.cpp/releases/download/{TAG}/{name}", cache / name, digest, size)
        with tempfile.TemporaryDirectory(dir=root) as temporary:
            stage = Path(temporary) / "runtime"
            stage.mkdir()
            if archive.suffix == ".zip":
                with zipfile.ZipFile(archive) as package:
                    for item in package.infolist():
                        if not (stage / item.filename).resolve().is_relative_to(stage):
                            raise ValueError("Invalid runtime path")
                    package.extractall(stage)
            else:
                with tarfile.open(archive, "r:gz") as package:
                    package.extractall(stage, filter="data")
            matches = list(stage.rglob(executable))
            if len(matches) != 1:
                raise ValueError("Runtime server not found")
            subprocess.run([str(matches[0]), "--version"], check=True, timeout=30)
            stage.rename(destination)
    matches = list(destination.rglob(executable))
    if len(matches) != 1:
        raise ValueError("Runtime installation is incomplete")
    subprocess.run([str(matches[0]), "--version"], check=True, timeout=30)
    return matches[0]


def install(root, cache, skip_model):
    if root == SOURCE or SOURCE.is_relative_to(root) or root.is_relative_to(SOURCE):
        raise ValueError("Use an installation directory outside the extracted package")
    marker = root / "INSTALL-INCOMPLETE"
    if root.exists() and any(root.iterdir()):
        if not marker.is_file():
            raise ValueError("Existing installation preserved. Select a new empty directory.")
        if marker.read_text(encoding="utf-8") != "Paiesta 2.2.0 local installer\n":
            raise ValueError("Unrecognized incomplete installation")
    else:
        root.mkdir(parents=True, exist_ok=True)
        marker.write_text("Paiesta 2.2.0 local installer\n", encoding="utf-8")
    shutil.copytree(SOURCE / "payload" / "core", root, dirs_exist_ok=True)
    shutil.copy2(SOURCE / "requirements-local.txt", root / "requirements-local.txt")
    shutil.copy2(SOURCE / "install_local.py", root / "install_local.py")
    server = runtime(root, cache)
    if not skip_model:
        model = root / "models" / MODEL_REPO / MODEL_FILE
        download(f"https://huggingface.co/{MODEL_REPO}/resolve/{MODEL_REV}/{MODEL_FILE}", model, MODEL_SHA, MODEL_SIZE)
        with model.open("rb") as stream:
            if stream.read(4) != b"GGUF":
                raise ValueError("Invalid GGUF model header")
    environment = root / ".venv-mcp1"
    python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.exists():
        subprocess.run([sys.executable, "-m", "venv", str(environment)], check=True)
    subprocess.run([str(python), "-m", "pip", "install", "--disable-pip-version-check", "-r", str(root / "requirements-local.txt")], check=True)
    subprocess.run([str(python), "-m", "pip", "check"], check=True)
    env = dict(os.environ, PAYESTA_ROOT=str(root), PAIESTA_LLAMA_SERVER=str(server))
    subprocess.run([str(python), str(root / "scripts/core_api.py"), "--check"], env=env, cwd=root, check=True)
    (root / "runtime-location.txt").write_text(str(server.relative_to(root)), encoding="utf-8")
    marker.unlink()
    print(f"Paiesta Core 2.2.0 installed: {root}. Start OPEN-WORKSPACE on your platform.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.home() / "Paiesta-2.2")
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--skip-model", action="store_true")
    args = parser.parse_args()
    if sys.version_info < (3, 12):
        parser.error("Python 3.12 or later required")
    try:
        root = args.root.expanduser().resolve()
        install(root, (args.cache or root / "runtime-cache").expanduser().resolve(), args.skip_model)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"Installation failed: {exc}\n")


if __name__ == "__main__":
    main()
