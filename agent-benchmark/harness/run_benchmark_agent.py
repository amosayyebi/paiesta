"""Paiesta 2.0.0 agent-level benchmark (V2-B03b).

Starts llama-server with a GGUF model, offers a session tool profile to the
model, executes the model's tool calls against the real MCP modules in a
disposable root, and records tool calls, steps, tokens, time to first token
and tool-level success.

Success here means the model selected the expected tools, each call had the
expected outcome (an error only where the task expects one) and the model
finished with an answer. It is a tool-selection/execution measure, not an
exact-argument match against the deterministic direct plan.
"""
import argparse
import json
import os
import pathlib
import shutil
import subprocess
import sys
import threading
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import run_benchmark as rb  # noqa: E402
import small_model_probe as smp  # noqa: E402

DOMAIN_PROFILE = {
    "memory": "memory-documents",
    "general": "memory-documents",
    "document": "memory-documents",
    "scheduler": "scheduler",
    "web": "search",
}

SEARXNG_SCHEMAS = {
    "web_search": {
        "description": "Free web search through localhost SearXNG.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string"},
            "engine": {"type": "string", "default": "auto"},
            "max_results": {"type": "integer", "default": 5},
            "language": {"type": "string", "default": "en"},
            "profile": {"type": "string", "default": "general"},
        }, "required": ["query"]},
    },
    "web_read": {
        "description": "Read a public HTTPS page.",
        "parameters": {"type": "object", "properties": {
            "url": {"type": "string"},
            "max_chars": {"type": "integer", "default": 12000},
        }, "required": ["url"]},
    },
    "research_audit": {
        "description": "Read the stored research audit trail.",
        "parameters": {"type": "object", "properties": {
            "research_id": {"type": "string", "default": ""},
            "limit": {"type": "integer", "default": 30},
        }},
    },
    "search_health": {
        "description": "Probe enabled SearXNG engines.",
        "parameters": {"type": "object", "properties": {}},
    },
}
SEARXNG_TOOLS = set(SEARXNG_SCHEMAS)


def _load_catalog(root):
    catalog = json.loads((root / "mcp" / "module-catalog.json").read_text(encoding="utf-8"))
    by_name = {}
    for module, info in catalog["modules"].items():
        for tool in info["tools"]:
            by_name[tool["name"]] = (module, tool)
    return by_name


def _tool_schemas(root, profile, by_name):
    profiles = json.loads((root / "mcp" / "tool-profiles.json").read_text(encoding="utf-8"))["profiles"]
    names = list(profiles[profile]["tools"])
    schemas = []
    for name in names:
        if name not in by_name:
            continue
        _, tool = by_name[name]
        schemas.append({"type": "function", "function": {
            "name": name,
            "description": tool.get("description", ""),
            "parameters": tool.get("inputSchema") or {"type": "object", "properties": {}},
        }})
    for name, spec in SEARXNG_SCHEMAS.items():
        schemas.append({"type": "function", "function": {
            "name": name, "description": spec["description"], "parameters": spec["parameters"]}})
    return schemas


def _import_all(root):
    modules = {}
    for name in ("qad", "general", "office", "scheduler_mcp", "searxng_mcp", "mind", "user_documents"):
        try:
            modules[name] = __import__(name)
        except Exception:  # noqa: BLE001
            modules[name] = None
    return modules


def _exec_tool(name, raw_args, modules, by_name):
    if name in SEARXNG_TOOLS:
        module = modules.get("searxng_mcp")
    else:
        entry = by_name.get(name)
        module = modules.get(entry[0]) if entry else None
    if module is None:
        return {"ok": False, "text": "unknown tool"}
    fn = getattr(module, name, None)
    if fn is None:
        return {"ok": False, "text": "tool not found"}
    try:
        args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
        if not isinstance(args, dict):
            raise ValueError("arguments must be a JSON object")
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "text": f"bad arguments: {exc}"}
    try:
        return {"ok": True, "text": rb._as_text(fn(**args))}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "text": f"{type(exc).__name__}: {exc}"}


