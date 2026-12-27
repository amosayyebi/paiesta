"""Paiesta 2 Stage 6: competence map, weekly reflection and the proposal queue.

Reflection never changes core code, AGENTS.md or opencode.json on its own.
It writes a summary and queues proposals that the user approves or rejects.
"""
import datetime
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
MCP = ROOT / "mcp"
if str(MCP) not in sys.path:
    sys.path.insert(0, str(MCP))

import mind_core  # noqa: E402


def _qad():
    import qad
    qad.DB = mind_core.qad_db()
    return qad


def _domain(name):
    cleaned = name.replace("learned-", "").replace("-", " ").replace("_", " ")
    return "-".join(mind_core.content_tokens(cleaned)[:3]) or "general"


def update_competence():
    """Build competence/<domain> memories from skill_runs and outcomes."""
    if not mind_core.skillbook_enabled():
        return {"ok": False, "disabled": True}
    qad = _qad()
    domains = {}
    for skill in mind_core.skill_list():
        domain = _domain(skill["name"])
        runs = mind_core.skill_runs(skill["id"])
        agg = domains.setdefault(domain, {"success": 0, "fail": 0, "steps": 0, "tokens": 0, "skills": []})
        agg["success"] += sum(1 for r in runs if r["outcome"] == "success")
        agg["fail"] += sum(1 for r in runs if r["outcome"] == "fail")
        agg["steps"] += sum(int(r["steps"]) for r in runs)
        agg["tokens"] += sum(int(r["tokens"]) for r in runs)
        agg["skills"].append(skill["name"])
    written = []
    for domain, agg in domains.items():
        content = (f"توانمندی در {domain}: {agg['success']} موفق، {agg['fail']} ناموفق؛ "
                   f"steps {agg['steps']}, tokens {agg['tokens']}; "
                   f"مهارت‌ها: {', '.join(agg['skills'][:5])}")
        qad.memory_add(f"competence/{domain}", content[:500], "reflect")
        written.append(domain)
    return {"ok": True, "domains": written, "count": len(written)}


def proposal_add(kind, title, body):
    qad = _qad()
    with qad.connect() as c:
        existing = c.execute("SELECT id FROM mind_proposals WHERE kind=? AND title=? AND status='pending'",
                             (kind, title)).fetchone()
        if existing:
            return {"id": existing[0], "status": "pending", "duplicate": True}
        cur = c.execute("INSERT INTO mind_proposals(kind, title, body, status, created_utc) "
                        "VALUES (?,?,?,?,?)", (kind, title, body, "pending", mind_core.now_utc()))
        return {"id": cur.lastrowid, "status": "pending"}


def proposal_list(status=None):
    qad = _qad()
    with qad.connect() as c:
        sql = "SELECT id, kind, title, body, status, created_utc, decided_utc, rollback_ref FROM mind_proposals"
        params = ()
        if status:
            sql += " WHERE status=?"
            params = (status,)
        sql += " ORDER BY id DESC"
        keys = ("id", "kind", "title", "body", "status", "created_utc", "decided_utc", "rollback_ref")
        return [dict(zip(keys, row)) for row in c.execute(sql, params).fetchall()]


def proposal_decide(proposal_id, approve):
    """Approve or reject a queued proposal. Approval writes a versioned override, never edits files in place."""
    qad = _qad()
    now = mind_core.now_utc()
    with qad.connect() as c:
        row = c.execute("SELECT id, kind, title, body, status FROM mind_proposals WHERE id=?",
                        (int(proposal_id),)).fetchone()
        if not row:
            raise ValueError("proposal not found")
        if row[4] != "pending":
            raise ValueError(f"proposal is already {row[4]}")
        if not approve:
            c.execute("UPDATE mind_proposals SET status='rejected', decided_utc=? WHERE id=?", (now, row[0]))
            return {"id": row[0], "status": "rejected"}
        overrides = mind_core.data_dir() / "overrides"
        overrides.mkdir(parents=True, exist_ok=True)
        ref = overrides / f"proposal-{row[0]}.md"
        ref.write_text(f"# Proposal {row[0]} ({row[1]})\n\n{row[2]}\n\n{row[3]}\n", encoding="utf-8")
        c.execute("UPDATE mind_proposals SET status='approved', decided_utc=?, rollback_ref=? WHERE id=?",
                  (now, str(ref), row[0]))
        return {"id": row[0], "status": "approved", "rollback_ref": str(ref)}


def proposal_rollback(proposal_id):
    qad = _qad()
    now = mind_core.now_utc()
    with qad.connect() as c:
        row = c.execute("SELECT id, status, rollback_ref FROM mind_proposals WHERE id=?",
                        (int(proposal_id),)).fetchone()
        if not row:
            raise ValueError("proposal not found")
        if row[1] != "approved":
            raise ValueError(f"only an approved proposal can be rolled back (status {row[1]})")
        if row[2]:
            ref = pathlib.Path(row[2])
            if ref.is_file():
                ref.unlink()
        c.execute("UPDATE mind_proposals SET status='rolled_back', decided_utc=? WHERE id=?", (now, row[0]))
        return {"id": row[0], "status": "rolled_back"}


def reflect(period="week", now=None):
    """Weekly reflection: summary of learning plus proposals in the queue (never auto-applied)."""
    if period != "week":
        return {"ok": False, "error": "only period=week is supported"}
    if not mind_core.consolidation_enabled():
        return {"ok": False, "disabled": True}
    now = now or datetime.datetime.now(datetime.timezone.utc)
    since = (now - datetime.timedelta(days=7)).isoformat()
    c = mind_core.chronicle_connect()
    try:
        rows = c.execute("SELECT outcome, COUNT(*) FROM episodes WHERE ts >= ? GROUP BY outcome",
                         (since,)).fetchall()
        total = c.execute("SELECT COUNT(*) FROM episodes WHERE ts >= ?", (since,)).fetchone()[0]
    finally:
        c.close()
    counts = {outcome or "unknown": count for outcome, count in rows}
    success = counts.get("success", 0)
    failed = counts.get("failed", 0) + counts.get("uncertain", 0)
    competence = update_competence()
    active_skills = [s["name"] for s in mind_core.skill_list(status="active")]
    iso = now.isocalendar()
    week_key = f"{iso[0]}-W{iso[1]:02d}"
    summary = (f"بازتاب هفتهٔ {week_key}: {total} رویداد، {success} موفق، {failed} ناموفق. "
               f"مهارت‌های فعال: {', '.join(active_skills[:5]) or 'هیچ'}.")
    proposals = []
    if failed:
        proposals.append(proposal_add(
            "agents_md", f"درس‌های ناموفق هفتهٔ {week_key}",
            f"در این هفته {failed} رویداد ناموفق ثبت شد. پیشنهاد: پیش از تکرار کارهای مشابه، "
            "ابتدا memory_recall و skill_search را اجرا کن و درس‌های mistake/ را مرور کن."))
    if success >= 3 and not active_skills:
        proposals.append(proposal_add(
            "profile", f"مهارت‌های پیشنهادی هفتهٔ {week_key}",
            "چند کار موفق تکرار شده است. پیشنهاد: پیش‌نویس‌های Skillbook را بررسی و در صورت قبولی فعال کن."))
    qad = _qad()
    qad.memory_add(f"digest/{week_key}-reflect", summary[:600], "reflect")
    return {"ok": True, "period": "week", "week": week_key, "episodes": total, "success": success,
            "failed": failed, "competence": competence.get("count", 0), "active_skills": len(active_skills),
            "proposals": [p["id"] for p in proposals], "summary": summary}
