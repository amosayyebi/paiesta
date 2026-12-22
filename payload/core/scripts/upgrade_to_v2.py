"""Upgrade an installed Paiesta 1.0.0 root to 2.0 and roll back as one unit.

The upgrade snapshots the application files it replaces, the SQLite databases
and the configuration files, then copies the 2.0 payload over the installation
and runs the versioned Mind migration. Rollback restores the application files
and the matching databases together; post-upgrade writes are not merged back.

Usage:
    python upgrade_to_v2.py --root <installed root> --package <2.0 package> --apply
    python upgrade_to_v2.py --root <installed root> --rollback <backup dir>
"""
import argparse
import contextlib
import datetime
import json
import pathlib
import shutil
import sqlite3
import sys

APP_DIRS = ("control", "mcp", "scheduler", "scripts", "supervisor", "tool-packages")
SKIP_DIRS = {"models", "data", "logs", "outputs", "temp", "__pycache__", "__PAYESTA_ROOT__",
             ".venv", ".venv-mcp1", "build", ".git"}
SKIP_NAMES = {"opencode.json"}
DATA_FILES = ("qad.sqlite", "chronicle.sqlite", "skillbook.sqlite")


def _now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _backup_db(src, dst):
    with contextlib.closing(sqlite3.connect(src.resolve().as_uri() + "?mode=ro", uri=True,
                                             timeout=30)) as a, \
            contextlib.closing(sqlite3.connect(dst)) as b:
        a.backup(b)
        if b.execute("pragma integrity_check").fetchone() != ("ok",):
            raise RuntimeError("Invalid SQLite backup: " + str(src))


