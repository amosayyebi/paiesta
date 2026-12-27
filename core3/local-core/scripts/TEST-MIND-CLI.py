"""Paiesta 2 Stage 5 tests: Mind CLI backend for the Control Center Mind tab.

Run with the MCP interpreter from the core root:
  .venv-mcp1\\Scripts\\python.exe -X utf8 scripts\\TEST-MIND-CLI.py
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

work = pathlib.Path(tempfile.mkdtemp(prefix="paiesta-mind-cli-"))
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

passed = 0


def check(name, condition, detail=""):
    global passed
    if not condition:
        raise AssertionError(f"{name}: {detail}")
    passed += 1
    print(f"PASS {name}")


def cli(*args):
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    out = subprocess.run([sys.executable, "-X", "utf8", str(SCRIPTS / "mind_cli.py"), *args],
                         capture_output=True, text=True, env=env, timeout=120)
    return json.loads(out.stdout.strip().splitlines()[-1])


def seed():
    qad.DB = DATA / "qad.sqlite"
    qad.memory_add("preference/font", "فونت پیش‌فرض B Nazanin است.")
    qad.memory_add("project/atlas", "مهلت پروژه اطلس ۳۰ دی است.")
    mind_core.chronicle_append("outcome", "گزارش ساخته شد", tool="word_count", outcome="success")
    skill = mind_core.skill_save("learned-word-count", "Word count procedure.", "# body", status="draft")
    return skill["id"]


def test_status_and_memories():
    status = cli("status")
    check("status reports layers", status["qad"]["active"] == 2 and status["chronicle"]["episodes"] == 1
          and status["skillbook"]["draft"] == 1, status)
    check("learning switch defaults on", status["learning"] is True, status)
    found = cli("memories", "--query", "اطلس")
    check("memory search returns the match", len(found) == 1 and "اطلس" in found[0]["content"], found)
    edited = cli("memory-edit", "--id", str(found[0]["id"]), "--content", "مهلت پروژه اطلس ۱۵ بهمن است.")
    check("memory edit supersedes", edited.get("status") == "updated", edited)
    active = cli("memories", "--query", "اطلس")
    check("edited memory is the active one", len(active) == 1 and "بهمن" in active[0]["content"], active)
    deleted = cli("memory-delete", "--id", str(active[0]["id"]))
    check("memory delete removes the row", deleted.get("deleted") == 1, deleted)


def test_skills_and_chronicle(skill_id):
    skills = cli("skills")
    check("skills list includes the draft", any(s["id"] == skill_id and s["status"] == "draft" for s in skills),
          skills)
    activated = cli("skill-set", "--id", str(skill_id), "--status", "active")
    check("skill can be activated from the CLI", activated.get("status") == "active", activated)
    chron = cli("chronicle", "--limit", "10")
    check("chronicle shows stats and episodes",
          chron["stats"]["episodes"] == 1 and len(chron["episodes"]) == 1, chron)


def test_learning_switch():
    off = cli("learning", "--state", "off")
    check("learning switch turns off", off.get("learning") is False, off)
    status = cli("status")
    check("status reflects learning off", status["learning"] is False, status)
    try:
        qad.memory_add("note/blocked", "نباید ذخیره شود")
        raise AssertionError("memory_add accepted while learning is off")
    except ValueError:
        pass
    check("learning off stops QAD writes immediately", True)
    on = cli("learning", "--state", "on")
    check("learning switch turns back on", on.get("learning") is True, on)


def test_backup_restore_export_wipe():
    backup = cli("backup")
    check("backup created", backup.get("ok") is True and pathlib.Path(backup["dir"]).is_dir(), backup)
    check("backup holds all three files", set(backup["files"]) == {"qad.sqlite", "chronicle.sqlite",
                                                                   "skillbook.sqlite"}, backup)
    exported = cli("export")
    check("export contains memories and skills",
          isinstance(exported.get("memories"), list) and isinstance(exported.get("skills"), list), exported)
    wiped = cli("wipe", "--layer", "all", "--confirm", "yes")
    check("wipe clears layers", wiped.get("ok") is True, wiped)
    after = cli("status")
    check("after wipe memory and episodes are zero",
          after["qad"]["total"] == 0 and after["chronicle"]["episodes"] == 0, after)
    restored = cli("restore", "--dir", backup["dir"])
    check("restore brings data back", restored.get("ok") is True, restored)
    back = cli("status")
    check("restored counts match",
          back["qad"]["active"] >= 1 and back["chronicle"]["episodes"] == 1 and back["skillbook"]["active"] == 1,
          back)
    refused = cli("wipe", "--layer", "qad")
    check("wipe refuses without confirmation", refused.get("ok") is False, refused)


def main():
    mind_migrate.migrate(ROOT, apply=True, data_dir=DATA)
    skill_id = seed()
    test_status_and_memories()
    test_skills_and_chronicle(skill_id)
    test_learning_switch()
    test_backup_restore_export_wipe()
    print(f"ALL PASS: {passed} checks (Stage 5 Mind CLI)")


if __name__ == "__main__":
    main()
