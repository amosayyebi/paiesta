"""Durable task execution records, checkpoints, dependencies and safe resume."""
from __future__ import annotations

import json
import os
import pathlib
import sqlite3
import time
from datetime import datetime, timedelta, timezone

from integration.contracts import ContractError, new_id, now_utc, valid_id

SCHEMA_VERSION = 2
STATUSES = (
    "created", "running", "paused", "waiting", "interrupted", "needs_attention",
    "completed", "failed", "cancelled",
)
TERMINAL = {"completed", "cancelled"}
TRANSITIONS = {
    "created": {"running", "paused", "cancelled"},
    "running": {"running", "paused", "waiting", "interrupted", "needs_attention",
                "completed", "failed", "cancelled"},
    "paused": {"running", "cancelled"},
    "waiting": {"running", "cancelled"},
    "interrupted": {"running", "needs_attention", "cancelled"},
    "needs_attention": {"running", "cancelled"},
    "failed": {"running", "cancelled"},
    "completed": set(),
    "cancelled": set(),
}
VERIFICATION_STATUSES = ("unverified", "pending", "verified", "failed", "uncertain")


def root_dir() -> pathlib.Path:
    configured = os.environ.get("PAYESTA_ROOT")
    if configured:
        return pathlib.Path(configured)
    return pathlib.Path(__file__).resolve().parents[3]


def data_dir() -> pathlib.Path:
    if os.environ.get("PAYESTA_DATA_DIR"):
        return pathlib.Path(os.environ["PAYESTA_DATA_DIR"])
    return root_dir() / "data"


def db_path() -> pathlib.Path:
    return pathlib.Path(os.environ.get("PAIESTA_TASKS_DB", str(data_dir() / "tasks.sqlite")))


