"""Paiesta 2 Stage 1 tests: QAD versioning, FTS5 retrieval, Chronicle, Skillbook, migration.

Run with the MCP interpreter from the core root:
  .venv-mcp1\\Scripts\\python.exe -X utf8 scripts\\TEST-MIND-STORE.py
Uses a temporary data directory; never touches the user's real data.
"""
import contextlib
import gc
import json
import os
import pathlib
import sqlite3
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
MCP = ROOT / "mcp"
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(MCP))
sys.path.insert(0, str(SCRIPTS))

work = pathlib.Path(tempfile.mkdtemp(prefix="paiesta-mind-store-"))
DATA = work / "data"
DATA.mkdir(parents=True, exist_ok=True)
os.environ["PAYESTA_QAD_DB"] = str(DATA / "qad.sqlite")
os.environ["PAYESTA_CHRONICLE_DB"] = str(DATA / "chronicle.sqlite")
os.environ["PAYESTA_SKILLBOOK_DB"] = str(DATA / "skillbook.sqlite")
os.environ.pop("PAIESTA_MIND", None)

import mind_core  # noqa: E402
import mind_migrate  # noqa: E402
import qad  # noqa: E402

passed = 0


def _connect(path):
    return contextlib.closing(sqlite3.connect(path))


def check(name, condition, detail=""):
    global passed
    if not condition:
        raise AssertionError(f"{name}: {detail}")
    passed += 1
    print(f"PASS {name}")


def make_v1_db(path):
    gc.collect()
    for suffix in ("", "-wal", "-shm"):
        extra = pathlib.Path(str(path) + suffix)
        if extra.exists():
            extra.unlink()
    with _connect(path) as c:
        c.execute("CREATE TABLE memories (id INTEGER PRIMARY KEY, subject TEXT NOT NULL, content TEXT NOT NULL, "
                  "source TEXT, created_utc TEXT NOT NULL, updated_utc TEXT NOT NULL)")
        c.execute("CREATE TABLE job_runs (id INTEGER PRIMARY KEY, job_name TEXT, status TEXT, details TEXT, "
                  "started_utc TEXT, completed_utc TEXT)")
        c.execute("INSERT INTO memories(subject,content,source,created_utc,updated_utc) VALUES "
                  "('preference/font','فونت پیش‌فرض B Nazanin است.','v1','2026-01-01','2026-01-01')")
        c.commit()


def columns(path, table):
    with _connect(path) as c:
        return {r[1] for r in c.execute(f"PRAGMA table_info({table})")}


def test_migration_and_rollback():
    data = DATA
    v1 = data / "qad.sqlite"
    make_v1_db(v1)
    os.environ["PAYESTA_QAD_DB"] = str(v1)
    qad.DB = v1
    first = mind_migrate.migrate(ROOT, apply=True, data_dir=data)
    check("migration changes v1", first["changed"] and first["backup"], first)
    check("migration adds columns", {"status", "superseded_by", "confidence", "importance", "use_count",
                                     "last_used", "source_episode"} <= columns(v1, "memories"))
    with _connect(v1) as c:
        version = c.execute("SELECT version FROM schema_version WHERE component='qad'").fetchone()[0]
        fts = c.execute("SELECT COUNT(*) FROM memories_fts").fetchone()[0]
        check("qad schema_version=2", version == 2, version)
        check("fts backfilled", fts == 1, fts)
    second = mind_migrate.migrate(ROOT, apply=True, data_dir=data)
    check("migration idempotent", second["needed"] is False and second["changed"] is False, second)
    back = mind_migrate.rollback(ROOT, first["backup"], data_dir=data)
    check("rollback restores v1", "qad.sqlite" in back["restored"]
          and "status" not in columns(v1, "memories"))
    os.environ["PAYESTA_QAD_DB"] = str(v1)
    qad.DB = v1
    mind_migrate.migrate(ROOT, apply=True, data_dir=data)


