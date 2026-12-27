"""Stage 7 R01: inventory an installed Paiesta root and create a consistent backup.

Usage:
    python backup_inventory.py --root <install-root> [--out <backup-dir>]

The backup copies configuration files and SQLite databases (using the SQLite
online backup API) but never copies model weights; model paths are recorded so
they can be reused in place.
"""
import argparse
import datetime
import json
import os
import pathlib
import shutil
import sqlite3
import subprocess
import sys


KNOWN_TABLES = ("memories", "scheduler_tasks", "scheduler_runs", "job_runs")
CONFIG_FILES = (
    "VERSION",
    "installation.json",
    "opencode.json",
    "llama-start.bat",
    "models/models.ini",
    "models/library.json",
    "control/client-adapters.json",
    "control/client-verification.json",
    "control/tool-packages.json",
    "control/ui-language.txt",
    "control/agent-mode.txt",
)


def free_space_mib(path):
    try:
        usage = shutil.disk_usage(str(path))
        return round(usage.free / (1024 * 1024), 1)
    except OSError:
        return None


def active_processes():
    names = ("llama-server", "opencode", "paiesta-control", "python")
    found = []
    try:
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True,
                             text=True, errors="replace", timeout=15).stdout
        for line in out.splitlines():
            parts = [p.strip('"') for p in line.split('","')]
            if parts and any(n in parts[0].lower() for n in names):
                found.append(parts[0])
    except Exception:
        pass
    return sorted(set(found))


def inspect_db(db_path):
    info = {"path": str(db_path), "exists": db_path.exists(), "integrity": None,
            "tables": [], "row_counts": {}}
    if not db_path.exists():
        return info
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        try:
            info["integrity"] = con.execute("PRAGMA integrity_check").fetchone()[0]
            tables = [r[0] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
            info["tables"] = tables
            for table in KNOWN_TABLES:
                if table in tables:
                    info["row_counts"][table] = con.execute(
                        f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        finally:
            con.close()
    except sqlite3.Error as exc:
        info["error"] = str(exc)
    return info


def backup_sqlite(src, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    source = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    target = sqlite3.connect(str(dest))
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--out", default="")
    args = parser.parse_args()
    root = pathlib.Path(args.root).resolve()
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = pathlib.Path(args.out).resolve() if args.out else root / "backups" / stamp
    out.mkdir(parents=True, exist_ok=True)

    version = ""
    version_file = root / "VERSION"
    if version_file.exists():
        version = version_file.read_text(encoding="utf-8", errors="replace").strip()

    databases = []
    data_dir = root / "data"
    if data_dir.exists():
        for db in sorted(data_dir.glob("*.sqlite")):
            info = inspect_db(db)
            dest = out / "data" / db.name
            try:
                backup_sqlite(db, dest)
                info["backup"] = str(dest)
            except sqlite3.Error as exc:
                info["backup_error"] = str(exc)
            databases.append(info)

    copied = []
    for rel in CONFIG_FILES:
        src = root / rel
        if src.exists():
            dest = out / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
            copied.append(rel)

    models = []
    library = root / "models" / "library.json"
    if library.exists():
        try:
            data = json.loads(library.read_text(encoding="utf-8"))
            entries = data.get("models", data) if isinstance(data, dict) else data
            if isinstance(entries, dict):
                entries = list(entries.values())
            for entry in entries or []:
                if isinstance(entry, dict):
                    path = entry.get("path") or entry.get("file") or ""
                    models.append({"id": entry.get("id") or entry.get("name"),
                                   "path": path,
                                   "exists": bool(path) and pathlib.Path(path).exists(),
                                   "ownership": entry.get("ownership", "unknown")})
        except (OSError, ValueError):
            pass
    if not models:
        for gguf in sorted((root / "models").glob("*.gguf")):
            models.append({"id": gguf.stem, "path": str(gguf), "exists": True,
                           "ownership": "managed-or-external"})

    clients = []
    opencode = root / "opencode.json"
    if opencode.exists():
        try:
            cfg = json.loads(opencode.read_text(encoding="utf-8"))
            servers = cfg.get("mcp", {}).get("servers", {})
            for name, server in servers.items():
                clients.append({"id": name, "disabled": bool(server.get("disabled", False))})
        except (OSError, ValueError):
            pass

    report = {
        "root": str(root),
        "backup_dir": str(out),
        "timestamp": stamp,
        "installed_version": version,
        "free_space_mib": free_space_mib(root),
        "active_processes": active_processes(),
        "databases": databases,
        "config_files_copied": copied,
        "models_reused_in_place": models,
        "client_profiles": clients,
        "model_weights_copied": False,
    }
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                     encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
