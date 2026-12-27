"""Offline Paiesta release installer, upgrade planner and recovery utility."""
from __future__ import annotations

import argparse
import ast
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import stat
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from uuid import uuid4


MAX_PACKAGE = 128 * 1024 * 1024
STATE = ".paiesta-updates"
TOP = {"VERSION", "README.md", "LICENSE.md", "LICENSING-POLICY.md", "THIRD-PARTY-NOTICES.md",
       "START-PAIESTA.ps1", "START-PAIESTA.sh", "ADD-ACCOUNT.sh", "PACK-RELEASE.py", "STAGE-LOCAL-CORE.py",
       "SMOKE-TEAM.py", "RELEASE-TEST-PLAN.md", "UI-STATE-AUDIT.md", "UPDATE-GUIDE.md", "update_manager.py",
       "INSTALL-PAIESTA.ps1", "INSTALL-PAIESTA.sh", "MANIFEST.json"}
CORE_TOP = {"VERSION", "AGENTS.md", "LICENSE.md", "THIRD-PARTY-NOTICES.md", "OPEN-WORKSPACE.ps1",
            "OPEN-WORKSPACE.sh", "RESOURCE-MIND.md", "hardware.py", "runtime_download.py"}
CORE_DIRS = {"integration", "mcp", "scripts", "scheduler", "tasks", "supervisor", "control", "workspace-ui", "tool-packages"}
MUTABLE_NAMES = {"installation.json", "opencode.json", "openclaw.json", "settings.json", "settings.yml", "ocr.json",
                 "api-pool.env", "agent-owner.json", "models.ini", "mind-settings.json"}
PROTECTED = {"data", "backups", "outputs", "logs", "node_modules", "runtime-cache", "models", "temp", "__pycache__"}
VERSION_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:[-+][a-zA-Z0-9.\-]+)?$")
HASH_RE = re.compile(r"^[0-9a-f]{64}$")


def digest(content):
    return hashlib.sha256(content).hexdigest()


def version_tuple(value):
    match = VERSION_RE.fullmatch(str(value))
    if not match:
        raise ValueError("Invalid release version")
    return tuple(int(part) for part in match.groups())


def relative(value):
    if not isinstance(value, str) or not value or re.search(r'[\\:*?<>|"\x00-\x1f]', value):
        raise ValueError("Invalid release path")
    path = PurePosixPath(value)
    if not path.parts or path.is_absolute() or path.as_posix() != value or any(part in (".", "..") or part.endswith((".", " ")) or re.fullmatch(r"(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?", part) for part in path.parts):
        raise ValueError("Invalid release path")
    return path


def checked(root, name):
    path = root
    for part in relative(name).parts:
        path = path / part
        try:
            attributes = getattr(path.lstat(), "st_file_attributes", 0)
        except FileNotFoundError:
            attributes = 0
        if path.is_symlink() or attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0):
            raise ValueError(f"Refusing linked path: {name}")
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("Path outside the installation")
    return path


def core_file(path):
    parts = relative(path).parts
    if len(parts) == 1:
        return parts[0] in CORE_TOP
    if parts[0] == "models":
        return path in {"models/models.ini", "models/model-compatibility.json"}
    return parts[0] in CORE_DIRS and not any(part.startswith(".") or part in PROTECTED for part in parts) and parts[-1] not in MUTABLE_NAMES


def release_file(path):
    parts = relative(path).parts
    if len(parts) == 1:
        return parts[0] in TOP
    if parts[0] == "local-core":
        return core_file("/".join(parts[1:]))
    return (parts[0] in {"team", "web", "deploy", "workspace", "tests", "third-party-licenses"}
            and not any(part.startswith(".") or part in PROTECTED for part in parts)
            and parts[-1] not in MUTABLE_NAMES)


