"""Tool execution governance: profiles, IDs, timeouts, idempotency and verification."""
from __future__ import annotations

import json
import pathlib
import random
import re
import sqlite3
import time
import zipfile

from . import mcp_bridge, store
from .contracts import ContractError, new_id, standard_error

HIGH_IMPACT = {
    "write_text", "create_docx", "create_xlsx", "create_pptx", "create_pdf",
    "task_create", "memory_add", "memory_update", "skill_save",
    "home_write_text", "documents_write_text", "documents_create_word_pdf",
    "docx_to_pdf", "home_copy_file", "documents_publish_output",
}

# Tools that may not run without a recorded user approval when the session policy asks for it.
APPROVAL_REQUIRED = HIGH_IMPACT


def _root() -> pathlib.Path:
    return mcp_bridge.root_dir()


def _result_path(payload: dict) -> pathlib.Path | None:
    text = (payload.get("text") or "").strip()
    if not text:
        return None
    if text.startswith("{"):
        try:
            data = json.loads(text)
            text = str(data.get("path") or data.get("file") or "")
        except ValueError:
            pass
    if not text:
        return None
    path = pathlib.Path(text)
    if not path.is_absolute():
        path = _root() / path
    return path


def _verify_file(payload: dict, *, zip_required: bool = False, pdf: bool = False,
                 expected_text: str | None = None) -> tuple[bool, dict]:
    path = _result_path(payload)
    if path is None or not path.is_file():
        return False, {"method": "file_exists", "path": str(path) if path else None,
                       "detail": "reported output file does not exist"}
    size = path.stat().st_size
    if size <= 0:
        return False, {"method": "file_exists", "path": str(path), "detail": "output file is empty"}
    if expected_text is not None:
        try:
            actual = path.read_text(encoding="utf-8")
        except OSError as exc:
            return False, {"method": "file_reopen", "path": str(path), "detail": str(exc)}
        if actual != expected_text:
            return False, {"method": "file_reopen", "path": str(path),
                           "detail": "reopened text does not match written text"}
    if zip_required:
        try:
            with zipfile.ZipFile(path) as archive:
                names = archive.namelist()
        except (OSError, zipfile.BadZipFile) as exc:
            return False, {"method": "ooxml_reopen", "path": str(path), "detail": str(exc)}
        if not any(name.startswith("word/") or name.startswith("xl/") or name.startswith("ppt/")
                   for name in names):
            return False, {"method": "ooxml_reopen", "path": str(path),
                           "detail": "archive has no Office document parts"}
    if pdf:
        try:
            head = path.read_bytes()[:5]
        except OSError as exc:
            return False, {"method": "pdf_reopen", "path": str(path), "detail": str(exc)}
        if head != b"%PDF-":
            return False, {"method": "pdf_reopen", "path": str(path), "detail": "missing PDF header"}
    return True, {"method": "file_reopen", "path": str(path), "bytes": size}


def _verify_scheduler_task(payload: dict) -> tuple[bool, dict]:
    try:
        data = json.loads(payload.get("text") or "{}")
        task_id = data.get("id")
    except ValueError:
        task_id = None
    if not task_id:
        return False, {"method": "scheduler_row", "detail": "task_create did not return an id"}
    db = _root() / "data" / "qad.sqlite"
    try:
        with sqlite3.connect(str(db), timeout=10) as conn:
            row = conn.execute("SELECT id,state FROM scheduler_tasks WHERE id=?", (task_id,)).fetchone()
    except sqlite3.Error as exc:
        return False, {"method": "scheduler_row", "detail": str(exc)}
    if row is None:
        return False, {"method": "scheduler_row", "task_id": task_id, "detail": "task row not found"}
    return True, {"method": "scheduler_row", "task_id": task_id, "state": row[1]}


def _verify_memory(payload: dict, arguments: dict) -> tuple[bool, dict]:
    text = payload.get("text") or ""
    memory_id = None
    match = re.search(r"id=(\d+)", text)
    if match:
        memory_id = int(match.group(1))
    elif text.startswith("{"):
        try:
            memory_id = int(json.loads(text).get("id"))
        except (ValueError, TypeError):
            memory_id = None
    if memory_id is None:
        return False, {"method": "qad_row", "detail": "memory operation did not return an id"}
    db = _root() / "data" / "qad.sqlite"
    try:
        with sqlite3.connect(str(db), timeout=10) as conn:
            row = conn.execute("SELECT id,subject,status FROM memories WHERE id=?", (memory_id,)).fetchone()
    except sqlite3.Error as exc:
        return False, {"method": "qad_row", "detail": str(exc)}
    if row is None or row[2] != "active":
        return False, {"method": "qad_row", "memory_id": memory_id, "detail": "active memory row not found"}
    return True, {"method": "qad_row", "memory_id": memory_id, "subject": row[1], "status": row[2]}


