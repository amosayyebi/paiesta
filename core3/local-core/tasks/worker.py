"""Durable task worker: lease/claim, heartbeat, crash recovery and a task-level tool loop."""
from __future__ import annotations

from integration import store as core_store
from integration import tool_governance
from integration.contracts import ContractError, new_id

from . import store as task_store


def run_task(task_id: str, session_id: str, steps: list[dict], *, owner: str = "",
             lease_seconds: int = 60, stop_event=None) -> dict:
    """Execute a task's steps through the governed tool path, checkpointing each step.

    Each step is ``{"tool": str, "arguments": dict, "idempotency_key": optional}``.
    A step's default idempotency key is ``<task_id>:step:<index>`` so a resumed task
    replays already-completed steps instead of repeating side effects.
    """
    if not isinstance(steps, list) or not steps:
        raise ContractError("invalid_steps", "steps must be a non-empty list")
    owner = owner or new_id("worker-")
    task_store.claim(task_id, owner, lease_seconds)
    start_index = task_store.completed_step_index(task_id)
    results: list[dict] = []
    try:
        for index in range(start_index, len(steps)):
            if stop_event is not None and stop_event.is_set():
                raise ContractError("cancelled", "task cancelled", category="permanent")
            if core_store.is_cancelled(task_id):
                raise ContractError("cancelled", "task cancelled", category="permanent")
            step = steps[index]
            tool = str(step.get("tool", ""))
            arguments = step.get("arguments") or {}
            idempotency_key = str(step.get("idempotency_key") or f"{task_id}:step:{index}")
            task_store.heartbeat(task_id, owner, lease_seconds)
            result = tool_governance.execute(
                session_id, tool, arguments,
                idempotency_key=idempotency_key, task_id=task_id,
            )
            if not result.get("ok"):
                error = result.get("error") or {}
                task_store.checkpoint(
                    task_id, "step_failed", f"step {index} failed",
                    {"index": index, "tool": tool, "error": error},
                )
                raise ContractError(
                    "step_failed",
                    f"step {index} ({tool}) failed: {error.get('code')}",
                    category=error.get("category", "permanent"),
                )
            task_store.checkpoint(
                task_id, "step_done", f"step {index} completed",
                {"index": index, "tool": tool, "operation_id": result.get("operation_id"),
                 "verified": bool((result.get("verification") or {}).get("verified"))},
            )
            results.append({"index": index, "tool": tool,
                            "operation_id": result.get("operation_id")})
        task_store.verify_task(task_id, "verified", "all steps verified")
        task_store.transition(task_id, "completed", "worker completed all steps")
        return {"ok": True, "task": task_store.get_task(task_id), "steps": results}
    except ContractError as exc:
        if exc.code == "cancelled":
            task_store.interrupt(task_id, "cancelled during execution")
        else:
            task_store.transition(task_id, "needs_attention", f"worker stopped: {exc.code}")
        return {"ok": False, "error": exc.as_dict()["error"], "task": task_store.get_task(task_id)}
    finally:
        task_store.release_lease(task_id, owner)
