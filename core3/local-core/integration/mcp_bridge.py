"""Thin MCP stdio bridge used by the client-neutral Core API.

This module does not implement a second tool router. It reads the existing
module catalog and session profiles, then invokes the existing MCP modules
through the existing Adaptive Module Controller.
"""
from __future__ import annotations

import asyncio
import hashlib
import functools
import json
import os
import pathlib
import sys
import subprocess
import threading
import time
from typing import Any

from .contracts import ContractError
from .resource_pool import pool

HERE = pathlib.Path(__file__).resolve().parent
CORE = HERE.parent
MCP_DIR = CORE / "mcp"
CATALOG = MCP_DIR / "module-catalog.json"
PROFILES = MCP_DIR / "tool-profiles.json"
_catalog_lock = threading.Lock()


def root_dir() -> pathlib.Path:
    return pathlib.Path(os.environ.get("PAYESTA_ROOT", str(CORE.parent.parent)))


@functools.lru_cache(maxsize=4)
def _read_json(path, stamp):
    return json.loads(path.read_text(encoding="utf-8"))


def _stamp(path):
    info = path.stat()
    return info.st_mtime_ns, info.st_size


@functools.lru_cache(maxsize=2)
def _digest_sources(sources):
    digest = hashlib.sha256()
    for source, _ in sources:
        digest.update(source.name.encode())
        digest.update(source.read_bytes())
    return digest.hexdigest()


def _source_digest():
    return _digest_sources(tuple((source, _stamp(source)) for source in sorted(MCP_DIR.glob("*.py"))))


def load_catalog() -> dict:
    try:
        with _catalog_lock:
            digest = _source_digest()
            try:
                data = _read_json(CATALOG, _stamp(CATALOG))
            except (OSError, ValueError):
                data = {}
            if not isinstance(data, dict) or data.get("digest") != digest or not isinstance(data.get("modules"), dict):
                subprocess.run([sys.executable, str(MCP_DIR / "module_controller.py")],
                               cwd=str(CORE), check=True, capture_output=True, timeout=30)
                data = _read_json(CATALOG, _stamp(CATALOG))
                if not isinstance(data, dict) or data.get("digest") != digest or not isinstance(data.get("modules"), dict):
                    raise ValueError("Catalog regeneration did not match source")
            return data
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise ContractError("catalog_unavailable", "module catalog is unavailable") from exc


def load_profiles() -> dict:
    try:
        return _read_json(PROFILES, _stamp(PROFILES))
    except (OSError, ValueError) as exc:
        raise ContractError("profiles_unavailable", "tool profiles are unavailable") from exc


def all_tools() -> list[dict]:
    catalog = load_catalog()
    out = []
    for module, entry in catalog.get("modules", {}).items():
        for tool in entry.get("tools", []):
            item = dict(tool)
            item["module"] = module
            out.append(item)
    return out


def module_for_tool(tool_name: str) -> str | None:
    for tool in all_tools():
        if tool["name"] == tool_name:
            return tool["module"]
    return None


def allowed_tools(profile: str) -> list[dict]:
    tools = all_tools()
    if profile == "full":
        return tools
    profiles = load_profiles().get("profiles", {})
    if profile not in profiles:
        raise ContractError("invalid_tool_profile", f"unknown tool profile {profile!r}")
    allowed = set(profiles[profile].get("tools", []))
    return [tool for tool in tools if tool["name"] in allowed]