def _verify_skill(payload: dict) -> tuple[bool, dict]:
    try:
        skill_id = int(json.loads(payload.get("text") or "{}").get("id"))
    except (ValueError, TypeError):
        return False, {"method": "skillbook_row", "detail": "skill_save did not return an id"}
    db = _root() / "data" / "skillbook.sqlite"
    try:
        with sqlite3.connect(str(db), timeout=10) as conn:
            row = conn.execute("SELECT id,name,status FROM skills WHERE id=?", (skill_id,)).fetchone()
    except sqlite3.Error as exc:
        return False, {"method": "skillbook_row", "detail": str(exc)}
    if row is None:
        return False, {"method": "skillbook_row", "skill_id": skill_id, "detail": "skill row not found"}
    return True, {"method": "skillbook_row", "skill_id": skill_id, "name": row[1], "status": row[2]}


def _payload_path(payload: dict) -> str:
    text = (payload.get("text") or "").strip()
    if not text:
        return ""
    if text.startswith("{"):
        try:
            data = json.loads(text)
        except ValueError:
            return ""
        for key in ("path", "docx", "pdf", "output", "file", "destination"):
            value = data.get(key)
            if value:
                return str(value)
        return ""
    return text


def _verify_payload_file(payload: dict, *, pdf: bool = False, expected_text: str | None = None):
    path = _payload_path(payload)
    if not path:
        return False, {"method": "payload_path", "detail": "tool did not report an output path"}
    return _verify_file({"text": path}, pdf=pdf, expected_text=expected_text)


def _verify_word_pdf(payload: dict):
    text = (payload.get("text") or "").strip()
    try:
        data = json.loads(text)
    except ValueError:
        return False, {"method": "word_pdf", "detail": "documents_create_word_pdf did not return JSON"}
    if not data.get("ok"):
        return False, {"method": "word_pdf", "detail": "tool did not report ok=true"}
    ok_docx, detail_docx = _verify_file({"text": str(data.get("docx") or "")}, zip_required=True)
    if not ok_docx:
        return False, {"method": "word_pdf_docx", **detail_docx}
    ok_pdf, detail_pdf = _verify_file({"text": str(data.get("pdf") or "")}, pdf=True)
    if not ok_pdf:
        return False, {"method": "word_pdf_pdf", **detail_pdf}
    return True, {"method": "word_pdf", "docx": str(data.get("docx") or ""),
                  "pdf": str(data.get("pdf") or "")}


def verify_result(tool: str, arguments: dict, payload: dict) -> dict:
    """Return verification evidence for high-impact operations."""
    if tool not in HIGH_IMPACT:
        return {"required": False, "verified": True, "method": "not_required"}
    if tool == "write_text":
        ok, detail = _verify_file(payload, expected_text=arguments.get("text"))
    elif tool in ("create_docx", "create_xlsx", "create_pptx"):
        ok, detail = _verify_file(payload, zip_required=True)
    elif tool == "create_pdf":
        ok, detail = _verify_file(payload, pdf=True)
    elif tool == "task_create":
        ok, detail = _verify_scheduler_task(payload)
    elif tool in ("memory_add", "memory_update"):
        ok, detail = _verify_memory(payload, arguments)
    elif tool == "skill_save":
        ok, detail = _verify_skill(payload)
    elif tool in ("home_write_text", "documents_write_text"):
        ok, detail = _verify_payload_file(payload, expected_text=arguments.get("text"))
    elif tool in ("home_copy_file", "documents_publish_output"):
        ok, detail = _verify_payload_file(payload)
    elif tool == "documents_create_word_pdf":
        ok, detail = _verify_word_pdf(payload)
    elif tool == "docx_to_pdf":
        ok, detail = _verify_payload_file(payload, pdf=True)
    else:
        ok, detail = False, {"method": "unknown", "detail": "no verifier registered"}
    return {"required": True, "verified": bool(ok), **detail}


