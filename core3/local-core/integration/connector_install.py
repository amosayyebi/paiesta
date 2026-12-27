"""Explicit, project-local optional connector installation."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
from pathlib import Path

from . import store
from .contracts import ContractError

PACKAGES = {
    "opencode": ("opencode-ai", "1.19.6"),
    "openclaw": ("openclaw", "2026.12.21"),
}
_lock = threading.RLock()
_jobs = {}


def npm_command():
    node = shutil.which("node")
    if not node:
        return None
    if os.name == "nt":
        cli = Path(node).parent / "node_modules" / "npm" / "bin" / "npm-cli.js"
        return [node, str(cli)] if cli.is_file() else None
    npm = shutil.which("npm")
    return [npm] if npm else None


def prefix(adapter_id):
    if adapter_id not in PACKAGES:
        raise ContractError("unknown_adapter", "This connector has no bundled installer")
    return store.data_dir() / "connectors" / adapter_id


def local_install(adapter_id):
    package, _ = PACKAGES[adapter_id]
    target = prefix(adapter_id)
    binary = target / "node_modules" / ".bin" / (adapter_id + (".cmd" if os.name == "nt" else ""))
    try:
        manifest = json.loads((target / "node_modules" / package / "package.json").read_text(encoding="utf-8"))
        if manifest.get("name") == package and isinstance(manifest.get("version"), str) and binary.is_file():
            return manifest["version"], str(binary)
    except (OSError, ValueError):
        pass
    return None, None


def status(adapter_id):
    package, version = PACKAGES[adapter_id]
    target = prefix(adapter_id)
    with _lock:
        installed_version, executable = local_install(adapter_id)
        try:
            verified_version = (target / "installed-version.txt").read_text(encoding="utf-8").strip()
        except OSError:
            verified_version = None
        if installed_version != verified_version:
            installed_version, executable = None, None
        external = shutil.which(adapter_id) if not executable else None
        job = _jobs.get(str(target), {})
        state = job.get("state", "installed" if executable or external else "available")
        return {"adapter_id": adapter_id, "package": package, "target_version": version,
                "installed_version": installed_version, "installed": bool(executable or external),
                "source": "paiesta" if executable else "system" if external else "none",
                "state": state, "npm_available": bool(npm_command()),
                "detail": job.get("detail", "Installed locally" if executable else "Detected on PATH" if external else "Ready to install"),
                "path": executable or external, "log": str(target / "install.log") if job else None}


def _install(adapter_id, command, target):
    package, version = PACKAGES[adapter_id]
    key = str(target)
    try:
        target.mkdir(parents=True, exist_ok=True)
        environment = os.environ.copy()
        environment["npm_config_cache"] = str(target / "npm-cache")
        with (target / "install.log").open("wb") as log:
            result = subprocess.run(
                command + ["install", "--prefix", str(target), "--save-exact", "--no-audit", "--no-fund",
                           "--engine-strict", "--registry=https://registry.npmjs.org", package + "@" + version],
                cwd=target, env=environment, stdout=log, stderr=subprocess.STDOUT, timeout=1200,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        if result.returncode != 0 or local_install(adapter_id)[0] != version:
            raise RuntimeError("npm did not complete the expected installation")
        marker = target / "installed-version.tmp"
        marker.write_text(version + "\n", encoding="utf-8")
        marker.replace(target / "installed-version.txt")
        state, detail = "installed", "Installed. Connector configuration is a separate step."
    except (OSError, RuntimeError, subprocess.TimeoutExpired):
        state, detail = "failed", "Installation did not complete. Check the installation log and retry."
    with _lock:
        _jobs[key] = {"state": state, "detail": detail}


def start(adapter_id):
    target = prefix(adapter_id)
    key = str(target)
    with _lock:
        current = status(adapter_id)
        if current["state"] == "installing" or any(job["state"] == "installing" for job in _jobs.values()):
            raise ContractError("connector_busy", "Another connector installation is in progress")
        if current["installed"] and current["state"] != "failed":
            return current
        command = npm_command()
        if not command:
            raise ContractError("npm_missing", "Install a supported Node.js distribution with npm first")
        _jobs[key] = {"state": "installing", "detail": "Downloading and installing the pinned npm package"}
        threading.Thread(target=_install, args=(adapter_id, command, target), daemon=True).start()
        return status(adapter_id)


def verify(adapter_id):
    current = status(adapter_id)
    if current["source"] != "paiesta" or current["state"] != "installed":
        raise ContractError("connector_unavailable", "Verify a completed Paiesta-local installation first")
    target = prefix(adapter_id)
    package, expected = PACKAGES[adapter_id]
    package_root = target / "node_modules" / package
    try:
        manifest = json.loads((package_root / "package.json").read_text(encoding="utf-8"))
        relative = manifest["bin"][adapter_id]
        executable = (package_root / relative).resolve()
        if not executable.is_relative_to(package_root.resolve()) or not executable.is_file():
            raise ValueError("invalid package entry point")
        if executable.suffix.lower() in (".js", ".mjs", ".cjs"):
            node = shutil.which("node")
            if not node:
                raise ValueError("node executable unavailable")
            command = [node, str(executable)]
        else:
            command = [str(executable)]
        result = subprocess.run(command + ["--version"], cwd=target, capture_output=True,
                                text=True, encoding="utf-8", errors="replace", timeout=20,
                                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        if result.returncode != 0 or expected not in result.stdout:
            raise ValueError("version verification failed")
    except (OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired) as exc:
        raise ContractError("connector_verify_failed", "The installed connector did not report the expected CLI version") from exc
    return {"ok": True, "adapter_id": adapter_id, "version": expected, "cli_verified": True,
            "detail": "CLI verification succeeded. Agent sessions require a separate connection integration."}


def route(method, path, body):
    if path == "/v1/connectors/installations" and method == "GET":
        return 200, {"ok": True, "installations": [status(adapter_id) for adapter_id in PACKAGES]}
    parts = path.split("/")
    if method == "POST" and len(parts) == 5 and parts[:3] == ["", "v1", "connectors"] and parts[4] == "install":
        body()
        return 202, {"ok": True, "installation": start(parts[3])}
    if method == "POST" and len(parts) == 5 and parts[:3] == ["", "v1", "connectors"] and parts[4] == "verify":
        body()
        prefix(parts[3])
        return 200, verify(parts[3])
    return None
