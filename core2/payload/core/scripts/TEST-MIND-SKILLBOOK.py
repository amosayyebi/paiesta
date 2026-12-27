"""Paiesta 2 Stage 3 tests: skill engine (compile, gate, lifecycle, export, index).

Run with the MCP interpreter from the core root:
  .venv-mcp1\\Scripts\\python.exe -X utf8 scripts\\TEST-MIND-SKILLBOOK.py
Uses a temporary data directory and a temporary learned-skills folder.
"""
import contextlib
import json
import os
import pathlib
import sqlite3
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
MCP = ROOT / "mcp"
SCHED = ROOT / "scheduler"
SCRIPTS = ROOT / "scripts"
for _p in (MCP, SCHED, SCRIPTS):
    sys.path.insert(0, str(_p))

work = pathlib.Path(tempfile.mkdtemp(prefix="paiesta-mind-skillbook-"))
DATA = work / "data"
LEARNED = work / "learned-skills"
DATA.mkdir(parents=True, exist_ok=True)
os.environ["PAYESTA_QAD_DB"] = str(DATA / "qad.sqlite")
os.environ["PAYESTA_CHRONICLE_DB"] = str(DATA / "chronicle.sqlite")
os.environ["PAYESTA_SKILLBOOK_DB"] = str(DATA / "skillbook.sqlite")
os.environ["PAIESTA_LEARNED_SKILLS_DIR"] = str(LEARNED)
for _k in ("PAIESTA_MIND", "PAIESTA_CHRONICLE", "PAIESTA_CONSOLIDATION", "PAIESTA_SKILLBOOK",
           "PAIESTA_AUTO_RECALL"):
    os.environ.pop(_k, None)

import mind_core  # noqa: E402
import mind_migrate  # noqa: E402
import skill_engine  # noqa: E402
import mind  # noqa: E402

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
    check("skillbook ready", (DATA / "skillbook.sqlite").is_file())


def test_compile_proposals():
    for _ in range(2):
        mind_core.chronicle_append("outcome", "گزارش فروش با ابزار word_count ساخته شد",
                                   tool="word_count", outcome="success")
    result = skill_engine.compile_proposals()
    check("fewer than 3 successes makes no proposal", result["count"] == 0, result)
    mind_core.chronicle_append("outcome", "گزارش فروش با ابزار word_count ساخته شد",
                               tool="word_count", outcome="success")
    mind_core.chronicle_append("task", "جستجوی ناموفق نرخ ارز", tool="word_count", outcome="failed")
    result = skill_engine.compile_proposals()
    check("3 successes make one draft proposal", result["count"] == 1, result)
    proposal = result["proposals"][0]
    check("proposal starts as draft", proposal["status"] == "draft", proposal)
    skill = mind_core.skill_get(proposal["id"])
    check("proposal body has when/steps/pitfalls",
          "When to use" in skill["body_md"] and "Steps" in skill["body_md"]
          and "Pitfalls" in skill["body_md"], skill["body_md"])
    check("proposal references Chronicle episodes", bool(skill["source_episodes"]), skill["source_episodes"])
    again = skill_engine.compile_proposals()
    check("compile is idempotent (no duplicate proposal)", again["count"] == 0, again)
    return proposal["id"]


def test_gate_rejects_bad_skill(skill_id):
    bad = skill_engine.run_gate(skill_id, [{"task": "t1", "passed": False, "steps": 2, "tokens": 100}],
                                {"steps": 3, "tokens": 200})
    check("bad skill fails the gate", bad["pass"] is False and bad["status"] == "draft", bad)
    check("failed skill is not exported", not (LEARNED / "learned-word-count").exists())
    violation = skill_engine.run_gate(skill_id, [{"task": "t1", "passed": True, "steps": 1, "tokens": 50,
                                                  "permission_violation": True}], {"steps": 3, "tokens": 200})
    check("permission violation fails the gate", violation["pass"] is False, violation)
    no_gain = skill_engine.run_gate(skill_id, [{"task": "t1", "passed": True, "steps": 5, "tokens": 500}],
                                    {"steps": 3, "tokens": 200})
    check("no step/token reduction fails the gate", no_gain["pass"] is False, no_gain)


def test_gate_activates(skill_id):
    good = skill_engine.run_gate(skill_id, [{"task": "t1", "passed": True, "steps": 1, "tokens": 80}],
                                 {"steps": 3, "tokens": 200})
    check("good skill passes the gate and activates", good["pass"] is True and good["status"] == "active", good)
    check("active skill exported to learned folder",
          (LEARNED / "learned-word-count" / "SKILL.md").is_file())
    return good