def test_duplicate_and_supersede():
    qad.DB = DATA / "qad.sqlite"
    first = qad.memory_add("preference/currency", "واحد پول گزارش‌ها تومان است.", "test")
    again = qad.memory_add("preference/currency", "واحد پول گزارش‌ها تومان است.", "test")
    check("identical add is a no-op", "unchanged" in again and first.split("id=")[1].split()[0] in again,
          (first, again))
    with _connect(qad.DB) as c:
        rows = c.execute("SELECT COUNT(*) FROM memories WHERE subject='preference/currency'").fetchone()[0]
    check("identical add keeps one row", rows == 1, rows)
    old_id = int(first.split("id=")[1].split()[0])
    updated = json.loads(qad.memory_update(old_id, "واحد پول گزارش‌ها ریال است."))
    check("update creates a new version", updated["status"] == "updated" and updated["id"] != old_id, updated)
    with _connect(qad.DB) as c:
        old = c.execute("SELECT status, superseded_by FROM memories WHERE id=?", (old_id,)).fetchone()
        count = c.execute("SELECT COUNT(*) FROM memories WHERE subject='preference/currency'").fetchone()[0]
    check("previous version kept as superseded", old == ("superseded", updated["id"]), old)
    check("history chain remains", count == 2, count)
    recalled = json.loads(qad.memory_recall("واحد پول گزارش", k=5, budget=600))
    text = json.dumps(recalled, ensure_ascii=False)
    check("recall returns only the active version", "ریال" in text and "تومان" not in text, text)
    # same subject, overlapping content -> supersede on add (the PQ08 pattern)
    qad.memory_add("project/atlas/deadline", "مهلت تحویل پروژهٔ اطلس ۱۵ دی است.", "test")
    qad.memory_add("project/atlas/deadline", "مهلت تحویل پروژهٔ اطلس به ۳۰ دی تغییر کرد؛ تاریخ قبلی دیگر معتبر نیست.", "test")
    recalled = json.loads(qad.memory_recall("مهلت تحویل پروژه اطلس", k=5, budget=600))
    text = json.dumps(recalled, ensure_ascii=False)
    check("stale fact is superseded on add", "۳۰ دی" in text and "۱۵ دی است" not in text, text)


def test_persian_retrieval():
    qad.DB = DATA / "qad.sqlite"
    seeds = [
        ("preference/report-font", "فونت پیش‌فرض گزارش‌های فارسی B Nazanin با اندازهٔ ۱۴ است."),
        ("project/atlas/decision", "تصمیم پروژهٔ اطلس: پایگاه داده روی همین دستگاه می‌ماند و کپی ابری ممنوع است."),
        ("preference/meeting-time", "جلسه‌های هفتگی تیم یکشنبه‌ها ساعت ۱۰ صبح برگزار می‌شود."),
        ("paiesta/config/model", "مدل پیش‌فرض گفت‌وگو روی این دستگاه Qwen3-4B با زمینهٔ ۸۱۹۲ تنظیم شد."),
        ("outcome/invoice-template", "قالب فاکتور شرکت در پوشهٔ outputs با نام invoice-fa.docx ساخته و تأیید شد."),
        ("paiesta/config/searxng", "SearXNG runs natively on port 8888 with Python 3.12 x64."),
        ("preference/answer-style", "The user wants short answers with the conclusion first and no long preamble."),
        ("integration/mizito/state", "اتصال Mizito غیرفعال است و فقط خواندن پروژه‌ها آزموده شده."),
        ("outcome/pdf-export", "تبدیل Word به PDF بدون نصب بودن Microsoft Word شکست می‌خورد؛ راه درست استفاده از create_pdf است."),
    ]
    for subject, content in seeds:
        qad.memory_add(subject, content, "test")
    cases = [
        ("برای گزارش‌های فارسی از چه فونتی استفاده می‌کردیم؟", "B Nazanin"),
        ("دربارهٔ پايگاه داده پروژه اطلس چه تصمیمی گرفتیم؟", "کپی ابری ممنوع"),
        ("جلسه های هفتگی چه روزی است؟", "یکشنبه"),
        ("الان کدام هوش مصنوعی برای چت انتخاب شده؟", "Qwen3-4B"),
        ("قالب فاکتور را کجا ذخیره کردیم؟", "invoice-fa.docx"),
        ("Which port does our search service use?", "8888"),
        ("وضعیت اتصال mizito چیست؟", "غیرفعال"),
        ("دفعهٔ قبل که خروجی پی‌دی‌اف خراب شد علتش چه بود؟", "create_pdf"),
    ]
    hits = 0
    for question, expect in cases:
        text = qad.memory_recall(question, k=5, budget=600)
        if expect in text:
            hits += 1
        else:
            print("  miss:", question, "->", text[:200])
    check("Persian retrieval >= 7 of 8 typed questions", hits >= 7, f"{hits}/8")
    focused = [("فونت", "B Nazanin"), ("پايگاه داده", "کپی ابری ممنوع"), ("جلسه های هفتگی", "یکشنبه"),
               ("هوش مصنوعی چت", "Qwen3-4B"), ("فاکتور ذخیره", "invoice-fa.docx"), ("SearXNG", "8888"),
               ("reply style", "conclusion first"), ("مهلت تحویل", "۳۰ دی"), ("mizito", "غیرفعال"),
               ("پی‌دی‌اف خراب", "create_pdf")]
    fhits = sum(1 for q, e in focused if e in qad.memory_recall(q, k=5, budget=600))
    check("focused queries >= 9 of 10", fhits >= 9, f"{fhits}/10")