def _replay(operation: dict) -> dict:
    if operation["status"] == "success" and operation.get("verified"):
        result = operation.get("result") or {}
        return {
            "ok": True,
            "status": "success",
            "operation_id": operation["operation_id"],
            "correlation_id": operation["correlation_id"],
            "tool": operation["tool"],
            "idempotent_replay": True,
            "result": result,
            "verification": operation.get("verification"),
        }
    category = operation.get("error_category") or (
        "uncertain" if operation["status"] in ("running", "uncertain") else "permanent"
    )
    response = standard_error(
        operation.get("error_code") or ("uncertain_outcome" if category == "uncertain" else "prior_failure"),
        category,
        "This idempotency key already has an execution record; inspect it instead of retrying blindly.",
        details={"operation_id": operation["operation_id"], "prior_status": operation["status"]},
        retryable=False,
    )
    response["operation_id"] = operation["operation_id"]
    response["correlation_id"] = operation["correlation_id"]
    response["idempotent_replay"] = True
    return response


def _approval_required(session: dict, tool: str) -> bool:
    if tool not in APPROVAL_REQUIRED:
        return False
    policy = session.get("policy") or {}
    if policy.get("require_approval"):
        return True
    required_for = policy.get("approval_required_for") or []
    return "side_effects" in required_for or "external_submission" in required_for


def _check_approval(session: dict, tool: str, arguments: dict, correlation_id: str,
                    approval_id: str) -> None:
    args_digest = store.digest(arguments)
    if approval_id:
        approval = store.get_approval(approval_id)
        if approval is None:
            raise ContractError("unknown_approval", f"approval {approval_id!r} does not exist")
        if (approval["session_id"] != session["session_id"] or approval["tool"] != tool
                or approval["args_digest"] != args_digest):
            raise ContractError("approval_mismatch",
                                "approval does not match this session, tool and arguments")
        if approval["status"] == "rejected":
            raise ContractError("approval_rejected", "the user rejected this operation",
                                details={"approval_id": approval_id})
        if approval["status"] != "approved":
            raise ContractError("approval_required", "operation is waiting for user approval",
                                details={"approval_id": approval_id})
        return
    pending = store.create_approval(session["session_id"], correlation_id, tool, args_digest)
    raise ContractError(
        "approval_required",
        f"tool {tool!r} requires explicit user approval before it can run",
        details={"approval_id": pending["approval_id"], "tool": tool},
    )


