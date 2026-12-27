"""Model Hub facade for the existing llama.cpp preset registry."""
from __future__ import annotations

import configparser
import ctypes
import hashlib
import json
import os
import platform
import shutil
import subprocess
import threading
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

from .contracts import ContractError

GIB = 1024 ** 3
_registry_lock = threading.RLock()


def memory():
    if os.name == "nt":
        class MemoryStatus(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                (name, ctypes.c_ulonglong) for name in
                ("total", "available", "page_total", "page_available",
                 "virtual_total", "virtual_available", "extended")
            ]
        status = MemoryStatus()
        status.length = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return status.total, status.available
    elif platform.system() == "Linux":
        values = {}
        try:
            for line in Path("/proc/meminfo").read_text().splitlines():
                key, value = line.split(":", 1)
                values[key] = int(value.split()[0]) * 1024
            return values.get("MemTotal"), values.get("MemAvailable")
        except (OSError, ValueError):
            pass
    return None, None


def hardware(root: Path):
    total, available = memory()
    gpus = []
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,memory.free",
             "--format=csv,noheader,nounits"], capture_output=True,
            text=True, timeout=5, check=True,
        )
        for line in result.stdout.splitlines():
            name, capacity, free = line.rsplit(",", 2)
            gpus.append({"name": name.strip(), "total_bytes": int(capacity) * 1024**2,
                         "available_bytes": int(free) * 1024**2})
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return {"ok": True, "os": platform.system(), "architecture": platform.machine(),
            "cpu": platform.processor() or platform.machine(), "logical_cores": os.cpu_count(),
            "ram_total_bytes": total, "ram_available_bytes": available,
            "cpu_model_budget_bytes": max(0, available - GIB) if available is not None else None,
            "gpus": gpus, "disk_free_bytes": shutil.disk_usage(root).free,
            "assessment": "CPU estimate; accelerator compatibility is not yet verified"}


def model_path(root, raw):
    value = str(raw).replace("__PAYESTA_MODELS___JSON", str(root / "models"))
    value = value.replace("__PAYESTA_MODELS__", str(root / "models"))
    if os.name != "nt":
        value = value.replace("\\", "/")
    path = Path(value)
    return path if path.is_absolute() else root / path


def gguf_file(path):
    try:
        with path.open("rb") as stream:
            return stream.read(4) == b"GGUF"
    except OSError:
        return False


def list_models(root: Path):
    preset = configparser.ConfigParser(interpolation=None)
    preset.read(root / "models" / "models.ini", encoding="utf-8-sig")
    try:
        descriptors = json.loads((root / "models" / "model-compatibility.json")
                                 .read_text(encoding="utf-8-sig")).get("models", {})
    except (OSError, ValueError):
        descriptors = {}
    models = []
    for model_id in preset.sections():
        section = preset[model_id]
        if model_id == "*" or "model" not in section:
            continue
        descriptor = descriptors.get(model_id, {})
        path = model_path(root, section["model"])
        exists = path.is_file()
        valid = gguf_file(path) if exists else False
        companion = section.get("mmproj") or descriptor.get("mmproj")
        companion_path = model_path(root, companion) if companion else None
        vision = bool(descriptor.get("vision") or companion)
        vision_status = ("unverified" if companion_path and gguf_file(companion_path)
                         else "missing") if vision else "not_declared"
        models.append({
            "id": model_id, "path": str(path), "filename": path.name,
            "size_bytes": path.stat().st_size if exists else None,
            "file_status": "header_valid" if valid else "invalid" if exists else "missing",
            "compatibility": "unsupported" if descriptor.get("requires_fork") else "unverified",
            "catalog_status": descriptor.get("status", "unknown"),
            "vision_status": vision_status, "companion": str(companion_path) if companion_path else None,
            "context": section.getint("ctx-size", fallback=None),
            "default": section.getboolean("load-on-startup", fallback=False),
            "source": descriptor.get("repo"), "tools_declared": descriptor.get("supports_tools"),
            "estimated_file_bytes": descriptor.get("estimated_file_bytes"),
            "agent_benchmark": descriptor.get("agent_benchmark"),
            "runtime_status": "unknown",
        })
    return {"ok": True, "registry": "models/models.ini", "models": models}


def storage(root: Path):
    result = list_models(root)
    sizes = {item["path"]: item["size_bytes"] for item in result["models"]
             if item["size_bytes"] is not None}
    return {"ok": True, "model_directory": str(root / "models"),
            "inbox": str(root / "models" / "inbox"),
            "registered_model_bytes": sum(sizes.values()),
            "disk_free_bytes": shutil.disk_usage(root).free}


