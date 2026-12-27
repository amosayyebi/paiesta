"""Paiesta 2 Stage 4 tests: retrieval discipline, budgets, decay, kill switches, pressure.

Run with the MCP interpreter from the core root:
  .venv-mcp1\\Scripts\\python.exe -X utf8 scripts\\TEST-MIND-BUDGET.py
Uses a temporary data directory; never touches the user's real data.
"""
import contextlib
import datetime
import json
import os
import pathlib
import sqlite3
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
MCP = ROOT / "mcp"
SCHED = ROOT / "scheduler"
SCRIPTS = ROOT / "scripts"
for _p in (MCP, SCHED, SCRIPTS):
    sys.path.insert(0, str(_p))

work = pathlib.Path(tempfile.mkdtemp(prefix="paiesta-mind-budget-"))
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
import qad  # noqa: E402
import mind  # noqa: E402
import module_controller  # noqa: E402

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
    qad.DB = DATA / "qad.sqlite"
    check("qad ready", qad.DB.is_file())


def test_budget_clamps():
    qad.memory_add("note/alpha", "یادداشت آلفا درباره گزارش فارسی")
    result = json.loads(qad.memory_recall("گزارش فارسی", k=50, budget=5000))
    check("k clamped to 5", result["k"] == 5 and len(result["items"]) <= 5, result)
    check("budget clamped to 600", result["budget_tokens"] == 600, result)
    check("output reports budget counters",
          {"returned", "used_tokens", "budget_tokens", "k"} <= set(result), list(result))
    check("used tokens within budget", result["used_tokens"] <= result["budget_tokens"], result)


def test_subject_cap():
    subject = "note/cap-test"
    for i in range(15):
        qad.memory_add(subject, f"fact{i} alpha{i} beta{i} gamma{i}")
    with connect(DATA / "qad.sqlite") as c:
        active = c.execute("SELECT COUNT(*) FROM memories WHERE subject=? AND status='active'",
                           (subject,)).fetchone()[0]
        archived = c.execute("SELECT COUNT(*) FROM memories WHERE subject=? AND status='archived'",
                             (subject,)).fetchone()[0]
    check("at most 10 active per subject", active == 10, active)
    check("older versions archived, not deleted", archived == 5, archived)
    recalled = json.loads(qad.memory_recall("fact0 alpha0 beta0 gamma0", k=5, budget=600))
    check("archived memories are not recalled",
          all(item["subject"] != subject or "fact0" not in item["content"] for item in recalled["items"]),
          recalled["items"])


def test_archive_low_scores():
    with connect(DATA / "qad.sqlite") as c:
        c.execute("INSERT INTO memories(subject,content,source,created_utc,updated_utc,confidence,status,"
                  "importance) VALUES ('note/stale','کهنه و بی‌اهمیت','test','2020-01-01T00:00:00+00:00',"
                  "'2020-01-01T00:00:00+00:00',0.5,'active',0.1)")
        c.commit()
    archived = qad.archive_low_scores()
    check("stale low-importance memory archived", len(archived) >= 1, archived)
    with connect(DATA / "qad.sqlite") as c:
        status = c.execute("SELECT status FROM memories WHERE subject='note/stale'").fetchone()[0]
    check("archived status set (not deleted)", status == "archived", status)


def test_kill_switches():
    os.environ["PAIESTA_AUTO_RECALL"] = "off"
    try:
        result = json.loads(qad.memory_recall("گزارش فارسی", k=5, budget=600))
        search = json.loads(qad.memory_search("گزارش"))
    finally:
        os.environ.pop("PAIESTA_AUTO_RECALL", None)
    check("auto-recall switch disables recall", result.get("disabled") is True and not result["items"], result)
    check("manual memory_search still works", isinstance(search, list), search)
    os.environ["PAIESTA_CHRONICLE"] = "off"
    try:
        try:
            mind.chronicle_log("outcome", "test")
            raise AssertionError("chronicle_log accepted while off")
        except ValueError:
            pass
    finally:
        os.environ.pop("PAIESTA_CHRONICLE", None)
    check("chronicle switch refuses writes", True)
    os.environ["PAIESTA_MIND"] = "off"
    try:
        try:
            qad.memory_add("note/x", "y")
            raise AssertionError("memory_add accepted while off")
        except ValueError:
            pass
    finally:
        os.environ.pop("PAIESTA_MIND", None)
    check("PAIESTA_MIND=off refuses QAD writes", True)


