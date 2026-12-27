"""Paiesta 2 Stage 2 tests: offline consolidation ("sleep").

Run with the MCP interpreter from the core root:
  .venv-mcp1\\Scripts\\python.exe -X utf8 scripts\\TEST-MIND-CONSOLIDATE.py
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

work = pathlib.Path(tempfile.mkdtemp(prefix="paiesta-mind-consolidate-"))
DATA = work / "data"
DATA.mkdir(parents=True, exist_ok=True)
os.environ["PAYESTA_QAD_DB"] = str(DATA / "qad.sqlite")
os.environ["PAYESTA_CHRONICLE_DB"] = str(DATA / "chronicle.sqlite")
os.environ["PAYESTA_SKILLBOOK_DB"] = str(DATA / "skillbook.sqlite")
for _k in ("PAIESTA_MIND", "PAIESTA_CHRONICLE", "PAIESTA_CONSOLIDATION", "PAIESTA_SKILLBOOK",
           "PAIESTA_AUTO_RECALL"):
    os.environ.pop(_k, None)

import mind_core  # noqa: E402
import mind_migrate  # noqa: E402
import qad  # noqa: E402
import consolidate  # noqa: E402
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


def count_memories(status=None):
    with connect(DATA / "qad.sqlite") as c:
        if status:
            return c.execute("SELECT COUNT(*) FROM memories WHERE status=?", (status,)).fetchone()[0]
        return c.execute("SELECT COUNT(*) FROM memories").fetchone()[0]


def watermark():
    with connect(DATA / "qad.sqlite") as c:
        row = c.execute("SELECT value FROM mind_state WHERE key='chronicle_watermark'").fetchone()
        return int(row[0]) if row else 0


def memories(subject_prefix=""):
    with connect(DATA / "qad.sqlite") as c:
        return c.execute(
            "SELECT id, subject, content, status, superseded_by FROM memories "
            "WHERE subject LIKE ? ORDER BY id", (subject_prefix + "%",)).fetchall()


def test_setup():
    report = mind_migrate.migrate(ROOT, apply=True, data_dir=DATA)
    check("migration ready", report["changed"] or report["needed"] is False, report)
    check("watermark starts at 0", watermark() == 0)


def test_idle_gate():
    first = mind_core.chronicle_append("outcome", "گزارش فروش با ابزار word_count ساخته شد",
                                       tool="word_count", outcome="success")
    original = consolidate.router_busy
    consolidate.router_busy = lambda *a, **k: True
    try:
        result = consolidate.consolidate()
    finally:
        consolidate.router_busy = original
    check("postponed while chat model active", result.get("postponed") is True, result)
    check("postponed writes nothing", count_memories() == 0 and watermark() == 0,
          (count_memories(), watermark()))
    return first


def test_budget_and_extract():
    ep2 = mind_core.chronicle_append("outcome", "گزارش فروش با ابزار word_count ساخته شد",
                                     tool="word_count", outcome="success")
    ep3 = mind_core.chronicle_append("task", "مهلت پروژه تا ۱۰ دی تمدید شد",
                                     tool="project_deadline", outcome="success")
    ep4 = mind_core.chronicle_append("task", "جستجوی وب برای نرخ ارز شکست خورد",
                                     tool="web_search", outcome="failed")
    result = consolidate.consolidate(max_episodes=2)
    check("episode budget respected", result["episodes"] == 2 and result["watermark"] == ep2, result)
    check("watermark advanced to second episode", watermark() == ep2, watermark())
    check("duplicate episode did not create a second memory",
          len(memories("outcome/word_count")) == 1, memories("outcome/word_count"))
    # remaining episodes: ep3, ep4
    result = consolidate.consolidate(max_episodes=100)
    check("max_episodes clamped to 100", result["episodes"] == 2 and result["watermark"] == ep4, result)
    check("failed episode becomes a mistake lesson",
          len(memories("mistake/web_search")) == 1 and "درس" in memories("mistake/web_search")[0][2],
          memories("mistake/web_search"))
    check("daily digest created", any(m[1].startswith("digest/") for m in memories("digest/")),
          memories("digest/"))
    check("consolidate returns resource counters",
          {"episodes", "added", "superseded", "noop", "digests"} <= set(result), result)


def test_rerun_idempotent():
    before = count_memories()
    result = consolidate.consolidate()
    check("rerun after watermark consumes nothing", result["episodes"] == 0, result)
    check("rerun does not double-write", count_memories() == before, (before, count_memories()))


def test_contradiction_supersedes():
    mind_core.chronicle_append("task", "مهلت پروژه تا ۲۰ دی تمدید شد",
                               tool="project_deadline", outcome="success")
    result = consolidate.consolidate()
    check("contradiction supersedes old version", result["superseded"] >= 1, result)
    rows = memories("outcome/project_deadline")
    active = [r for r in rows if r[3] == "active"]
    superseded = [r for r in rows if r[3] == "superseded"]
    check("exactly one active deadline remains", len(active) == 1 and "۲۰" in active[0][2], rows)
    check("old deadline kept with superseded_by link",
          len(superseded) == 1 and superseded[0][4] == active[0][0], rows)
    recalled = json.loads(qad.memory_recall("مهلت پروژه", k=5, budget=600))
    texts = [item["content"] for item in recalled["items"]]
    check("recall returns only the new version",
          any("۲۰" in t for t in texts) and not any("۱۰ دی" in t for t in texts), texts)


def test_interruption_no_double_write():
    mind_core.chronicle_append("outcome", "خروجی جدول مالی با ابزار office_table ساخته شد",
                               tool="office_table", outcome="success")
    before_count, before_wm = count_memories(), watermark()
    original_apply = consolidate._apply
    calls = {"n": 0}

    def flaky(conn, candidate, now):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("simulated interruption")
        return original_apply(conn, candidate, now)

    consolidate._apply = flaky
    try:
        raised = False
        try:
            consolidate.consolidate()
        except RuntimeError:
            raised = True
    finally:
        consolidate._apply = original_apply
    check("interruption propagates", raised)
    check("interruption rolls back memories and watermark",
          count_memories() == before_count and watermark() == before_wm,
          (before_count, count_memories(), before_wm, watermark()))
    result = consolidate.consolidate()
    check("rerun after interruption writes once", result["episodes"] == 1 and result["added"] >= 1, result)
    after = count_memories()
    again = consolidate.consolidate()
    check("second rerun is a no-op", again["episodes"] == 0 and count_memories() == after, again)


def test_kill_switch():
    os.environ["PAIESTA_CONSOLIDATION"] = "off"
    try:
        result = consolidate.consolidate()
    finally:
        os.environ.pop("PAIESTA_CONSOLIDATION", None)
    check("consolidation kill switch refuses", result.get("disabled") is True, result)


def test_validator():
    engine.validate("consolidate", {"max_episodes": 5})
    engine.validate("consolidate", {"max_episodes": 100})
    engine.validate("reflect", {"period": "week"})
    for bad in ({"max_episodes": 0}, {"max_episodes": 101}, {"max_episodes": "5"},
                {"max_episodes": 5, "x": 1}, {}, {"max_episodes": True}):
        try:
            engine.validate("consolidate", bad)
            raise AssertionError(f"validator accepted {bad!r}")
        except ValueError:
            pass
    for bad in ({"period": "day"}, {"period": "week", "x": 1}, {}):
        try:
            engine.validate("reflect", bad)
            raise AssertionError(f"validator accepted {bad!r}")
        except ValueError:
            pass
    check("validator accepts bounded consolidate/reflect and rejects the rest", True)


def test_uncertain_no_auto_retry():
    with engine.db() as c:
        c.execute("INSERT INTO scheduler_tasks(id,name,action,args,interval,next_due,max_runs,state,attempts) "
                  "VALUES('t1','night','consolidate','{\"max_episodes\":20}',3600,0,5,'active',1)")
        c.execute("INSERT INTO scheduler_runs(id,task_id,started,status) VALUES('r1','t1','2026-01-01','running')")
    engine.recover()
    with engine.db() as c:
        run = c.execute("SELECT status FROM scheduler_runs WHERE id='r1'").fetchone()["status"]
        task = c.execute("SELECT state,last_status FROM scheduler_tasks WHERE id='t1'").fetchone()
    check("interrupted run marked uncertain", run == "uncertain", run)
    check("task paused after uncertain", task["state"] == "paused" and task["last_status"] == "uncertain",
          dict(task))
    try:
        engine.change("t1", "resume")
        raise AssertionError("resume accepted after uncertain")
    except ValueError as exc:
        check("no automatic retry after uncertain", "uncertain" in str(exc), str(exc))


def test_scheduler_end_to_end():
    with engine.db() as c:
        c.execute("DELETE FROM scheduler_tasks")
        c.execute("DELETE FROM scheduler_runs")
        c.execute("DELETE FROM job_runs")
    mind_core.chronicle_append("outcome", "گزارش هفتگی با ابزار report_builder تولید شد",
                               tool="report_builder", outcome="success")
    task = engine.create("nightly-consolidate", "consolidate", {"max_episodes": 20}, 3600, 1)
    engine.change(task["id"], "run_now")
    ran = engine.tick()
    check("scheduler tick executed consolidate worker", ran is True)
    with engine.db() as c:
        run = c.execute("SELECT status,detail FROM scheduler_runs WHERE task_id=? ORDER BY rowid DESC LIMIT 1",
                        (task["id"],)).fetchone()
        job = c.execute("SELECT status FROM job_runs ORDER BY id DESC LIMIT 1").fetchone()
        state = c.execute("SELECT state FROM scheduler_tasks WHERE id=?", (task["id"],)).fetchone()["state"]
    check("consolidate task completed successfully", run["status"] == "success" and job["status"] == "success",
          (dict(run), dict(job)))
    check("one-shot task completes", state == "completed", state)
    detail = json.loads(run["detail"])
    check("worker consolidated the new episode", detail.get("episodes") == 1 and detail.get("added", 0) >= 1,
          detail)
    check("scheduler run produced a memory", len(memories("outcome/report_builder")) == 1,
          memories("outcome/report_builder"))


def main():
    test_setup()
    test_idle_gate()
    test_budget_and_extract()
    test_rerun_idempotent()
    test_contradiction_supersedes()
    test_interruption_no_double_write()
    test_kill_switch()
    test_validator()
    test_uncertain_no_auto_retry()
    test_scheduler_end_to_end()
    print(f"ALL PASS: {passed} checks (Stage 2 consolidation)")


if __name__ == "__main__":
    main()
