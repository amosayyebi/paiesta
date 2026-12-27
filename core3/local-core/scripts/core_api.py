"""Loopback HTTP API for client-neutral Paiesta Core integration.

Run with the MCP 1 Python environment:
    python core_api.py [--port 8892] [--print-token]
"""
from __future__ import annotations

import argparse
import contextlib
import json
import mimetypes
import os
import pathlib
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CORE = pathlib.Path(__file__).resolve().parents[1]
if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))

from integration import store  # noqa: E402
from integration.contracts import ContractError, standard_error  # noqa: E402
from integration.service import CoreService  # noqa: E402
from integration import model_hub  # noqa: E402
from integration import native_chat  # noqa: E402
from integration.resource_pool import pool  # noqa: E402
from integration import connector_install  # noqa: E402
from tasks import store as task_store  # noqa: E402

VERSION = "2.2.0-alpha.2"


def _version() -> str:
    try:
        return (CORE / "VERSION").read_text(encoding="utf-8-sig").strip() or VERSION
    except OSError:
        return VERSION


class CoreHandler(BaseHTTPRequestHandler):
    service: CoreService

    def log_message(self, fmt, *args):
        return

    def _send(self, status: int, payload: dict) -> None:
        data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _authorized(self) -> bool:
        header = self.headers.get("Authorization", "")
        token = header[7:].strip() if header.lower().startswith("bearer ") else ""
        token = token or self.headers.get("X-Paiesta-Token", "").strip()
        return store.verify_token(token)

    def _workspace(self) -> bool:
        path = urllib.parse.urlsplit(self.path).path
        if path not in ("/", "/index.html") and not path.startswith("/assets/"):
            return False
        base = CORE / "workspace-ui"
        target = (base / ("index.html" if path == "/" else path.lstrip("/"))).resolve()
        if not target.is_relative_to(base.resolve()) or not target.is_file():
            self.send_error(404, "Workspace asset unavailable")
            return True
        content = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(target.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'self'")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(content)
        return True

    def _body(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ContractError("invalid_request", "invalid Content-Length") from exc
        if length > 2_000_000:
            raise ContractError("request_too_large", "request body exceeds 2 MB")
        raw = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise ContractError("invalid_json", "request body must be valid UTF-8 JSON") from exc
        if not isinstance(data, dict):
            raise ContractError("invalid_json", "request body must be a JSON object")
        return data

    def _route(self, method: str) -> tuple[int, dict]:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = urllib.parse.parse_qs(parsed.query)
        if method == "GET" and path == "/health":
            health = self.service.health()
            health["version"] = _version()
            return 200, health
        if not self._authorized():
            return 401, standard_error("unauthorized", "permanent",
                                       "missing or invalid local Core API token")
        model_route = model_hub.route(CORE, method, path, self._body, query)
        if model_route is not None:
            return model_route
        chat_route = native_chat.route(CORE, method, path, self._body)
        if chat_route is not None:
            return chat_route
        connector_route = connector_install.route(method, path, self._body)
        if connector_route is not None:
            return connector_route
        if method == "GET" and path == "/v1/contract":
            return 200, self.service.contract()
        if method == "GET" and path == "/v1/mind/status":
            from scripts import mind_cli
            return 200, {"ok": True, **mind_cli.status()}
        if method == "GET" and path == "/v1/mind/proposals":
            from scripts import mind_cli
            return 200, {"ok": True, "proposals": mind_cli.proposals()[:100]}
        if method == "GET" and path == "/v1/mind/skills":
            from integration.service import _mind_core
            mind = _mind_core()
            skills = mind.skill_list()[:100] if mind.skillbook_enabled() else []
            return 200, {"ok": True, "skills": skills}
        if method == "POST" and path == "/v1/mind/learning":
            from scripts import mind_cli
            enabled = self._body().get("enabled")
            if not isinstance(enabled, bool):
                raise ContractError("invalid_learning", "Choose whether learning is enabled")
            return 200, {"ok": True, **mind_cli.learning("on" if enabled else "off")}
        if method == "POST" and path.startswith("/v1/mind/proposals/"):
            from scripts import mind_cli
            parts = path.split("/")
            if len(parts) == 6 and parts[4].isdigit() and parts[5] == "decision":
                decision = self._body().get("decision")
                if decision not in ("approved", "rejected"):
                    raise ContractError("invalid_decision", "Choose approve or reject")
                try:
                    result = mind_cli.proposal_decide(int(parts[4]), decision == "approved")
                except ValueError as exc:
                    raise ContractError("invalid_proposal", str(exc)) from exc
                return 200, {"ok": True, "proposal": result}
        if method == "GET" and path == "/v1/modules":
            from integration.mcp_bridge import load_catalog
            return 200, {"ok": True, "modules": [
                {"id": module_id, "tool_count": len(module.get("tools", []))}
                for module_id, module in load_catalog().get("modules", {}).items()
            ]}
        if method == "GET" and path == "/v1/modules/runtime":
            import importlib.util
            return 200, {"ok": True, "mcp_available": importlib.util.find_spec("mcp") is not None}
        if method == "POST" and path == "/v1/clients/register":
            return 200, self.service.register_client(self._body())
        if method == "POST" and path == "/v1/sessions":
            return 200, self.service.create_session(self._body())
        if method == "GET" and path == "/v1/tools":
            session_id = (query.get("session_id") or [""])[0]
            return 200, self.service.discover_tools(session_id)
        if method == "POST" and path == "/v1/tools/call":
            return 200, self.service.call_tool(self._body())
        if method == "POST" and path == "/v1/tools/cancel":
            return 200, self.service.cancel_tool(self._body())
        if method == "POST" and path == "/v1/context/assemble":
            return 200, self.service.assemble_context(self._body())
        if method == "GET" and path == "/v1/approvals":
            status = (query.get("status") or [""])[0]
            session_id = (query.get("session_id") or [""])[0]
            limit = int((query.get("limit") or ["100"])[0])
            return 200, self.service.list_approvals(status, session_id, limit)
        if method == "GET" and path == "/v1/audit":
            session_id = (query.get("session_id") or [""])[0]
            task_id = (query.get("task_id") or [""])[0]
            limit = int((query.get("limit") or ["100"])[0])
            return 200, self.service.audit(session_id, task_id, limit)
        if method == "GET" and path == "/v1/metrics":
            return 200, self.service.metrics()
        if method == "POST" and path == "/v1/events":
            return 200, self.service.ingest_event(self._body())
        if method == "GET" and path == "/v1/adapters":
            return 200, self.service.list_adapters()
        if method == "POST" and path == "/v1/adapters/register":
            return 200, self.service.register_adapter(self._body())
        if method == "POST" and path == "/v1/skills/export":
            return 200, self.service.export_skill(self._body())
        if method == "GET" and path == "/v1/tasks":
            status = (query.get("status") or [""])[0]
            limit = int((query.get("limit") or ["100"])[0])
            return 200, self.service.list_tasks(status, limit)
        if method == "POST" and path == "/v1/tasks":
            return 200, self.service.create_task(self._body())

        parts = [p for p in path.split("/") if p]
        if len(parts) == 3 and parts[:2] == ["v1", "operations"] and method == "POST" and parts[2]:
            return 200, self.service.cancel_operation(parts[2])
        if len(parts) == 4 and parts[:2] == ["v1", "approvals"] and method == "POST" \
                and parts[3] == "decision":
            return 200, self.service.decide_approval(parts[2], self._body())
        if len(parts) >= 3 and parts[:2] == ["v1", "sessions"]:
            session_id = parts[2]
            if method == "GET" and len(parts) == 3:
                return 200, self.service.get_session(session_id)
            if method == "DELETE" and len(parts) == 3:
                return 200, self.service.close_session(session_id)
        if len(parts) >= 3 and parts[:2] == ["v1", "tasks"]:
            task_id = parts[2]
            if method == "GET" and len(parts) == 3:
                return 200, self.service.get_task(task_id)
            if method == "POST" and len(parts) == 4:
                action = parts[3]
                if action == "transition":
                    return 200, self.service.transition_task(task_id, self._body())
                if action == "checkpoint":
                    return 200, self.service.checkpoint_task(task_id, self._body())
                if action == "verify":
                    return 200, self.service.verify_task(task_id, self._body())
                if action == "resume":
                    return 200, self.service.resume_task(task_id)
                if action == "dependencies":
                    return 200, self.service.task_dependency(task_id, self._body())
                if action == "run":
                    return 200, self.service.run_task(task_id, self._body())
                if action == "cancel":
                    return 200, self.service.cancel_task(task_id)
        if len(parts) == 4 and parts[:2] == ["v1", "adapters"]:
            adapter_id, action = parts[2], parts[3]
            if method == "POST" and action in ("connect", "disconnect", "health"):
                return 200, self.service.adapter_action(adapter_id, action, self._body())
        return 404, standard_error("not_found", "permanent", f"no route for {method} {path}")

    def _handle(self, method: str) -> None:
        try:
            status, payload = self._route(method)
        except ContractError as exc:
            status = 400
            if exc.code in ("unknown_client", "unknown_session", "unknown_task", "unknown_adapter",
                            "unknown_skill", "unknown_operation", "unknown_approval", "unknown_conversation"):
                status = 404
            elif exc.code in ("session_closed", "client_disconnected", "task_terminal",
                              "task_leased", "approval_required", "approval_rejected",
                              "approval_already_decided", "approval_mismatch", "cancelled", "chat_busy", "runtime_busy", "connector_busy"):
                status = 409
            payload = exc.as_dict()
        except Exception as exc:
            status = 500
            payload = standard_error("internal_error", "uncertain",
                                     f"{type(exc).__name__}: {exc}", retryable=False)
        self._send(status, payload)

    def do_GET(self):
        if self._workspace():
            return
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    def do_DELETE(self):
        self._handle("DELETE")


@contextlib.contextmanager
def instance_lock():
    folder = store.data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "core.lock").open("a+b", buffering=0) as lock:
        if lock.tell() == 0:
            lock.write(b"1")
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise SystemExit("Paiesta Core is already running or updating") from exc
        yield


def serve(host: str = "127.0.0.1", port: int | None = None) -> None:
    with instance_lock():
        _serve(host, port)


def _serve(host: str, port: int | None) -> None:
    if host not in ("127.0.0.1", "localhost", "::1"):
        raise SystemExit("Paiesta Core API is loopback-only")
    port = int(port or os.environ.get("PAIESTA_CORE_API_PORT", "8892"))
    store.ensure_token()
    store.mark_interrupted_operations()
    task_store.recover_interrupted()
    task_store.reclaim_stale_leases()
    CoreHandler.service = CoreService()
    server = ThreadingHTTPServer((host, port), CoreHandler)
    print(json.dumps({"service": "paiesta-core-api", "host": host, "port": port,
                      "version": _version(), "token_file": str(store.token_path())}), flush=True)
    try:
        server.serve_forever()
    finally:
        native_chat.shutdown()
        pool.close()
        server.server_close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Paiesta client-neutral Core API")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--print-token", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.print_token:
        print(store.ensure_token())
        return 0
    if args.check:
        service = CoreService()
        print(json.dumps({"health": service.health(), "contract": service.contract()["version"],
                          "adapters": list(service.adapters.list())}, ensure_ascii=False, indent=2))
        return 0
    serve(args.host, args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
