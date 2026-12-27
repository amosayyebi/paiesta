"""Paiesta Mind command-line backend for the Control Center Mind tab (Stage 5).

Prints JSON on stdout. Bounded operations, no arbitrary code. Used by the Qt
Control Center through QProcess, and testable directly.
"""
import argparse
import contextlib
import datetime
import json
import pathlib
import shutil
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
MCP = ROOT / "mcp"
SCHED = ROOT / "scheduler"
for _p in (MCP, SCHED):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import mind_core  # noqa: E402


def _connect(path):
    return contextlib.closing(sqlite3.connect(str(path), timeout=15))


def _count(path, sql, params=()):
    if not pathlib.Path(path).is_file():
        return 0
    with _connect(path) as c:
        try:
            return c.execute(sql, params).fetchone()[0]
        except sqlite3.Error:
            return 0


def status():
    qad, chron, skill = mind_core.qad_db(), mind_core.chronicle_db(), mind_core.skillbook_db()
    chron_stats = {"episodes": 0, "first": None, "last": None}
    if chron.is_file():
        with _connect(chron) as c:
            try:
                count, first, last = c.execute("SELECT COUNT(*), MIN(id), MAX(id) FROM episodes").fetchone()
                chron_stats = {"episodes": count, "first": first, "last": last}
            except sqlite3.Error:
                pass
    return {
        "learning": mind_core.learning_enabled(),
        "qad": {
            "active": _count(qad, "SELECT COUNT(*) FROM memories WHERE status='active'"),
            "archived": _count(qad, "SELECT COUNT(*) FROM memories WHERE status='archived'"),
            "superseded": _count(qad, "SELECT COUNT(*) FROM memories WHERE status='superseded'"),
            "total": _count(qad, "SELECT COUNT(*) FROM memories"),
        },
        "chronicle": chron_stats,
        "skillbook": {
            "active": _count(skill, "SELECT COUNT(*) FROM skills WHERE status='active'"),
            "trial": _count(skill, "SELECT COUNT(*) FROM skills WHERE status='trial'"),
            "draft": _count(skill, "SELECT COUNT(*) FROM skills WHERE status='draft'"),
            "retired": _count(skill, "SELECT COUNT(*) FROM skills WHERE status='retired'"),
        },
        "proposals": {"pending": _count(qad, "SELECT COUNT(*) FROM mind_proposals WHERE status='pending'")},
    }


def memories(query="", status="active", limit=200):
    qad = mind_core.qad_db()
    if not qad.is_file():
        return []
    limit = max(1, min(int(limit), 500))
    sql = ("SELECT id, subject, content, status, importance, updated_utc FROM memories")
    params = []
    clauses = []
    if status and status != "all":
        clauses.append("status=?")
        params.append(status)
    if query:
        clauses.append("(subject LIKE ? OR content LIKE ?)")
        like = "%" + query.replace("%", "\\%").replace("_", "\\_") + "%"
        params += [like, like]
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limit)
    with _connect(qad) as c:
        rows = c.execute(sql, params).fetchall()
    keys = ("id", "subject", "content", "status", "importance", "updated_utc")
    return [dict(zip(keys, row)) for row in rows]


def memory_edit(memory_id, content):
    import qad
    qad.DB = mind_core.qad_db()
    return json.loads(qad.memory_update(int(memory_id), content))


def memory_delete(memory_id):
    qad = mind_core.qad_db()
    with _connect(qad) as c:
        c.execute("DELETE FROM memory_evidence WHERE memory_id=?", (int(memory_id),))
        c.execute("DELETE FROM memories_fts WHERE rowid=?", (int(memory_id),))
        cur = c.execute("DELETE FROM memories WHERE id=?", (int(memory_id),))
        c.commit()
    return {"deleted": cur.rowcount, "id": int(memory_id)}


def skills():
    out = []
    for skill in mind_core.skill_list():
        runs = mind_core.skill_runs(skill["id"])
        item = dict(skill)
        item["runs"] = len(runs)
        out.append(item)
    return out


