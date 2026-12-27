"""Minimal reference client for the Paiesta Client Integration Contract."""
from __future__ import annotations

import json
import pathlib
import urllib.error
import urllib.request


class CoreClientError(RuntimeError):
    def __init__(self, status: int, payload: dict):
        super().__init__(payload.get("error", {}).get("message", f"HTTP {status}"))
        self.status = status
        self.payload = payload


class ReferenceClient:
    """A small stdlib-only client; custom adapters can use it as a reference."""

    def __init__(self, base_url: str, token: str, client_id: str = "reference-client",
                 adapter_id: str = "custom", name: str = "Paiesta reference client",
                 version: str = "1.0"):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.client_id = client_id
        self.adapter_id = adapter_id
        self.name = name
        self.version = version
        self.session_id: str | None = None

    @classmethod
    def from_token_file(cls, base_url: str, token_file: str | pathlib.Path, **kwargs) -> "ReferenceClient":
        token = pathlib.Path(token_file).read_text(encoding="utf-8").strip()
        return cls(base_url, token, **kwargs)

    def _request(self, method: str, path: str, body=None, authenticated: bool = True) -> dict:
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers = {"Content-Type": "application/json; charset=utf-8"}
        if authenticated:
            headers["Authorization"] = "Bearer " + self.token
        req = urllib.request.Request(self.base_url + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=60) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            try:
                payload = json.loads(exc.read().decode("utf-8"))
            except Exception:
                payload = {"error": {"message": str(exc)}}
            raise CoreClientError(exc.code, payload) from exc

    def health(self) -> dict:
        return self._request("GET", "/health", authenticated=False)

    def contract(self) -> dict:
        return self._request("GET", "/v1/contract")

    def connect(self, capabilities=None, contract_version: str = "1.0") -> dict:
        return self._request("POST", "/v1/clients/register", {
            "client_id": self.client_id,
            "adapter_id": self.adapter_id,
            "name": self.name,
            "version": self.version,
            "contract_version": contract_version,
            "capabilities": capabilities or {
                "streaming": True,
                "tool_calls": True,
                "events": True,
                "tasks": True,
            },
        })

    def open_session(self, tool_profile: str = "memory-documents", recall_budget: int = 600,
                     policy=None) -> dict:
        response = self._request("POST", "/v1/sessions", {
            "client_id": self.client_id,
            "tool_profile": tool_profile,
            "recall_budget": recall_budget,
            "policy": policy or {"least_privilege": True},
        })
        self.session_id = response["session"]["session_id"]
        return response

    def discover_tools(self) -> dict:
        if not self.session_id:
            raise RuntimeError("open a session first")
        return self._request("GET", f"/v1/tools?session_id={self.session_id}")

    def call_tool(self, tool: str, arguments: dict | None = None, **options) -> dict:
        if not self.session_id:
            raise RuntimeError("open a session first")
        body = {"session_id": self.session_id, "tool": tool, "arguments": arguments or {}}
        body.update(options)
        return self._request("POST", "/v1/tools/call", body)

    def ingest_event(self, event_type: str, payload: dict, correlation_id: str,
                     task_id: str | None = None, metadata=None) -> dict:
        if not self.session_id:
            raise RuntimeError("open a session first")
        import datetime
        import uuid
        return self._request("POST", "/v1/events", {
            "schema_version": "1.0",
            "event_id": "evt-" + uuid.uuid4().hex,
            "event_type": event_type,
            "occurred_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            "client": {
                "client_id": self.client_id,
                "adapter_id": self.adapter_id,
                "name": self.name,
                "version": self.version,
            },
            "session_id": self.session_id,
            "correlation_id": correlation_id,
            "task_id": task_id,
            "payload": payload,
            "metadata": metadata or {},
        })

    def create_task(self, title: str, **options) -> dict:
        body = {"title": title, "client_id": self.client_id, "session_id": self.session_id}
        body.update(options)
        return self._request("POST", "/v1/tasks", body)

    def get_task(self, task_id: str) -> dict:
        return self._request("GET", f"/v1/tasks/{task_id}")

    def task_action(self, task_id: str, action: str, body=None) -> dict:
        return self._request("POST", f"/v1/tasks/{task_id}/{action}", body or {})

    def assemble_context(self, query: str = "", k: int = 5, budget: int = 600) -> dict:
        if not self.session_id:
            raise RuntimeError("open a session first")
        return self._request("POST", "/v1/context/assemble", {
            "session_id": self.session_id, "query": query, "k": k, "budget": budget,
        })

    def cancel_tool(self, correlation_id: str, reason: str = "") -> dict:
        return self._request("POST", "/v1/tools/cancel", {
            "correlation_id": correlation_id, "reason": reason,
        })

    def list_approvals(self, status: str = "", session_id: str = "") -> dict:
        query = f"?status={status}&session_id={session_id}"
        return self._request("GET", "/v1/approvals" + query)

    def decide_approval(self, approval_id: str, decision: str, decided_by: str = "user") -> dict:
        return self._request("POST", f"/v1/approvals/{approval_id}/decision", {
            "decision": decision, "decided_by": decided_by,
        })

    def audit(self, session_id: str = "", task_id: str = "", limit: int = 100) -> dict:
        return self._request(
            "GET", f"/v1/audit?session_id={session_id}&task_id={task_id}&limit={limit}")

    def metrics(self) -> dict:
        return self._request("GET", "/v1/metrics")

    def run_task(self, task_id: str, steps: list[dict], owner: str = "") -> dict:
        if not self.session_id:
            raise RuntimeError("open a session first")
        return self._request("POST", f"/v1/tasks/{task_id}/run", {
            "session_id": self.session_id, "steps": steps, "owner": owner,
        })

    def cancel_task(self, task_id: str) -> dict:
        return self._request("POST", f"/v1/tasks/{task_id}/cancel", {})
