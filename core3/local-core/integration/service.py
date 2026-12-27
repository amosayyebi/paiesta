"""Client-neutral Core service operations used by the local HTTP API."""
from __future__ import annotations

import json
import os
import pathlib
import sys

from . import adapters, mcp_bridge, store, tool_governance
from .contracts import (
    CONTRACT_VERSION,
    ContractError,
    client_integration_contract,
    negotiate,
    new_id,
    now_utc,
    validate_agent_event,
)


def _core_root() -> pathlib.Path:
    return pathlib.Path(__file__).resolve().parents[1]


def _mind_core():
    mcp_dir = str(_core_root() / "mcp")
    if mcp_dir not in sys.path:
        sys.path.insert(0, mcp_dir)
    import mind_core
    return mind_core


def _task_store():
    core_root = str(_core_root())
    if core_root not in sys.path:
        sys.path.insert(0, core_root)
    from tasks import store as task_store
    return task_store


class CoreService:
    def __init__(self, root: pathlib.Path | None = None):
        self.root = pathlib.Path(root) if root else store.root_dir()
        self.adapters = adapters.AdapterRegistry(self.root)

    def health(self) -> dict:
        return {
            "ok": True,
            "service": "paiesta-core-api",
            "contract_version": CONTRACT_VERSION,
            "root": str(self.root),
            "checked_utc": now_utc(),
        }

    def contract(self) -> dict:
        return client_integration_contract()

    def register_client(self, body: dict) -> dict:
        contract_version = str(body.get("contract_version", CONTRACT_VERSION))
        negotiated = negotiate(contract_version, body.get("capabilities") or {})
        client = store.register_client(
            str(body.get("client_id", "")),
            str(body.get("adapter_id", "")),
            str(body.get("name", "")),
            str(body.get("version", "")),
            contract_version,
            body.get("capabilities") or {},
        )
        return {"ok": True, "client": client, "negotiation": negotiated}

    def create_session(self, body: dict) -> dict:
        session = store.create_session(
            str(body.get("client_id", "")),
            str(body.get("tool_profile", "memory-documents")),
            int(body.get("recall_budget", 600)),
            body.get("policy") or {},
        )
        return {"ok": True, "session": session}

    def get_session(self, session_id: str) -> dict:
        session = store.get_session(session_id)
        if session is None:
            raise ContractError("unknown_session", f"session {session_id!r} does not exist")
        return {"ok": True, "session": session}

    def close_session(self, session_id: str) -> dict:
        session = store.close_session(session_id)
        if session is None:
            raise ContractError("unknown_session", f"session {session_id!r} does not exist")
        return {"ok": True, "session": session, "tasks_preserved": True}

    def discover_tools(self, session_id: str) -> dict:
        session = store.get_session(session_id)
        if session is None:
            raise ContractError("unknown_session", f"session {session_id!r} does not exist")
        if session.get("closed"):
            raise ContractError("session_closed", "session is closed")
        tools = mcp_bridge.allowed_tools(session["tool_profile"])
        return {
            "ok": True,
            "session_id": session_id,
            "tool_profile": session["tool_profile"],
            "count": len(tools),
            "tools": tools,
        }

    def _append_tool_event(self, session: dict, event_type: str, correlation_id: str, payload: dict,
                           task_id: str | None = None) -> int | None:
        try:
            client = store.get_client(session["client_id"]) or {}
            event = {
                "schema_version": "1.0",
                "event_id": new_id("evt-"),
                "event_type": event_type,
                "occurred_utc": now_utc(),
                "client": {
                    "client_id": session["client_id"],
                    "adapter_id": client.get("adapter_id", "unknown"),
                    "name": client.get("name", ""),
                    "version": client.get("version", ""),
                },
                "session_id": session["session_id"],
                "correlation_id": correlation_id,
                "task_id": task_id,
                "payload": payload,
                "metadata": {"source": "core_api"},
            }
            episode_id = _mind_core().ingest_agent_event(event)
            if task_id:
                try:
                    _task_store().link_episode(task_id, episode_id, correlation_id)
                except Exception:
                    pass
            return episode_id
        except Exception:
            return None

    def call_tool(self, body: dict) -> dict:
        session_id = str(body.get("session_id", ""))
        session = store.get_session(session_id)
        if session is None:
            raise ContractError("unknown_session", f"session {session_id!r} does not exist")
        correlation_id = str(body.get("correlation_id") or new_id("corr-"))
        task_id = body.get("task_id") or None
        tool = str(body.get("tool", ""))
        arguments = body.get("arguments") or {}
        self._append_tool_event(
            session,
            "tool_request",
            correlation_id,
            {"tool": tool, "arguments_digest": store.digest(arguments), "task_id": task_id},
            task_id,
        )
        try:
            result = tool_governance.execute(
                session_id,
                tool,
                arguments,
                correlation_id=correlation_id,
                idempotency_key=str(body.get("idempotency_key") or ""),
                timeout_seconds=float(body.get("timeout_seconds", 30)),
                task_id=task_id,
                max_attempts=int(body.get("max_attempts", 1)),
                backoff_base_seconds=float(body.get("backoff_base_seconds", 0.5)),
                approval_id=str(body.get("approval_id") or ""),
            )
        except ContractError as exc:
            result = exc.as_dict()
            result.update(correlation_id=correlation_id, tool=tool)
        self._append_tool_event(
            session,
            "tool_result",
            correlation_id,
            {
                "tool": tool,
                "outcome": result.get("status", "failed"),
                "operation_id": result.get("operation_id"),
                "verified": bool((result.get("verification") or {}).get("verified")),
                "error_code": (result.get("error") or {}).get("code"),
            },
            task_id,
        )
        return result

    def ingest_event(self, body: dict) -> dict:
        event = validate_agent_event(body)
        client = store.get_client(event["client"]["client_id"])
        if client is None:
            raise ContractError("unknown_client", "register the client before ingesting events")
        session = store.get_session(event["session_id"])
        if session is None:
            raise ContractError("unknown_session", "create a Core session before ingesting events")
        if session.get("closed"):
            raise ContractError("session_closed", "cannot ingest an event into a closed session")
        try:
            episode_id = _mind_core().ingest_agent_event(event)
        except ValueError as exc:
            raise ContractError("event_rejected", str(exc), "permanent") from exc
        if event.get("task_id"):
            try:
                _task_store().link_episode(event["task_id"], episode_id, event["correlation_id"])
            except Exception:
                pass
        return {"ok": True, "episode_id": episode_id, "event_id": event["event_id"]}

    def create_task(self, body: dict) -> dict:
        task = _task_store().create_task(
            str(body.get("title", "")),
            str(body.get("client_id", "")),
            str(body.get("session_id", "")),
            body.get("metadata") or {},
            int(body.get("max_retries", 1)),
            str(body.get("idempotency_key") or ""),
        )
        return {"ok": True, "task": task}

    def list_tasks(self, status: str = "", limit: int = 100) -> dict:
        tasks = _task_store().list_tasks(status, limit)
        return {"ok": True, "tasks": tasks, "count": len(tasks), "stats": _task_store().stats()}

    def get_task(self, task_id: str) -> dict:
        task = _task_store().get_task(task_id)
        if task is None:
            raise ContractError("unknown_task", f"task {task_id!r} does not exist")
        return {"ok": True, "task": task}

    def transition_task(self, task_id: str, body: dict) -> dict:
        task = _task_store().transition(
            task_id, str(body.get("status", "")), str(body.get("note", "")), str(body.get("error", ""))
        )
        return {"ok": True, "task": task}

    def checkpoint_task(self, task_id: str, body: dict) -> dict:
        task = _task_store().checkpoint(
            task_id, str(body.get("state", "checkpoint")), str(body.get("note", "")), body.get("data") or {}
        )
        return {"ok": True, "task": task}

    def verify_task(self, task_id: str, body: dict) -> dict:
        task = _task_store().verify_task(
            task_id, str(body.get("status", "")), str(body.get("detail", ""))
        )
        return {"ok": True, "task": task}

    def resume_task(self, task_id: str) -> dict:
        return {"ok": True, "task": _task_store().resume(task_id)}

    def task_dependency(self, task_id: str, body: dict) -> dict:
        return {"ok": True, "task": _task_store().add_dependency(task_id, str(body.get("depends_on", "")))}

    def list_adapters(self) -> dict:
        return {"ok": True, "diagnostics": self.adapters.diagnostics()}

    def adapter_action(self, adapter_id: str, action: str, body: dict) -> dict:
        if action == "connect":
            return {"ok": True, "adapter": self.adapters.connect(adapter_id)}
        if action == "disconnect":
            return {"ok": True, "adapter": self.adapters.disconnect(adapter_id)}
        if action == "health":
            return {"ok": True, "adapter": self.adapters.health(adapter_id, bool(body.get("probe", False)))}
        raise ContractError("unknown_adapter_action", f"unknown adapter action {action!r}")

    def register_adapter(self, body: dict) -> dict:
        adapter = self.adapters.register_custom(
            str(body.get("adapter_id", "")),
            str(body.get("label", "")),
            body.get("capabilities") or [],
            body.get("config") or {},
        )
        return {"ok": True, "adapter": adapter}

    def export_skill(self, body: dict) -> dict:
        skill_id = int(body.get("skill_id", 0))
        adapter_id = str(body.get("adapter_id", ""))
        skill = _mind_core().skill_get(skill_id)
        if skill is None:
            raise ContractError("unknown_skill", f"skill {skill_id} does not exist")
        if skill.get("status") not in ("active", "trial"):
            raise ContractError("skill_not_exportable", "only active or trial skills can be exported")
        return {"ok": True, "export": self.adapters.export_skill(skill, adapter_id)}

    # ---- runtime control plane: cancellation, approvals, context, worker ----

    def cancel_tool(self, body: dict) -> dict:
        correlation_id = str(body.get("correlation_id", ""))
        if not correlation_id:
            raise ContractError("invalid_correlation_id", "correlation_id is required")
        store.request_cancel(correlation_id, str(body.get("reason", "")))
        return {"ok": True, "correlation_id": correlation_id, "cancelled": True}

    def cancel_operation(self, operation_id: str) -> dict:
        operation = store.get_operation(operation_id)
        if operation is None:
            raise ContractError("unknown_operation", f"operation {operation_id!r} does not exist")
        store.request_cancel(operation["correlation_id"], "cancel requested for operation")
        return {"ok": True, "operation_id": operation_id,
                "correlation_id": operation["correlation_id"], "cancelled": True}

    def list_approvals(self, status: str = "", session_id: str = "", limit: int = 100) -> dict:
        items = store.list_approvals(status, session_id, limit)
        return {"ok": True, "approvals": items, "count": len(items)}

    def decide_approval(self, approval_id: str, body: dict) -> dict:
        approval = store.decide_approval(
            approval_id, str(body.get("decision", "")), str(body.get("decided_by", ""))
        )
        return {"ok": True, "approval": approval}

    def assemble_context(self, body: dict) -> dict:
        session_id = str(body.get("session_id", ""))
        session = store.get_session(session_id)
        if session is None:
            raise ContractError("unknown_session", f"session {session_id!r} does not exist")
        if session.get("closed"):
            raise ContractError("session_closed", "session is closed")
        query = str(body.get("query", ""))
        k = max(1, min(int(body.get("k", 5)), 5))
        budget = max(100, min(int(body.get("budget", session.get("recall_budget", 600))), 600))
        memory = self._recall_memory(query, k, budget)
        skills = self._skill_index(query)
        policy = session.get("policy") or {}
        return {
            "ok": True,
            "session_id": session_id,
            "query": query,
            "memory": memory,
            "skills": skills,
            "policy": {
                "tool_profile": session["tool_profile"],
                "recall_budget": session["recall_budget"],
                "require_approval": bool(policy.get("require_approval", False)),
                "approval_required_for": policy.get(
                    "approval_required_for", ["side_effects", "external_submission"]),
            },
            "budget": {
                "recall_tokens_used": memory.get("used_tokens", 0),
                "recall_budget_tokens": budget,
                "skill_index_tokens": skills.get("tokens", 0),
            },
        }

    def _recall_memory(self, query: str, k: int, budget: int) -> dict:
        try:
            mcp_dir = str(_core_root() / "mcp")
            if mcp_dir not in sys.path:
                sys.path.insert(0, mcp_dir)
            import qad
            data = json.loads(qad.memory_recall(query, k, budget))
            return {"items": data.get("items", []), "used_tokens": data.get("used_tokens", 0),
                    "returned": data.get("returned", 0)}
        except Exception as exc:
            return {"items": [], "used_tokens": 0, "returned": 0, "error": type(exc).__name__}

    def _skill_index(self, query: str, max_tokens: int = 200) -> dict:
        try:
            mind = _mind_core()
            rows = mind.skill_list(status="active")
            if query:
                matched_ids = {m["id"] for m in mind.skill_search(query, k=5)}
                rows = [r for r in rows if r["id"] in matched_ids]
            items, tokens = [], 0
            for row in rows[:10]:
                line = f"{row['name']}: {(row['description'] or '')[:80]}"
                size = max(1, len(line) // 4)
                if tokens + size > max_tokens:
                    break
                items.append({"id": row["id"], "name": row["name"],
                              "description": (row["description"] or "")[:80]})
                tokens += size
            return {"items": items, "tokens": tokens}
        except Exception as exc:
            return {"items": [], "tokens": 0, "error": type(exc).__name__}

    def run_task(self, task_id: str, body: dict) -> dict:
        from tasks import worker
        return worker.run_task(
            task_id,
            str(body.get("session_id", "")),
            body.get("steps") or [],
            owner=str(body.get("owner", "")),
        )

    def cancel_task(self, task_id: str) -> dict:
        task = _task_store().get_task(task_id)
        if task is None:
            raise ContractError("unknown_task", f"task {task_id!r} does not exist")
        try:
            operations = store.list_operations(task_id=task_id, limit=500)
        except Exception:
            operations = []
        for operation in operations:
            if operation["status"] == "running":
                store.request_cancel(operation["correlation_id"], "task cancelled by client")
        return {"ok": True, "task": _task_store().interrupt(task_id, "Cancelled by client")}

    def audit(self, session_id: str = "", task_id: str = "", limit: int = 100) -> dict:
        operations = store.list_operations(session_id, task_id, limit)
        return {"ok": True, "operations": operations, "count": len(operations)}

    def metrics(self) -> dict:
        operations = store.list_operations(limit=500)
        by_status: dict[str, int] = {}
        for operation in operations:
            by_status[operation["status"]] = by_status.get(operation["status"], 0) + 1
        return {
            "ok": True,
            "operations": {"total": len(operations), "by_status": by_status},
            "tasks": _task_store().stats(),
            "approvals": {"pending": len(store.list_approvals(status="pending", limit=500))},
            "resources": mcp_bridge.pool.metrics(),
        }
