"""Benchmark MCP wrapper for the agent-level client-shell benchmark.

Paiesta's MCP modules run behind ``module_controller``, which keeps the FastMCP
tool surface lazy: the controller process answers ``tools/list`` (honouring
``PAIESTA_TOOL_PROFILE``) and spawns a ``--paiesta-worker`` child that actually
executes tools. To record real tool calls we therefore hook *two* points:

* the worker process (``FastMCP.call_tool``) - logs name, arguments, ok/error;
* the controller process (``Controller.start``) - forces the worker to boot
  through this same wrapper, so the hook survives into the child.

The product modules are not modified; only a copy inside a disposable
benchmark root and the module catalog (rebuilt to match) are touched.
"""
import json
import os
import pathlib
import runpy
import sys
import threading

from mcp.server.fastmcp import FastMCP


def _resolve_log() -> str:
    """Find the benchmark log path.

    Client shells do not always forward custom environment variables to MCP
    server processes, so fall back to a path derived from this file's location
    (the wrapper is copied to ``<benchmark-root>/mcp/_bench_wrap.py``).
    """
    env = os.environ.get("PAIESTA_BENCH_LOG")
    if env:
        return env
    try:
        return str(pathlib.Path(__file__).resolve().parent.parent / "bench-tools.jsonl")
    except Exception:  # noqa: BLE001
        return ""


LOG = _resolve_log()
WRAPPER = os.path.abspath(__file__)
_lock = threading.Lock()
_orig_call_tool = FastMCP.call_tool


def _log(record: dict) -> None:
    if not LOG:
        if os.environ.get("PAIESTA_BENCH_DEBUG"):
            sys.stderr.write("bench-wrap: LOG env is empty\n")
            sys.stderr.flush()
        return
    with _lock:
        try:
            with open(LOG, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError as exc:
            if os.environ.get("PAIESTA_BENCH_DEBUG"):
                sys.stderr.write(f"bench-wrap: log write failed: {exc!r}\n")
                sys.stderr.flush()


def _debug(kind: str) -> None:
    if os.environ.get("PAIESTA_BENCH_DEBUG"):
        sys.stderr.write(f"bench-wrap: {kind} pid={os.getpid()} LOG={LOG!r} "
                         f"env_log={os.environ.get('PAIESTA_BENCH_LOG')!r} argv={sys.argv[:3]}\n")
        sys.stderr.flush()
        _log({"tool": f"__{kind}__", "ok": True, "pid": os.getpid(),
              "log_env": LOG, "argv": sys.argv[:3]})


async def _logged_call_tool(self, name, arguments):
    ok = True
    error = None
    try:
        return await _orig_call_tool(self, name, arguments)
    except Exception as exc:  # noqa: BLE001
        ok = False
        error = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        record = {"tool": name, "ok": ok, "error": error, "pid": os.getpid()}
        try:
            record["args"] = {k: str(v)[:300] for k, v in (arguments or {}).items()}
        except Exception:  # noqa: BLE001
            record["args"] = {}
        _log(record)


FastMCP.call_tool = _logged_call_tool
_debug("import")

# Worker invocation: run the real module with the original argv.
if "--paiesta-worker" in sys.argv:
    _debug("worker-boot")
    target = os.environ.get("PAIESTA_BENCH_TARGET")
    if not target:
        raise SystemExit("PAIESTA_BENCH_TARGET is not set for the worker")
    sys.argv = [target, "--paiesta-worker"]
    runpy.run_path(target, run_name="__main__")
    raise SystemExit(0)

if len(sys.argv) < 2:
    raise SystemExit("usage: _bench_wrap.py <module.py> [args...]")

target = os.path.abspath(sys.argv[1])
os.environ["PAIESTA_BENCH_TARGET"] = target
sys.argv = [target] + sys.argv[2:]

try:
    import module_controller  # sibling module in the same directory

    _orig_start = module_controller.Controller.start

    def _start(self):
        self.script = WRAPPER
        return _orig_start(self)

    module_controller.Controller.start = _start
except Exception:  # noqa: BLE001 - controller is optional (resident mode)
    pass

runpy.run_path(target, run_name="__main__")
