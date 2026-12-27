"""Paiesta Mind shared helpers: Persian normalization, secret filter, switches, paths.

Paiesta Mind has three layers and three files:
  Chronicle  (episodic)   data/chronicle.sqlite  - owned by mind.py
  QAD        (semantic)   data/qad.sqlite        - owned by qad.py
  Skillbook  (procedural) data/skillbook.sqlite  - owned by mind.py
"""
import datetime
import json
import os
import pathlib
import re
import sqlite3
import unicodedata

ZWNJ = "\u200c"

_TRANS = str.maketrans({
    "\u064a": "\u06cc", "\u0649": "\u06cc", "\u0643": "\u06a9",
    "\u0629": "\u0647", "\u0623": "\u0627", "\u0625": "\u0627", "\u0622": "\u0627",
    "\u0624": "\u0648", "\u0626": "\u06cc", "\u0671": "\u0627",
})
_DIACRITICS = re.compile("[\u064b-\u065f\u0670\u0640]")
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_SPACE = re.compile(r"\s+")
_KEEP = re.compile(r"[^\w\s.\-]", re.UNICODE)

_PHRASES = (
    ("پی دی اف", "pdf"),
    ("پیدیاف", "pdf"),
    ("گفت و گو", "گفت وگو"),
    ("گفتگو", "گفت وگو"),
)

_ALIASES = {
    "چت": ("گفت", "وگو"),
    "chat": ("گفت", "وگو"),
}

STOPWORDS = set("""
و در به از که این آن را با برای چه هم تا بر یا اما اگر یک دو سه های ها است هست بود شد شده می نمی شود شوند
کرد کردن کنیم کنید کردیم کردم کردی از بی روی زیر بین پس قبل بعد دیگر فقط همه هر چند کدام کجا کی چی چیست
چطور چگونه آیا چون ولی درباره دربارهٔ
the a an is are was were be been being of to in on at for with and or but if then than that this these those it its
i me my we our you your he she they them his her their what which who whom how why when where do does did done
have has had will would can could should may might must not no yes
""".split())


def now_utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def norm(text):
    """Normalize Persian/Arabic text for indexing and matching."""
    s = unicodedata.normalize("NFKC", "" if text is None else str(text))
    s = s.translate(_TRANS).translate(_DIGITS)
    s = _DIACRITICS.sub("", s)
    s = s.replace(ZWNJ, " ").replace("\u200e", " ").replace("\u200f", " ")
    s = s.lower()
    s = _KEEP.sub(" ", s)
    s = _SPACE.sub(" ", s).strip()
    for a, b in _PHRASES:
        s = s.replace(a, b)
    return s


def content_tokens(text):
    return [t for t in norm(text).split() if t not in STOPWORDS]


def query_terms(query):
    """Deterministic query terms: normalized, stopwords removed, aliases expanded."""
    out = []
    for tok in norm(query).split():
        if tok in STOPWORDS:
            continue
        if tok not in out:
            out.append(tok)
        for extra in _ALIASES.get(tok, ()):
            if extra not in out:
                out.append(extra)
    return out


def same_fact(a, b):
    """True when two texts describe the same fact (same subject + overlapping words)."""
    ta, tb = set(content_tokens(a)), set(content_tokens(b))
    if not ta or not tb:
        return norm(a) == norm(b)
    return len(ta & tb) / min(len(ta), len(tb)) >= 0.5


_SECRET_PATTERNS = (
    (re.compile(r"(?i)(?<![a-z0-9])(password|passwd|pwd|passcode)\s*[:=]"), "password"),
    (re.compile(r"(?i)(?<![a-z0-9])(api[_-]?key|apikey|access[_-]?token|auth[_-]?token|refresh[_-]?token|"
                r"secret[_-]?key|client[_-]?secret|private[_-]?key)\s*[:=]"), "token"),
    (re.compile(r"(?i)\bbearer\s+[a-z0-9._~+/=-]{8,}"), "bearer token"),
    (re.compile(r"\b(sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
                r"AKIA[0-9A-Z]{16}|xox[baprs]-[A-Za-z0-9-]{10,})\b"), "token"),
    (re.compile(r"(?i)(?<![a-z0-9])(cookie|set-cookie|sessionid|session_id|jsessionid)\s*[:=]"), "cookie"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "private key"),
    (re.compile(r"(?<![\w\u0600-\u06FF])(رمز عبور|رمزعبور|رمز ورود|گذرواژه|کلمه عبور|کلمهٔ عبور|پسورد|پس‌ورد)"
                r"(?![\w\u0600-\u06FF])"), "password"),
    (re.compile(r"(?<![\w\u0600-\u06FF])(توکن|کلید api|کلید دسترسی|کلید خصوصی)(?![\w\u0600-\u06FF])"), "token"),
)