def test_budget():
    qad.DB = DATA / "qad.sqlite"
    for i in range(30):
        qad.memory_add(f"note/budget-{i}", f"یادداشت آزمون بودجه شمارهٔ {i} دربارهٔ گزارش‌های فارسی و فونت.", "test")
    result = json.loads(qad.memory_recall("گزارش فارسی فونت", k=10, budget=120))
    check("budget respected", result["used_tokens"] <= 120 and result["returned"] >= 1, result)
    check("k respected", len(result["items"]) <= 10, len(result["items"]))


def test_secret_filter():
    qad.DB = DATA / "qad.sqlite"
    rejected = False
    try:
        qad.memory_add("config/server", "رمز عبور سرور Zx9!kLm2 است", "test")
    except ValueError as error:
        rejected = "Rejected" in str(error)
    check("secret write rejected in QAD", rejected)
    with _connect(qad.DB) as c:
        stored = c.execute("SELECT COUNT(*) FROM memories WHERE content LIKE '%Zx9!kLm2%'").fetchone()[0]
    check("secret not stored in QAD", stored == 0, stored)
    rejected = False
    try:
        mind.chronicle_log("note", "api_key=sk-abcdefghijklmnopqrstuvwxyz123456")
    except ValueError as error:
        rejected = "Rejected" in str(error)
    check("secret write rejected in Chronicle", rejected)


def test_chronicle_append_only():
    episode = json.loads(mind.chronicle_log("outcome", "ساخت قالب فاکتور با موفقیت تأیید شد.", tool="office",
                                            outcome="success", importance=0.7))
    check("chronicle_log returns an id", isinstance(episode.get("episode_id"), int), episode)
    blocked = 0
    with _connect(mind_core.chronicle_db()) as c:
        for sql in ("UPDATE episodes SET content='x' WHERE id=1", "DELETE FROM episodes WHERE id=1"):
            try:
                c.execute(sql)
            except sqlite3.DatabaseError:
                blocked += 1
    check("chronicle rejects update and delete", blocked == 2, blocked)
    check("chronicle has no update/delete tool",
          not hasattr(mind, "chronicle_update") and not hasattr(mind, "chronicle_delete"))


def test_skillbook():
    saved = json.loads(mind.skill_save("invoice-template", "ساخت قالب فاکتور فارسی با office-documents",
                                       "1. create_docx ...\n2. verify_docx ...", "1,2,3"))
    check("skill_save creates a draft", saved["status"] == "draft" and saved["version"] == 1, saved)
    found = json.loads(mind.skill_search("قالب فاکتور"))
    check("skill_search finds the draft", any(s["name"] == "invoice-template" for s in found), found)
    check("skill_search returns only name/description/status",
          all(set(s) <= {"id", "name", "version", "description", "status"} for s in found), found)
    mind.skill_feedback(saved["id"], "success", task="invoice", steps=4, tokens=900)
    with _connect(mind_core.skillbook_db()) as c:
        row = c.execute("SELECT success_count, fail_count FROM skills WHERE id=?", (saved["id"],)).fetchone()
        runs = c.execute("SELECT COUNT(*) FROM skill_runs WHERE skill_id=?", (saved["id"],)).fetchone()[0]
    check("skill_feedback updates counters", row == (1, 0) and runs == 1, (row, runs))
    second = json.loads(mind.skill_save("invoice-template", "نسخهٔ دوم", "body v2", "4"))
    check("new skill version keeps the previous one",
          second["version"] == 2 and second["supersedes"] == saved["id"], second)


def test_switches():
    os.environ["PAIESTA_MIND"] = "off"
    refused = 0
    for call in (lambda: qad.memory_add("x/y", "z", "test"), lambda: qad.memory_recall("z"),
                 lambda: mind.chronicle_log("note", "z"), lambda: mind.skill_search("z")):
        try:
            call()
        except ValueError:
            refused += 1
    os.environ.pop("PAIESTA_MIND", None)
    check("PAIESTA_MIND=off refuses writes and recall", refused == 4, refused)


if __name__ == "__main__":
    import mind  # noqa: E402  (imported after env setup)
    test_migration_and_rollback()
    test_duplicate_and_supersede()
    test_persian_retrieval()
    test_budget()
    test_secret_filter()
    test_chronicle_append_only()
    test_skillbook()
    test_switches()
    print(f"\nPASS: {passed} checks. Data dir: {work}")
