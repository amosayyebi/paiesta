"""Paiesta 2 Stage 6 D04: end-to-end self-development scenario.

Repeated task -> offline consolidation -> draft skill -> regression gate ->
active skill exported and discovered in a fresh session -> used and recorded
-> weekly reflection -> one AGENTS.md proposal approved by the user -> rollback.

Run with the MCP interpreter from the core root:
  .venv-mcp1\\Scripts\\python.exe -X utf8 scripts\\TEST-MIND-E2E.py
Uses a temporary data directory; never touches the user's real data.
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

work = pathlib.Path(tempfile.mkdtemp(prefix="paiesta-mind-e2e-"))
DATA = work / "data"
LEARNED = work / "learned"
DATA.mkdir(parents=True, exist_ok=True)
os.environ["PAYESTA_ROOT"] = str(work)
os.environ["PAYESTA_DATA_DIR"] = str(DATA)
os.environ["PAYESTA_QAD_DB"] = str(DATA / "qad.sqlite")
os.environ["PAYESTA_CHRONICLE_DB"] = str(DATA / "chronicle.sqlite")
os.environ["PAYESTA_SKILLBOOK_DB"] = str(DATA / "skillbook.sqlite")
os.environ["PAIESTA_LEARNED_SKILLS_DIR"] = str(LEARNED)
for _k in ("PAIESTA_MIND", "PAIESTA_CHRONICLE", "PAIESTA_CONSOLIDATION", "PAIESTA_SKILLBOOK",
           "PAIESTA_AUTO_RECALL"):
    os.environ.pop(_k, None)

import mind_core  # noqa: E402
import mind_migrate  # noqa: E402
import consolidate  # noqa: E402
import skill_engine  # noqa: E402
import reflect  # noqa: E402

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
    check("all three Mind databases exist",
          all((DATA / n).is_file() for n in ("qad.sqlite", "chronicle.sqlite", "skillbook.sqlite")))


def test_repeated_task_and_consolidation():
    for i in range(3):
        mind_core.chronicle_append(
            "outcome", f"Counted words in report {i} with the word_count tool",
            tool="word_count", outcome="success")
    mind_core.chronicle_append(
        "task", "Word count failed when the document path was missing",
        tool="word_count", outcome="failed")
    original = consolidate.router_busy
    consolidate.router_busy = lambda: False
    try:
        result = consolidate.consolidate(max_episodes=50)
    finally:
        consolidate.router_busy = original
    check("offline consolidation ran", result.get("ok") is True, result)
    check("consolidation compiled one draft skill",
          result.get("skill_proposals") == 1, result)
    drafts = [s for s in mind_core.skill_list(status="draft") if s["name"] == "learned-word-count"]
    check("draft skill exists and is not exported yet",
          len(drafts) == 1 and not (LEARNED / "learned-word-count").exists(), drafts)
    return drafts[0]["id"]


def test_gate_and_activation(skill_id):
    baseline = {"steps": 4, "tokens": 300}
    trial = [{"task": "repeat-word-count", "passed": True, "steps": 2, "tokens": 120}]
    verdict = skill_engine.run_gate(skill_id, trial, baseline)
    check("regression gate passes with fewer steps and tokens",
          verdict["pass"] is True and verdict["steps"] < baseline["steps"]
          and verdict["tokens"] < baseline["tokens"], verdict)
    check("skill is active and exported",
          verdict["status"] == "active"
          and (LEARNED / "learned-word-count" / "SKILL.md").is_file(), verdict)
    return verdict


def test_fresh_session_use(skill_id):
    script = (
        "import json,os,pathlib,sys\n"
        f"sys.path.insert(0, r'{MCP}')\n"
        f"sys.path.insert(0, r'{SCHED}')\n"
        "import mind_core, skill_engine\n"
        "hits = mind_core.skill_search('word_count report', 5)\n"
        "index = skill_engine.skill_index()\n"
        "p = pathlib.Path(os.environ['PAIESTA_LEARNED_SKILLS_DIR']) / 'learned-word-count' / 'SKILL.md'\n"
        "print(json.dumps({'hits': hits, 'index': index, 'file': p.is_file()}, ensure_ascii=False))\n"
    )
    out = subprocess.run([sys.executable, "-X", "utf8", "-c", script], capture_output=True, text=True,
                         env=dict(os.environ), timeout=60)
    check("fresh session subprocess succeeded", out.returncode == 0, out.stderr[-400:])
    data = json.loads(out.stdout.strip().splitlines()[-1])
    check("fresh session discovers the active skill",
          data["file"] and any(h["id"] == skill_id and h["status"] == "active" for h in data["hits"]), data)
    check("progressive-disclosure index stays within 200 tokens",
          data["index"]["used_tokens"] <= 200
          and any(i["name"] == "learned-word-count" for i in data["index"]["items"]), data["index"])
    mind_core.skill_record_run(skill_id, "success", task="fresh-session", steps=2, tokens=120)
    runs = mind_core.skill_runs(skill_id)
    check("fresh-session use is recorded in the Skillbook",
          len(runs) == 1 and runs[0]["outcome"] == "success", runs)


def test_reflection_and_agents_proposal():
    result = reflect.reflect("week")
    check("weekly reflection ran", result.get("ok") is True and result["episodes"] == 4, result)
    pending = reflect.proposal_list("pending")
    agents = [p for p in pending if p["kind"] == "agents_md"]
    check("reflection queued an AGENTS.md proposal", len(agents) >= 1, pending)
    proposal = agents[0]
    check("proposal is pending and not applied automatically",
          proposal["status"] == "pending" and not (DATA / "overrides").exists(), proposal)
    approved = reflect.proposal_decide(proposal["id"], True)
    override = pathlib.Path(approved["rollback_ref"])
    check("user approval writes a versioned override",
          approved["status"] == "approved" and override.is_file()
          and "Proposal" in override.read_text(encoding="utf-8"), approved)
    rolled = reflect.proposal_rollback(proposal["id"])
    check("approved proposal can be rolled back",
          rolled["status"] == "rolled_back" and not override.exists(), rolled)
    with connect(DATA / "qad.sqlite") as c:
        competence = c.execute(
            "SELECT subject, content FROM memories WHERE subject LIKE 'competence/%' "
            "AND status='active'").fetchall()
    check("competence map reflects the recorded skill run",
          any("word-count" in r[0] and "1" in r[1] for r in competence), competence)


def main():
    test_setup()
    skill_id = test_repeated_task_and_consolidation()
    test_gate_and_activation(skill_id)
    test_fresh_session_use(skill_id)
    test_reflection_and_agents_proposal()
    print(f"ALL PASS: {passed} checks (Stage 6 D04 end-to-end self-development)")


if __name__ == "__main__":
    main()
