"""Event-driven stdio front end for Paiesta's stateless FastMCP tools."""
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time

MODULES = ("general", "qad", "mind", "office", "user_documents", "scheduler_mcp")
HERE = Path(__file__).resolve().parent
CATALOG = HERE / "module-catalog.json"


def trace(event, **fields):
    path = os.getenv("PAIESTA_CONTROLLER_TRACE", "").strip()
    if not path:
        return
    try:
        with open(path, "a", encoding="utf-8") as stream:
            stream.write(json.dumps(dict(event=event, **fields), ensure_ascii=False) + "\n")
    except OSError:
        pass


def fingerprint():
    import hashlib

    digest = hashlib.sha256()
    for source in sorted(HERE.glob("*.py")):
        digest.update(source.name.encode())
        digest.update(source.read_bytes())
    return digest.hexdigest()


def build_catalog():
    import asyncio
    import importlib

    async def collect():
        entries = {}
        for module in MODULES:
            service = importlib.import_module(module).mcp
            entries[module] = dict(name=service.name, tools=[
                tool.model_dump(mode="json", by_alias=True, exclude_none=True)
                for tool in await service.list_tools()
            ])
        return entries

    data = dict(digest=fingerprint(), modules=asyncio.run(collect()))
    temp = CATALOG.with_suffix(".tmp")
    temp.write_text(json.dumps(data), encoding="utf-8")
    temp.replace(CATALOG)


def retention(recent, available_mb):
    if available_mb < 768:
        return 0
    if available_mb < 1536:
        return 3
    return 60 if recent else 15


def free_mb():
    if sys.platform == "win32":
        import ctypes

        status = (ctypes.c_ulonglong * 8)()
        status[0] = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return status[2] // (1024 * 1024)
    if sys.platform.startswith("linux"):
        try:
            with open("/proc/meminfo", encoding="ascii") as stream:
                for line in stream:
                    if line.startswith("MemAvailable:"):
                        return int(line.split()[1]) // 1024
        except (OSError, ValueError):
            pass
    try:
        return os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") // (1024 * 1024)
    except (AttributeError, OSError, ValueError):
        return 0


def send(stream, message):
    stream.write(json.dumps(message, separators=(",", ":")).encode() + b"\n")
    stream.flush()


def receive(stream, source, events):
    try:
        for line in stream:
            events.put((source, json.loads(line)))
    finally:
        events.put((source, None))


class Controller:
    def __init__(self, script, entry):
        self.script = script
        self.entry = entry
        self.events = queue.Queue(maxsize=64)
        self.worker = None
        self.pending = set()
        self.initialize = None
        self.ready = False
        self.last_call = None
        self.deadline = None
        self.recent = False

    def start(self):
        trace("worker_started", module=self.entry.get("name", ""))
        self.worker = subprocess.Popen(
            [sys.executable, self.script, "--paiesta-worker"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        send(self.worker.stdin, self.initialize)
        response = json.loads(self.worker.stdout.readline())
        if "result" not in response:
            raise RuntimeError("Worker initialization failed")
        send(self.worker.stdin, dict(jsonrpc="2.0", method="notifications/initialized"))
        threading.Thread(target=receive, args=(self.worker.stdout, self.worker, self.events),
                         daemon=True).start()

    def release(self):
        worker, self.worker = self.worker, None
        self.deadline = None
        if worker:
            try:
                worker.stdin.close()
            except BrokenPipeError:
                pass
            try:
                worker.wait(timeout=3)
            except subprocess.TimeoutExpired:
                worker.terminate()
                try:
                    worker.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    worker.kill()
                    worker.wait()

    def request(self, message):
        method = message.get("method")
        request_id = message.get("id")
        reply = dict(jsonrpc="2.0", id=request_id)
        if method == "initialize":
            self.initialize = message
            version = message["params"]["protocolVersion"]
            if version not in ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"):
                version = "2025-06-18"
            reply["result"] = dict(protocolVersion=version, capabilities={"tools": {}},
                                   serverInfo=dict(name=self.entry["name"], version="1.0"))
        elif method == "notifications/initialized":
            self.ready = self.initialize is not None
            return
        elif method == "ping":
            reply["result"] = {}
        elif "id" not in message:
            if self.worker:
                send(self.worker.stdin, message)
            return
        elif not self.ready:
            reply["error"] = dict(code=-32600, message="Initialize first")
        elif method == "tools/list":
            reply["result"] = dict(tools=self.entry["tools"])
        elif method == "tools/call" and message.get("params", {}).get("name") in {
                tool["name"] for tool in self.entry["tools"]}:
            if not self.worker:
                self.start()
            now = time.monotonic()
            self.recent = self.last_call is not None and now - self.last_call < 60
            self.last_call = now
            self.deadline = None
            self.pending.add(request_id)
            send(self.worker.stdin, message)
            return
        else:
            reply["error"] = dict(code=-32601, message="Unknown method or tool")
        send(sys.stdout.buffer, reply)

    def run(self):
        threading.Thread(target=receive, args=(sys.stdin.buffer, None, self.events),
                         daemon=True).start()
        try:
            while True:
                wait = None if self.deadline is None else max(0, self.deadline - time.monotonic())
                try:
                    source, message = self.events.get(timeout=wait)
                except queue.Empty:
                    self.release()
                    continue
                if source is None:
                    if message is None:
                        break
                    self.request(message)
                elif source is self.worker:
                    if message is None:
                        for request_id in self.pending:
                            send(sys.stdout.buffer, dict(jsonrpc="2.0", id=request_id,
                                 error=dict(code=-32603, message="Worker exited; check outcome before retry")))
                        self.pending.clear()
                        self.release()
                    else:
                        send(sys.stdout.buffer, message)
                        if "method" not in message and "id" in message:
                            self.pending.discard(message["id"])
                            if not self.pending:
                                self.deadline = time.monotonic() + retention(self.recent, free_mb())
        finally:
            self.release()


def manage(script):
    module = Path(script).stem
    mode = os.getenv("PAIESTA_MODULE_" + module.upper(), "auto")
    if mode == "resident" or "--paiesta-worker" in sys.argv:
        return
    try:
        data = json.loads(CATALOG.read_text(encoding="utf-8"))
        if data["digest"] != fingerprint():
            return
        entry = apply_profile(data["modules"][module])
    except (OSError, ValueError, KeyError, TypeError):
        return
    trace("controller_run", module=module, tools=len(entry.get("tools", [])))
    Controller(script, entry).run()
    raise SystemExit(0)


def apply_profile(entry):
    """Filter a module's tools to the session profile named by PAIESTA_TOOL_PROFILE."""
    name = os.getenv("PAIESTA_TOOL_PROFILE", "").strip()
    if not name or name == "full":
        return entry
    try:
        data = json.loads((HERE / "tool-profiles.json").read_text(encoding="utf-8"))
        allowed = set(data["profiles"][name]["tools"])
    except (OSError, ValueError, KeyError, TypeError):
        return entry
    filtered = dict(entry)
    filtered["tools"] = [tool for tool in entry["tools"] if tool["name"] in allowed]
    return filtered


if __name__ == "__main__":
    build_catalog()