def recommendations(root: Path):
    profile = hardware(root)
    budget = profile["cpu_model_budget_bytes"]
    models = []
    for item in list_models(root)["models"]:
        size = item["size_bytes"] or item.get("estimated_file_bytes")
        estimate = int(size * 1.4 + 512 * 1024**2) if size else None
        fit = "unknown"
        if item["compatibility"] == "unsupported":
            fit = "unsupported"
        elif budget is not None and estimate is not None:
            fit = "likely_fits" if estimate <= budget else "memory_pressure"
        models.append({**item, "estimated_memory_bytes": estimate, "cpu_fit": fit})
    models.sort(key=lambda item: (
        item["cpu_fit"] != "likely_fits",
        -((item["agent_benchmark"] or {}).get("passed", 0)),
        item.get("estimated_memory_bytes") or 2**64,
    ))
    return {"ok": True, "models": models, "budget_bytes": budget,
            "method": "Conservative CPU planning heuristic, not a runtime guarantee; context and vision overhead require testing."}


def import_models(root: Path, body: dict):
    from scripts.model_folder import scan

    requested = body.get("directory")
    if requested is not None and (not isinstance(requested, str) or not Path(requested).is_absolute()):
        raise ContractError("invalid_directory", "Select an absolute model directory")
    folder = Path(requested).resolve() if requested else root / "models" / "inbox"
    if not folder.is_dir():
        raise ContractError("invalid_directory", "Model directory does not exist")
    registry = root / "models" / "models.ini"
    client = root / "opencode.json"
    if not registry.is_file():
        raise ContractError("registry_not_initialized", "Complete the installation before importing models")
    with _registry_lock:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        backup = root / "backups" / "model-hub" / stamp
        backup.mkdir(parents=True)
        shutil.copy2(registry, backup / registry.name)
        if client.is_file():
            shutil.copy2(client, backup / client.name)
        try:
            report = scan(root, folder=folder, copy=False)
        except Exception:
            shutil.copy2(backup / registry.name, registry)
            if (backup / client.name).is_file():
                shutil.copy2(backup / client.name, client)
            raise
    return {"ok": True, "report": report, "backup": str(backup)}


def repository(root: Path, repository_id: str, refresh: bool = False):
    from runtime_download import list_model_files, validate_repo
    try:
        validate_repo(repository_id)
    except ValueError as exc:
        raise ContractError("invalid_repository", "Expected a Hugging Face owner/repository ID") from exc
    cache = root / "data" / "model-hub" / "catalog"
    key = hashlib.sha256(repository_id.encode()).hexdigest()
    target = cache / (key + ".json")
    if target.is_file() and not refresh:
        return {**json.loads(target.read_text(encoding="utf-8")), "cached": True}
    try:
        revision, files = list_model_files(repository_id)
    except (OSError, RuntimeError, ValueError) as exc:
        raise ContractError("repository_unavailable", f"Could not retrieve public repository metadata: {exc}") from exc
    record = {"ok": True, "repository": repository_id, "revision": revision,
              "files": files, "checked_utc": datetime.now(timezone.utc).isoformat()}
    cache.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return {**record, "cached": False}


def search_repositories(term: str):
    from runtime_download import api
    if not 1 <= len(term.strip()) <= 100:
        raise ContractError("invalid_search", "Search must contain 1–100 characters")
    params = urllib.parse.urlencode({"search": term, "filter": "gguf", "limit": 30})
    try:
        results = api("https://huggingface.co/api/models?" + params)
    except (OSError, ValueError) as exc:
        raise ContractError("repository_unavailable", f"Could not search public repositories: {exc}") from exc
    return {"ok": True, "repositories": [
        {"id": item.get("id") or item.get("modelId"), "downloads": item.get("downloads"),
         "likes": item.get("likes"), "tags": item.get("tags", [])}
        for item in results if isinstance(item, dict) and (item.get("id") or item.get("modelId"))
    ]}


def route(root: Path, method, path, body=None, query=None):
    if path == "/v1/models/downloads" or path.startswith("/v1/models/downloads/"):
        from .model_downloads import queue_for
        queue = queue_for(root)
        if path == "/v1/models/downloads":
            if method == "GET":
                return 200, queue.list()
            if method == "POST":
                return 200, queue.enqueue(body())
        parts = path.split("/")
        if method == "POST" and len(parts) == 6:
            return 200, queue.action(parts[4], parts[5])
    routes = {"/v1/models": list_models, "/v1/models/hardware": hardware,
              "/v1/models/storage": storage, "/v1/models/recommendations": recommendations}
    if method == "GET" and path in routes:
        with _registry_lock:
            return 200, routes[path](root)
    if method == "POST" and path == "/v1/models/import":
        return 200, import_models(root, body())
    if method == "GET" and path == "/v1/models/repository":
        values = query or {}
        return 200, repository(root, (values.get("repo") or [""])[0],
                               (values.get("refresh") or [""])[0] == "1")
    if method == "GET" and path == "/v1/models/search":
        return 200, search_repositories(((query or {}).get("q") or [""])[0])
    return None