def secret_reason(text):
    """Return a short reason when text looks like it holds a secret, else None."""
    s = "" if text is None else str(text)
    for pattern, reason in _SECRET_PATTERNS:
        if pattern.search(s):
            return reason
    return None


_CODE_FENCE = re.compile(r"```")
_SHEBANG = re.compile(r"(?m)^\s*#!")


def code_reason(text):
    """Return a short reason when text looks like executable code, else None."""
    s = "" if text is None else str(text)
    if _CODE_FENCE.search(s):
        return "fenced code block"
    if _SHEBANG.search(s):
        return "shebang script"
    return None


def est_tokens(value):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return round(len(text.encode("utf-8")) / 4)


def _flag(name, default=True):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() not in ("off", "0", "false", "no", "")


def mind_enabled():
    return learning_enabled() and _flag("PAIESTA_MIND", True)


def chronicle_enabled():
    return mind_enabled() and _flag("PAIESTA_CHRONICLE", True)


def consolidation_enabled():
    return mind_enabled() and _flag("PAIESTA_CONSOLIDATION", True)


def skillbook_enabled():
    return mind_enabled() and _flag("PAIESTA_SKILLBOOK", True)


def auto_recall_enabled():
    return mind_enabled() and _flag("PAIESTA_AUTO_RECALL", True)


def root_dir():
    configured = os.environ.get("PAYESTA_ROOT")
    if configured:
        return pathlib.Path(configured)
    return pathlib.Path(__file__).resolve().parents[3]


def data_dir():
    if os.environ.get("PAYESTA_DATA_DIR"):
        return pathlib.Path(os.environ["PAYESTA_DATA_DIR"])
    if os.environ.get("PAYESTA_ROOT"):
        return pathlib.Path(os.environ["PAYESTA_ROOT"]) / "data"
    if os.environ.get("PAYESTA_QAD_DB"):
        return pathlib.Path(os.environ["PAYESTA_QAD_DB"]).parent
    return root_dir() / "data"


def settings_path():
    return data_dir() / "mind-settings.json"


def learning_enabled():
    """The user's Learning switch (V2-C02). Missing file means on."""
    try:
        data = json.loads(settings_path().read_text(encoding="utf-8"))
        return bool(data.get("learning", True))
    except (OSError, ValueError):
        return True


def set_learning(enabled):
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    current = {}
    try:
        current = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        current = {}
    current["learning"] = bool(enabled)
    path.write_text(json.dumps(current, ensure_ascii=False, indent=1), encoding="utf-8")
    return bool(enabled)


def qad_db():
    return pathlib.Path(os.environ.get("PAYESTA_QAD_DB", str(data_dir() / "qad.sqlite")))


def chronicle_db():
    return pathlib.Path(os.environ.get("PAYESTA_CHRONICLE_DB", str(data_dir() / "chronicle.sqlite")))


def skillbook_db():
    return pathlib.Path(os.environ.get("PAYESTA_SKILLBOOK_DB", str(data_dir() / "skillbook.sqlite")))


def skills_dir():
    return pathlib.Path(os.environ.get("PAIESTA_SKILLS_DIR", str(root_dir() / ".opencode" / "skills")))


def home_dir():
    return pathlib.Path(os.environ.get("USERPROFILE") or os.environ.get("HOME") or str(pathlib.Path.home()))


def learned_skills_dir():
    """Canonical native learned skill snapshots; adapters export separately."""
    return pathlib.Path(os.environ.get(
        "PAIESTA_LEARNED_SKILLS_DIR", str(data_dir() / "learned-skills")))


# ---------------------------------------------------------------------------
# Chronicle (episodic layer, append-only)
# ---------------------------------------------------------------------------

CHRONICLE_SCHEMA_VERSION = 2
SKILLBOOK_SCHEMA_VERSION = 1

