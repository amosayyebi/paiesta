"""Paiesta 3 collaboration HTTP interface and operator CLI."""
import argparse
import contextlib
import getpass
import json
import mimetypes
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from . import VERSION
from .core import ApiError, ROLES, Team
from .runtime import Runtime

ROOT = Path(__file__).resolve().parents[1]
MAX_BODY = 32_000


@contextlib.contextmanager
def instance_lock(data):
    data.mkdir(parents=True, exist_ok=True)
    with (data / "server.lock").open("a+b", buffering=0) as lock:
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
            raise RuntimeError("This data directory already has an active Paiesta server") from exc
        yield


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 32

    def __init__(self, address, team=None, web=None):
        self.team, self.web = team, Path(web or ROOT / "web")
        self.slots = threading.BoundedSemaphore(32)
        super().__init__(address, Handler)

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(15)
        super().setup()

    def log_message(self, fmt, *args):
        pass

    def send_bytes(self, status, data, content_type, mobile=False):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        policy = "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        if mobile:
            policy += "; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; worker-src 'self'; manifest-src 'self'"
        self.send_header("Content-Security-Policy", policy)
        self.end_headers()
        self.wfile.write(data)

    def reply(self, status, payload):
        self.send_bytes(status, json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
                        "application/json; charset=utf-8")

    def body(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ApiError(400, "Invalid request length") from exc
        if self.headers.get("Transfer-Encoding") or not 1 <= length <= MAX_BODY:
            raise ApiError(400, "Invalid request length")
        if self.headers.get_content_type() != "application/json":
            raise ApiError(415, "Use JSON requests")
        try:
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ApiError(400, "Incomplete request body")
            obj = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeError) as exc:
            raise ApiError(400, "Invalid JSON") from exc
        if not isinstance(obj, dict):
            raise ApiError(400, "Use a JSON object")
        return obj

    def route(self, method):
        path = urlsplit(self.path).path
        team = self.server.team
        if method == "GET" and path == "/health":
            return self.reply(200, {"ok": True, "version": VERSION, "edition": "collaboration-preview"})
        if method == "GET" and path == "/mobile":
            self.send_response(308)
            self.send_header("Location", "/mobile/")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if method == "GET" and path.startswith("/mobile/"):
            root = (self.server.web / "mobile").resolve()
            target = (root / (path[len("/mobile/"):] or "index.html")).resolve()
            if not target.is_relative_to(root) or not target.is_file():
                raise ApiError(404, "Mobile asset not found")
            content_type = {".webmanifest": "application/manifest+json", ".js": "text/javascript"}.get(target.suffix, mimetypes.guess_type(target.name)[0] or "application/octet-stream")
            return self.send_bytes(200, target.read_bytes(), content_type, mobile=True)
        if method == "GET" and (path == "/" or path.startswith("/assets/")):
            root = self.server.web.resolve()
            target = (root / ("index.html" if path == "/" else path.lstrip("/"))).resolve()
            if not target.is_relative_to(root) or not target.is_file():
                raise ApiError(404, "Workspace asset not found")
            return self.send_bytes(200, target.read_bytes(), mimetypes.guess_type(target.name)[0] or "application/octet-stream")
        if method == "POST" and path == "/api/login":
            body = self.body()
            return self.reply(200, team.login(body.get("username"), body.get("password")))
        auth = self.headers.get("Authorization", "")
        token = auth[7:] if auth.startswith("Bearer ") else ""
        user = team.authenticate(token)
        if method == "POST" and path == "/api/logout":
            team.logout(token)
            return self.reply(200, {"ok": True})
        if method == "GET" and path == "/api/me":
            return self.reply(200, {"user": user})
        if method == "GET" and path == "/api/models":
            return self.reply(200, {"models": team.runtime.models(),
                                   "roles": [{"id": role, "label": value[0]} for role,value in ROLES.items()]})
        if path == "/api/workspaces":
            if method == "GET":
                return self.reply(200, {"workspaces": team.workspaces(user["id"])})
            if method == "POST":
                return self.reply(201, {"workspace": team.create_workspace(user["id"], self.body().get("name"))})
        parts = path.strip("/").split("/")
        if len(parts) >= 3 and parts[:2] == ["api", "workspaces"]:
            workspace_id = parts[2]
            if len(parts) == 3 and method == "GET":
                return self.reply(200, team.details(user["id"], workspace_id))
            if len(parts) == 4 and method == "POST":
                body = self.body()
                if parts[3] == "send":
                    return self.reply(202, team.send(user, workspace_id, body.get("prompt"), body.get("roles"), body.get("model")))
                if parts[3] in ("invite", "remove"):
                    return self.reply(200, team.change_member(user["id"], workspace_id, body.get("username"), parts[3] == "remove"))
                if parts[3] == "cancel":
                    return self.reply(200, team.cancel(user["id"], workspace_id, body.get("run_id")))
                if parts[3] == "memory-save":
                    return self.reply(201, team.save_memory(user["id"], workspace_id, body.get("subject"), body.get("content")))
                if parts[3] == "memory-remove":
                    return self.reply(200, team.remove_memory(user["id"], workspace_id, body.get("memory_id")))
        raise ApiError(404, "Route not found")

    def handle_request(self, method):
        try:
            self.route(method)
        except ApiError as exc:
            self.reply(exc.status, {"error": exc.message})
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            return
        except Exception as exc:
            print(f"Request failed: {type(exc).__name__}", file=sys.stderr, flush=True)
            self.reply(500, {"error": "Core could not complete that request"})

    def do_GET(self):
        self.handle_request("GET")

    def do_POST(self):
        self.handle_request("POST")


