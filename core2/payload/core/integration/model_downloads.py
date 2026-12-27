"""Persistent single-worker Hugging Face GGUF transfer queue."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import threading
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from .contracts import ContractError, now_utc
from . import model_hub


class Queue:
    def __init__(self, root: Path):
        self.root = root
        self.path = root / "data" / "model-hub" / "downloads.json"
        self.lock = threading.RLock()
        self.worker = None
        self.entries = json.loads(self.path.read_text(encoding="utf-8")) if self.path.is_file() else []
        for entry in self.entries:
            if entry["state"] in ("downloading", "verifying", "queued"):
                entry["state"] = "paused"
                entry["detail"] = "Interrupted; resume explicitly"
        if self.entries:
            self.save()

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(self.entries, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(self.path)

    def list(self):
        with self.lock:
            with model_hub._registry_lock:
                registered = {Path(path).resolve() for item in model_hub.list_models(self.root)["models"]
                              for path in (item["path"], item["companion"]) if path}
                return {"ok": True, "downloads": [{**entry,
                        "removable": entry["state"] == "verified" and Path(entry["destination"]).resolve() not in registered,
                        "state": "missing" if entry["state"] == "verified" and not Path(entry["destination"]).is_file() else entry["state"]}
                        for entry in self.entries]}

    def enqueue(self, body):
        repo = str(body.get("repository", ""))
        meta = model_hub.repository(self.root, repo)
        if meta["revision"] != body.get("revision"):
            raise ContractError("metadata_changed", "Refresh and select the repository revision again")
        revision = meta["revision"]
        if not re.fullmatch("[a-fA-F0-9]{40,64}", revision):
            raise ContractError("invalid_revision", "Repository revision is not a commit hash")
        item = next((item for item in meta["files"] if item["file"] == body.get("file")), None)
        if not item or item["kind"] == "shard":
            raise ContractError("unsupported_file", "Select a single GGUF file or a companion file")
        filename = item["file"]
        if not re.fullmatch(r"[A-Za-z0-9._+/-]+\.gguf", filename, re.I) or any(
                part in ("", ".", "..") for part in filename.split("/")):
            raise ContractError("invalid_filename", "This repository file path is unsupported")
        if not re.fullmatch(r"[a-fA-F0-9]{64}", item.get("sha256") or "") or not item.get("bytes"):
            raise ContractError("unverified_file", "Repository must supply a SHA-256 checksum and file size")
        base = self.root / "models" / "inbox"
        destination = (base / repo / revision / filename).resolve()
        if not destination.is_relative_to(base.resolve()):
            raise ContractError("invalid_filename", "File is outside the managed model inbox")
        with self.lock:
            previous = next((e for e in self.entries if e["destination"] == str(destination)), None)
            if previous:
                if previous["state"] == "verified" and not destination.exists():
                    previous["state"] = "queued"
                    previous["received_bytes"] = 0
                    previous["detail"] = ""
                    self.save()
                    self.start()
                return {"ok": True, "download": dict(previous)}
            if shutil.disk_usage(self.root).free < item["bytes"]:
                raise ContractError("insufficient_storage", "Not enough free storage for this file")
            entry = {"id": uuid.uuid4().hex, "repository": repo, "revision": revision,
                     "file": filename, "kind": item["kind"], "size_bytes": item["bytes"],
                     "sha256": item["sha256"].lower(), "destination": str(destination),
                     "received_bytes": 0, "state": "queued", "created_utc": now_utc(), "detail": ""}
            self.entries.append(entry)
            self.save()
            self.start()
            return {"ok": True, "download": dict(entry)}

    def start(self):
        if self.worker is None or not self.worker.is_alive():
            self.worker = threading.Thread(target=self.run, daemon=True, name="model-downloads")
            self.worker.start()

    def action(self, id_, action):
        with self.lock:
            entry = next((e for e in self.entries if e["id"] == id_), None)
            if entry is None:
                raise ContractError("unknown_download", "Unknown download")
            if action == "pause" and entry["state"] in ("queued", "downloading", "verifying"):
                entry["state"] = "paused"
            elif action == "cancel" and entry["state"] in ("queued", "downloading", "verifying", "paused", "failed"):
                entry["state"] = "cancelled"
                entry["detail"] = "Partial data retained for explicit retry"
            elif action == "resume" and entry["state"] in ("paused", "failed", "cancelled"):
                entry["state"] = "queued"
                entry["detail"] = ""
            elif action == "resume" and entry["state"] == "verified" and not Path(entry["destination"]).exists():
                entry["state"] = "queued"
                entry["received_bytes"] = 0
                entry["detail"] = ""
            elif action == "remove" and entry["state"] == "verified":
                with model_hub._registry_lock:
                    target = Path(entry["destination"])
                    inbox = (self.root / "models" / "inbox").resolve()
                    if target.is_symlink() or not target.resolve().is_relative_to(inbox):
                        raise ContractError("invalid_download", "Only managed inbox files can be removed")
                    registered = {Path(path).resolve() for item in model_hub.list_models(self.root)["models"]
                                  for path in (item["path"], item["companion"]) if path}
                    if target.resolve() in registered:
                        raise ContractError("model_registered", "This file is registered as a model or vision projector; keep it in place")
                    removed = self.root / "data" / "model-hub" / "removed" / entry["id"] / target.name
                    if target.is_file():
                        removed.parent.mkdir(parents=True, exist_ok=True)
                        if removed.exists():
                            raise ContractError("recovery_exists", "A recovery copy already exists")
                        target.rename(removed)
                    self.entries.remove(entry)
                    self.save()
                    return {"ok": True, "download": {**entry, "state": "removed"}}
            else:
                raise ContractError("invalid_download_action", "Action not allowed in current state")
            self.save()
            if action == "resume":
                self.start()
            return {"ok": True, "download": dict(entry)}

    def run(self):
        while True:
            with self.lock:
                entry = next((e for e in self.entries if e["state"] == "queued"), None)
                if not entry:
                    self.worker = None
                    return
                entry["state"] = "downloading"
                self.save()
            try:
                self.transfer(entry)
            except Exception as exc:
                with self.lock:
                    if entry["state"] in ("downloading", "verifying"):
                        entry["state"] = "failed"
                        entry["detail"] = str(exc)
                    self.save()

    def transfer(self, entry):
        target = Path(entry["destination"])
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_suffix(target.suffix + ".partial")
        if target.exists():
            raise RuntimeError("Destination already exists; import it manually")
        offset = partial.stat().st_size if partial.exists() else 0
        if offset > entry["size_bytes"]:
            raise RuntimeError("Partial file is larger than expected")
        if offset < entry["size_bytes"]:
            if shutil.disk_usage(target.parent).free < entry["size_bytes"] - offset:
                raise RuntimeError("Not enough free disk space")
            url = ("https://huggingface.co/" + entry["repository"] + "/resolve/" +
                   entry["revision"] + "/" + urllib.parse.quote(entry["file"], safe="/"))
            headers = {"User-Agent": "Paiesta-ModelHub/2.2", "Accept-Encoding": "identity"}
            if offset:
                headers["Range"] = f"bytes={offset}-"
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as response:
                if offset:
                    expected = f"bytes {offset}-{entry['size_bytes'] - 1}/{entry['size_bytes']}"
                    if response.status == 200:
                        offset = 0
                    elif response.status != 206 or response.headers.get("Content-Range") != expected:
                        raise RuntimeError("Unexpected HTTP range response")
                with partial.open("ab" if offset else "wb") as output:
                    while True:
                        with self.lock:
                            if entry["state"] != "downloading":
                                return
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        offset += len(chunk)
                        if offset > entry["size_bytes"]:
                            raise RuntimeError("Transfer exceeds declared file size")
                        output.write(chunk)
                        with self.lock:
                            entry["received_bytes"] = offset
                            self.save()
        with self.lock:
            if entry["state"] != "downloading":
                return
            entry["state"] = "verifying"
            self.save()
        with partial.open("rb") as source:
            if source.read(4) != b"GGUF":
                raise RuntimeError("File does not have a GGUF header")
            source.seek(0)
            digest = hashlib.file_digest(source, "sha256").hexdigest()
        if partial.stat().st_size != entry["size_bytes"] or digest != entry["sha256"]:
            raise RuntimeError("File verification failed; partial retained for inspection")
        with self.lock:
            if entry["state"] != "verifying":
                return
            if target.exists():
                raise RuntimeError("Destination already exists")
            os.link(partial, target)
            partial.unlink()
            entry["received_bytes"] = entry["size_bytes"]
            entry["state"] = "verified"
            entry["detail"] = "File verified; import and runtime validation are still required"
            self.save()


_queues = {}
_lock = threading.Lock()


def queue_for(root):
    with _lock:
        if root not in _queues:
            _queues[root] = Queue(root)
        return _queues[root]