_CHRONICLE_SQL = (
    "CREATE TABLE IF NOT EXISTS episodes (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, "
    "session_id TEXT NOT NULL DEFAULT '', kind TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'agent', "
    "content TEXT NOT NULL, tool TEXT NOT NULL DEFAULT '', args_digest TEXT NOT NULL DEFAULT '', "
    "result_digest TEXT NOT NULL DEFAULT '', outcome TEXT NOT NULL DEFAULT '', "
    "importance REAL NOT NULL DEFAULT 0.5, sensitivity TEXT NOT NULL DEFAULT 'normal', "
    "event_id TEXT NOT NULL DEFAULT '', client_id TEXT NOT NULL DEFAULT '', "
    "adapter_id TEXT NOT NULL DEFAULT '', correlation_id TEXT NOT NULL DEFAULT '', "
    "metadata_json TEXT NOT NULL DEFAULT '{}', portable_json TEXT NOT NULL DEFAULT '{}')",
    "CREATE INDEX IF NOT EXISTS idx_episodes_kind ON episodes(kind, id)",
    "CREATE TRIGGER IF NOT EXISTS episodes_no_update BEFORE UPDATE ON episodes "
    "BEGIN SELECT RAISE(ABORT, 'chronicle is append-only'); END",
    "CREATE TRIGGER IF NOT EXISTS episodes_no_delete BEFORE DELETE ON episodes "
    "BEGIN SELECT RAISE(ABORT, 'chronicle is append-only'); END",
)

_CHRONICLE_COLUMNS = (
    ("event_id", "TEXT NOT NULL DEFAULT ''"),
    ("client_id", "TEXT NOT NULL DEFAULT ''"),
    ("adapter_id", "TEXT NOT NULL DEFAULT ''"),
    ("correlation_id", "TEXT NOT NULL DEFAULT ''"),
    ("metadata_json", "TEXT NOT NULL DEFAULT '{}'"),
    ("portable_json", "TEXT NOT NULL DEFAULT '{}'"),
)

_SKILLBOOK_SQL = (
    "CREATE TABLE IF NOT EXISTS skills (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, "
    "version INTEGER NOT NULL DEFAULT 1, description TEXT NOT NULL, body_md TEXT NOT NULL, "
    "status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','trial','active','retired')), "
    "success_count INTEGER NOT NULL DEFAULT 0, fail_count INTEGER NOT NULL DEFAULT 0, "
    "supersedes INTEGER, source_episodes TEXT NOT NULL DEFAULT '', "
    "created_utc TEXT NOT NULL, updated_utc TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS skill_runs (id INTEGER PRIMARY KEY AUTOINCREMENT, skill_id INTEGER NOT NULL, "
    "task TEXT NOT NULL DEFAULT '', outcome TEXT NOT NULL, steps INTEGER NOT NULL DEFAULT 0, "
    "tokens INTEGER NOT NULL DEFAULT 0, ts TEXT NOT NULL)",
    "CREATE INDEX IF NOT EXISTS idx_skill_runs_skill ON skill_runs(skill_id)",
)


def _ensure_version(c, component, version):
    c.execute("CREATE TABLE IF NOT EXISTS schema_version (component TEXT PRIMARY KEY, version INTEGER NOT NULL, "
              "updated_utc TEXT NOT NULL)")
    row = c.execute("SELECT version FROM schema_version WHERE component=?", (component,)).fetchone()
    if row is None:
        c.execute("INSERT INTO schema_version(component, version, updated_utc) VALUES (?,?,?)",
                  (component, version, now_utc()))
    elif row[0] < version:
        c.execute("UPDATE schema_version SET version=?, updated_utc=? WHERE component=?",
                  (version, now_utc(), component))


def chronicle_connect():
    path = chronicle_db()
    path.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(path), timeout=15)
    c.execute("PRAGMA journal_mode=WAL")
    for statement in _CHRONICLE_SQL:
        c.execute(statement)
    have = {row[1] for row in c.execute("PRAGMA table_info(episodes)")}
    for name, decl in _CHRONICLE_COLUMNS:
        if name not in have:
            c.execute(f"ALTER TABLE episodes ADD COLUMN {name} {decl}")
    _ensure_version(c, "chronicle", CHRONICLE_SCHEMA_VERSION)
    c.commit()
    return c