def create_account(team, username):
    first = getpass.getpass("Password (12 characters minimum): ")
    if first != getpass.getpass("Confirm password: "):
        raise ValueError("Passwords do not match")
    team.create_account(username, first)
    print("Account created with a private workspace.", flush=True)


def main():
    if os.name != "nt":
        os.umask(0o077)
    parser = argparse.ArgumentParser(description="Paiesta 3 collaboration preview")
    parser.add_argument("--data", type=Path, default=Path(os.environ.get("PAIESTA_TEAM_DATA", ROOT / "data")))
    commands = parser.add_subparsers(dest="command", required=True)
    account = commands.add_parser("create-account", help="Create an account locally on the server")
    account.add_argument("username")
    account.add_argument("--data", type=Path, default=argparse.SUPPRESS)
    serve = commands.add_parser("serve")
    serve.add_argument("--data", type=Path, default=argparse.SUPPRESS)
    serve.add_argument("--port", type=int, default=18893)
    serve.add_argument("--inference-port", type=int, default=19933)
    serve.add_argument("--setup", action="store_true", help="Prompt for first local account when database is empty")
    serve.add_argument("--llama-server", type=Path)
    serve.add_argument("--gguf", type=Path)
    serve.add_argument("--alias", default="local-model")
    serve.add_argument("--context", type=int, choices=(2048,4096,8192,16384), default=4096)
    args = parser.parse_args()
    data = args.data.resolve()
    try:
        if args.command == "create-account":
            create_account(Team(data, Runtime(), recover=False), args.username)
            return
        if bool(args.llama_server) != bool(args.gguf):
            raise ValueError("Supply both --llama-server and --gguf, or use an existing local inference service")
        with instance_lock(data):
            with Server(("127.0.0.1", args.port)) as server:
                runtime = Runtime(args.inference_port)
                team = Team(data, runtime)
                server.team = team
                try:
                    if not team.account_count():
                        if not args.setup:
                            raise ValueError("Create one account first: python -m team.server create-account USERNAME")
                        create_account(team, input("First Paiesta username: "))
                    if args.llama_server:
                        runtime.start(args.llama_server, args.gguf, args.alias, args.context, data)
                    print(f"Paiesta {VERSION}: http://127.0.0.1:{args.port}/", flush=True)
                    server.serve_forever()
                except KeyboardInterrupt:
                    pass
                finally:
                    team.close()
    except (ApiError, OSError, ValueError, RuntimeError) as exc:
        raise SystemExit(str(exc)) from exc


if __name__ == "__main__":
    main()