def _copy(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    partial = dst.with_name(dst.name + ".paiesta-tmp")
    if partial.exists():
        partial.unlink()
    shutil.copy2(src, partial)
    partial.replace(dst)


def _iter_payload(payload_core):
    for path in sorted(payload_core.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(payload_core)
        if any(part in SKIP_DIRS for part in rel.parts):
            if rel.as_posix() != "models/models.ini":
                continue
        if path.suffix.lower() in (".pyc", ".pyo"):
            continue
        yield path, rel


def _rebase(text, root):
    return text.replace("__PAYESTA_ROOT___JSON", str(root).replace("\\", "\\\\")).replace(
        "__PAYESTA_ROOT__", str(root))


def _merge_mind_server(root, package):
    template = package / "payload" / "opencode" / "opencode.json"
    target = root / "opencode.json"
    if not template.is_file() or not target.is_file():
        return None
    template_cfg = json.loads(_rebase(template.read_text(encoding="utf-8-sig"), root))
    server = template_cfg.get("mcp", {}).get("servers", {}).get("paiesta-mind")
    if not server:
        return None
    cfg = json.loads(target.read_text(encoding="utf-8-sig"))
    servers = cfg.setdefault("mcp", {}).setdefault("servers", {})
    servers["paiesta-mind"] = server
    target.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return "paiesta-mind"


def upgrade(root, package, apply=True):
    root = pathlib.Path(root).resolve()
    package = pathlib.Path(package).resolve()
    payload_core = package / "payload" / "core"
    if not (root / "VERSION").is_file():
        raise RuntimeError("Not an installed Paiesta root: " + str(root))
    version_before = (root / "VERSION").read_text(encoding="utf-8-sig").strip()
    version_after = (payload_core / "VERSION").read_text(encoding="utf-8-sig").strip()
    report = {"root": str(root), "package": str(package), "version_before": version_before,
              "version_after": version_after, "applied": False, "backup": None,
              "added_files": [], "overwritten_files": [], "migration": None}
    if not apply:
        return report

    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup = root / "data" / "backups" / ("upgrade-" + stamp)
    backup_app = backup / "app"
    backup_data = backup / "data"
    backup_app.mkdir(parents=True, exist_ok=True)
    backup_data.mkdir(parents=True, exist_ok=True)

    for src, rel in _iter_payload(payload_core):
        target = root / rel
        if target.exists():
            _copy(target, backup_app / rel)
            report["overwritten_files"].append(str(rel))
        else:
            report["added_files"].append(str(rel))

    for rel in ("opencode.json", "installation.json"):
        target = root / rel
        if target.is_file():
            _copy(target, backup_app / rel)
            if rel not in report["overwritten_files"]:
                report["overwritten_files"].append(rel)

    opencode_src = package / "payload" / "opencode"
    opencode_files = []
    if opencode_src.is_dir():
        for folder in ("agents", "skills"):
            source = opencode_src / folder
            if not source.is_dir():
                continue
            for src in sorted(source.rglob("*")):
                if not src.is_file():
                    continue
                rel = pathlib.Path(".opencode") / folder / src.relative_to(source)
                target = root / rel
                if target.exists():
                    _copy(target, backup_app / rel)
                    if str(rel) not in report["overwritten_files"]:
                        report["overwritten_files"].append(str(rel))
                else:
                    report["added_files"].append(str(rel))
                opencode_files.append((src, rel))

    for name in DATA_FILES:
        src = root / "data" / name
        if src.is_file():
            _backup_db(src, backup_data / name)

    manifest = {
        "created_utc": _now(),
        "version_before": version_before,
        "version_after": version_after,
        "added_files": report["added_files"],
        "overwritten_files": report["overwritten_files"],
        "data_files": [n for n in DATA_FILES if (backup_data / n).is_file()],
    }
    (backup / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                          encoding="utf-8")

    for src, rel in _iter_payload(payload_core):
        _copy(src, root / rel)

    for src, rel in opencode_files:
        _copy(src, root / rel)

    _merge_mind_server(root, package)

    scripts = str(root / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import mind_migrate
    report["migration"] = mind_migrate.migrate(root, apply=True)

    install_json = root / "installation.json"
    if install_json.is_file():
        info = json.loads(install_json.read_text(encoding="utf-8-sig"))
        info["version"] = version_after
        info["upgraded_from"] = version_before
        info["upgraded_utc"] = _now()
        install_json.write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n",
                                encoding="utf-8")

    report["applied"] = True
    report["backup"] = str(backup)
    return report


def rollback(root, backup):
    root = pathlib.Path(root).resolve()
    backup = pathlib.Path(backup).resolve()
    manifest_path = backup / "manifest.json"
    if not manifest_path.is_file():
        raise RuntimeError("Upgrade backup manifest is missing: " + str(manifest_path))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    backup_app = backup / "app"
    backup_data = backup / "data"
    restored = []
    removed = []

    for name in DATA_FILES:
        src = backup_data / name
        target = root / "data" / name
        for suffix in ("-wal", "-shm"):
            extra = root / "data" / (name + suffix)
            if extra.exists():
                extra.unlink()
        if src.is_file():
            _backup_db(src, target)
            restored.append("data/" + name)
        elif target.exists():
            target.unlink()
            removed.append("data/" + name)

    for rel in manifest.get("added_files", []):
        target = root / rel
        if target.is_file():
            try:
                target.unlink()
                removed.append(rel)
            except OSError:
                pass
    for rel in manifest.get("overwritten_files", []):
        src = backup_app / rel
        if src.is_file():
            _copy(src, root / rel)
            restored.append(rel)

    for directory in sorted({p.parent for p in root.rglob("*") if p.is_dir()},
                            key=lambda p: len(p.parts), reverse=True):
        try:
            if directory != root and not any(directory.iterdir()):
                directory.rmdir()
        except OSError:
            pass

    return {"root": str(root), "backup": str(backup), "restored": restored,
            "removed": removed, "version": (root / "VERSION").read_text(
                encoding="utf-8-sig").strip() if (root / "VERSION").is_file() else None}


def main():
    parser = argparse.ArgumentParser(description="Upgrade Paiesta 1.0.0 to 2.0 or roll back")
    parser.add_argument("--root", required=True, type=pathlib.Path)
    parser.add_argument("--package", type=pathlib.Path, default=None)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--rollback", type=pathlib.Path, default=None)
    args = parser.parse_args()
    if args.rollback:
        print(json.dumps(rollback(args.root, args.rollback), ensure_ascii=False, indent=2))
        return 0
    if not args.package:
        parser.error("--package is required for an upgrade")
    report = upgrade(args.root, args.package, apply=args.apply)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
