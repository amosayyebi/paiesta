"""Paiesta 2 Stage 6 tests: competence map, weekly reflection, proposal queue.

Run with the MCP interpreter from the core root:
  .venv-mcp1\\Scripts\\python.exe -X utf8 scripts\\TEST-MIND-REFLECT.py
Uses a temporary data directory; never touches the user's real data.
"""
import contextlib
import json
import os
import pathlib
import sqlite3
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
MCP = ROOT / "mcp"
SCHED = ROOT / "scheduler"
SCRIPTS = ROOT / "scripts"
for _p in (MCP, SCHED, SCRIPTS):
    sys.path.insert(0, str(_p))

work = pathlib.Path(tempfile.mkdtemp(prefix="paiesta-mind-reflect-"))
DATA = work / "data"
DATA.mkdir(parents=True, exist_ok=True)
os.environ["PAYESTA_QAD_DB"] = str(DATA / "qad.sqlite")
os.environ["PAYESTA_CHRONICLE_DB"] = str(DATA / "chronicle.sqlite")
os.environ["PAYESTA_SKILLBOOK_DB"] = str(DATA / "skillbook.sqlite")
os.environ["PAIESTA_LEARNED_SKILLS_DIR"] = str(work / "learned")
for _k in ("PAIESTA_MIND", "PAIESTA_CHRONICLE", "PAIESTA_CONSOLIDATION", "PAIESTA_SKILLBOOK",
           "PAIESTA_AUTO_RECALL"):
    os.environ.pop(_k, None)

import mind_core  # noqa: E402
import mind_migrate  # noqa: E402
import reflect  # noqa: E402
import engine  # noqa: E402

engine.DB = DATA / "qad.sqlite"

passed = 0


def check(name, condition, detail=""):
    global passed
    if not condition:
        raise AssertionError(f"{name}: {detail}")
    passed += 1
    print(f"PASS {name}")


def connect(path):
    return contextlib.closing(sqlite3.connect(path))


def test_setup():
    mind_migrate.migrate(ROOT, apply=True, data_dir=DATA)
    with connect(DATA / "qad.sqlite") as c:
        tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    check("mind_proposals table exists", "mind_proposals" in tables, tables)


def seed():
    for i in range(3):
        mind_core.chronicle_append("outcome", f"کار موفق شماره {i}", tool="word_count", outcome="success")
    mind_core.chronicle_append("task", "کار ناموفق", tool="web_search", outcome="failed")
    skill = mind_core.skill_save("learned-word-count", "Word count procedure.", "# body", status="active")
    mind_core.skill_record_run(skill["id"], "success", task="t1", steps=2, tokens=100)
    mind_core.skill_record_run(skill["id"], "success", task="t2", steps=2, tokens=100)
    mind_core.skill_record_run(skill["id"], "fail", task="t3", steps=4, tokens=300)
    return skill["id"]


def test_competence():
    result = reflect.update_competence()
    check("competence domains written", result["count"] >= 1, result)
    with connect(DATA / "qad.sqlite") as c:
        rows = c.execute("SELECT subject, content FROM memories WHERE subject LIKE 'competence/%' "
                         "AND status='active'").fetchall()
    check("competence memory has success/fail counts",
          any("2 موفق" in r[1] and "1 ناموفق" in r[1] for r in rows), rows)


def test_reflect_and_proposals():
    result = reflect.reflect("week")
    check("weekly reflection ok", result["ok"] is True and result["week"], result)
    check("reflection counts episodes", result["episodes"] == 4 and result["success"] == 3
          and result["failed"] == 1, result)
    check("reflection queues a proposal for failures", len(result["proposals"]) >= 1, result)
    pending = reflect.proposal_list("pending")
    check("proposal is pending, not applied", len(pending) >= 1 and all(p["status"] == "pending" for p in pending),
          pending)
    check("reflection wrote a weekly digest memory",
          any(m[0].endswith("-reflect") for m in _subjects("digest/%")))
    reflect.reflect("week")
    check("reflect is idempotent for pending proposals",
          len(reflect.proposal_list("pending")) == len(pending), reflect.proposal_list("pending"))
    pid = pending[0]["id"]
    approved = reflect.proposal_decide(pid, True)
    check("approval writes a versioned override",
          approved["status"] == "approved" and pathlib.Path(approved["rollback_ref"]).is_file(), approved)
    rolled = reflect.proposal_rollback(pid)
    check("rollback removes the override and marks rolled_back",
          rolled["status"] == "rolled_back" and not pathlib.Path(approved["rollback_ref"]).exists(), rolled)
    second = reflect.proposal_add("profile", "test reject", "body")
    rejected = reflect.proposal_decide(second["id"], False)
    check("reject marks the proposal rejected", rejected["status"] == "rejected", rejected)


def _subjects(prefix):
    with connect(DATA / "qad.sqlite") as c:
        return c.execute("SELECT subject FROM memories WHERE subject LIKE ?", (prefix,)).fetchall()


def test_scheduler_reflect():
    with engine.db() as c:
        c.execute("DELETE FROM scheduler_tasks")
        c.execute("DELETE FROM scheduler_runs")
        c.execute("DELETE FROM job_runs")
    task = engine.create("weekly-reflect", "reflect", {"period": "week"}, 3600, 1)
    engine.change(task["id"], "run_now")
    ran = engine.tick()
    check("scheduler tick ran reflect worker", ran is True)
    with engine.db() as c:
        run = c.execute("SELECT status, detail FROM scheduler_runs WHERE task_id=? ORDER BY rowid DESC LIMIT 1",
                        (task["id"],)).fetchone()
    detail = json.loads(run["detail"])
    check("reflect task completed", run["status"] == "success" and detail.get("ok") is True, dict(run))


def test_kill_switch():
    os.environ["PAIESTA_CONSOLIDATION"] = "off"
    try:
        result = reflect.reflect("week")
    finally:
        os.environ.pop("PAIESTA_CONSOLIDATION", None)
    check("reflection respects the kill switch", result.get("disabled") is True, result)
    check("only week period is accepted", reflect.reflect("day").get("ok") is False)


def main():
    test_setup()
    seed()
    test_competence()
    test_reflect_and_proposals()
    test_scheduler_reflect()
    test_kill_switch()
    print(f"ALL PASS: {passed} checks (Stage 6 reflection and proposals)")


if __name__ == "__main__":
    main()
