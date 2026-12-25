"""Paiesta agent-level benchmark, client-shell mode (V2 shell split).

Same frozen tasks as the direct harness, but the agent loop is run by a real
client shell (OpenCode or OpenClaw) instead of the harness itself. The shell is
configured against a disposable copy of ``payload/core``: a local
``llama-server`` for the model and Paiesta's own MCP modules for the tools.

A small normalising proxy sits in front of ``llama-server`` so shell runs are
comparable with the direct runs and cannot generate unbounded output (the direct
harness sends ``max_tokens`` and disables thinking; client shells do not).

Tool calls are read from the shell's own run record:

* OpenCode: the ``--format json`` event stream (``tool`` events).
* OpenClaw: the ``--json`` agent-exec envelope.

The report schema is ``paiesta-v2-agent-benchmark/1`` plus a ``shell`` field, so
``update_results.py`` can group results by shell.
"""
from __future__ import annotations

import argparse
import http.server
import json
import os
import pathlib
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import run_benchmark as rb  # noqa: E402
import small_model_probe as smp  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
WRAPPER = HERE / "bench_mcp_wrap.py"

MODULES = {
    "general-tools": "general.py",
    "qad-memory": "qad.py",
    "paiesta-mind": "mind.py",
    "office-documents": "office.py",
    "user-documents": "user_documents.py",
    "paiesta-scheduler": "scheduler_mcp.py",
    "searxng-search": "searxng_mcp.py",
}

PROFILE_BY_DOMAIN = {
    "memory": "memory-documents",
    "general": "memory-documents",
    "document": "memory-documents",
    "scheduler": "scheduler",
    "web": "search",
}

SYSTEM_HINT = (
    "You are Paiesta, a local assistant. Whenever the user asks you to save, "
    "remember, search, update, schedule, create, read, list, verify, count or "
    "check something, call the matching Paiesta MCP tool instead of answering "
    "from memory. Every file path you pass to a tool must start with 'outputs/'."
)


# --------------------------------------------------------------------------- #
# normalising proxy
# --------------------------------------------------------------------------- #
class Proxy:
    """Forwards to llama-server, injecting max_tokens / disabling thinking."""

    def __init__(self, upstream: str, listen_port: int, max_tokens: int | None,
                 no_thinking: bool, log_path: pathlib.Path):
        self.upstream = upstream.rstrip("/")
        self.max_tokens = max_tokens
        self.no_thinking = no_thinking
        self.log_path = log_path
        self.requests: list[dict] = []
        self.errors: list[dict] = []
        self._lock = threading.Lock()
        proxy = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def _forward(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else b""
                if body and self.path.endswith("/chat/completions"):
                    body = proxy._normalise(body)
                req = urllib.request.Request(proxy.upstream + self.path,
                                             data=body if body else None, method=self.command)
                for key, value in self.headers.items():
                    if key.lower() in ("host", "content-length", "connection", "accept-encoding"):
                        continue
                    req.add_header(key, value)
                try:
                    with urllib.request.urlopen(req, timeout=900) as resp:
                        data = resp.read()
                        self.send_response(resp.status)
                        for key, value in resp.headers.items():
                            if key.lower() in ("transfer-encoding", "connection", "content-length"):
                                continue
                            self.send_header(key, value)
                        self.send_header("Content-Length", str(len(data)))
                        self.end_headers()
                        self.wfile.write(data)
                except urllib.error.HTTPError as exc:  # noqa: BLE001
                    detail = exc.read().decode("utf-8", "replace")
                    proxy.errors.append({"status": exc.code, "body": detail[:1000]})
                    payload = json.dumps({"error": repr(exc), "detail": detail[:1000]}).encode()
                    self.send_response(502)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
                except Exception as exc:  # noqa: BLE001
                    proxy.errors.append({"status": None, "body": repr(exc)})
                    payload = json.dumps({"error": repr(exc)}).encode()
                    self.send_response(502)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)

            do_GET = _forward
            do_POST = _forward

        class Server(http.server.ThreadingHTTPServer):
            def handle_error(self, request, client_address):
                pass

        self.server = Server(("127.0.0.1", listen_port), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def _normalise(self, body: bytes) -> bytes:
        try:
            doc = json.loads(body.decode("utf-8"))
        except Exception:  # noqa: BLE001
            return body
        if not isinstance(doc, dict):
            return body
        changed = False
        if self.max_tokens and doc.get("max_tokens") is None and doc.get("max_completion_tokens") is None:
            doc["max_tokens"] = self.max_tokens
            changed = True
        if self.no_thinking and "chat_template_kwargs" not in doc:
            doc["chat_template_kwargs"] = {"enable_thinking": False}
            changed = True
        messages = doc.get("messages") or []
        system_chars = sum(len(m.get("content") or "") for m in messages
                           if isinstance(m, dict) and m.get("role") == "system")
        tool_names = []
        for tool in doc.get("tools") or []:
            if isinstance(tool, dict):
                name = (tool.get("function") or {}).get("name") or tool.get("name")
                if name:
                    tool_names.append(name)
        with self._lock:
            self.requests.append({
                "path": "/chat/completions",
                "n_tools": len(doc.get("tools") or []),
                "n_messages": len(messages),
                "system_chars": system_chars,
                "tool_names": tool_names,
                "max_tokens": doc.get("max_tokens"),
                "max_completion_tokens": doc.get("max_completion_tokens"),
            })
        if not changed:
            return body
        return json.dumps(doc, ensure_ascii=False).encode("utf-8")

    def stop(self):
        try:
            self.server.shutdown()
            self.server.server_close()
        except Exception:  # noqa: BLE001
            pass
        self.log_path.write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in self.requests + self.errors) + "\n",
            encoding="utf-8",
        )


