"""Paiesta Mind migration (V2-M01).

Upgrades qad.sqlite to schema version 2 and creates chronicle.sqlite and
skillbook.sqlite. A consistent SQLite backup is taken before any change.
Idempotent: a second run changes nothing and takes no backup.
"""
import argparse
import contextlib
import datetime
import json
import os
import pathlib
import sqlite3
import sys

QAD_VERSION = 2


def _backup(src, dst):
    with contextlib.closing(sqlite3.connect(src.resolve().as_uri() + "?mode=ro", uri=True, timeout=30)) as a, \
            contextlib.closing(sqlite3.connect(dst)) as b:
        a.backup(b)
        if b.execute("pragma integrity_check").fetchone() != ("ok",):
            raise RuntimeError("Invalid SQLite backup")


def _versions(path):
    if not path.is_file():
        return None
    with contextlib.closing(sqlite3.connect(path)) as c:
        try:
            rows = c.execute("SELECT component, version FROM schema_version").fetchall()
            return dict(rows)
        except sqlite3.Error:
            return {}


def _qad_needs_migration(path):
    if not path.is_file():
        return True
    with contextlib.closing(sqlite3.connect(path)) as c:
        tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view')")}
        if "schema_version" not in tables or "memories_fts" not in tables:
            return True
        if "memories" in tables:
            cols = {r[1] for r in c.execute("PRAGMA table_info(memories)")}
            if not {"status", "superseded_by", "confidence", "importance", "use_count",
                    "last_used", "source_episode"} <= cols:
                return True
        row = c.execute("SELECT version FROM schema_version WHERE component='qad'").fetchone()
        return row is None or row[0] < QAD_VERSION


def migrate(root, apply=True, data_dir=None):
    root = pathlib.Path(root).resolve()
    data = pathlib.Path(data_dir).resolve() if data_dir else root / "data"
    data.mkdir(parents=True, exist_ok=True)
    os.environ["PAYESTA_ROOT"] = str(root)
    os.environ["PAYESTA_DATA_DIR"] = str(data)
    os.environ["PAYESTA_QAD_DB"] = str(data / "qad.sqlite")
    os.environ["PAYESTA_CHRONICLE_DB"] = str(data / "chronicle.sqlite")
    os.environ["PAYESTA_SKILLBOOK_DB"] = str(data / "skillbook.sqlite")
    mcp = root / "mcp"
    if str(mcp) not in sys.path:
        sys.path.insert(0, str(mcp))
    import mind_core
    import qad

    qad_path = data / "qad.sqlite"
    chronicle_path = data / "chronicle.sqlite"
    skillbook_path = data / "skillbook.sqlite"
    needs = (_qad_needs_migration(qad_path) or not chronicle_path.is_file()
             or not skillbook_path.is_file())
    report = {"root": str(root), "needed": needs, "changed": False, "backup": None,
              "before": {"qad": _versions(qad_path), "chronicle": _versions(chronicle_path),
                         "skillbook": _versions(skillbook_path)}}
    if not needs:
        report["after"] = report["before"]
        return report
    if not apply:
        return report

    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup_dir = data / "backups" / ("mind-" + stamp)
    existing = [p for p in (qad_path, chronicle_path, skillbook_path) if p.is_file()]
    if existing:
        backup_dir.mkdir(parents=True, exist_ok=True)
        for path in existing:
            _backup(path, backup_dir / path.name)
        (backup_dir / "manifest.json").write_text(
            json.dumps({"created_utc": mind_core.now_utc(), "files": [p.name for p in existing],
                        "versions": report["before"]}, ensure_ascii=False, indent=2), encoding="utf-8")
        report["backup"] = str(backup_dir)

    qad.DB = qad_path
    qad.connect().close()
    mind_core.chronicle_connect().close()
    mind_core.skillbook_connect().close()
    report["changed"] = True
    report["after"] = {"qad": _versions(qad_path), "chronicle": _versions(chronicle_path),
                       "skillbook": _versions(skillbook_path)}
    return report


def rollback(root, backup_dir, data_dir=None):
    """Restore the three files from a backup directory. Later writes are lost by design."""
    root = pathlib.Path(root).resolve()
    data = pathlib.Path(data_dir).resolve() if data_dir else root / "data"
    backup_dir = pathlib.Path(backup_dir).resolve()
    restored = []
    for name in ("qad.sqlite", "chronicle.sqlite", "skillbook.sqlite"):
        src = backup_dir / name
        if not src.is_file():
            continue
        for suffix in ("-wal", "-shm"):
            extra = data / (name + suffix)
            if extra.exists():
                extra.unlink()
        _backup(src, data / name)
        restored.append(name)
    return {"restored": restored, "from": str(backup_dir)}


def main():
    parser = argparse.ArgumentParser(description="Paiesta Mind schema migration")
    parser.add_argument("--root", type=pathlib.Path, required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--rollback", type=pathlib.Path, default=None)
    args = parser.parse_args()
    if args.rollback:
        print(json.dumps(rollback(args.root, args.rollback), ensure_ascii=False))
        return
    print(json.dumps(migrate(args.root, apply=args.apply), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
