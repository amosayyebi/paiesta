"""SQLite state for client sessions, tool operations and local trust tokens."""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import pathlib
import secrets
import sqlite3
import threading

from .contracts import CONTRACT_VERSION, ContractError, new_id, now_utc, valid_id

SCHEMA_VERSION = 2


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
    return pathlib.Path(os.environ.get("PAIESTA_CORE_DB", str(data_dir() / "core.sqlite")))


def token_path() -> pathlib.Path:
    return pathlib.Path(os.environ.get("PAIESTA_CORE_TOKEN_FILE", str(data_dir() / "core-token")))


def ensure_token() -> str:
    path = token_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        token = path.read_text(encoding="utf-8").strip()
        if token:
            return token
    except OSError:
        pass
    token = secrets.token_urlsafe(32)
    path.write_text(token + "\n", encoding="utf-8")
    return token


def verify_token(value: str) -> bool:
    if not value:
        return False
    expected = ensure_token()
    return secrets.compare_digest(str(value), expected)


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
        CREATE TABLE IF NOT EXISTS clients (
            client_id TEXT PRIMARY KEY,
            adapter_id TEXT NOT NULL,
            name TEXT NOT NULL DEFAULT '',
            version TEXT NOT NULL DEFAULT '',
            contract_version TEXT NOT NULL,
            capabilities_json TEXT NOT NULL DEFAULT '{}',
            connected INTEGER NOT NULL DEFAULT 1,
            created_utc TEXT NOT NULL,
            last_seen_utc TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sessions (
            session_id TEXT PRIMARY KEY,
            client_id TEXT NOT NULL,
            tool_profile TEXT NOT NULL DEFAULT 'memory-documents',
            recall_budget INTEGER NOT NULL DEFAULT 600,
            policy_json TEXT NOT NULL DEFAULT '{}',
            created_utc TEXT NOT NULL,
            last_seen_utc TEXT NOT NULL,
            closed_utc TEXT,
            FOREIGN KEY(client_id) REFERENCES clients(client_id)
        );
        CREATE TABLE IF NOT EXISTS tool_operations (
            operation_id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL,
            correlation_id TEXT NOT NULL,
            task_id TEXT,
            tool TEXT NOT NULL,
            module TEXT NOT NULL,
            args_digest TEXT NOT NULL,
            request_digest TEXT NOT NULL,
            idempotency_key TEXT,
            status TEXT NOT NULL,
            started_utc TEXT NOT NULL,
            finished_utc TEXT,
            duration_ms INTEGER,
            error_code TEXT,
            error_category TEXT,
            result_json TEXT,
            verification_json TEXT,
            verified INTEGER NOT NULL DEFAULT 0
        );
        CREATE UNIQUE INDEX IF NOT EXISTS idx_tool_idempotency
            ON tool_operations(session_id, idempotency_key)
            WHERE idempotency_key IS NOT NULL AND idempotency_key != '';
        CREATE INDEX IF NOT EXISTS idx_tool_session ON tool_operations(session_id, started_utc);
        CREATE TABLE IF NOT EXISTS cancel_requests (
            correlation_id TEXT PRIMARY KEY,
            reason TEXT NOT NULL DEFAULT '',
            requested_utc TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS approvals (
            approval_id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL,
            correlation_id TEXT NOT NULL,
            tool TEXT NOT NULL,
            args_digest TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            reason TEXT NOT NULL DEFAULT '',
            requested_utc TEXT NOT NULL,
            decided_utc TEXT,
            decided_by TEXT NOT NULL DEFAULT ''
        );
        CREATE INDEX IF NOT EXISTS idx_approvals_session ON approvals(session_id, status);
        CREATE TABLE IF NOT EXISTS operation_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            operation_id TEXT NOT NULL,
            attempt INTEGER NOT NULL,
            outcome TEXT NOT NULL,
            error_code TEXT,
            error_category TEXT,
            delay_ms INTEGER NOT NULL DEFAULT 0,
            started_utc TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_attempts_operation ON operation_attempts(operation_id, attempt);
        CREATE TABLE IF NOT EXISTS schema_version (
            component TEXT PRIMARY KEY,
            version INTEGER NOT NULL,
            updated_utc TEXT NOT NULL
        );
        """
    )
    row = conn.execute("SELECT version FROM schema_version WHERE component='core_integration'").fetchone()
    if row is None:
        conn.execute(
            "INSERT INTO schema_version(component,version,updated_utc) VALUES('core_integration',?,?)",
            (SCHEMA_VERSION, now_utc()),
        )
    elif int(row["version"]) < SCHEMA_VERSION:
        conn.execute(
            "UPDATE schema_version SET version=?,updated_utc=? WHERE component='core_integration'",
            (SCHEMA_VERSION, now_utc()),
        )
    conn.commit()


_CANCEL_EVENTS: dict[str, threading.Event] = {}
_CANCEL_LOCK = threading.Lock()


def cancel_event_for(correlation_id: str) -> threading.Event:
    """In-process cancellation token for one correlation id (shared by threads)."""
    with _CANCEL_LOCK:
        event = _CANCEL_EVENTS.get(correlation_id)
        if event is None:
            event = threading.Event()
            _CANCEL_EVENTS[correlation_id] = event
        return event


def clear_cancel_event(correlation_id: str) -> None:
    with _CANCEL_LOCK:
        _CANCEL_EVENTS.pop(correlation_id, None)


def request_cancel(correlation_id: str, reason: str = "") -> bool:
    """Record a cancellation request and wake any in-process waiter."""
    if not correlation_id:
        raise ContractError("invalid_correlation_id", "correlation_id is required")
    conn = _connect()
    try:
        conn.execute(
            "INSERT INTO cancel_requests(correlation_id,reason,requested_utc) VALUES(?,?,?) "
            "ON CONFLICT(correlation_id) DO UPDATE SET reason=excluded.reason",
            (correlation_id, str(reason)[:500], now_utc()),
        )
        conn.commit()
    finally:
        conn.close()
    with _CANCEL_LOCK:
        event = _CANCEL_EVENTS.get(correlation_id)
        if event is not None:
            event.set()
    return True


def is_cancelled(correlation_id: str) -> bool:
    if not correlation_id:
        return False
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT 1 FROM cancel_requests WHERE correlation_id=?", (correlation_id,)
        ).fetchone()
        return row is not None
    finally:
        conn.close()


def clear_cancel_request(correlation_id: str) -> None:
    conn = _connect()
    try:
        conn.execute("DELETE FROM cancel_requests WHERE correlation_id=?", (correlation_id,))
        conn.commit()
    finally:
        conn.close()
    clear_cancel_event(correlation_id)


def create_approval(session_id: str, correlation_id: str, tool: str, args_digest: str,
                    reason: str = "") -> dict:
    """Create (or return) the pending approval for one exact tool request."""
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT * FROM approvals WHERE session_id=? AND correlation_id=? AND tool=? AND args_digest=?",
            (session_id, correlation_id, tool, args_digest),
        ).fetchone()
        if row is not None:
            return dict(row)
        approval_id = new_id("apr-")
        conn.execute(
            "INSERT INTO approvals(approval_id,session_id,correlation_id,tool,args_digest,status,"
            "reason,requested_utc) VALUES(?,?,?,?,?,'pending',?,?)",
            (approval_id, session_id, correlation_id, tool, args_digest, str(reason)[:500], now_utc()),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM approvals WHERE approval_id=?", (approval_id,)).fetchone()
        return dict(row)
    finally:
        conn.close()


def get_approval(approval_id: str) -> dict | None:
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM approvals WHERE approval_id=?", (approval_id,)).fetchone()
        return dict(row) if row is not None else None
    finally:
        conn.close()


def decide_approval(approval_id: str, decision: str, decided_by: str = "") -> dict:
    if decision not in ("approved", "rejected"):
        raise ContractError("invalid_decision", "decision must be 'approved' or 'rejected'")
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM approvals WHERE approval_id=?", (approval_id,)).fetchone()
        if row is None:
            raise ContractError("unknown_approval", f"approval {approval_id!r} does not exist")
        if row["status"] != "pending":
            raise ContractError("approval_already_decided",
                                f"approval {approval_id!r} is already {row['status']}")
        conn.execute(
            "UPDATE approvals SET status=?,decided_utc=?,decided_by=? WHERE approval_id=?",
            (decision, now_utc(), str(decided_by)[:200], approval_id),
        )
        conn.commit()
        return dict(conn.execute("SELECT * FROM approvals WHERE approval_id=?", (approval_id,)).fetchone())
    finally:
        conn.close()


def list_approvals(status: str = "", session_id: str = "", limit: int = 100) -> list[dict]:
    conn = _connect()
    try:
        sql = "SELECT * FROM approvals WHERE 1=1"
        params: list = []
        if status:
            sql += " AND status=?"
            params.append(status)
        if session_id:
            sql += " AND session_id=?"
            params.append(session_id)
        sql += " ORDER BY requested_utc DESC LIMIT ?"
        params.append(max(1, min(int(limit), 500)))
        return [dict(row) for row in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def record_attempt(operation_id: str, attempt: int, outcome: str, error_code: str | None = None,
                   error_category: str | None = None, delay_ms: int = 0) -> None:
    conn = _connect()
    try:
        conn.execute(
            "INSERT INTO operation_attempts(operation_id,attempt,outcome,error_code,error_category,"
            "delay_ms,started_utc) VALUES(?,?,?,?,?,?,?)",
            (operation_id, int(attempt), outcome, error_code, error_category, int(delay_ms), now_utc()),
        )
        conn.commit()
    finally:
        conn.close()


def list_attempts(operation_id: str) -> list[dict]:
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT attempt,outcome,error_code,error_category,delay_ms,started_utc "
            "FROM operation_attempts WHERE operation_id=? ORDER BY attempt", (operation_id,)
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def _dump(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _row(row: sqlite3.Row | None) -> dict | None:
    return dict(row) if row is not None else None


def register_client(client_id: str, adapter_id: str, name: str = "", version: str = "",
                    contract_version: str = CONTRACT_VERSION, capabilities=None) -> dict:
    if not valid_id(client_id) or not valid_id(adapter_id):
        raise ContractError("invalid_client", "client_id and adapter_id must be valid identifiers")
    now = now_utc()
    conn = _connect()
    try:
        conn.execute(
            "INSERT INTO clients(client_id,adapter_id,name,version,contract_version,capabilities_json,"
            "connected,created_utc,last_seen_utc) VALUES(?,?,?,?,?,?,1,?,?) "
            "ON CONFLICT(client_id) DO UPDATE SET adapter_id=excluded.adapter_id,name=excluded.name,"
            "version=excluded.version,contract_version=excluded.contract_version,"
            "capabilities_json=excluded.capabilities_json,connected=1,last_seen_utc=excluded.last_seen_utc",
            (client_id, adapter_id, name, version, contract_version, _dump(capabilities or {}), now, now),
        )
        conn.commit()
        return get_client(client_id) or {}
    finally:
        conn.close()


def get_client(client_id: str) -> dict | None:
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM clients WHERE client_id=?", (client_id,)).fetchone()
        if row is None:
            return None
        out = dict(row)
        out["capabilities"] = json.loads(out.pop("capabilities_json") or "{}")
        out["connected"] = bool(out["connected"])
        return out
    finally:
        conn.close()


def create_session(client_id: str, tool_profile: str = "memory-documents",
                   recall_budget: int = 600, policy=None) -> dict:
    client = get_client(client_id)
    if client is None:
        raise ContractError("unknown_client", f"client {client_id!r} is not registered")
    if not client["connected"]:
        raise ContractError("client_disconnected", f"client {client_id!r} is disconnected")
    from .contracts import TOOL_PROFILES

    if tool_profile not in TOOL_PROFILES:
        raise ContractError("invalid_tool_profile", f"tool_profile must be one of {list(TOOL_PROFILES)}")
    if not isinstance(recall_budget, int) or not 100 <= recall_budget <= 600:
        raise ContractError("invalid_recall_budget", "recall_budget must be an integer 100..600")
    session_id = new_id("s-")
    now = now_utc()
    conn = _connect()
    try:
        conn.execute(
            "INSERT INTO sessions(session_id,client_id,tool_profile,recall_budget,policy_json,"
            "created_utc,last_seen_utc) VALUES(?,?,?,?,?,?,?)",
            (session_id, client_id, tool_profile, recall_budget, _dump(policy or {}), now, now),
        )
        conn.commit()
    finally:
        conn.close()
    return get_session(session_id) or {}


def get_session(session_id: str) -> dict | None:
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM sessions WHERE session_id=?", (session_id,)).fetchone()
        if row is None:
            return None
        out = dict(row)
        out["policy"] = json.loads(out.pop("policy_json") or "{}")
        out["closed"] = out["closed_utc"] is not None
        return out
    finally:
        conn.close()


def touch_session(session_id: str) -> None:
    conn = _connect()
    try:
        conn.execute("UPDATE sessions SET last_seen_utc=? WHERE session_id=?", (now_utc(), session_id))
        conn.commit()
    finally:
        conn.close()


def close_session(session_id: str) -> dict | None:
    conn = _connect()
    try:
        row = conn.execute("SELECT session_id FROM sessions WHERE session_id=?", (session_id,)).fetchone()
        if row is None:
            return None
        conn.execute(
            "UPDATE sessions SET closed_utc=?,last_seen_utc=? WHERE session_id=?",
            (now_utc(), now_utc(), session_id),
        )
        conn.commit()
    finally:
        conn.close()
    return get_session(session_id)


def list_sessions(client_id: str = "", include_closed: bool = False) -> list[dict]:
    conn = _connect()
    try:
        sql = "SELECT * FROM sessions WHERE 1=1"
        params: list = []
        if client_id:
            sql += " AND client_id=?"
            params.append(client_id)
        if not include_closed:
            sql += " AND closed_utc IS NULL"
        sql += " ORDER BY created_utc DESC"
        out = []
        for row in conn.execute(sql, params).fetchall():
            item = dict(row)
            item["policy"] = json.loads(item.pop("policy_json") or "{}")
            item["closed"] = item["closed_utc"] is not None
            out.append(item)
        return out
    finally:
        conn.close()


def digest(value) -> str:
    raw = value if isinstance(value, str) else _dump(value)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def find_idempotent_operation(session_id: str, key: str) -> dict | None:
    if not key:
        return None
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT * FROM tool_operations WHERE session_id=? AND idempotency_key=?",
            (session_id, key),
        ).fetchone()
        return _decode_operation(row)
    finally:
        conn.close()


def begin_operation(session_id: str, correlation_id: str, tool: str, module: str, arguments,
                    idempotency_key: str = "", task_id: str | None = None) -> dict:
    if not valid_id(session_id):
        raise ContractError("invalid_session", "session_id is not valid")
    if not valid_id(correlation_id):
        raise ContractError("invalid_correlation_id", "correlation_id is not valid")
    operation_id = new_id("op-")
    args_digest = digest(arguments)
    request_digest = digest({"tool": tool, "arguments": arguments})
    now = now_utc()
    conn = _connect()
    try:
        conn.execute(
            "INSERT INTO tool_operations(operation_id,session_id,correlation_id,task_id,tool,module,"
            "args_digest,request_digest,idempotency_key,status,started_utc) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (operation_id, session_id, correlation_id, task_id, tool, module, args_digest, request_digest,
             idempotency_key or None, "running", now),
        )
        conn.commit()
    finally:
        conn.close()
    return {
        "operation_id": operation_id,
        "session_id": session_id,
        "correlation_id": correlation_id,
        "task_id": task_id,
        "tool": tool,
        "module": module,
        "args_digest": args_digest,
        "request_digest": request_digest,
        "idempotency_key": idempotency_key or None,
        "status": "running",
        "started_utc": now,
    }


def finish_operation(operation_id: str, status: str, duration_ms: int, result=None,
                     error_code: str | None = None, error_category: str | None = None,
                     verification=None, verified: bool = False) -> dict | None:
    conn = _connect()
    try:
        conn.execute(
            "UPDATE tool_operations SET status=?,finished_utc=?,duration_ms=?,error_code=?,"
            "error_category=?,result_json=?,verification_json=?,verified=? WHERE operation_id=?",
            (
                status, now_utc(), int(duration_ms), error_code, error_category,
                _dump(result) if result is not None else None,
                _dump(verification) if verification is not None else None,
                1 if verified else 0, operation_id,
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM tool_operations WHERE operation_id=?", (operation_id,)).fetchone()
        return _decode_operation(row)
    finally:
        conn.close()


def get_operation(operation_id: str) -> dict | None:
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM tool_operations WHERE operation_id=?", (operation_id,)).fetchone()
        return _decode_operation(row)
    finally:
        conn.close()


def list_operations(session_id: str = "", task_id: str = "", limit: int = 100) -> list[dict]:
    conn = _connect()
    try:
        sql = "SELECT * FROM tool_operations WHERE 1=1"
        params: list = []
        if session_id:
            sql += " AND session_id=?"
            params.append(session_id)
        if task_id:
            sql += " AND task_id=?"
            params.append(task_id)
        sql += " ORDER BY started_utc DESC LIMIT ?"
        params.append(max(1, min(int(limit), 500)))
        return [_decode_operation(row) for row in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def _decode_operation(row: sqlite3.Row | None) -> dict | None:
    if row is None:
        return None
    out = dict(row)
    out["result"] = json.loads(out.pop("result_json")) if out.get("result_json") else None
    out["verification"] = (
        json.loads(out.pop("verification_json")) if out.get("verification_json") else None
    )
    out["verified"] = bool(out["verified"])
    return out


def mark_interrupted_operations() -> int:
    """On service restart, running operations become uncertain and are not retried."""
    conn = _connect()
    try:
        cur = conn.execute(
            "UPDATE tool_operations SET status='uncertain',finished_utc=?,error_code='interrupted',"
            "error_category='uncertain' WHERE status='running'",
            (now_utc(),),
        )
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()


@contextlib.contextmanager
def connection():
    conn = _connect()
    try:
        yield conn
    finally:
        conn.close()