def test_fresh_session_discovery():
    script = (
        "import json,os,pathlib,sys\n"
        f"sys.path.insert(0, r'{MCP}')\n"
        "import mind_core\n"
        "hits = mind_core.skill_search('word_count report', 5)\n"
        "active = [h for h in hits if h['status'] == 'active']\n"
        "p = pathlib.Path(os.environ['PAIESTA_LEARNED_SKILLS_DIR']) / 'learned-word-count' / 'SKILL.md'\n"
        "print(json.dumps({'hits': hits, 'file': p.is_file()}, ensure_ascii=False))\n"
    )
    out = subprocess.run([sys.executable, "-X", "utf8", "-c", script], capture_output=True, text=True,
                         env=dict(os.environ), timeout=60)
    check("fresh session subprocess succeeded", out.returncode == 0, out.stderr[-400:])
    data = json.loads(out.stdout.strip().splitlines()[-1])
    check("fresh session discovers the active skill",
          data["file"] and any(h["status"] == "active" for h in data["hits"]), data)


def test_versions_and_rollback(skill_id):
    v2 = mind_core.skill_save("learned-word-count", "Improved word_count procedure.",
                              "# learned-word-count\n\n## When to use\nBetter steps.", status="draft")
    check("new version supersedes previous", v2["version"] == 2 and v2["supersedes"] == skill_id, v2)
    good = skill_engine.run_gate(v2["id"], [{"task": "t1", "passed": True, "steps": 1, "tokens": 60}],
                                 {"steps": 3, "tokens": 200})
    check("v2 activates and retires v1",
          good["status"] == "active" and mind_core.skill_get(skill_id)["status"] == "retired", good)
    back = skill_engine.rollback(v2["id"])
    check("rollback returns to previous version",
          back["active"] == skill_id and back["version"] == 1
          and mind_core.skill_get(skill_id)["status"] == "active"
          and mind_core.skill_get(v2["id"])["status"] == "retired", back)
    skill_engine._activate(v2["id"])
    rolled = json.loads(mind.skill_feedback(v2["id"], "rollback"))
    check("rollback through skill_feedback works",
          rolled["active"] == skill_id and mind_core.skill_get(skill_id)["status"] == "active", rolled)


def test_index_budget():
    for n in range(40):
        saved = mind_core.skill_save(f"learned-skill-{n:02d}",
                                     "A learned procedure with a reasonably long one-line description. " * 2,
                                     "# body", status="active")
        if n == 0:
            first = saved["id"]
    index = skill_engine.skill_index()
    check("index respects 200-token budget", index["used_tokens"] <= 200, index)
    check("index has name and description only",
          all(set(item) == {"name", "description"} for item in index["items"]), index["items"][:1])
    check("index is bounded in item count", len(index["items"]) < 40, len(index["items"]))
    for n in range(40):
        for s in mind_core.skill_list(status="active"):
            if s["name"] == f"learned-skill-{n:02d}":
                mind_core.skill_set_status(s["id"], "retired")


def test_code_rejected():
    try:
        mind.skill_save("learned-code", "code skill", "```python\nprint('hi')\n```")
        raise AssertionError("code skill accepted")
    except ValueError as exc:
        check("fenced code skill rejected", "instruction text only" in str(exc), str(exc))
    try:
        mind.skill_save("learned-big", "big skill", "x " * 2000)
        raise AssertionError("oversized skill accepted")
    except ValueError as exc:
        check("oversized skill body rejected", "800" in str(exc), str(exc))


def test_retire_unused():
    saved = mind_core.skill_save("learned-stale", "Stale procedure.", "# body", status="active")
    with connect(DATA / "skillbook.sqlite") as c:
        c.execute("UPDATE skills SET updated_utc='2020-01-01T00:00:00+00:00' WHERE id=?", (saved["id"],))
        c.commit()
    skill_engine.retire_unused(days=30)
    check("unused active skill retired", mind_core.skill_get(saved["id"])["status"] == "retired",
          mind_core.skill_get(saved["id"]))


def test_kill_switch():
    os.environ["PAIESTA_SKILLBOOK"] = "off"
    try:
        result = skill_engine.compile_proposals()
        gate = skill_engine.run_gate(1, [{"passed": True, "steps": 1, "tokens": 1}], {"steps": 2, "tokens": 2})
    finally:
        os.environ.pop("PAIESTA_SKILLBOOK", None)
    check("skillbook kill switch refuses compile and gate",
          result.get("disabled") is True and gate.get("disabled") is True, (result, gate))


def main():
    test_setup()
    skill_id = test_compile_proposals()
    test_gate_rejects_bad_skill(skill_id)
    test_gate_activates(skill_id)
    test_fresh_session_discovery()
    test_versions_and_rollback(skill_id)
    test_index_budget()
    test_code_rejected()
    test_retire_unused()
    test_kill_switch()
    print(f"ALL PASS: {passed} checks (Stage 3 skill engine)")


if __name__ == "__main__":
    main()