def skill_set(skill_id, status):
    if status not in ("draft", "trial", "active", "retired"):
        raise ValueError("status must be draft, trial, active or retired")
    import skill_engine
    if status == "active":
        skill_engine._activate(int(skill_id))
    else:
        mind_core.skill_set_status(int(skill_id), status)
    return {"id": int(skill_id), "status": status}


def skill_rollback(skill_id):
    import skill_engine
    return skill_engine.rollback(int(skill_id))


def chronicle(limit=50):
    limit = max(1, min(int(limit), 500))
    chron = mind_core.chronicle_db()
    stats = {"episodes": 0, "first": None, "last": None}
    episodes = []
    if chron.is_file():
        with _connect(chron) as c:
            count, first, last = c.execute("SELECT COUNT(*), MIN(id), MAX(id) FROM episodes").fetchone()
            stats = {"episodes": count, "first": first, "last": last}
            rows = c.execute("SELECT id, ts, kind, tool, outcome, content FROM episodes "
                             "ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            keys = ("id", "ts", "kind", "tool", "outcome", "content")
            episodes = [dict(zip(keys, row)) for row in rows]
    return {"stats": stats, "episodes": episodes}


def proposals(status=None):
    import reflect
    return reflect.proposal_list(status)


def proposal_decide(proposal_id, approve):
    import reflect
    return reflect.proposal_decide(int(proposal_id), bool(approve))


def proposal_rollback(proposal_id):
    import reflect
    return reflect.proposal_rollback(int(proposal_id))


def learning(state):
    if state not in ("on", "off"):
        raise ValueError("state must be on or off")
    return {"learning": mind_core.set_learning(state == "on")}


def _sqlite_backup(src, dst):
    with contextlib.closing(sqlite3.connect(src.resolve().as_uri() + "?mode=ro", uri=True, timeout=30)) as a, \
            contextlib.closing(sqlite3.connect(str(dst))) as b:
        a.backup(b)
        if b.execute("pragma integrity_check").fetchone() != ("ok",):
            raise RuntimeError("Invalid SQLite backup")


def backup():
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    dest = mind_core.data_dir() / "backups" / ("mind-" + stamp)
    dest.mkdir(parents=True, exist_ok=True)
    files = []
    for name in ("qad.sqlite", "chronicle.sqlite", "skillbook.sqlite"):
        src = mind_core.data_dir() / name
        if src.is_file():
            _sqlite_backup(src, dest / name)
            files.append(name)
    settings = mind_core.settings_path()
    if settings.is_file():
        shutil.copy2(settings, dest / "mind-settings.json")
    learned = mind_core.learned_skills_dir()
    if learned.is_dir():
        shutil.copytree(learned, dest / "learned-skills", dirs_exist_ok=True)
    manifest = {"created_utc": mind_core.now_utc(), "files": files, "root": str(mind_core.root_dir())}
    (dest / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"ok": True, "dir": str(dest), "files": files}


def restore(backup_dir):
    src = pathlib.Path(backup_dir)
    manifest = json.loads((src / "manifest.json").read_text(encoding="utf-8"))
    restored = []
    for name in manifest.get("files", []):
        target = mind_core.data_dir() / name
        for suffix in ("-wal", "-shm"):
            extra = pathlib.Path(str(target) + suffix)
            if extra.exists():
                extra.unlink()
        shutil.copy2(src / name, target)
        restored.append(name)
    if (src / "mind-settings.json").is_file():
        shutil.copy2(src / "mind-settings.json", mind_core.settings_path())
    if (src / "learned-skills").is_dir():
        shutil.copytree(src / "learned-skills", mind_core.learned_skills_dir(), dirs_exist_ok=True)
    return {"ok": True, "restored": restored}


def export():
    return {
        "exported_utc": mind_core.now_utc(),
        "memories": memories(status="all", limit=500),
        "skills": skills(),
        "proposals": proposals(),
    }


def wipe(layer, confirm):
    if confirm != "yes":
        raise ValueError("wipe requires --confirm yes")
    if layer not in ("qad", "chronicle", "skillbook", "all"):
        raise ValueError("layer must be qad, chronicle, skillbook or all")
    removed = {}
    if layer in ("qad", "all"):
        qad = mind_core.qad_db()
        if qad.is_file():
            with _connect(qad) as c:
                removed["memories"] = c.execute("DELETE FROM memories").rowcount
                c.execute("DELETE FROM memories_fts")
                c.execute("DELETE FROM memory_evidence")
                c.execute("DELETE FROM mind_proposals")
                c.commit()
    if layer in ("chronicle", "all"):
        chron = mind_core.chronicle_db()
        if chron.is_file():
            with _connect(chron) as c:
                c.execute("DROP TRIGGER IF EXISTS episodes_no_delete")
                removed["episodes"] = c.execute("DELETE FROM episodes").rowcount
                c.commit()
            mind_core.chronicle_connect().close()
    if layer in ("skillbook", "all"):
        skill = mind_core.skillbook_db()
        if skill.is_file():
            with _connect(skill) as c:
                removed["skills"] = c.execute("DELETE FROM skills").rowcount
                c.execute("DELETE FROM skill_runs")
                c.commit()
        learned = mind_core.learned_skills_dir()
        if learned.is_dir():
            shutil.rmtree(learned, ignore_errors=True)
    return {"ok": True, "layer": layer, "removed": removed}


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status")
    p = sub.add_parser("memories")
    p.add_argument("--query", default="")
    p.add_argument("--status", default="active")
    p.add_argument("--limit", type=int, default=200)
    p = sub.add_parser("memory-edit")
    p.add_argument("--id", type=int, required=True)
    p.add_argument("--content", required=True)
    p = sub.add_parser("memory-delete")
    p.add_argument("--id", type=int, required=True)
    sub.add_parser("skills")
    p = sub.add_parser("skill-set")
    p.add_argument("--id", type=int, required=True)
    p.add_argument("--status", required=True)
    p = sub.add_parser("skill-rollback")
    p.add_argument("--id", type=int, required=True)
    p = sub.add_parser("chronicle")
    p.add_argument("--limit", type=int, default=50)
    p = sub.add_parser("proposals")
    p.add_argument("--status", default="")
    p = sub.add_parser("proposal-decide")
    p.add_argument("--id", type=int, required=True)
    p.add_argument("--approve", choices=("yes", "no"), required=True)
    p = sub.add_parser("proposal-rollback")
    p.add_argument("--id", type=int, required=True)
    p = sub.add_parser("learning")
    p.add_argument("--state", choices=("on", "off"), required=True)
    sub.add_parser("backup")
    p = sub.add_parser("restore")
    p.add_argument("--dir", required=True)
    sub.add_parser("export")
    p = sub.add_parser("wipe")
    p.add_argument("--layer", required=True)
    p.add_argument("--confirm", default="")
    args = parser.parse_args()
    handlers = {
        "status": lambda: status(),
        "memories": lambda: memories(args.query, args.status, args.limit),
        "memory-edit": lambda: memory_edit(args.id, args.content),
        "memory-delete": lambda: memory_delete(args.id),
        "skills": lambda: skills(),
        "skill-set": lambda: skill_set(args.id, args.status),
        "skill-rollback": lambda: skill_rollback(args.id),
        "chronicle": lambda: chronicle(args.limit),
        "proposals": lambda: proposals(args.status or None),
        "proposal-decide": lambda: proposal_decide(args.id, args.approve == "yes"),
        "proposal-rollback": lambda: proposal_rollback(args.id),
        "learning": lambda: learning(args.state),
        "backup": lambda: backup(),
        "restore": lambda: restore(args.dir),
        "export": lambda: export(),
        "wipe": lambda: wipe(args.layer, args.confirm),
    }
    try:
        print(json.dumps(handlers[args.command](), ensure_ascii=False))
    except Exception as exc:  # noqa: BLE001 - the CLI reports errors as JSON
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