def atomic_write(path, content, mode=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".paiesta-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        if mode is not None:
            os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def write_json(path, value):
    atomic_write(path, json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8"))


def trust_index(index, signature, public_key):
    """Verify a detached Ed25519 signature against an operator-pinned public key."""
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        from cryptography.hazmat.primitives.serialization import load_pem_public_key
        from cryptography.exceptions import InvalidSignature
    except ImportError as exc:
        raise ValueError("Signed index verification requires cryptography in the updater's Python environment") from exc
    payload = Path(index).read_bytes()
    key = load_pem_public_key(Path(public_key).read_bytes())
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError("Expected a trusted Ed25519 public key")
    try:
        key.verify(Path(signature).read_bytes(), payload)
    except InvalidSignature as exc:
        raise ValueError("Release index signature is invalid") from exc
    data = json.loads(payload)
    version_tuple(data["version"])
    if data.get("channel") not in ("stable", "preview"):
        raise ValueError("Invalid release channel")
    return data


def index_hash(index, source):
    if source.is_dir():
        result = index.get("manifest_sha256")
    else:
        result = next((item.get("sha256") for item in index.get("packages", []) if item.get("name") == source.name), None)
    if not isinstance(result, str) or not HASH_RE.fullmatch(result):
        raise ValueError("Package is not in the trusted release index")
    return result


def package_files(source, trusted_hash):
    source = Path(source).resolve()
    if not HASH_RE.fullmatch(trusted_hash):
        raise ValueError("Provide the independently obtained SHA-256 digest")
    files = {}
    names = set()
    total = 0

    def add(name, content):
        nonlocal total
        if not release_file(name) or name.casefold() in names:
            raise ValueError(f"Unexpected or duplicate release file: {name}")
        total += len(content)
        if total > MAX_PACKAGE:
            raise ValueError("Package exceeds application size limit")
        names.add(name.casefold())
        files[name] = content

    if source.is_dir():
        manifest_path = checked(source, "MANIFEST.json")
        payload = manifest_path.read_bytes()
        if digest(payload) != trusted_hash:
            raise ValueError("Extracted manifest digest mismatch")
        manifest = json.loads(payload)
        add("MANIFEST.json", payload)
        for name in manifest["files"]:
            path = checked(source, name)
            if not path.is_file() or path.stat().st_size > MAX_PACKAGE - total:
                raise ValueError(f"Missing or oversized release file: {name}")
            add(name, path.read_bytes())
    else:
        if not source.is_file() or source.stat().st_size > MAX_PACKAGE:
            raise ValueError("Missing or oversized release archive")
        payload = source.read_bytes()
        if digest(payload) != trusted_hash:
            raise ValueError("Release archive digest mismatch")
        prefix = None

        def member_name(name):
            nonlocal prefix
            parts = relative(name).parts
            if len(parts) < 2 or not parts[0].startswith("paiesta-"):
                raise ValueError("Unexpected archive root")
            if prefix is None:
                prefix = parts[0]
            if prefix != parts[0]:
                raise ValueError("Multiple archive roots")
            return "/".join(parts[1:])

        if zipfile.is_zipfile(io.BytesIO(payload)):
            with zipfile.ZipFile(io.BytesIO(payload)) as archive:
                for item in archive.infolist():
                    if item.is_dir():
                        continue
                    if stat.S_ISLNK(item.external_attr >> 16) or item.file_size > MAX_PACKAGE - total:
                        raise ValueError("Unexpected archive member")
                    add(member_name(item.filename), archive.read(item))
        else:
            with tarfile.open(fileobj=io.BytesIO(payload), mode="r:gz") as archive:
                for item in archive:
                    if item.isdir():
                        continue
                    if not item.isfile() or item.size > MAX_PACKAGE - total:
                        raise ValueError("Unexpected archive member")
                    add(member_name(item.name), archive.extractfile(item).read())
        manifest = json.loads(files["MANIFEST.json"])
    version = manifest["version"]
    version_tuple(version)
    expected = manifest["files"]
    if set(files) != set(expected) | {"MANIFEST.json"} or files.get("VERSION", b"").decode().strip() != version:
        raise ValueError("Release manifest does not describe the entire package")
    for name, value in expected.items():
        if not isinstance(value, str) or not HASH_RE.fullmatch(value) or digest(files[name]) != value:
            raise ValueError(f"Release file digest mismatch: {name}")
    for name in ("team/server.py", "web/index.html", "local-core/scripts/core_api.py", "local-core/workspace-ui/index.html"):
        if name not in files:
            raise ValueError(f"Missing application component: {name}")
    return manifest, files


def identify(root):
    if not root.exists() or (root.is_dir() and all(path.name == STATE for path in root.iterdir())):
        return root, "new"
    if (root / STATE / "pending.json").is_file():
        return root, "recovery"
    if (root / "team/server.py").is_file() and (root / "VERSION").is_file():
        return root, "portable"
    for candidate in (root, root / "payload/core"):
        if (candidate / "mcp/general.py").is_file() and (candidate / "scripts").is_dir() and (candidate / "VERSION").is_file():
            if (candidate / "INSTALL-INCOMPLETE").exists():
                raise ValueError("Repair the incomplete installation before updating")
            return candidate, "legacy"
    raise ValueError("Select an existing Paiesta installation or an empty folder")


def current_version(root):
    marker = checked(root, STATE + "/installed.json")
    if marker.is_file():
        return json.loads(marker.read_text(encoding="utf-8"))["version"]
    path = root / "VERSION"
    return path.read_text(encoding="utf-8-sig").strip() if path.is_file() else None


def mapped_files(root, edition, files):
    result = {}
    for name, content in files.items():
        targets = [name]
        if edition == "legacy":
            targets = ["collaboration/" + name]
            if name.startswith("local-core/"):
                local = name.removeprefix("local-core/")
                if not local.startswith("models/") and local != "AGENTS.md":
                    targets.append(local)
            elif name in {"update_manager.py", "INSTALL-PAIESTA.ps1", "INSTALL-PAIESTA.sh", "UPDATE-GUIDE.md"}:
                targets.append(name)
        for target in targets:
            path = checked(root, target)
            if path.is_file() and (path.name in MUTABLE_NAMES or path.name == "AGENTS.md"):
                continue
            if edition == "legacy" and target == name.removeprefix("local-core/") and name.startswith("local-core/"):
                if path.suffix.lower() == ".py":
                    text = content.decode("utf-8-sig")
                    def rebase_literal(match):
                        base = {"ROOT": root, "HOME": Path.home(), "MODELS": root / "models"}[match[2]]
                        suffix = match[3].lstrip("/\\")
                        return repr(str(base.joinpath(*re.split(r"[/\\]+", suffix))) if suffix else str(base))
                    text = re.sub(r"r(['\"])__PAYESTA_(ROOT|HOME|MODELS)__([^'\"]*)\1", rebase_literal, text)
                    content = text.encode("utf-8")
            result[target] = content
    return result


def plan(root, manifest, files):
    root, edition = identify(Path(root).expanduser().resolve())
    if edition == "recovery":
        raise ValueError("Recover the interrupted update before continuing")
    previous = current_version(root)
    if previous and version_tuple(manifest["version"]) < version_tuple(previous):
        raise ValueError("Downgrades require the rollback command")
    mapped = mapped_files(root, edition, files)
    changes = []
    for name, content in sorted(mapped.items()):
        path = checked(root, name)
        if path.exists() and not path.is_file():
            raise ValueError(f"Application path is not a regular file: {name}")
        before = digest(path.read_bytes()) if path.is_file() else None
        after = digest(content)
        if before == after:
            continue
        if path.suffix == ".py":
            ast.parse(content, filename=name)
        changes.append({"path": name, "before": before, "after": after, "mode": stat.S_IMODE(path.stat().st_mode) if before else None})
    return root, mapped, {"root": str(root), "edition": edition, "from": previous, "version": manifest["version"], "changes": changes}


@contextlib.contextmanager
def lock_file(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b", buffering=0) as handle:
        if path.stat().st_size == 0:
            handle.write(b"1")
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError("Paiesta is running or another update is in progress") from exc
        yield


def data_folders(root):
    for name in ("data", "data/preview", "local-core/data", "local-core/data/preview", "collaboration/data", "collaboration/local-core/data", "collaboration/local-core/data/preview"):
        folder = checked(root, name)
        if folder.is_dir():
            yield name, folder


def backup_databases(root, transaction):
    snapshots = []
    for name, folder in data_folders(root):
        for path in sorted(folder.iterdir()):
            if path.suffix.lower() not in (".sqlite", ".db", ".sqlite3") or not path.is_file() or path.is_symlink():
                continue
            relative_name = name + "/" + path.name
            destination = checked(transaction, "databases/" + relative_name)
            destination.parent.mkdir(parents=True, exist_ok=True)
            with contextlib.closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as old, contextlib.closing(sqlite3.connect(destination)) as saved:
                old.backup(saved)
                if saved.execute("PRAGMA quick_check").fetchone() != ("ok",):
                    raise ValueError(f"Database snapshot failed: {relative_name}")
            snapshots.append(relative_name)
    return snapshots


def restore_files(root, transaction, journal):
    for item in journal["changes"]:
        name = item["path"]
        if journal["edition"] == "legacy":
            allowed = (name.startswith("collaboration/") and release_file(name.removeprefix("collaboration/"))) or (core_file(name) and not name.startswith("models/") and name != "AGENTS.md") or name in {"update_manager.py", "INSTALL-PAIESTA.ps1", "INSTALL-PAIESTA.sh", "UPDATE-GUIDE.md"}
        else:
            allowed = release_file(name)
        if not allowed:
            raise ValueError("Unexpected rollback target")
        target = checked(root, item["path"])
        if target.exists() and not target.is_file():
            raise ValueError(f"Cannot restore changed path: {item['path']}")
        now = digest(target.read_bytes()) if target.is_file() else None
        if now not in (item["before"], item["after"]):
            raise ValueError(f"File changed after update; preserve it before rollback: {item['path']}")
        if item["before"] is not None:
            copy = checked(transaction, "files/" + item["path"])
            if not copy.is_file() or digest(copy.read_bytes()) != item["before"]:
                raise ValueError(f"Invalid rollback backup: {item['path']}")
    for item in reversed(journal["changes"]):
        target = checked(root, item["path"])
        if item["before"] is None:
            if target.is_file():
                target.unlink()
            if journal["edition"] == "new":
                parent = target.parent
                while parent != root:
                    try:
                        parent.rmdir()
                    except OSError:
                        break
                    parent = parent.parent
        else:
            atomic_write(target, checked(transaction, "files/" + item["path"]).read_bytes(), item["mode"])


def apply(root, manifest, files):
    root, _, _ = plan(root, manifest, files)
    root.mkdir(parents=True, exist_ok=True)
    with contextlib.ExitStack() as locks:
        locks.enter_context(lock_file(checked(root, STATE + "/update.lock")))
        for _, folder in data_folders(root):
            locks.enter_context(lock_file(checked(folder, "server.lock")))
            locks.enter_context(lock_file(checked(folder, "core.lock")))
        root, mapped, journal = plan(root, manifest, files)
        state = checked(root, STATE)
        active_path = state / "pending.json"
        if active_path.exists():
            raise ValueError("Recover the interrupted update before continuing")
        transaction_id = uuid4().hex
        transaction = state / "transactions" / transaction_id
        transaction.mkdir(parents=True, mode=0o700)
        if (state / "installed.json").is_file():
            shutil.copy2(state / "installed.json", transaction / "installed-before.json")
        for item in journal["changes"]:
            if item["before"] is not None:
                source = checked(root, item["path"])
                copy = checked(transaction, "files/" + item["path"])
                copy.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, copy)
                if digest(copy.read_bytes()) != item["before"]:
                    raise ValueError("Application changed while preparing update")
        journal.update(id=transaction_id, status="prepared", snapshots=backup_databases(root, transaction))
        write_json(transaction / "journal.json", journal)
        write_json(active_path, {"id": transaction_id})
        try:
            for item in journal["changes"]:
                path = checked(root, item["path"])
                current = digest(path.read_bytes()) if path.is_file() else None
                if current != item["before"]:
                    raise ValueError(f"Application changed during update: {item['path']}")
                mode = 0o755 if path.suffix == ".sh" else item["mode"] or 0o644
                atomic_write(path, mapped[item["path"]], mode)
            for item in journal["changes"]:
                if digest(checked(root, item["path"]).read_bytes()) != item["after"]:
                    raise ValueError("Post-install integrity check failed")
            journal["status"] = "complete"
            write_json(transaction / "journal.json", journal)
            write_json(state / "installed.json", {"version": manifest["version"], "edition": journal["edition"], "transaction": transaction_id})
            active_path.unlink()
        except BaseException:
            restore_files(root, transaction, journal)
            restore_marker(state, transaction)
            journal["status"] = "rolled_back"
            write_json(transaction / "journal.json", journal)
            active_path.unlink()
            raise
        return journal


def restore_marker(state, transaction):
    marker = checked(state, "installed.json")
    saved = checked(transaction, "installed-before.json")
    if saved.is_file():
        atomic_write(marker, saved.read_bytes())
    elif marker.is_file():
        marker.unlink()


def rollback(root):
    root, _ = identify(Path(root).expanduser().resolve())
    state = checked(root, STATE)
    with contextlib.ExitStack() as locks:
        locks.enter_context(lock_file(state / "update.lock"))
        for _, folder in data_folders(root):
            locks.enter_context(lock_file(checked(folder, "server.lock")))
            locks.enter_context(lock_file(checked(folder, "core.lock")))
        pending = state / "pending.json"
        marker = state / "installed.json"
        reference = json.loads((pending if pending.is_file() else marker).read_text(encoding="utf-8"))
        identifier = reference.get("id") or reference.get("transaction")
        if not isinstance(identifier, str) or not re.fullmatch(r"[0-9a-f]{32}", identifier):
            raise ValueError("Invalid rollback transaction")
        transaction = checked(state, "transactions/" + identifier)
        journal = json.loads((transaction / "journal.json").read_text(encoding="utf-8"))
        restore_files(root, transaction, journal)
        restore_marker(state, transaction)
        journal["status"] = "rolled_back"
        write_json(transaction / "journal.json", journal)
        if pending.is_file():
            pending.unlink()
        return journal


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "install", "rollback", "check"))
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--package", type=Path)
    parser.add_argument("--sha256", help="Trusted archive digest, or MANIFEST.json digest for an extracted package")
    parser.add_argument("--index", type=Path)
    parser.add_argument("--signature", type=Path)
    parser.add_argument("--public-key", type=Path)
    parser.add_argument("--channel", choices=("stable", "preview"), default="preview")
    parser.add_argument("--stopped", action="store_true", help="Confirm all Paiesta services using this installation are stopped")
    args = parser.parse_args()
    try:
        if args.action in ("install", "rollback") and not args.stopped:
            raise ValueError("Stop all Paiesta services and pass --stopped before modifying the installation")
        if args.action == "rollback":
            report = rollback(args.root)
        else:
            index = None
            if args.index or args.signature or args.public_key:
                if not (args.index and args.signature and args.public_key):
                    raise ValueError("Provide the signed index, signature and independently trusted public key together")
                index = trust_index(args.index, args.signature, args.public_key)
                if index["channel"] != args.channel:
                    raise ValueError("Release channel does not match")
            if args.action == "check":
                if not index:
                    raise ValueError("Check requires a trusted signed release index")
                root, edition = identify(args.root.resolve())
                installed = current_version(root)
                report = {"installed": installed, "available": index["version"], "channel": index["channel"], "edition": edition,
                          "newer": installed is None or version_tuple(index["version"]) > version_tuple(installed)}
            else:
                if not args.package or not (args.sha256 or index):
                    raise ValueError("Supply a package and an independently trusted digest or signed index")
                expected = index_hash(index, args.package) if index else args.sha256.lower()
                manifest, files = package_files(args.package, expected)
                if index and manifest["version"] != index["version"]:
                    raise ValueError("Release version does not match its signed index")
                report = apply(args.root, manifest, files) if args.action == "install" else plan(args.root, manifest, files)[2]
        print(json.dumps(report, ensure_ascii=False, indent=2))
    except (ValueError, OSError, KeyError, TypeError, SyntaxError, sqlite3.Error, zipfile.BadZipFile, tarfile.TarError) as exc:
        print(f"Update refused: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
