"""Paiesta QAD - the semantic layer of Paiesta Mind (schema version 2).

The QAD file owns: memories (versioned, superseded instead of overwritten),
memory_evidence, memories_fts (FTS5 with Persian normalization), mind_state
(consolidation watermark), scheduler and registry tables, schema_version.
"""
import datetime
import json
import os
import pathlib
import sqlite3

from mcp.server.fastmcp import FastMCP

from mind_core import (auto_recall_enabled, est_tokens, mind_enabled, norm, now_utc, query_terms, qad_db,
                       same_fact, secret_reason)

mcp = FastMCP('qad-memory')
DB = qad_db()
SCHEMA_VERSION = 2
RECALL_K_MAX = 5
RECALL_BUDGET_MAX = 600
ACTIVE_PER_SUBJECT_MAX = 10
RECENCY_HALF_LIFE_DAYS = 30.0


class _ClosingConnection(sqlite3.Connection):
    """Commit or roll back on exit, then close the handle (no leaked connections)."""

    def __exit__(self, exc_type, exc, tb):
        try:
            return super().__exit__(exc_type, exc, tb)
        finally:
            self.close()


_MEMORY_COLUMNS = (
    ('confidence', 'REAL NOT NULL DEFAULT 0.8'),
    ('status', "TEXT NOT NULL DEFAULT 'active'"),
    ('superseded_by', 'INTEGER'),
    ('importance', 'REAL NOT NULL DEFAULT 0.5'),
    ('last_used', 'TEXT'),
    ('use_count', 'INTEGER NOT NULL DEFAULT 0'),
    ('source_episode', 'INTEGER'),
)


def ensure_schema(c):
    """Create or upgrade the QAD schema in place. Idempotent."""
    c.execute('CREATE TABLE IF NOT EXISTS memories (id INTEGER PRIMARY KEY, subject TEXT NOT NULL, '
              'content TEXT NOT NULL, source TEXT, created_utc TEXT NOT NULL, updated_utc TEXT NOT NULL)')
    have = {row[1] for row in c.execute('PRAGMA table_info(memories)')}
    for name, decl in _MEMORY_COLUMNS:
        if name not in have:
            c.execute(f'ALTER TABLE memories ADD COLUMN {name} {decl}')
    c.execute('CREATE TABLE IF NOT EXISTS memory_evidence (id INTEGER PRIMARY KEY, memory_id INTEGER NOT NULL, '
              'episode_id INTEGER NOT NULL, relation TEXT NOT NULL DEFAULT \'supports\', created_utc TEXT NOT NULL)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_memory_evidence_memory ON memory_evidence(memory_id)')
    c.execute('CREATE TABLE IF NOT EXISTS mind_state (key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_utc TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS mind_proposals (id INTEGER PRIMARY KEY AUTOINCREMENT, '
              'kind TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL, '
              "status TEXT NOT NULL DEFAULT 'pending', created_utc TEXT NOT NULL, decided_utc TEXT, "
              'rollback_ref TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS schema_version (component TEXT PRIMARY KEY, version INTEGER NOT NULL, '
              'updated_utc TEXT NOT NULL)')
    c.execute('CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(subject_norm, content_norm, '
              'tokenize=\'unicode61 remove_diacritics 2\')')
    missing = c.execute('SELECT id, subject, content FROM memories WHERE id NOT IN (SELECT rowid FROM memories_fts)').fetchall()
    for row in missing:
        c.execute('INSERT INTO memories_fts(rowid, subject_norm, content_norm) VALUES (?,?,?)',
                  (row[0], norm(row[1]), norm(row[2])))
    row = c.execute("SELECT version FROM schema_version WHERE component='qad'").fetchone()
    if row is None:
        c.execute("INSERT INTO schema_version(component, version, updated_utc) VALUES ('qad', ?, ?)", (SCHEMA_VERSION, now_utc()))
    elif row[0] < SCHEMA_VERSION:
        c.execute("UPDATE schema_version SET version=?, updated_utc=? WHERE component='qad'", (SCHEMA_VERSION, now_utc()))


def connect(path=None):
    path = pathlib.Path(path) if path is not None else DB
    path.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(path), timeout=15, factory=_ClosingConnection)
    c.execute('PRAGMA journal_mode=WAL')
    c.execute('CREATE TABLE IF NOT EXISTS job_runs (id INTEGER PRIMARY KEY, job_name TEXT, status TEXT, '
              'details TEXT, started_utc TEXT, completed_utc TEXT)')
    ensure_schema(c)
    c.commit()
    return c


def _guard(tool):
    if not mind_enabled():
        raise ValueError(f'Paiesta Mind is switched off (PAIESTA_MIND=off); {tool} refused')


def _reject_secret(*texts):
    for text in texts:
        reason = secret_reason(text)
        if reason:
            raise ValueError(f'Rejected: the text looks like it contains a {reason}. '
                             'Secrets are never stored in Paiesta Mind.')