def _env_for(module: str, profile: str) -> dict[str, str]:
    root = root_dir()
    data = pathlib.Path(os.environ.get("PAYESTA_DATA_DIR", str(root / "data")))
    env = {
        "PAYESTA_ROOT": str(root),
        "PAYESTA_DATA_DIR": str(data),
        "PAYESTA_QAD_DB": str(data / "qad.sqlite"),
        "PAYESTA_CHRONICLE_DB": str(data / "chronicle.sqlite"),
        "PAYESTA_SKILLBOOK_DB": str(data / "skillbook.sqlite"),
        "PAIESTA_TOOL_PROFILE": profile,
        "PAIESTA_MODULE_" + module.upper(): "auto",
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    return env


def _result_payload(result: Any) -> dict:
    content = []
    for item in getattr(result, "content", []) or []:
        text = getattr(item, "text", None)
        if text is not None:
            content.append(text)
        else:
            content.append(str(item))
    return {
        "is_error": bool(getattr(result, "isError", False)),
        "content": content,
        "text": "\n".join(content),
    }


async def _run_stdio_call(params, tool: str, arguments: dict):
    from mcp import ClientSession
    from mcp.client.stdio import stdio_client

    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            return await session.call_tool(tool, arguments)


async def _call_async(tool: str, arguments: dict, profile: str, timeout_seconds: float,
                      cancel_event=None) -> dict:
    module = module_for_tool(tool)
    if module is None:
        raise ContractError("unknown_tool", f"tool {tool!r} is not in the module catalog")
    allowed = {item["name"] for item in allowed_tools(profile)}
    if tool not in allowed:
        raise ContractError(
            "tool_not_allowed",
            f"tool {tool!r} is not allowed by session profile {profile!r}",
            details={"profile": profile, "tool": tool},
        )
    try:
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
    except ImportError as exc:
        raise ContractError("mcp_unavailable", "MCP client runtime is not installed") from exc

    script = MCP_DIR / (module + ".py")
    if not script.is_file():
        raise ContractError("module_unavailable", f"MCP module file is missing: {script.name}")
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(script)],
        env=_env_for(module, profile),
        cwd=str(root_dir()),
    )
    timeout = max(0.1, float(timeout_seconds))
    key = (module, profile, str(root_dir().resolve()), tuple(sorted(params.env.items())), _source_digest(),
           hashlib.sha256(PROFILES.read_bytes()).hexdigest())
    task = asyncio.ensure_future(pool.call(key, params, tool, arguments))
    try:
        if cancel_event is None:
            result = await asyncio.wait_for(task, timeout=timeout)
        else:
            deadline = time.monotonic() + timeout
            while True:
                if cancel_event.is_set():
                    task.cancel()
                    raise ContractError(
                        "cancelled",
                        f"tool {tool!r} was cancelled before completion",
                        category="permanent",
                        details={"tool": tool},
                    )
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    task.cancel()
                    raise ContractError(
                        "tool_timeout",
                        f"tool {tool!r} did not finish within {timeout_seconds} seconds",
                        category="uncertain",
                        details={"tool": tool, "timeout_seconds": timeout_seconds},
                    )
                done, _ = await asyncio.wait({task}, timeout=min(0.1, remaining))
                if task in done:
                    result = task.result()
                    break
    except asyncio.TimeoutError as exc:
        raise ContractError(
            "tool_timeout",
            f"tool {tool!r} did not finish within {timeout_seconds} seconds",
            category="uncertain",
            details={"tool": tool, "timeout_seconds": timeout_seconds},
        ) from exc
    except ContractError:
        raise
    except asyncio.CancelledError as exc:
        raise ContractError(
            "cancelled",
            f"tool {tool!r} was cancelled before completion",
            category="permanent",
            details={"tool": tool},
        ) from exc
    except Exception as exc:
        raise ContractError(
            "tool_transport_error",
            f"tool {tool!r} transport failed: {type(exc).__name__}: {exc}",
            category="uncertain",
            details={"tool": tool},
        ) from exc
    finally:
        if not task.done():
            task.cancel()
            try:
                await task
            except BaseException:
                pass
    payload = _result_payload(result)
    if payload["is_error"]:
        raise ContractError(
            "tool_reported_error",
            payload["text"] or f"tool {tool!r} reported an error",
            category="recoverable",
            details={"tool": tool, "content": payload["content"]},
        )
    return payload


def call_tool(tool: str, arguments: dict | None = None, profile: str = "memory-documents",
              timeout_seconds: float = 30.0, cancel_event=None) -> dict:
    arguments = arguments or {}
    if not isinstance(arguments, dict):
        raise ContractError("invalid_arguments", "tool arguments must be an object")
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(_call_async(tool, arguments, profile, timeout_seconds, cancel_event))
    # The HTTP server runs in worker threads, so a running loop is unusual;
    # keep a clear error rather than silently nesting event loops.
    raise ContractError("event_loop_busy", "synchronous MCP bridge cannot run inside an active event loop")