def _dump(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    _ensure_schema(conn)
    return conn


def _ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS tasks (
            task_id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            client_id TEXT NOT NULL DEFAULT '',
            session_id TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'created',
            created_utc TEXT NOT NULL,
            updated_utc TEXT NOT NULL,
            started_utc TEXT,
            finished_utc TEXT,
            elapsed_ms INTEGER NOT NULL DEFAULT 0,
            retry_count INTEGER NOT NULL DEFAULT 0,
            max_retries INTEGER NOT NULL DEFAULT 1,
            verification_status TEXT NOT NULL DEFAULT 'unverified',
            verification_detail TEXT NOT NULL DEFAULT '',
            last_error TEXT NOT NULL DEFAULT '',
            metadata_json TEXT NOT NULL DEFAULT '{}',
            idempotency_key TEXT
        );
        CREATE UNIQUE INDEX IF NOT EXISTS idx_task_idempotency
            ON tasks(client_id, idempotency_key)
            WHERE idempotency_key IS NOT NULL AND idempotency_key != '';
        CREATE TABLE IF NOT EXISTS task_checkpoints (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id TEXT NOT NULL,
            sequence INTEGER NOT NULL,
            state TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '',
            data_json TEXT NOT NULL DEFAULT '{}',
            created_utc TEXT NOT NULL,
            FOREIGN KEY(task_id) REFERENCES tasks(task_id)
        );
        CREATE INDEX IF NOT EXISTS idx_checkpoints_task ON task_checkpoints(task_id, sequence);
        CREATE TABLE IF NOT EXISTS task_links (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            reference_id TEXT NOT NULL,
            correlation_id TEXT NOT NULL DEFAULT '',
            created_utc TEXT NOT NULL,
            UNIQUE(task_id, kind, reference_id),
            FOREIGN KEY(task_id) REFERENCES tasks(task_id)
        );
        CREATE TABLE IF NOT EXISTS task_dependencies (
            task_id TEXT NOT NULL,
            depends_on_task_id TEXT NOT NULL,
            created_utc TEXT NOT NULL,
            PRIMARY KEY(task_id, depends_on_task_id),
            FOREIGN KEY(task_id) REFERENCES tasks(task_id),
            FOREIGN KEY(depends_on_task_id) REFERENCES tasks(task_id)
        );
        CREATE TABLE IF NOT EXISTS schema_version (
            component TEXT PRIMARY KEY,
            version INTEGER NOT NULL,
            updated_utc TEXT NOT NULL
        );
        """
    )
    row = conn.execute("SELECT version FROM schema_version WHERE component='tasks'").fetchone()
    if row is None:
        conn.execute(
            "INSERT INTO schema_version(component,version,updated_utc) VALUES('tasks',?,?)",
            (SCHEMA_VERSION, now_utc()),
        )
    columns = {r[1] for r in conn.execute("PRAGMA table_info(tasks)").fetchall()}
    for name, decl in (("lease_owner", "TEXT"), ("lease_expires_utc", "TEXT"),
                       ("heartbeat_utc", "TEXT")):
        if name not in columns:
            conn.execute(f"ALTER TABLE tasks ADD COLUMN {name} {decl}")
    conn.execute(
        "UPDATE schema_version SET version=?,updated_utc=? WHERE component='tasks' AND version<?",
        (SCHEMA_VERSION, now_utc(), SCHEMA_VERSION),
    )
    conn.commit()


def _decode_task(row: sqlite3.Row | None) -> dict | None:
    if row is None:
        return None
    out = dict(row)
    out["metadata"] = json.loads(out.pop("metadata_json") or "{}")
    return out


def create_task(title: str, client_id: str = "", session_id: str = "", metadata=None,
                max_retries: int = 1, idempotency_key: str = "") -> dict:
    if not isinstance(title, str) or not title.strip() or len(title) > 300:
        raise ContractError("invalid_task", "title must be non-empty text, max 300 characters")
    if client_id and not valid_id(client_id):
        raise ContractError("invalid_client", "client_id is not a valid identifier")
    if session_id and not valid_id(session_id):
        raise ContractError("invalid_session", "session_id is not a valid identifier")
    if not isinstance(max_retries, int) or not 0 <= max_retries <= 10:
        raise ContractError("invalid_retries", "max_retries must be an integer 0..10")
    if idempotency_key:
        existing = find_by_idempotency(client_id, idempotency_key)
        if existing is not None:
            return existing
    task_id = new_id("task-")
    now = now_utc()
    conn = _connect()
    try:
        conn.execute(
            "INSERT INTO tasks(task_id,title,client_id,session_id,status,created_utc,updated_utc,"
            "max_retries,metadata_json,idempotency_key) VALUES(?,?,?,?,'created',?,?,?,?,?)",
            (task_id, title.strip(), client_id, session_id, now, now, max_retries,
             _dump(metadata or {}), idempotency_key or None),
        )
        conn.execute(
            "INSERT INTO task_checkpoints(task_id,sequence,state,note,created_utc) VALUES(?,?,?,?,?)",
            (task_id, 1, "created", "Task record created", now),
        )
        conn.commit()
    finally:
        conn.close()
    return get_task(task_id) or {}


def find_by_idempotency(client_id: str, key: str) -> dict | None:
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT * FROM tasks WHERE client_id=? AND idempotency_key=?",
            (client_id, key),
        ).fetchone()
        return _decode_task(row)
    finally:
        conn.close()


def get_task(task_id: str, include_detail: bool = True) -> dict | None:
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
        task = _decode_task(row)
        if task is None or not include_detail:
            return task
        task["checkpoints"] = [
            dict(r) for r in conn.execute(
                "SELECT id,sequence,state,note,data_json,created_utc FROM task_checkpoints "
                "WHERE task_id=? ORDER BY sequence", (task_id,)
            ).fetchall()
        ]
        for checkpoint in task["checkpoints"]:
            checkpoint["data"] = json.loads(checkpoint.pop("data_json") or "{}")
        task["links"] = [
            dict(r) for r in conn.execute(
                "SELECT kind,reference_id,correlation_id,created_utc FROM task_links "
                "WHERE task_id=? ORDER BY id", (task_id,)
            ).fetchall()
        ]
        task["depends_on"] = [
            r[0] for r in conn.execute(
                "SELECT depends_on_task_id FROM task_dependencies WHERE task_id=? ORDER BY depends_on_task_id",
                (task_id,),
            ).fetchall()
        ]
        return task
    finally:
        conn.close()


def list_tasks(status: str = "", limit: int = 100) -> list[dict]:
    conn = _connect()
    try:
        sql = "SELECT * FROM tasks"
        params: list = []
        if status:
            if status not in STATUSES:
                raise ContractError("invalid_task_status", f"unknown status {status!r}")
            sql += " WHERE status=?"
            params.append(status)
        sql += " ORDER BY created_utc DESC LIMIT ?"
        params.append(max(1, min(int(limit), 500)))
        return [_decode_task(row) for row in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def _elapsed_ms(started_utc: str | None, finished_utc: str | None) -> int:
    if not started_utc:
        return 0
    try:
        start = datetime.fromisoformat(started_utc)
        end = datetime.fromisoformat(finished_utc) if finished_utc else datetime.now(timezone.utc)
        return max(0, int((end - start).total_seconds() * 1000))
    except ValueError:
        return 0


def transition(task_id: str, new_status: str, note: str = "", error: str = "") -> dict:
    if new_status not in STATUSES:
        raise ContractError("invalid_task_status", f"unknown status {new_status!r}")
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
        if row is None:
            raise ContractError("unknown_task", f"task {task_id!r} does not exist")
        current = row["status"]
        if new_status not in TRANSITIONS[current]:
            raise ContractError(
                "invalid_task_transition",
                f"task cannot move from {current!r} to {new_status!r}",
                details={"from": current, "to": new_status},
            )
        if new_status == "completed" and row["verification_status"] != "verified":
            raise ContractError(
                "verification_required",
                "task completion requires verified outcome evidence",
                details={"verification_status": row["verification_status"]},
            )
        now = now_utc()
        started = row["started_utc"] or (now if new_status == "running" else None)
        finished = now if new_status in ("completed", "cancelled") else row["finished_utc"]
        elapsed = _elapsed_ms(started, finished)
        conn.execute(
            "UPDATE tasks SET status=?,updated_utc=?,started_utc=?,finished_utc=?,elapsed_ms=?,"
            "last_error=? WHERE task_id=?",
            (new_status, now, started, finished, elapsed, error or row["last_error"], task_id),
        )
        seq = conn.execute(
            "SELECT COALESCE(MAX(sequence),0)+1 FROM task_checkpoints WHERE task_id=?", (task_id,)
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO task_checkpoints(task_id,sequence,state,note,created_utc) VALUES(?,?,?,?,?)",
            (task_id, seq, new_status, note or f"Transitioned to {new_status}", now),
        )
        conn.commit()
    finally:
        conn.close()
    return get_task(task_id) or {}


def checkpoint(task_id: str, state: str, note: str = "", data=None) -> dict:
    conn = _connect()
    try:
        row = conn.execute("SELECT task_id,status FROM tasks WHERE task_id=?", (task_id,)).fetchone()
        if row is None:
            raise ContractError("unknown_task", f"task {task_id!r} does not exist")
        if row["status"] in TERMINAL:
            raise ContractError("task_terminal", "cannot add a checkpoint to a terminal task")
        seq = conn.execute(
            "SELECT COALESCE(MAX(sequence),0)+1 FROM task_checkpoints WHERE task_id=?", (task_id,)
        ).fetchone()[0]
        now = now_utc()
        conn.execute(
            "INSERT INTO task_checkpoints(task_id,sequence,state,note,data_json,created_utc) "
            "VALUES(?,?,?,?,?,?)",
            (task_id, seq, state, note, _dump(data or {}), now),
        )
        conn.execute("UPDATE tasks SET updated_utc=? WHERE task_id=?", (now, task_id))
        conn.commit()
    finally:
        conn.close()
    return get_task(task_id) or {}


def link_operation(task_id: str, operation_id: str, correlation_id: str = "") -> None:
    _link(task_id, "tool_operation", operation_id, correlation_id)


def link_episode(task_id: str, episode_id: int | str, correlation_id: str = "") -> None:
    _link(task_id, "chronicle_episode", str(episode_id), correlation_id)


def _link(task_id: str, kind: str, reference_id: str, correlation_id: str) -> None:
    conn = _connect()
    try:
        if conn.execute("SELECT 1 FROM tasks WHERE task_id=?", (task_id,)).fetchone() is None:
            raise ContractError("unknown_task", f"task {task_id!r} does not exist")
        conn.execute(
            "INSERT OR IGNORE INTO task_links(task_id,kind,reference_id,correlation_id,created_utc) "
            "VALUES(?,?,?,?,?)",
            (task_id, kind, reference_id, correlation_id, now_utc()),
        )
        conn.execute("UPDATE tasks SET updated_utc=? WHERE task_id=?", (now_utc(), task_id))
        conn.commit()
    finally:
        conn.close()


def add_dependency(task_id: str, depends_on_task_id: str) -> dict:
    if task_id == depends_on_task_id:
        raise ContractError("dependency_cycle", "a task cannot depend on itself")
    conn = _connect()
    try:
        for tid in (task_id, depends_on_task_id):
            if conn.execute("SELECT 1 FROM tasks WHERE task_id=?", (tid,)).fetchone() is None:
                raise ContractError("unknown_task", f"task {tid!r} does not exist")
        # Reject cycles by walking existing dependencies from the proposed dependency.
        seen = set()
        stack = [depends_on_task_id]
        while stack:
            current = stack.pop()
            if current == task_id:
                raise ContractError("dependency_cycle", "dependency would create a cycle")
            if current in seen:
                continue
            seen.add(current)
            stack.extend(
                r[0] for r in conn.execute(
                    "SELECT depends_on_task_id FROM task_dependencies WHERE task_id=?", (current,)
                ).fetchall()
            )
        conn.execute(
            "INSERT OR IGNORE INTO task_dependencies(task_id,depends_on_task_id,created_utc) "
            "VALUES(?,?,?)",
            (task_id, depends_on_task_id, now_utc()),
        )
        conn.commit()
    finally:
        conn.close()
    return get_task(task_id) or {}


def record_retry(task_id: str, reason: str = "") -> dict:
    conn = _connect()
    try:
        row = conn.execute("SELECT retry_count,max_retries,status FROM tasks WHERE task_id=?",
                           (task_id,)).fetchone()
        if row is None:
            raise ContractError("unknown_task", f"task {task_id!r} does not exist")
        if row["retry_count"] >= row["max_retries"]:
            raise ContractError("retry_limit", "task retry limit reached")
        conn.execute(
            "UPDATE tasks SET retry_count=retry_count+1,last_error=?,updated_utc=? WHERE task_id=?",
            (reason, now_utc(), task_id),
        )
        conn.commit()
    finally:
        conn.close()
    return get_task(task_id) or {}


def verify_task(task_id: str, status: str, detail: str = "") -> dict:
    if status not in VERIFICATION_STATUSES:
        raise ContractError("invalid_verification", f"verification status must be one of {list(VERIFICATION_STATUSES)}")
    conn = _connect()
    try:
        if conn.execute("SELECT 1 FROM tasks WHERE task_id=?", (task_id,)).fetchone() is None:
            raise ContractError("unknown_task", f"task {task_id!r} does not exist")
        conn.execute(
            "UPDATE tasks SET verification_status=?,verification_detail=?,updated_utc=? WHERE task_id=?",
            (status, str(detail)[:4000], now_utc(), task_id),
        )
        conn.commit()
    finally:
        conn.close()
    return get_task(task_id) or {}


def resume(task_id: str) -> dict:
    """Safe resume: never resume while linked tool operations are uncertain."""
    task = get_task(task_id)
    if task is None:
        raise ContractError("unknown_task", f"task {task_id!r} does not exist")
    if task["status"] in ("completed", "cancelled"):
        raise ContractError("task_terminal", "cannot resume a completed or cancelled task")
    try:
        from integration.store import list_operations
        operations = list_operations(task_id=task_id, limit=500)
    except Exception:
        operations = []
    uncertain = [op for op in operations if op["status"] in ("uncertain", "running")]
    if uncertain:
        transition(task_id, "needs_attention", "Resume blocked: uncertain tool outcome exists")
        raise ContractError(
            "uncertain_outcome_blocks_resume",
            "a linked tool operation has an uncertain outcome; inspect it before resuming",
            category="uncertain",
            details={"operation_ids": [op["operation_id"] for op in uncertain]},
        )
    if task["verification_status"] == "uncertain":
        transition(task_id, "needs_attention", "Resume blocked: outcome verification is uncertain")
        raise ContractError(
            "uncertain_verification_blocks_resume",
            "task verification is uncertain; inspect evidence before resuming",
            category="uncertain",
        )
    if task["status"] in ("interrupted", "failed"):
        record_retry(task_id, "safe resume after " + task["status"])
    return transition(task_id, "running", "Resumed from durable checkpoint")


def recover_interrupted() -> int:
    """Mark tasks left running by a previous Core process as interrupted."""
    conn = _connect()
    try:
        rows = conn.execute("SELECT task_id FROM tasks WHERE status='running'").fetchall()
        now = now_utc()
        for row in rows:
            seq = conn.execute(
                "SELECT COALESCE(MAX(sequence),0)+1 FROM task_checkpoints WHERE task_id=?",
                (row[0],),
            ).fetchone()[0]
            conn.execute(
                "UPDATE tasks SET status='interrupted',updated_utc=?,last_error=? WHERE task_id=?",
                (now, "Core process restarted while task was running", row[0]),
            )
            conn.execute(
                "INSERT INTO task_checkpoints(task_id,sequence,state,note,created_utc) VALUES(?,?,?,?,?)",
                (row[0], seq, "interrupted", "Recovered after Core restart; no automatic retry", now),
            )
        conn.commit()
        return len(rows)
    finally:
        conn.close()


def claim(task_id: str, owner: str, lease_seconds: int = 60) -> dict:
    """Lease a task to one worker. A live lease held by another owner is rejected."""
    if not owner:
        raise ContractError("invalid_owner", "a worker owner id is required")
    if not isinstance(lease_seconds, int) or not 5 <= lease_seconds <= 3600:
        raise ContractError("invalid_lease", "lease_seconds must be an integer 5..3600")
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
        if row is None:
            raise ContractError("unknown_task", f"task {task_id!r} does not exist")
        if row["status"] in TERMINAL:
            raise ContractError("task_terminal", "cannot claim a terminal task")
        now = now_utc()
        if (row["lease_owner"] and row["lease_owner"] != owner
                and row["lease_expires_utc"] and row["lease_expires_utc"] > now):
            raise ContractError("task_leased",
                                f"task is leased by another worker until {row['lease_expires_utc']}")
        expires = _plus_seconds(now, lease_seconds)
        conn.execute(
            "UPDATE tasks SET lease_owner=?,lease_expires_utc=?,heartbeat_utc=?,updated_utc=? "
            "WHERE task_id=?",
            (owner, expires, now, now, task_id),
        )
        conn.commit()
    finally:
        conn.close()
    if get_task(task_id)["status"] != "running":
        return transition(task_id, "running", f"Claimed by worker {owner}")
    return get_task(task_id) or {}


def heartbeat(task_id: str, owner: str, lease_seconds: int = 60) -> dict:
    conn = _connect()
    try:
        row = conn.execute("SELECT lease_owner,status FROM tasks WHERE task_id=?",
                           (task_id,)).fetchone()
        if row is None:
            raise ContractError("unknown_task", f"task {task_id!r} does not exist")
        if row["lease_owner"] != owner:
            raise ContractError("lease_owner_mismatch", "worker does not hold this task lease")
        now = now_utc()
        conn.execute(
            "UPDATE tasks SET heartbeat_utc=?,lease_expires_utc=?,updated_utc=? WHERE task_id=?",
            (now, _plus_seconds(now, lease_seconds), now, task_id),
        )
        conn.commit()
    finally:
        conn.close()
    return get_task(task_id) or {}


def release_lease(task_id: str, owner: str) -> None:
    conn = _connect()
    try:
        conn.execute(
            "UPDATE tasks SET lease_owner=NULL,lease_expires_utc=NULL WHERE task_id=? AND lease_owner=?",
            (task_id, owner),
        )
        conn.commit()
    finally:
        conn.close()


def reclaim_stale_leases() -> int:
    """Tasks whose lease expired while running are marked interrupted (never auto-retried)."""
    conn = _connect()
    try:
        now = now_utc()
        rows = conn.execute(
            "SELECT task_id FROM tasks WHERE status='running' AND lease_expires_utc IS NOT NULL "
            "AND lease_expires_utc < ?", (now,),
        ).fetchall()
        for row in rows:
            seq = conn.execute(
                "SELECT COALESCE(MAX(sequence),0)+1 FROM task_checkpoints WHERE task_id=?",
                (row[0],),
            ).fetchone()[0]
            conn.execute(
                "UPDATE tasks SET status='interrupted',lease_owner=NULL,lease_expires_utc=NULL,"
                "updated_utc=?,last_error=? WHERE task_id=?",
                (now, "Worker lease expired", row[0]),
            )
            conn.execute(
                "INSERT INTO task_checkpoints(task_id,sequence,state,note,created_utc) "
                "VALUES(?,?,?,?,?)",
                (row[0], seq, "interrupted", "Lease expired; recovered without automatic retry", now),
            )
        conn.commit()
        return len(rows)
    finally:
        conn.close()


def completed_step_index(task_id: str) -> int:
    """Highest completed step index + 1, so a resumed worker continues where it stopped."""
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT data_json FROM task_checkpoints WHERE task_id=? AND state='step_done' "
            "ORDER BY sequence", (task_id,),
        ).fetchall()
        best = -1
        for row in rows:
            try:
                index = int(json.loads(row[0] or "{}").get("index", -1))
            except (ValueError, TypeError):
                continue
            best = max(best, index)
        return best + 1
    finally:
        conn.close()


def interrupt(task_id: str, note: str = "") -> dict:
    """Interrupt a task (used by task_control / cancel). Terminal tasks are rejected."""
    return transition(task_id, "cancelled", note or "Interrupted by client")


def _plus_seconds(iso_utc: str, seconds: int) -> str:
    base = datetime.fromisoformat(iso_utc)
    return (base + timedelta(seconds=int(seconds))).isoformat(timespec="seconds")


def stats() -> dict:
    conn = _connect()
    try:
        by_status = {
            row[0]: row[1] for row in conn.execute(
                "SELECT status,COUNT(*) FROM tasks GROUP BY status ORDER BY status"
            ).fetchall()
        }
        total = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        verified = conn.execute(
            "SELECT COUNT(*) FROM tasks WHERE verification_status='verified'"
        ).fetchone()[0]
        return {"total": total, "verified": verified, "by_status": by_status}
    finally:
        conn.close()