def skillbook_connect():
    path = skillbook_db()
    path.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(path), timeout=15)
    c.execute("PRAGMA journal_mode=WAL")
    for statement in _SKILLBOOK_SQL:
        c.execute(statement)
    _ensure_version(c, "skillbook", SKILLBOOK_SCHEMA_VERSION)
    c.commit()
    return c


def chronicle_append(kind, content, tool="", outcome="", importance=0.5, session_id="", role="agent",
                     args_digest="", result_digest="", event_id="", client_id="", adapter_id="",
                     correlation_id="", metadata_json="{}", portable_json="{}"):
    """One INSERT, no LLM. Returns the new episode id."""
    c = chronicle_connect()
    try:
        cur = c.execute(
            "INSERT INTO episodes(ts, session_id, kind, role, content, tool, args_digest, result_digest, "
            "outcome, importance, sensitivity, event_id, client_id, adapter_id, correlation_id, "
            "metadata_json, portable_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (now_utc(), session_id, kind, role, content, tool, args_digest, result_digest, outcome,
             float(importance), "normal", event_id, client_id, adapter_id, correlation_id,
             metadata_json, portable_json))
        c.commit()
        return cur.lastrowid
    finally:
        c.close()


def chronicle_episodes(after_id=0, limit=100):
    c = chronicle_connect()
    try:
        rows = c.execute(
            "SELECT id, ts, session_id, kind, role, content, tool, args_digest, result_digest, outcome, "
            "importance, sensitivity, event_id, client_id, adapter_id, correlation_id, metadata_json, "
            "portable_json FROM episodes WHERE id > ? ORDER BY id LIMIT ?",
            (int(after_id), max(1, min(int(limit), 1000)))).fetchall()
        keys = ("id", "ts", "session_id", "kind", "role", "content", "tool", "args_digest",
                "result_digest", "outcome", "importance", "sensitivity", "event_id", "client_id",
                "adapter_id", "correlation_id", "metadata_json", "portable_json")
        return [dict(zip(keys, r)) for r in rows]
    finally:
        c.close()


def ingest_agent_event(event):
    """Validate and append one client-neutral Agent Event to the Chronicle.

    Portable task facts go into content/portable_json; client-specific metadata
    stays in metadata_json and is never required by consolidation.
    """
    if not chronicle_enabled():
        raise ValueError("Chronicle learning is disabled")
    import sys
    core_root = str(pathlib.Path(__file__).resolve().parents[1])
    if core_root not in sys.path:
        sys.path.insert(0, core_root)
    from integration.contracts import validate_agent_event

    event = validate_agent_event(event)
    payload = event["payload"]
    metadata = event.get("metadata") or {}
    text = payload.get("text") or payload.get("content") or payload.get("summary")
    if text is None:
        text = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    text = str(text)
    metadata_text = json.dumps(metadata, ensure_ascii=False, sort_keys=True)
    reason = secret_reason(text) or secret_reason(metadata_text) or secret_reason(json.dumps(payload, ensure_ascii=False))
    if reason:
        raise ValueError(f"Rejected: the event looks like it contains a {reason}.")
    event_type = event["event_type"]
    role = "user" if event_type == "user_request" else "agent"
    if event_type == "tool_result":
        role = "tool"
    outcome = str(payload.get("outcome") or "")
    importance = payload.get("importance", 0.5)
    try:
        importance = max(0.0, min(float(importance), 1.0))
    except (TypeError, ValueError):
        importance = 0.5
    return chronicle_append(
        event_type,
        text[:12000],
        tool=str(payload.get("tool") or ""),
        outcome=outcome,
        importance=importance,
        session_id=event["session_id"],
        role=role,
        event_id=event["event_id"],
        client_id=event["client"]["client_id"],
        adapter_id=event["client"]["adapter_id"],
        correlation_id=event["correlation_id"],
        metadata_json=metadata_text,
        portable_json=json.dumps(payload, ensure_ascii=False, sort_keys=True),
    )


def chronicle_stats():
    c = chronicle_connect()
    try:
        count, first, last = c.execute("SELECT COUNT(*), MIN(id), MAX(id) FROM episodes").fetchone()
        return {"episodes": count, "first_id": first, "last_id": last}
    finally:
        c.close()