def _timings(resp):
    t = resp.get("timings") or {}
    prompt_ms = t.get("prompt_ms") or 0.0
    predicted_ms = t.get("predicted_ms") or 0.0
    predicted_n = t.get("predicted_n") or 0
    ttft = prompt_ms + (predicted_ms / predicted_n if predicted_n else 0.0)
    return {"prompt_n": t.get("prompt_n"), "predicted_n": predicted_n,
            "prompt_ms": round(prompt_ms, 1), "predicted_ms": round(predicted_ms, 1),
            "ttft_ms": round(ttft, 1)}


def _run_task(task, base, tools, modules, by_name, max_steps, thinking, system_prompt):
    messages = [{"role": "system", "content": system_prompt},
                {"role": "user", "content": task["prompt"]}]
    executed = []
    turns = []
    final_content = ""
    completed = False
    for _ in range(max_steps):
        payload = {
            "messages": messages,
            "temperature": 0,
            "max_tokens": 256,
            "chat_template_kwargs": {"enable_thinking": bool(thinking)},
            "tools": tools,
            "tool_choice": "auto",
        }
        try:
            resp = smp.post(base + "/v1/chat/completions", payload, timeout=300)
        except Exception as exc:  # noqa: BLE001
            turns.append({"error": repr(exc)})
            break
        msg = resp["choices"][0]["message"]
        calls = msg.get("tool_calls") or []
        timings = _timings(resp)
        turns.append({"tool_calls": [c.get("function", {}).get("name") for c in calls],
                      "finish_reason": resp["choices"][0].get("finish_reason"), **timings})
        assistant = {"role": "assistant", "content": msg.get("content") or ""}
        if calls:
            assistant["tool_calls"] = calls
            messages.append(assistant)
            for call in calls:
                fn = call.get("function", {})
                name = fn.get("name")
                outcome = _exec_tool(name, fn.get("arguments"), modules, by_name)
                executed.append({"tool": name, "ok": outcome["ok"],
                                 "args": (fn.get("arguments") or "")[:400],
                                 "text": outcome["text"][:600]})
                messages.append({"role": "tool", "tool_call_id": call.get("id"),
                                 "content": outcome["text"][:2000]})
        else:
            final_content = (msg.get("content") or "").strip()
            completed = bool(final_content)
            break

    direct_steps = task["direct"]["steps"]
    expected = [s["tool"] for s in direct_steps]
    expect_err = {s["tool"]: bool(s.get("expect_error")) for s in direct_steps}
    called = [e["tool"] for e in executed]
    missing = [t for t in expected if t not in called]
    outcome_ok = True
    for tool in expected:
        calls = [e for e in executed if e["tool"] == tool]
        if not calls:
            outcome_ok = False
        elif expect_err.get(tool):
            outcome_ok = outcome_ok and any(not c["ok"] for c in calls)
        else:
            outcome_ok = outcome_ok and any(c["ok"] for c in calls)
    tools_ok = not missing and outcome_ok
    prompt_tokens = sum(t.get("prompt_n") or 0 for t in turns)
    completion_tokens = sum(t.get("predicted_n") or 0 for t in turns)
    return {
        "id": task["id"], "domain": task["domain"], "title": task["title"],
        "expected_tools": expected, "called_tools": called,
        "missing_tools": missing, "tools_ok": tools_ok, "completed": completed,
        "ok": tools_ok and completed,
        "turns": len(turns), "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "first_turn_ttft_ms": turns[0].get("ttft_ms") if turns else None,
        "executed": executed,
        "final_content": final_content[:300],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", required=True)
    parser.add_argument("--tasks", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--server", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--ctx", type=int, default=4096)
    parser.add_argument("--ngl", type=int, default=999)
    parser.add_argument("--port", type=int, default=9942)
    parser.add_argument("--threads", type=int, default=5)
    parser.add_argument("--max-steps", type=int, default=5)
    parser.add_argument("--thinking", action="store_true")
    parser.add_argument("--floor-mib", type=int, default=300)
    parser.add_argument("--load-timeout", type=int, default=180)
    parser.add_argument("--only", default="")
    parser.add_argument("--task", default="")
    parser.add_argument("--work-base", default=str(
        pathlib.Path(__file__).resolve().parents[1] / "work"))
    args = parser.parse_args()

    package = pathlib.Path(args.package).resolve()
    tasks_doc = json.loads(pathlib.Path(args.tasks).read_text(encoding="utf-8"))
    tasks = tasks_doc["tasks"]
    if args.only:
        tasks = [t for t in tasks if t["domain"] == args.only]
    if args.task:
        tasks = [t for t in tasks if t["id"] == args.task]

    root = rb._prepare_root(package, args.work_base)
    modules = _import_all(root)
    if modules.get("qad") is not None:
        modules["qad"].connect()
    by_name = _load_catalog(root)

    cmd = [args.server, "-m", args.model, "--ctx-size", str(args.ctx), "--parallel", "1",
           "--cache-type-k", "q8_0", "--cache-type-v", "q8_0", "-ngl", str(args.ngl),
           "--threads", str(args.threads), "--threads-batch", str(args.threads),
           "--flash-attn", "auto", "--jinja", "--host", "127.0.0.1", "--port", str(args.port)]
    server_log = open(pathlib.Path(args.out).with_suffix(".server.log"), "w",
                      encoding="utf-8", errors="replace")
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    started = time.monotonic()
    proc = subprocess.Popen(cmd, stdout=server_log, stderr=subprocess.STDOUT,
                            cwd=str(pathlib.Path(args.server).parent), creationflags=flags)
    base = f"http://127.0.0.1:{args.port}"
    tripped = threading.Event()

    def watchdog():
        while proc.poll() is None and not tripped.is_set():
            free = smp.avail_mib()
            if free is not None and free < args.floor_mib:
                tripped.set()
                try:
                    proc.terminate()
                except OSError:
                    pass
                return
            time.sleep(0.5)

    threading.Thread(target=watchdog, daemon=True).start()
    system_prompt = (
        "You are Paiesta, a local assistant with access to the provided tools. "
        "Whenever the user asks you to save, remember, search, update, schedule, create, "
        "read, list, verify, count or check something, you MUST call the matching tool "
        "instead of answering from memory. Call a tool before you answer. "
        "Every file path you pass to a tool MUST start with 'outputs/', for example "
        "'outputs/bench/report.docx'. Never use absolute paths and never omit the "
        "'outputs/' prefix. "
        "After the tool result, answer briefly in the user's language."
    )
    results = []
    try:
        ready = smp.wait_health(base, args.load_timeout, proc)
        load = {"ready": ready, "load_seconds": round(time.monotonic() - started, 2),
                "model": pathlib.Path(args.model).name, "ctx": args.ctx,
                "avail_mib_after_load": smp.avail_mib(), "watchdog_tripped": tripped.is_set()}
        if not ready:
            report = {"schema": "paiesta-v2-agent-benchmark/1", "load": load, "results": []}
            pathlib.Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                                              encoding="utf-8")
            print(json.dumps({"ready": False, "load": load}, ensure_ascii=False))
            return 1
        for task in tasks:
            profile = DOMAIN_PROFILE.get(task["domain"], "memory-documents")
            tools = _tool_schemas(root, profile, by_name)
            row = _run_task(task, base, tools, modules, by_name, args.max_steps,
                            args.thinking, system_prompt)
            row["profile"] = profile
            row["tool_schema_count"] = len(tools)
            results.append(row)
            print(json.dumps({"id": row["id"], "ok": row["ok"], "tools_ok": row["tools_ok"],
                              "completed": row["completed"], "called": row["called_tools"],
                              "turns": row["turns"]}, ensure_ascii=False), flush=True)
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=10)
        except Exception:  # noqa: BLE001
            proc.kill()
        server_log.close()
        shutil.rmtree(root, ignore_errors=True)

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
        "total_prompt_tokens": sum(r["prompt_tokens"] for r in results),
        "total_completion_tokens": sum(r["completion_tokens"] for r in results),
        "total_turns": sum(r["turns"] for r in results),
    }
    report = {
        "schema": "paiesta-v2-agent-benchmark/1",
        "mode": "agent",
        "package": str(package),
        "tasks_file": str(pathlib.Path(args.tasks).resolve()),
        "model": pathlib.Path(args.model).name,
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