def test_pressure():
    """E05: 10,000 episodes and 2,000 synthetic memories."""
    now = mind_core.now_utc()
    with connect(DATA / "chronicle.sqlite") as c:
        rows = [(now, "", "outcome", "agent", f"episode {i} content", "tool", "", "", "success", 0.5, "normal")
                for i in range(10000)]
        c.executemany("INSERT INTO episodes(ts,session_id,kind,role,content,tool,args_digest,result_digest,"
                      "outcome,importance,sensitivity) VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
        c.commit()
    words = ["alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta"]
    with connect(DATA / "qad.sqlite") as c:
        for i in range(2000):
            content = f"memory {i} " + " ".join(words[(i + j) % len(words)] for j in range(4))
            cur = c.execute(
                "INSERT INTO memories(subject,content,source,created_utc,updated_utc,confidence,status,importance) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (f"pressure/{i % 50}", content, "test", now, now, 0.8, "active", 0.5))
            c.execute("INSERT INTO memories_fts(rowid, subject_norm, content_norm) VALUES (?,?,?)",
                      (cur.lastrowid, mind_core.norm(f"pressure/{i % 50}"), mind_core.norm(content)))
        c.commit()
    timings = []
    for i in range(60):
        start = time.perf_counter()
        qad.memory_recall(f"memory {i} alpha", k=5, budget=600)
        timings.append((time.perf_counter() - start) * 1000)
    timings.sort()
    p95 = timings[int(len(timings) * 0.95) - 1]
    check("pressure p95 within 50 ms budget", p95 <= 50.0, round(p95, 2))
    sizes = {name: round((DATA / name).stat().st_size / 1024, 1)
             for name in ("qad.sqlite", "chronicle.sqlite", "skillbook.sqlite")}
    check("files measured", all(size >= 0 for size in sizes.values()), sizes)
    print("PRESSURE", json.dumps({"p95_ms": round(p95, 2), "sizes_kib": sizes}, ensure_ascii=False))


def test_tool_profiles():
    catalog = json.loads((MCP / "module-catalog.json").read_text(encoding="utf-8"))
    profiles = json.loads((MCP / "tool-profiles.json").read_text(encoding="utf-8"))["profiles"]
    all_tools = {tool["name"]: tool for entry in catalog["modules"].values() for tool in entry["tools"]}

    def est(names):
        return round(len(json.dumps([all_tools[name] for name in names], ensure_ascii=False)
                         .encode("utf-8")) / 4)

    md = profiles["memory-documents"]["tools"]
    md_budget = profiles["memory-documents"].get("max_est_tokens", 2500)
    check(f"memory-documents profile within {md_budget} est tokens", est(md) <= md_budget, est(md))
    for name, profile in profiles.items():
        if name == "full" or not profile.get("max_est_tokens"):
            continue
        check(f"{name} profile within declared {profile['max_est_tokens']} est tokens",
              est(profile["tools"]) <= profile["max_est_tokens"], est(profile["tools"]))
    for name, profile in profiles.items():
        if name == "full":
            continue
        check(f"{name} profile excludes Mizito registry tools",
              not any(tool.startswith("qad_") for tool in profile["tools"]), name)
        check(f"{name} profile tools exist in catalog", all(tool in all_tools for tool in profile["tools"]), name)
    os.environ["PAIESTA_TOOL_PROFILE"] = "memory-documents"
    try:
        entry = catalog["modules"]["qad"]
        filtered = module_controller.apply_profile(entry)
    finally:
        os.environ.pop("PAIESTA_TOOL_PROFILE", None)
    check("controller filters qad to the profile",
          {t["name"] for t in filtered["tools"]} == {"memory_add", "memory_search", "memory_update",
                                                     "memory_recall"}, filtered["tools"])


def main():
    test_setup()
    test_budget_clamps()
    test_subject_cap()
    test_archive_low_scores()
    test_kill_switches()
    test_tool_profiles()
    test_pressure()
    print(f"ALL PASS: {passed} checks (Stage 4 budgets and pressure)")


if __name__ == "__main__":
    main()