# --------------------------------------------------------------------------- #
# disposable root + shell config
# --------------------------------------------------------------------------- #
def prepare_root(package: pathlib.Path, work_base: pathlib.Path, python_exe: str) -> pathlib.Path:
    root = rb._prepare_root(package, work_base)
    shutil.copy2(WRAPPER, root / "mcp" / "_bench_wrap.py")
    # The wrapper changes the module fingerprint; rebuild the catalog so the
    # controller path (which enforces tool profiles) stays active.
    subprocess.run([python_exe, str(root / "mcp" / "module_controller.py")],
                   cwd=str(root / "mcp"), capture_output=True,
                   creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    return root


def _mcp_env(root: pathlib.Path, profile: str) -> dict:
    return {
        "PAYESTA_ROOT": str(root),
        "PAYESTA_QAD_DB": str(root / "data" / "qad.sqlite"),
        "PAYESTA_BENCH_LOG": str(root / "bench-tools.jsonl"),
        "PAYESTA_TOOL_PROFILE": profile,
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8",
    }


def write_config(root: pathlib.Path, python_exe: str, base_url: str, model_id: str,
                 ctx: int, out_limit: int, shell: str, profile: str,
                 state_dir: pathlib.Path | None = None,
                 extra_config: dict | None = None,
                 modules: set[str] | None = None) -> None:
    """Point the shell at the disposable MCP servers for one tool profile."""
    env_common = {
        **_mcp_env(root, profile),
    }
    selected = {name: script for name, script in MODULES.items()
                if modules is None or script in modules}
    if shell == "opencode":
        servers = {}
        for name, script in selected.items():
            env = dict(env_common)
            if name == "searxng-search":
                env["PAYESTA_SEARXNG_URL"] = "http://127.0.0.1:8888"
            servers[name] = {
                "type": "local",
                "command": [python_exe, str(root / "mcp" / "_bench_wrap.py"), str(root / "mcp" / script)],
                "cwd": str(root),
                "codemode": False,
                "environment": env,
            }
        config = {
            "$schema": "https://opencode.ai/config.json",
            "providers": {
                "paiesta-local": {
                    "name": "Paiesta Local (benchmark)",
                    "package": "@opencode/ai/providers/openai-compatible",
                    "settings": {"baseURL": base_url},
                    "models": {model_id: {
                        "name": model_id,
                        "capabilities": {"tools": True, "input": ["text"], "output": ["text"]},
                        "limit": {"context": ctx, "output": out_limit},
                    }},
                }
            },
            "mcp": {"servers": servers},
            "default_agent": "paiesta",
        }
        if extra_config:
            _merge(config, extra_config)
        (root / "opencode.json").write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
        (root / "AGENTS.md").write_text(SYSTEM_HINT + "\n", encoding="utf-8")
    else:  # openclaw
        servers = {}
        for name, script in selected.items():
            env = dict(env_common)
            if name == "searxng-search":
                env["PAYESTA_SEARXNG_URL"] = "http://127.0.0.1:8888"
            servers[name] = {
                "command": python_exe,
                "args": [str(root / "mcp" / "_bench_wrap.py"), str(root / "mcp" / script)],
                "cwd": str(root),
                "env": env,
            }
        config = {
            "gateway": {"mode": "local"},
            "models": {"providers": {"paiesta-local": {
                "baseUrl": base_url, "apiKey": "local", "api": "openai-completions",
                "models": [{
                    "id": model_id, "name": model_id, "input": ["text"],
                    "contextWindow": ctx, "maxTokens": out_limit,
                    "compat": {"supportsTools": True},
                }],
            }}},
            "agents": {"defaults": {"model": {"primary": f"paiesta-local/{model_id}"}}},
            "mcp": {"servers": servers},
        }
        target = (state_dir or (root / "openclaw-home")) / "openclaw.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        if extra_config:
            _merge(config, extra_config)
        target.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")


def _merge(base: dict, extra: dict) -> None:
    """Recursively merge ``extra`` into ``base`` (in place)."""
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _merge(base[key], value)
        else:
            base[key] = value


def load_tool_modules(root: pathlib.Path) -> dict[str, str]:
    """Map every Paiesta tool name to the MCP server script that owns it."""
    try:
        data = json.loads((root / "mcp" / "module-catalog.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    mapping: dict[str, str] = {}
    for entry in (data.get("modules") or {}).values():
        script = MODULES.get(entry.get("name"))
        if not script:
            continue
        for tool in entry.get("tools") or []:
            if tool.get("name"):
                mapping[tool["name"]] = script
    return mapping


def modules_for_task(tool_module: dict[str, str], task: dict) -> set[str] | None:
    """Pick the MCP servers a task needs (keeps the shell's prompt small)."""
    expected = [step["tool"] for step in task["direct"]["steps"]]
    scripts = {tool_module[name] for name in expected if name in tool_module}
    if task["domain"] == "web":
        scripts.add("searxng_mcp.py")
    return scripts or None


# --------------------------------------------------------------------------- #
# shell runners
# --------------------------------------------------------------------------- #
def _last_json_object(path) -> dict | None:
    """Return the JSON document printed by a shell, or ``None``."""
    try:
        text = pathlib.Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    return _parse_json_document(text)


def _parse_json_document(text: str) -> dict | None:
    """Parse a shell's JSON output, tolerating pretty-printing and preamble."""
    if not text:
        return None
    stripped = text.strip()
    try:
        value = json.loads(stripped)
        return value if isinstance(value, dict) else None
    except json.JSONDecodeError:
        pass
    start = stripped.find("{")
    end = stripped.rfind("}")
    if 0 <= start < end:
        try:
            value = json.loads(stripped[start:end + 1])
            return value if isinstance(value, dict) else None
        except json.JSONDecodeError:
            return None
    return None


def _kill_tree(proc) -> None:
    """Terminate a shell process and its children (Node spawns helpers)."""
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                       capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    else:
        proc.kill()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        pass


def _stop_proc(proc) -> None:
    """Stop a model-server process if it is still running."""
    if proc is None or proc.poll() is not None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=15)
    except Exception:  # noqa: BLE001
        try:
            proc.kill()
        except Exception:  # noqa: BLE001
            pass


def _run(cmd, cwd, timeout, env=None, out_path=None, err_path=None, done_check=None):
    """Run a client shell and return ``(exit_code, stdout, stderr)``.

    Output is captured through files, not pipes: client shells (Node) often
    spawn grandchildren that inherit the stdout handle, so a pipe never reaches
    EOF and ``subprocess.run`` would block until the timeout even after the CLI
    exited. File capture also preserves the JSON envelope printed before a
    lingering process is killed.
    """
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    if out_path is None:
        try:
            proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=timeout, env=env,
                                  creationflags=flags)
            return proc.returncode, proc.stdout or "", proc.stderr or ""
        except subprocess.TimeoutExpired as exc:
            return 124, exc.stdout or "", (exc.stderr or "") + f"\n[timeout after {timeout}s]"
    timed_out = False
    lingered = False
    with open(out_path, "w", encoding="utf-8", errors="replace") as fo, \
            open(err_path, "w", encoding="utf-8", errors="replace") as fe:
        proc = subprocess.Popen(cmd, cwd=str(cwd), stdin=subprocess.DEVNULL,
                                stdout=fo, stderr=fe, text=True, env=env, creationflags=flags)
        deadline = time.monotonic() + timeout
        code = None
        while True:
            code = proc.poll()
            if code is not None:
                break
            if done_check is not None and done_check():
                # The agent finished and printed its envelope but the CLI keeps
                # a helper process alive; stop it rather than waiting it out.
                lingered = True
                _kill_tree(proc)
                code = 0
                break
            if time.monotonic() >= deadline:
                timed_out = True
                _kill_tree(proc)
                code = 124
                break
            time.sleep(0.4)
    out = pathlib.Path(out_path).read_text(encoding="utf-8", errors="replace")
    err = pathlib.Path(err_path).read_text(encoding="utf-8", errors="replace")
    if timed_out:
        err += f"\n[timeout after {timeout}s]"
    if lingered:
        err += "\n[agent finished; shell process stopped early]"
    return code, out, err


def run_opencode(shell_exe: str, root: pathlib.Path, prompt: str, model_id: str,
                 timeout: int, extra_env: dict, out_path=None, err_path=None) -> dict:
    env = dict(os.environ)
    env.update(extra_env)
    cmd = [shell_exe, "run", "--format", "json", "--auto",
           "--model", f"paiesta-local/{model_id}", prompt]
    code, out, err = _run(cmd, root, timeout, env, out_path, err_path)
    tools, texts, session, turns = [], [], None, 0
    for line in out.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        session = event.get("sessionID") or session
        part = event.get("part") or {}
        if event.get("type") == "step-start" or part.get("type") == "step-start":
            turns += 1
        if event.get("type") in ("tool", "tool_use") or part.get("type") == "tool":
            state = part.get("state") or {}
            name = _normalize_tool(part.get("tool") or part.get("name"))
            if not name:
                continue
            tools.append({
                "tool": name,
                "ok": state.get("status") == "completed",
                "status": state.get("status"),
                "args": json.dumps(state.get("input") or {}, ensure_ascii=False)[:400],
            })
        elif part.get("type") == "text" and part.get("text"):
            texts.append(part["text"])
    return {"exit": code, "tools": tools, "final": "\n".join(texts).strip(),
            "session": session, "stderr": err[-2000:], "raw_lines": len(out.splitlines()),
            "raw_out": out, "raw_err": err, "turns": turns or len(tools),
            "shell_tool_names": [t["tool"] for t in tools], "surface": {},
            "timed_out": code == 124, "shell_error": "" if code == 0 else f"exit={code}"}


def run_openclaw(shell_exe: str, root: pathlib.Path, prompt: str, model_id: str,
                 timeout: int, state_dir: pathlib.Path, extra_env: dict,
                 extra_flags: list[str] | None = None, out_path=None, err_path=None) -> dict:
    env = dict(os.environ)
    env.update(extra_env)
    config = state_dir / "openclaw.json"
    cmd = [shell_exe, "agent", "exec", "--json", "--config", str(config),
           "--cwd", str(root), "--state-dir", str(state_dir),
           "--model", f"paiesta-local/{model_id}", "--thinking", "off",
           "--timeout", str(int(timeout))]
    cmd += list(extra_flags or []) + [prompt]

    def _done():
        obj = _last_json_object(out_path) if out_path else None
        return isinstance(obj, dict) and "sessionId" in obj and ("final" in obj or "status" in obj)

    code, out, err = _run(cmd, root, timeout, env, out_path, err_path, done_check=_done)
    tools, final, surface = [], "", {}
    payload = _parse_json_document(out)
    if isinstance(payload, dict):
        final = payload.get("final") or _find_text(payload)
        summary = payload.get("toolSummary") or {}
        for name in summary.get("tools") or []:
            tool_name = _normalize_tool(name)
            if tool_name:
                tools.append({"tool": tool_name, "ok": True,
                              "status": "shell", "args": ""})
        error = payload.get("error")
        surface = {
            "assistant_turns": payload.get("assistantTurns"),
            "code_mode": payload.get("codeModeEngaged"),
            "bridge_calls": payload.get("bridgeCalls"),
            "tool_calls": summary.get("calls"),
            "tool_failures": summary.get("failures"),
            "tool_names": summary.get("tools"),
            "error": error.get("message") if isinstance(error, dict) else error,
        }
    return {"exit": code, "tools": tools, "final": final, "session": None,
            "stderr": err[-2000:], "raw": payload, "raw_out": out, "raw_err": err,
            "turns": (surface.get("assistant_turns") or 0) or len(tools),
            "shell_tool_names": [t["tool"] for t in tools], "surface": surface,
            "timed_out": code == 124,
            "shell_error": surface.get("error") or ("" if code == 0 else f"exit={code}")}


SERVER_PREFIXES = ("general-tools", "qad-memory", "paiesta-mind", "office-documents",
                   "user-documents", "paiesta-scheduler", "searxng-search")


def _normalize_tool(name) -> str:
    """Reduce a shell-qualified tool id to the Paiesta tool name.

    OpenClaw qualifies a tool as ``module__tool``; OpenCode joins the server
    name and the tool name with a single underscore (``qad-memory_memory_add``).
    """
    if not name:
        return ""
    text = str(name)
    if "__" in text:
        return text.split("__")[-1]
    for server in SERVER_PREFIXES:
        if text.startswith(server + "_"):
            return text[len(server) + 1:]
    return text


def _find_text(obj, depth=0):
    if depth > 6:
        return ""
    if isinstance(obj, str):
        return obj
    if isinstance(obj, dict):
        for key in ("text", "reply", "message", "answer", "content", "output"):
            if key in obj:
                value = _find_text(obj[key], depth + 1)
                if value:
                    return value
        for value in obj.values():
            found = _find_text(value, depth + 1)
            if found:
                return found
    if isinstance(obj, list):
        for value in obj:
            found = _find_text(value, depth + 1)
            if found:
                return found
    return ""


def _iter_tool_calls(obj, depth=0):
    if depth > 8:
        return
    if isinstance(obj, dict):
        name = obj.get("tool") or obj.get("toolName") or obj.get("name")
        if isinstance(name, str) and ("ok" in obj or "status" in obj or "result" in obj or "isError" in obj):
            status = obj.get("status")
            ok = obj.get("ok")
            if ok is None:
                ok = not obj.get("isError") if "isError" in obj else (status in (None, "completed", "ok", "success"))
            yield {"tool": name, "ok": bool(ok), "status": status, "args": ""}
        for value in obj.values():
            yield from _iter_tool_calls(value, depth + 1)
    elif isinstance(obj, list):
        for value in obj:
            yield from _iter_tool_calls(value, depth + 1)


def read_mcp_log(path: pathlib.Path) -> list[dict]:
    calls = []
    if not path.exists():
        return calls
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        calls.append({"tool": rec.get("tool"), "ok": bool(rec.get("ok")),
                      "status": "completed" if rec.get("ok") else "error",
                      "args": json.dumps(rec.get("args") or {}, ensure_ascii=False)[:400]})
    return calls


# --------------------------------------------------------------------------- #
# evaluation
# --------------------------------------------------------------------------- #
def evaluate(task: dict, tool_calls: list[dict], final_answer: str) -> dict:
    direct_steps = task["direct"]["steps"]
    expected = [s["tool"] for s in direct_steps]
    expect_err = {s["tool"]: bool(s.get("expect_error")) for s in direct_steps}
    called = [c["tool"] for c in tool_calls if c.get("tool")]
    missing = [t for t in expected if t not in called]
    outcome_ok = True
    for tool in expected:
        matches = [c for c in tool_calls if c["tool"] == tool]
        if not matches:
            outcome_ok = False
        elif expect_err.get(tool):
            outcome_ok = outcome_ok and any(not c["ok"] for c in matches)
        else:
            outcome_ok = outcome_ok and any(c["ok"] for c in matches)
    completed = bool(final_answer)
    return {
        "expected_tools": expected, "called_tools": called, "missing_tools": missing,
        "tools_ok": (not missing) and outcome_ok, "completed": completed,
        "ok": (not missing) and outcome_ok and completed,
    }


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shell", required=True, choices=["opencode", "openclaw"])
    ap.add_argument("--shell-exe", required=True)
    ap.add_argument("--package", required=True)
    ap.add_argument("--tasks", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--server", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--model-id", default=None)
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--ctx", type=int, default=8192)
    ap.add_argument("--ngl", type=int, default=999)
    ap.add_argument("--threads", type=int, default=5)
    ap.add_argument("--port", type=int, default=9955)
    ap.add_argument("--proxy-port", type=int, default=9956)
    ap.add_argument("--out-limit", type=int, default=1024)
    ap.add_argument("--task-timeout", type=int, default=300)
    ap.add_argument("--max-tokens", type=int, default=1024)
    ap.add_argument("--thinking", action="store_true")
    ap.add_argument("--floor-mib", type=int, default=300)
    ap.add_argument("--load-timeout", type=int, default=240)
    ap.add_argument("--only", default="")
    ap.add_argument("--task", default="")
    ap.add_argument("--version", default="")
    ap.add_argument("--work-base", default=str(HERE.parent / "work"))
    ap.add_argument("--shell-config", default="",
                    help="JSON merged into the shell config (overrides), recorded in flags")
    ap.add_argument("--openclaw-flags", default="",
                    help="extra CLI flags for openclaw agent exec (space separated)")
    args = ap.parse_args()

    package = pathlib.Path(args.package).resolve()
    tasks_doc = json.loads(pathlib.Path(args.tasks).read_text(encoding="utf-8"))
    tasks = tasks_doc["tasks"]
    if args.only:
        tasks = [t for t in tasks if t["domain"] == args.only]
    if args.task:
        tasks = [t for t in tasks if t["id"] == args.task]
    model_id = args.model_id or pathlib.Path(args.model).stem

    work_base = pathlib.Path(args.work_base)
    base_url = f"http://127.0.0.1:{args.proxy_port}/v1"
    state_dir = (work_base / "openclaw-state") if args.shell == "openclaw" else None
    root = prepare_root(package, work_base, args.python)
    tool_module = load_tool_modules(root)

    cmd = [args.server, "-m", args.model, "--ctx-size", str(args.ctx), "--parallel", "1",
           "--cache-type-k", "q8_0", "--cache-type-v", "q8_0", "-ngl", str(args.ngl),
           "--threads", str(args.threads), "--threads-batch", str(args.threads),
           "--flash-attn", "auto", "--jinja", "--host", "127.0.0.1", "--port", str(args.port)]
    server_log = open(pathlib.Path(args.out).with_suffix(".server.log"), "w",
                      encoding="utf-8", errors="replace")
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    started = time.monotonic()
    server_procs: list = []

    def start_server():
        p = subprocess.Popen(cmd, stdout=server_log, stderr=subprocess.STDOUT,
                             cwd=str(pathlib.Path(args.server).parent), creationflags=flags)
        server_procs.append(p)
        return p

    proc = start_server()
    base = f"http://127.0.0.1:{args.port}"
    tripped = threading.Event()
    restarts = 0

    def watchdog():
        while not tripped.is_set():
            p = server_procs[-1] if server_procs else None
            if p is not None and p.poll() is None:
                free = smp.avail_mib()
                if free is not None and free < args.floor_mib:
                    tripped.set()
                    try:
                        p.terminate()
                    except OSError:
                        pass
                    return
            time.sleep(0.5)

    threading.Thread(target=watchdog, daemon=True).start()
    proxy = Proxy(base, args.proxy_port, args.max_tokens or None, not args.thinking,
                  pathlib.Path(args.out).with_suffix(".proxy.jsonl"))

    extra_env = {"OPENCODE_DISABLE_TELEMETRY": "1", "NO_COLOR": "1"}
    shell_config = json.loads(args.shell_config) if args.shell_config else None
    openclaw_flags = [x for x in args.openclaw_flags.split(" ") if x]
    raw_dir = pathlib.Path(args.out).with_suffix("")
    raw_dir.mkdir(parents=True, exist_ok=True)
    results = []
    load = {}
    try:
        ready = smp.wait_health(base, args.load_timeout, proc)
        load = {"ready": ready, "load_seconds": round(time.monotonic() - started, 2),
                "model": pathlib.Path(args.model).name, "ctx": args.ctx,
                "avail_mib_after_load": smp.avail_mib(), "watchdog_tripped": tripped.is_set()}
        if not ready:
            report = {"schema": "paiesta-v2-agent-benchmark/1", "mode": "shell",
                      "shell": args.shell, "version": args.version or None, "load": load, "results": []}
            pathlib.Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                                              encoding="utf-8")
            print(json.dumps({"ready": False, "load": load}, ensure_ascii=False))
            return 1
        def recycle():
            """Start a fresh model server (small machines crash under load)."""
            nonlocal proc, restarts
            restarts += 1
            _stop_proc(proc)
            proc = start_server()
            return smp.wait_health(base, args.load_timeout, proc)

        def run_task(task) -> dict:
            profile = PROFILE_BY_DOMAIN.get(task["domain"], "memory-documents")
            needed = modules_for_task(tool_module, task)
            write_config(root, args.python, base_url, model_id, args.ctx, args.out_limit,
                         args.shell, profile, state_dir, shell_config, needed)
            (root / "bench-tools.jsonl").write_text("", encoding="utf-8")
            proxy.requests.clear()
            t0 = time.monotonic()
            out_p = raw_dir / f"{task['id']}.stdout.txt"
            err_p = raw_dir / f"{task['id']}.stderr.txt"
            if args.shell == "opencode":
                run = run_opencode(args.shell_exe, root, task["prompt"], model_id,
                                   args.task_timeout, extra_env, out_p, err_p)
            else:
                run = run_openclaw(args.shell_exe, root, task["prompt"], model_id,
                                   args.task_timeout, state_dir, extra_env,
                                   openclaw_flags, out_p, err_p)
            wall = round(time.monotonic() - t0, 1)
            mcp_calls = read_mcp_log(root / "bench-tools.jsonl")
            # The proxy also sees the shell's startup probe (a compacted-tool
            # request) before the real task request; take the request with the
            # most tools so the recorded surface is the task's real one.
            exposed = max(proxy.requests, key=lambda r: r.get("n_tools") or 0,
                          default={})
            combined = list(run["tools"]) + [dict(c, status="mcp") for c in mcp_calls]
            verdict = evaluate(task, combined, run["final"])
            return {"id": task["id"], "domain": task["domain"], "title": task["title"],
                    "wall_seconds": wall, "shell_exit": run["exit"],
                    "profile": profile, "tool_profile": profile,
                    "mcp_servers": sorted(needed) if needed else "all",
                    "called_tools": verdict["called_tools"], "expected_tools": verdict["expected_tools"],
                    "missing_tools": verdict["missing_tools"], "tools_ok": verdict["tools_ok"],
                    "completed": verdict["completed"], "ok": verdict["ok"],
                    "turns": run.get("turns", len(combined)),
                    "tool_source": "mcp" if mcp_calls else ("shell" if run["tools"] else "none"),
                    "executed": combined, "mcp_calls": mcp_calls,
                    "shell_tools": run.get("shell_tool_names") or [],
                    "mcp_tools_ok": sum(1 for c in mcp_calls if c.get("ok")),
                    "exposed_direct_tools": exposed.get("n_tools"),
                    "exposed_tool_names": exposed.get("tool_names") or [],
                    "system_prompt_chars": exposed.get("system_chars"),
                    "timed_out": run.get("timed_out", False),
                    "shell_error": (run.get("shell_error") or "")[:300],
                    "shell_surface": run.get("surface") or {},
                    "final_content": (run["final"] or "")[:300],
                    "shell_stderr": run.get("stderr", "")[-500:]}

        for index, task in enumerate(tasks):
            if index > 0:
                # Recycle the model server between tasks. On small machines the
                # long shell prompts plus a grown KV cache can push the runtime
                # into a crash; a fresh server per task bounds that and isolates
                # a bad task from the rest of the suite.
                if not recycle():
                    print(json.dumps({"server_unavailable": True, "task": task["id"]}),
                          flush=True)
                    break
            elif proc.poll() is not None and not tripped.is_set():
                print(json.dumps({"restart": restarts, "before_task": task["id"],
                                  "exit": proc.returncode}, ensure_ascii=False), flush=True)
                proc = start_server()
                if not smp.wait_health(base, args.load_timeout, proc):
                    print(json.dumps({"server_unavailable": True, "task": task["id"]}),
                          flush=True)
                    break
            attempt = 0
            while True:
                row = run_task(task)
                # A row with no answer, no tool call and no MCP call is not a
                # model outcome: the request never reached the model (Vulkan
                # ``device lost`` / a mid-task crash the shell retried into a
                # 502). Retry it on a fresh server instead of recording noise.
                dead = (not row["completed"] and not row["mcp_calls"]
                        and not row["shell_tools"] and not row["exposed_direct_tools"])
                if dead and attempt < 2:
                    attempt += 1
                    print(json.dumps({"retry": attempt, "task": task["id"],
                                      "reason": row["shell_error"] or "no-model-response"},
                                     ensure_ascii=False), flush=True)
                    if not recycle():
                        break
                    continue
                break
            row["attempts"] = attempt + 1
            results.append(row)
            print(json.dumps({"id": row["id"], "ok": row["ok"], "tools_ok": row["tools_ok"],
                              "completed": row["completed"], "called": row["called_tools"],
                              "wall": row["wall_seconds"], "attempts": row["attempts"]},
                             ensure_ascii=False), flush=True)
    finally:
        proxy.stop()
        for p in server_procs:
            try:
                p.terminate()
                p.wait(timeout=10)
            except Exception:  # noqa: BLE001
                try:
                    p.kill()
                except Exception:  # noqa: BLE001
                    pass
        server_log.close()
        shutil.rmtree(root, ignore_errors=True)
    load["server_restarts"] = restarts

    by_domain = {}
    for row in results:
        bucket = by_domain.setdefault(row["domain"], {"total": 0, "passed": 0})
        bucket["total"] += 1
        if row["ok"]:
            bucket["passed"] += 1
    summary = {
        "tasks_total": len(results),
        "tasks_passed": sum(1 for r in results if r["ok"]),
        "tool_selection_passed": sum(1 for r in results if r["tools_ok"]),
        "completed": sum(1 for r in results if r["completed"]),
        "by_domain": by_domain,
        "total_prompt_tokens": 0,
        "total_completion_tokens": 0,
        "total_turns": sum(r["turns"] for r in results),
        "total_wall_seconds": round(sum(r["wall_seconds"] for r in results), 1),
    }
    report = {
        "schema": "paiesta-v2-agent-benchmark/1",
        "mode": "shell",
        "shell": args.shell,
        "version": args.version or None,
        "package": str(package),
        "tasks_file": str(pathlib.Path(args.tasks).resolve()),
        "model": pathlib.Path(args.model).name,
        "model_id": model_id,
        "flags": {"ctx": args.ctx, "ngl": args.ngl, "threads": args.threads,
                  "task_timeout": args.task_timeout, "max_tokens": args.max_tokens,
                  "thinking": args.thinking, "shell_exe": pathlib.Path(args.shell_exe).name,
                  "shell_config": shell_config or {}, "openclaw_flags": openclaw_flags},
        "load": load,
        "summary": summary,
        "results": results,
    }
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