def execute(session_id: str, tool: str, arguments: dict | None = None, *,
            correlation_id: str | None = None, idempotency_key: str = "",
            timeout_seconds: float = 30.0, task_id: str | None = None,
            max_attempts: int = 1, backoff_base_seconds: float = 0.5,
            approval_id: str = "", cancel_event=None) -> dict:
    """Execute one tool under the session's profile, approvals, cancellation and retry policy."""
    session = store.get_session(session_id)
    if session is None:
        raise ContractError("unknown_session", f"session {session_id!r} does not exist")
    if session.get("closed"):
        raise ContractError("session_closed", f"session {session_id!r} is closed")
    client = store.get_client(session["client_id"])
    if client is None or not client.get("connected"):
        raise ContractError("client_disconnected", "the session's client is disconnected")
    arguments = arguments or {}
    if not isinstance(arguments, dict):
        raise ContractError("invalid_arguments", "tool arguments must be an object")
    correlation_id = correlation_id or new_id("corr-")
    if not isinstance(timeout_seconds, (int, float)) or not 0.1 <= float(timeout_seconds) <= 300:
        raise ContractError("invalid_timeout", "timeout_seconds must be between 0.1 and 300")
    if not isinstance(max_attempts, int) or not 1 <= max_attempts <= 5:
        raise ContractError("invalid_attempts", "max_attempts must be an integer 1..5")
    if not isinstance(backoff_base_seconds, (int, float)) or not 0 <= float(backoff_base_seconds) <= 30:
        raise ContractError("invalid_backoff", "backoff_base_seconds must be between 0 and 30")
    module = mcp_bridge.module_for_tool(tool)
    if module is None:
        raise ContractError("unknown_tool", f"tool {tool!r} is not in the module catalog")

    existing = store.find_idempotent_operation(session_id, idempotency_key)
    if existing is not None:
        return _replay(existing)

    if cancel_event is None:
        cancel_event = store.cancel_event_for(correlation_id)
    if store.is_cancelled(correlation_id) or cancel_event.is_set():
        store.clear_cancel_event(correlation_id)
        raise ContractError("cancelled", f"tool {tool!r} was cancelled before execution",
                            category="permanent", details={"tool": tool})

    if _approval_required(session, tool):
        try:
            _check_approval(session, tool, arguments, correlation_id, approval_id)
        except ContractError:
            store.clear_cancel_event(correlation_id)
            raise

    operation = store.begin_operation(
        session_id, correlation_id, tool, module, arguments, idempotency_key, task_id
    )
    started = time.monotonic()
    attempt = 0
    try:
        while attempt < int(max_attempts):
            attempt += 1
            if store.is_cancelled(correlation_id) or cancel_event.is_set():
                raise ContractError("cancelled", f"tool {tool!r} was cancelled",
                                    category="permanent", details={"tool": tool})
            try:
                payload = mcp_bridge.call_tool(
                    tool, arguments, profile=session["tool_profile"],
                    timeout_seconds=float(timeout_seconds), cancel_event=cancel_event,
                )
                verification = verify_result(tool, arguments, payload)
                duration_ms = round((time.monotonic() - started) * 1000)
                if verification["required"] and not verification["verified"]:
                    store.record_attempt(operation["operation_id"], attempt, "verification_failed",
                                         "verification_failed", "uncertain", 0)
                    result = standard_error(
                        "verification_failed",
                        "uncertain",
                        f"tool {tool!r} returned success, but post-execution verification failed",
                        details={"verification": verification},
                        retryable=False,
                    )
                    store.finish_operation(
                        operation["operation_id"], "uncertain", duration_ms, payload,
                        "verification_failed", "uncertain", verification, False,
                    )
                    result.update(operation_id=operation["operation_id"],
                                  correlation_id=correlation_id, tool=tool,
                                  verification=verification, attempts=attempt)
                    return result
                store.record_attempt(operation["operation_id"], attempt, "success", None, None, 0)
                store.finish_operation(
                    operation["operation_id"], "success", duration_ms, payload,
                    verification=verification, verified=True,
                )
                store.touch_session(session_id)
                if task_id:
                    try:
                        from tasks.store import link_operation
                        link_operation(task_id, operation["operation_id"], correlation_id)
                    except Exception:
                        pass
                return {
                    "ok": True,
                    "status": "success",
                    "operation_id": operation["operation_id"],
                    "correlation_id": correlation_id,
                    "tool": tool,
                    "idempotent_replay": False,
                    "attempts": attempt,
                    "result": payload,
                    "verification": verification,
                }
            except ContractError as exc:
                retryable = exc.category == "recoverable" and attempt < int(max_attempts)
                if retryable:
                    delay = float(backoff_base_seconds) * (2 ** (attempt - 1))
                    delay = delay * (0.5 + random.random() * 0.5)
                    store.record_attempt(operation["operation_id"], attempt, "retry",
                                         exc.code, exc.category, int(delay * 1000))
                    time.sleep(delay)
                    continue
                duration_ms = round((time.monotonic() - started) * 1000)
                status = ("cancelled" if exc.code == "cancelled"
                          else "uncertain" if exc.category == "uncertain" else "failed")
                store.record_attempt(operation["operation_id"], attempt, status,
                                     exc.code, exc.category, 0)
                store.finish_operation(
                    operation["operation_id"], status, duration_ms, None,
                    exc.code, exc.category, None, False,
                )
                response = exc.as_dict()
                response.update(operation_id=operation["operation_id"],
                                correlation_id=correlation_id, tool=tool, attempts=attempt)
                return response
        raise ContractError("retry_exhausted", "retry attempts exhausted")
    except ContractError as exc:
        duration_ms = round((time.monotonic() - started) * 1000)
        status = ("cancelled" if exc.code == "cancelled"
                  else "uncertain" if exc.category == "uncertain" else "failed")
        store.finish_operation(
            operation["operation_id"], status, duration_ms, None,
            exc.code, exc.category, None, False,
        )
        response = exc.as_dict()
        response.update(operation_id=operation["operation_id"],
                        correlation_id=correlation_id, tool=tool, attempts=attempt)
        return response
    except Exception as exc:  # defensive: never leave a running row on an unexpected bug
        duration_ms = round((time.monotonic() - started) * 1000)
        store.finish_operation(
            operation["operation_id"], "uncertain", duration_ms, None,
            "unexpected_error", "uncertain", None, False,
        )
        response = standard_error(
            "unexpected_error", "uncertain", f"{type(exc).__name__}: {exc}",
            details={"operation_id": operation["operation_id"]}, retryable=False,
        )
        response.update(operation_id=operation["operation_id"],
                        correlation_id=correlation_id, tool=tool, attempts=attempt)
        return response
    finally:
        store.clear_cancel_event(correlation_id)
