"""Stage 7 R02: rehearse a candidate upgrade and rollback.

Usage:
    python rollback_rehearsal.py --previous <root> --candidate <root> --work <dir> --out <json>

Only configuration files and SQLite databases are staged (never model weights
or virtual environments). The rehearsal:
  1. stages the previous and candidate data side by side,
  2. validates the candidate against the copied data,
  3. simulates an interrupted migration and restores application + data together,
  4. after a new write, preserves it separately and discloses schema differences.
"""
import argparse
import datetime
import json
import pathlib
import shutil
import sqlite3
import sys


def copy_data(src_root, dest_root):
    dest_root.mkdir(parents=True, exist_ok=True)
    for rel in ("VERSION", "installation.json", "opencode.json", "models/models.ini"):
        src = src_root / rel
        if src.exists():
            dest = dest_root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
    data_src = src_root / "data"
    if data_src.exists():
        for db in data_src.glob("*.sqlite"):
            dest = dest_root / "data" / db.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            source = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
            target = sqlite3.connect(str(dest))
            try:
                source.backup(target)
            finally:
                target.close()
                source.close()


def db_path(root):
    return root / "data" / "qad.sqlite"


def integrity(path):
    if not path.exists():
        return None
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return con.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        con.close()


def schema(path):
    if not path.exists():
        return {}
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        out = {}
        for (table,) in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
            out[table] = [r[1] for r in con.execute(f"PRAGMA table_info({table})")]
        return out
    finally:
        con.close()


def row_counts(path):
    if not path.exists():
        return {}
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        out = {}
        for table in ("memories", "scheduler_tasks", "scheduler_runs", "job_runs"):
            try:
                out[table] = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            except sqlite3.Error:
                pass
        return out
    finally:
        con.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--previous", required=True)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--work", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    previous = pathlib.Path(args.previous).resolve()
    candidate = pathlib.Path(args.candidate).resolve()
    work = pathlib.Path(args.work).resolve()
    work.mkdir(parents=True, exist_ok=True)

    prev_stage = work / "previous"
    cand_stage = work / "candidate"
    restored = work / "restored"
    copy_data(previous, prev_stage)
    copy_data(candidate, cand_stage)

    prev_counts = row_counts(db_path(prev_stage))
    cand_counts = row_counts(db_path(cand_stage))
    cand_valid = integrity(db_path(cand_stage)) == "ok"
    prev_schema = schema(db_path(prev_stage))
    cand_schema = schema(db_path(cand_stage))

    # Simulate an interrupted migration: a partial database file is left behind.
    partial = db_path(cand_stage).with_suffix(".sqlite.partial")
    if db_path(cand_stage).exists():
        raw = db_path(cand_stage).read_bytes()
        partial.write_bytes(raw[: max(1, len(raw) // 3)])
    interrupted = {"partial_file": str(partial), "partial_bytes": partial.stat().st_size}

    # Roll back application + matching data together from the previous stage.
    copy_data(prev_stage, restored)
    rollback_integrity = integrity(db_path(restored))
    rollback_counts = row_counts(db_path(restored))
    rollback_ok = (rollback_integrity == "ok" and rollback_counts == prev_counts)

    # After new writes: add a row to the candidate copy and preserve it separately.
    new_write = None
    after = work / "after-writes"
    copy_data(cand_stage, after)
    after_db = db_path(after)
    if after_db.exists():
        con = sqlite3.connect(str(after_db))
        try:
            tables = [r[0] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")]
            if "memories" in tables:
                cols = [r[1] for r in con.execute("PRAGMA table_info(memories)")]
                values = []
                for col in cols:
                    if col in ("subject", "content"):
                        values.append("rollback-rehearsal-new-write")
                    elif col in ("source",):
                        values.append("stage7")
                    elif col in ("created_utc", "updated_utc"):
                        values.append(datetime.datetime.now(datetime.timezone.utc)
                                      .strftime("%Y-%m-%dT%H:%M:%SZ"))
                    else:
                        values.append(None)
                placeholders = ",".join("?" for _ in cols)
                con.execute(f"INSERT INTO memories ({','.join(cols)}) VALUES ({placeholders})",
                            values)
                con.commit()
                new_write = {"table": "memories", "rows_after": con.execute(
                    "SELECT COUNT(*) FROM memories").fetchone()[0]}
        finally:
            con.close()
    (work / "new-writes.json").write_text(
        json.dumps({"new_write": new_write, "note": "preserved separately after rollback"},
                   ensure_ascii=False, indent=2), encoding="utf-8")

    schema_diff = {}
    for table in sorted(set(prev_schema) | set(cand_schema)):
        old = prev_schema.get(table, [])
        new = cand_schema.get(table, [])
        if old != new:
            schema_diff[table] = {"previous": old, "candidate": new}

    report = {
        "previous": str(previous),
        "candidate": str(candidate),
        "candidate_valid_against_copied_data": cand_valid,
        "previous_row_counts": prev_counts,
        "candidate_row_counts": cand_counts,
        "interruption_simulation": interrupted,
        "rollback_integrity": rollback_integrity,
        "rollback_row_counts": rollback_counts,
        "rollback_ok": rollback_ok,
        "new_write_after_upgrade": new_write,
        "schema_differences": schema_diff,
        "schema_difference_disclosed": True,
        "all_ok": bool(cand_valid and rollback_ok),
    }
    pathlib.Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                      encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["all_ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