def _recency(stamp, now):
    try:
        then = datetime.datetime.fromisoformat(stamp)
    except (TypeError, ValueError):
        return 0.5
    if then.tzinfo is None:
        then = then.replace(tzinfo=datetime.timezone.utc)
    age_days = max(0.0, (now - then).total_seconds() / 86400.0)
    return 0.5 ** (age_days / RECENCY_HALF_LIFE_DAYS)


def enforce_subject_cap(conn, subject, cap=ACTIVE_PER_SUBJECT_MAX):
    """Keep at most `cap` active versions per subject; archive the lowest scorers."""
    rows = conn.execute(
        "SELECT id FROM memories WHERE subject=? AND status='active' "
        "ORDER BY importance DESC, updated_utc DESC, id DESC", (subject,)).fetchall()
    if len(rows) <= cap:
        return []
    archived = [row[0] for row in rows[cap:]]
    stamp = now_utc()
    for memory_id in archived:
        conn.execute("UPDATE memories SET status='archived', updated_utc=? WHERE id=?", (stamp, memory_id))
    return archived


def archive_low_scores(conn=None, days=180, min_importance=0.2, now=None):
    """Archive stale, low-importance active memories instead of deleting them."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    cutoff = now - datetime.timedelta(days=days)
    own = conn is None
    c = connect() if own else conn
    try:
        rows = c.execute("SELECT id, importance, updated_utc, last_used FROM memories "
                         "WHERE status='active'").fetchall()
        archived = []
        for memory_id, importance, updated_utc, last_used in rows:
            if float(importance) >= min_importance:
                continue
            stamp = last_used or updated_utc
            try:
                then = datetime.datetime.fromisoformat(stamp)
            except (TypeError, ValueError):
                continue
            if then.tzinfo is None:
                then = then.replace(tzinfo=datetime.timezone.utc)
            if then < cutoff:
                c.execute("UPDATE memories SET status='archived' WHERE id=?", (memory_id,))
                archived.append(memory_id)
        if own:
            c.commit()
        return archived
    finally:
        if own:
            c.close()


@mcp.tool()
def memory_add(subject: str, content: str, source: str = 'agent') -> str:
    """Save a verified fact or decision (avoid passwords, access tokens and raw private messages)."""
    _guard('memory_add')
    _reject_secret(subject, content)
    now = now_utc()
    with connect() as c:
        active = c.execute("SELECT id, content FROM memories WHERE subject=? AND status='active' ORDER BY id",
                           (subject,)).fetchall()
        for memory_id, old in active:
            if norm(old) == norm(content):
                return f'Memory saved id={memory_id} (unchanged)'
        superseded = []
        for memory_id, old in active:
            if same_fact(old, content):
                superseded.append(memory_id)
        cur = c.execute('INSERT INTO memories(subject,content,source,created_utc,updated_utc,confidence,status,importance) '
                        'VALUES (?,?,?,?,?,?,?,?)', (subject, content, source, now, now, 0.8, 'active', 0.5))
        new_id = cur.lastrowid
        for memory_id in superseded:
            c.execute("UPDATE memories SET status='superseded', superseded_by=?, updated_utc=? WHERE id=?",
                      (new_id, now, memory_id))
        c.execute('INSERT INTO memories_fts(rowid, subject_norm, content_norm) VALUES (?,?,?)',
                  (new_id, norm(subject), norm(content)))
        enforce_subject_cap(c, subject)
    if superseded:
        return f'Memory saved id={new_id} (superseded {",".join(str(i) for i in superseded)})'
    return f'Memory saved id={new_id}'


@mcp.tool()
def memory_search(query: str, limit: int = 10) -> str:
    """Search saved operational memories by subject or content.

    Literal LIKE search runs first. When it returns nothing, the bounded
    memory_recall fallback provides normalized/FTS matching for natural-language
    questions while keeping the legacy list-shaped response.
    """
    q = '%' + query.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
    with connect() as c:
        rows = c.execute("SELECT id,subject,content,source,updated_utc FROM memories "
                         "WHERE status='active' AND (subject LIKE ? ESCAPE '\\' OR content LIKE ? ESCAPE '\\') "
                         "ORDER BY id DESC LIMIT ?", (q, q, min(max(limit, 1), 30))).fetchall()
    if rows:
        return json.dumps([dict(zip(['id', 'subject', 'content', 'source', 'updated_utc'], r))
                           for r in rows], ensure_ascii=False)
    recalled = json.loads(memory_recall(query, k=min(max(limit, 1), RECALL_K_MAX), budget=RECALL_BUDGET_MAX))
    items = recalled.get("items") or []
    return json.dumps([{"id": item["id"], "subject": item["subject"], "content": item["content"],
                        "source": "recall", "updated_utc": item["updated_utc"]} for item in items],
                      ensure_ascii=False)


@mcp.tool()
def memory_update(memory_id: int, content: str) -> str:
    """Update a saved memory with new verified information; the previous version stays as superseded."""
    _guard('memory_update')
    _reject_secret(content)
    now = now_utc()
    with connect() as c:
        row = c.execute('SELECT id, subject, content, source, confidence, importance, source_episode '
                        'FROM memories WHERE id=?', (memory_id,)).fetchone()
        if not row:
            return 'Not found'
        if norm(row[2]) == norm(content):
            return json.dumps({'id': memory_id, 'status': 'unchanged'}, ensure_ascii=False)
        cur = c.execute('INSERT INTO memories(subject,content,source,created_utc,updated_utc,confidence,status,'
                        'importance,source_episode) VALUES (?,?,?,?,?,?,?,?,?)',
                        (row[1], content, row[3], now, now, row[4], 'active', row[5], row[6]))
        new_id = cur.lastrowid
        c.execute("UPDATE memories SET status='superseded', superseded_by=?, updated_utc=? WHERE id=?",
                  (new_id, now, memory_id))
        c.execute('INSERT INTO memories_fts(rowid, subject_norm, content_norm) VALUES (?,?,?)',
                  (new_id, norm(row[1]), norm(content)))
        enforce_subject_cap(c, row[1])
    return json.dumps({'id': new_id, 'status': 'updated', 'superseded': memory_id}, ensure_ascii=False)


@mcp.tool()
def memory_recall(query: str, k: int = 5, budget: int = 600) -> str:
    """Recall active memories within a token budget (k <= 5, budget <= 600)."""
    _guard('memory_recall')
    return recall(query, k, budget)


def recall(query, k=5, budget=600, path=None):
    k = max(1, min(int(k), RECALL_K_MAX))
    budget = max(100, min(int(budget), RECALL_BUDGET_MAX))
    if not auto_recall_enabled():
        return json.dumps({'query': query, 'items': [], 'returned': 0, 'used_tokens': 0,
                           'budget_tokens': budget, 'k': k, 'disabled': True}, ensure_ascii=False)
    terms = query_terms(query)
    if not terms:
        return json.dumps({'query': query, 'items': [], 'returned': 0, 'used_tokens': 0,
                           'budget_tokens': budget, 'k': k}, ensure_ascii=False)
    match = ' OR '.join('"' + t.replace('"', '""') + '"' for t in terms)
    now = datetime.datetime.now(datetime.timezone.utc)
    with connect(path) as c:
        rows = c.execute(
            "SELECT m.id, m.subject, m.content, m.confidence, m.importance, m.updated_utc, bm25(memories_fts) AS rank "
            "FROM memories_fts JOIN memories m ON m.id = memories_fts.rowid "
            "WHERE memories_fts MATCH ? AND m.status='active' ORDER BY rank, m.id DESC LIMIT ?",
            (match, k * 6)).fetchall()
        scored = []
        for row in rows:
            relevance = -float(row[6]) if row[6] is not None else 0.0
            # Superseded rows are excluded above. Rank active facts by
            # relevance, importance, confidence and recency.
            score = (relevance * (0.5 + float(row[4])) * (0.5 + float(row[3] or 0.8))
                     * (0.5 + _recency(row[5], now)))
            scored.append((score, row))
        scored.sort(key=lambda pair: (-pair[0], -pair[1][0]))
        items, used, ids = [], 0, []
        for _score, row in scored:
            if len(items) >= k:
                break
            item = {'id': row[0], 'subject': row[1], 'content': row[2], 'confidence': row[3],
                    'importance': row[4], 'updated_utc': row[5]}
            size = est_tokens(item)
            if used + size > budget:
                continue
            items.append(item)
            used += size
            ids.append(row[0])
        if ids:
            marks = ','.join('?' for _ in ids)
            c.execute(f'UPDATE memories SET use_count=use_count+1, last_used=? WHERE id IN ({marks})',
                      [now_utc()] + ids)
    return json.dumps({'query': query, 'items': items, 'returned': len(items), 'used_tokens': used,
                       'budget_tokens': budget, 'k': k}, ensure_ascii=False)


@mcp.tool()
def latest_jobs(limit: int = 10) -> str:
    """Show scheduler execution results from SQLite."""
    with connect() as c:
        rows = c.execute('SELECT job_name,status,details,started_utc,completed_utc FROM job_runs '
                         'ORDER BY id DESC LIMIT ?', (min(max(limit, 1), 50),)).fetchall()
    return json.dumps([dict(zip(['job_name', 'status', 'details', 'started_utc', 'completed_utc'], r)) for r in rows],
                      ensure_ascii=False)


from qad_registry_addon import register_registry_tools
register_registry_tools(mcp, connect)

if __name__ == '__main__':
    import module_controller
    module_controller.manage(__file__)
    mcp.run(transport='stdio')