def skill_save(name, description, body_md, source_episodes="", status="draft"):
    """Insert a new skill version. A new version never deletes the previous one."""
    now = now_utc()
    c = skillbook_connect()
    try:
        prev = c.execute("SELECT id, version FROM skills WHERE name=? ORDER BY version DESC LIMIT 1",
                         (name,)).fetchone()
        version = 1 if prev is None else prev[1] + 1
        supersedes = None if prev is None else prev[0]
        cur = c.execute(
            "INSERT INTO skills(name, version, description, body_md, status, supersedes, source_episodes, "
            "created_utc, updated_utc) VALUES (?,?,?,?,?,?,?,?,?)",
            (name, version, description, body_md, status, supersedes, str(source_episodes), now, now))
        c.commit()
        return {"id": cur.lastrowid, "name": name, "version": version, "status": status,
                "supersedes": supersedes}
    finally:
        c.close()


def skill_get(skill_id):
    c = skillbook_connect()
    try:
        row = c.execute("SELECT id, name, version, description, body_md, status, success_count, fail_count, "
                        "supersedes, source_episodes, created_utc, updated_utc FROM skills WHERE id=?",
                        (int(skill_id),)).fetchone()
        if not row:
            return None
        keys = ("id", "name", "version", "description", "body_md", "status", "success_count", "fail_count",
                "supersedes", "source_episodes", "created_utc", "updated_utc")
        return dict(zip(keys, row))
    finally:
        c.close()


def skill_list(status=None):
    c = skillbook_connect()
    try:
        sql = ("SELECT id, name, version, description, status, success_count, fail_count, supersedes "
               "FROM skills")
        params = ()
        if status:
            sql += " WHERE status=?"
            params = (status,)
        sql += " ORDER BY name, version"
        keys = ("id", "name", "version", "description", "status", "success_count", "fail_count", "supersedes")
        return [dict(zip(keys, r)) for r in c.execute(sql, params).fetchall()]
    finally:
        c.close()


def skill_set_status(skill_id, status):
    c = skillbook_connect()
    try:
        c.execute("UPDATE skills SET status=?, updated_utc=? WHERE id=?", (status, now_utc(), int(skill_id)))
        c.commit()
    finally:
        c.close()


def skill_record_run(skill_id, outcome, task="", steps=0, tokens=0):
    c = skillbook_connect()
    try:
        c.execute("INSERT INTO skill_runs(skill_id, task, outcome, steps, tokens, ts) VALUES (?,?,?,?,?,?)",
                  (int(skill_id), task, outcome, int(steps), int(tokens), now_utc()))
        if outcome == "success":
            c.execute("UPDATE skills SET success_count=success_count+1, updated_utc=? WHERE id=?",
                      (now_utc(), int(skill_id)))
        elif outcome == "fail":
            c.execute("UPDATE skills SET fail_count=fail_count+1, updated_utc=? WHERE id=?",
                      (now_utc(), int(skill_id)))
        c.commit()
    finally:
        c.close()


def skill_runs(skill_id):
    c = skillbook_connect()
    try:
        rows = c.execute("SELECT id, skill_id, task, outcome, steps, tokens, ts FROM skill_runs "
                         "WHERE skill_id=? ORDER BY id", (int(skill_id),)).fetchall()
        keys = ("id", "skill_id", "task", "outcome", "steps", "tokens", "ts")
        return [dict(zip(keys, r)) for r in rows]
    finally:
        c.close()


def skill_search(query, k=5):
    """Rank skills by normalized token overlap with name and description. Active first."""
    terms = set(query_terms(query))
    if not terms:
        return []
    c = skillbook_connect()
    try:
        rows = c.execute("SELECT id, name, version, description, status, success_count, fail_count "
                         "FROM skills WHERE status IN ('active','trial','draft') ORDER BY id DESC").fetchall()
    finally:
        c.close()
    priority = {"active": 0, "trial": 1, "draft": 2}
    scored = []
    for row in rows:
        words = set(norm(row[1]).split()) | set(norm(row[3]).split())
        score = len(terms & words)
        if score:
            scored.append((score, row))
    scored.sort(key=lambda pair: (-pair[0], priority.get(pair[1][4], 3), pair[1][0]))
    out = []
    for _, row in scored[:max(1, min(int(k), 20))]:
        out.append({"id": row[0], "name": row[1], "version": row[2], "description": row[3],
                    "status": row[4]})
    return out
