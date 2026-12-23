"""Beta 2 acceptance suite: contracts, adapters, governance, Mind events and tasks."""
from __future__ import annotations

import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

CORE = pathlib.Path(__file__).resolve().parents[1]
if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))

WORK_BASE = CORE.parents[3] / "validation"
WORK_BASE.mkdir(parents=True, exist_ok=True)
WORK = pathlib.Path(tempfile.mkdtemp(prefix="paiesta-beta2-", dir=WORK_BASE))
os.environ["PAYESTA_ROOT"] = str(WORK)
os.environ["PAYESTA_DATA_DIR"] = str(WORK / "data")
os.environ["PAYESTA_QAD_DB"] = str(WORK / "data" / "qad.sqlite")
os.environ["PAYESTA_CHRONICLE_DB"] = str(WORK / "data" / "chronicle.sqlite")
os.environ["PAYESTA_SKILLBOOK_DB"] = str(WORK / "data" / "skillbook.sqlite")
os.environ["PAIESTA_TASKS_DB"] = str(WORK / "data" / "tasks.sqlite")
os.environ["PAIESTA_CORE_DB"] = str(WORK / "data" / "core.sqlite")
os.environ["PAIESTA_CORE_TOKEN_FILE"] = str(WORK / "data" / "core-token")
os.environ["PAIESTA_OPENCLAW_CONFIG"] = str(WORK / "openclaw.json")
os.environ["PAIESTA_OPENCLAW_SKILLS_DIR"] = str(WORK / "openclaw-skills")
os.environ["PAIESTA_OPENCODE_SKILLS_DIR"] = str(WORK / "opencode-skills")
os.environ["PAIESTA_ADAPTER_STATE"] = str(WORK / "data" / "adapters.json")
os.environ["PYTHONUTF8"] = "1"

from integration import adapters, contracts, mcp_bridge, store, tool_governance  # noqa: E402
from integration.contracts import ContractError, new_id, now_utc  # noqa: E402
from integration.reference_client import ReferenceClient  # noqa: E402
from integration.service import CoreService  # noqa: E402
from tasks import store as task_store  # noqa: E402

CHECKS = 0


def check(name, condition, detail=None):
    global CHECKS
    CHECKS += 1
    if not condition:
        raise AssertionError(f"{name}: {detail}")
    print(f"PASS {CHECKS:02d} {name}")


def expect_error(name, code, fn):
    try:
        fn()
    except ContractError as exc:
        check(name, exc.code == code, {"expected": code, "actual": exc.code, "message": exc.message})
        return exc
    raise AssertionError(f"{name}: expected ContractError {code}")


def test_contracts():
    negotiated = contracts.negotiate("1.0", {"streaming": True})
    check("contract 1.0 negotiates", negotiated["contract_version"] == "1.0", negotiated)
    expect_error("unsupported contract version rejected", "unsupported_contract_version",
                 lambda: contracts.negotiate("9.9", {}))
    schema = contracts.agent_event_schema()
    check("event schema is versioned", schema["$id"] == "paiesta:agent-event:1.0", schema["$id"])
    event = {
        "schema_version": "1.0",
        "event_id": "evt-test-1",
        "event_type": "user_request",
        "occurred_utc": now_utc(),
        "client": {"client_id": "client-a", "adapter_id": "custom"},
        "session_id": "s-test",
        "correlation_id": "corr-test",
        "payload": {"text": "سلام"},
    }
    check("valid agent event accepted", contracts.validate_agent_event(event)["event_id"] == "evt-test-1")
    bad = dict(event, event_type="unknown")
    expect_error("unknown event type rejected", "invalid_event", lambda: contracts.validate_agent_event(bad))
    err = contracts.standard_error("x", "uncertain", "check outcome")
    check("uncertain errors are not retryable", err["error"]["retryable"] is False, err)


def test_adapters_and_sessions(service):
    health = service.health()
    check("Core starts without OpenCode", health["ok"] and not (WORK / "opencode.json").exists(), health)
    listed = service.adapters.list()
    check("OpenCode is optional and absent", listed["opencode"]["detected"] is False, listed["opencode"])
    (WORK / "openclaw.json").write_text(json.dumps({"gateway": {"mode": "local"}}), encoding="utf-8")
    openclaw = service.adapters.health("openclaw")
    check("OpenClaw adapter detects its own config", openclaw["healthy"] and openclaw["detected"], openclaw)
    generic = service.adapters.health("openai-compatible")
    check("generic OpenAI-compatible adapter is loopback-only",
          generic["healthy"] and "local_only" in generic["capabilities"], generic)
    custom = service.adapters.register_custom("custom-client", "Custom client", ["events", "tools"])
    check("custom adapter can register", custom["adapter_id"] == "custom-client", custom)
    connected = service.adapters.connect("openclaw")
    check("adapter connect state recorded", connected["connected"] and connected["enabled"], connected)
    disconnected = service.adapters.disconnect("openclaw")
    check("adapter disconnect state recorded", not disconnected["connected"], disconnected)

    registered = service.register_client({
        "client_id": "client-a", "adapter_id": "custom", "name": "Test client", "version": "1",
        "contract_version": "1.0", "capabilities": {"tools": True, "events": True},
    })
    check("client registers through contract", registered["client"]["client_id"] == "client-a", registered)
    session = service.create_session({"client_id": "client-a", "tool_profile": "memory-documents"})["session"]
    check("session context created", session["tool_profile"] == "memory-documents", session)
    tools = service.discover_tools(session["session_id"])
    names = {tool["name"] for tool in tools["tools"]}
    check("session discovers profile tools", "read_text" in names and "write_text" in names, names)
    check("profile hides scheduler tools", "task_create" not in names, names)
    return session["session_id"]


def test_tool_governance(service, session_id):
    result = service.call_tool({"session_id": session_id, "tool": "write_text",
                                "arguments": {"path": "outputs/beta2-first.txt", "text": "first"}})
    check("reference tool executes with IDs", result["ok"] and result["operation_id"] and result["correlation_id"],
          result)
    denied = service.call_tool({"session_id": session_id, "tool": "task_create",
                                "arguments": {"name": "x", "action": "memory_search",
                                              "interval_seconds": 60, "query": "x"}})
    check("profile denial is permanent", not denied["ok"] and denied["error"]["category"] == "permanent", denied)

    key = "idem-write-" + new_id()
    args = {"path": "outputs/beta2-governance.txt", "text": "verified beta2 output"}
    first = service.call_tool({"session_id": session_id, "tool": "write_text", "arguments": args,
                               "idempotency_key": key})
    check("high-impact write is verified", first["ok"] and first["verification"]["verified"], first)
    second = service.call_tool({"session_id": session_id, "tool": "write_text", "arguments": args,
                                "idempotency_key": key})
    check("idempotency replays without duplicate execution",
          second["ok"] and second["idempotent_replay"] and second["operation_id"] == first["operation_id"], second)
    check("verified file exists and reopens",
          (WORK / "outputs" / "beta2-governance.txt").read_text(encoding="utf-8") == args["text"])

    original = tool_governance.verify_result
    try:
        tool_governance.verify_result = lambda *a, **k: {
            "required": True, "verified": False, "method": "test", "detail": "forced failure"
        }
        uncertain_key = "idem-uncertain-" + new_id()
        uncertain = service.call_tool({
            "session_id": session_id, "tool": "write_text",
            "arguments": {"path": "outputs/beta2-uncertain.txt", "text": "x"},
            "idempotency_key": uncertain_key,
        })
        check("unverified success is reported uncertain",
              not uncertain["ok"] and uncertain["error"]["category"] == "uncertain", uncertain)
        replay = service.call_tool({
            "session_id": session_id, "tool": "write_text",
            "arguments": {"path": "outputs/beta2-uncertain.txt", "text": "x"},
            "idempotency_key": uncertain_key,
        })
        check("uncertain operation is not blindly retried",
              not replay["ok"] and replay["idempotent_replay"] and replay["error"]["category"] == "uncertain",
              replay)
    finally:
        tool_governance.verify_result = original


def test_events(service, session_id):
    event = {
        "schema_version": "1.0",
        "event_id": "evt-" + new_id(),
        "event_type": "user_request",
        "occurred_utc": now_utc(),
        "client": {"client_id": "client-a", "adapter_id": "custom", "name": "Test client", "version": "1"},
        "session_id": session_id,
        "correlation_id": "corr-" + new_id(),
        "payload": {"text": "قرارداد بتای دو با موفقیت ثبت شد", "outcome": "success"},
        "metadata": {"ui_theme": "dark", "client_only": True},
    }
    result = service.ingest_event(event)
    check("canonical event enters Chronicle", result["ok"] and result["episode_id"] > 0, result)
    mcp_dir = str(CORE / "mcp")
    if mcp_dir not in sys.path:
        sys.path.insert(0, mcp_dir)
    import mind_core
    episodes = mind_core.chronicle_episodes(after_id=result["episode_id"] - 1, limit=1)
    episode = episodes[0]
    check("client metadata is separated from portable payload",
          episode["client_id"] == "client-a" and '"ui_theme"' in episode["metadata_json"]
          and "ui_theme" not in episode["portable_json"], episode)
    secret_event = dict(event, event_id="evt-" + new_id(),
                        payload={"text": "api_key=sk-abcdefghijklmnopqrstuvwxyz123456"})
    expect_error("secret event rejected", "event_rejected", lambda: service.ingest_event(secret_event))
    return result["episode_id"]


def test_tasks(service, session_id, episode_id):
    created = service.create_task({"title": "Beta 2 durable workflow", "client_id": "client-a",
                                   "session_id": session_id})["task"]
    task_id = created["task_id"]
    check("durable task created", created["status"] == "created", created)
    running = service.transition_task(task_id, {"status": "running", "note": "started"})["task"]
    check("task transitions to running", running["status"] == "running" and running["started_utc"], running)
    checkpointed = service.checkpoint_task(task_id, {"state": "tool_phase", "note": "before tool",
                                                     "data": {"step": 1}})["task"]
    check("task checkpoint persisted", checkpointed["checkpoints"][-1]["state"] == "tool_phase", checkpointed)
    call = service.call_tool({"session_id": session_id, "tool": "write_text",
                              "arguments": {"path": "outputs/beta2-task-link.txt", "text": "linked"},
                              "task_id": task_id})
    check("task links tool operation", call["ok"] and any(
        link["kind"] == "tool_operation" and link["reference_id"] == call["operation_id"]
        for link in service.get_task(task_id)["task"]["links"]), call)
    try:
        service.transition_task(task_id, {"status": "completed"})
        check("completion requires verification", False, "completed without verification")
    except ContractError as exc:
        check("completion requires verification", exc.code == "verification_required", exc.code)
    service.verify_task(task_id, {"status": "verified", "detail": "write_text reopened and matched"})
    completed = service.transition_task(task_id, {"status": "completed", "note": "verified"})["task"]
    check("verified task completes", completed["status"] == "completed" and completed["verification_status"] == "verified",
          completed)

    second = service.create_task({"title": "Interrupted task", "client_id": "client-a",
                                  "session_id": session_id})["task"]
    service.transition_task(second["task_id"], {"status": "running"})
    recovered = task_store.recover_interrupted()
    interrupted = service.get_task(second["task_id"])["task"]
    check("restart marks running task interrupted", recovered >= 1 and interrupted["status"] == "interrupted",
          {"recovered": recovered, "task": interrupted})
    resumed = service.resume_task(second["task_id"])["task"]
    check("interrupted task resumes deterministically", resumed["status"] == "running" and resumed["retry_count"] == 1,
          resumed)

    blocked = service.create_task({"title": "Uncertain operation task", "client_id": "client-a",
                                   "session_id": session_id})["task"]
    service.transition_task(blocked["task_id"], {"status": "running"})
    original = tool_governance.verify_result
    try:
        tool_governance.verify_result = lambda *a, **k: {
            "required": True, "verified": False, "method": "test", "detail": "forced"
        }
        service.call_tool({"session_id": session_id, "tool": "write_text",
                           "arguments": {"path": "outputs/beta2-task-uncertain.txt", "text": "x"},
                           "task_id": blocked["task_id"]})
    finally:
        tool_governance.verify_result = original
    try:
        service.resume_task(blocked["task_id"])
        check("uncertain tool blocks resume", False, "resumed uncertain task")
    except ContractError as exc:
        check("uncertain tool blocks resume", exc.code == "uncertain_outcome_blocks_resume", exc.code)
    check("blocked task needs attention",
          service.get_task(blocked["task_id"])["task"]["status"] == "needs_attention")


def test_skill_export(service):
    mcp_dir = str(CORE / "mcp")
    if mcp_dir not in sys.path:
        sys.path.insert(0, mcp_dir)
    import mind_core
    saved = mind_core.skill_save("beta2-export", "Export through adapter", "# Steps\n1. Verify output",
                                 status="active")
    exported = service.export_skill({"skill_id": saved["id"], "adapter_id": "openclaw"})
    path = pathlib.Path(exported["export"]["path"])
    check("canonical skill exports through OpenClaw adapter",
          path.is_file() and "beta2-export" in path.read_text(encoding="utf-8"), exported)


def _free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_http_reference_client():
    port = _free_port()
    env = dict(os.environ, PAIESTA_CORE_API_PORT=str(port), PYTHONUTF8="1")
    proc = subprocess.Popen([sys.executable, str(CORE / "scripts" / "core_api.py")],
                            env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        deadline = time.time() + 15
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1) as response:
                    if response.status == 200:
                        break
            except Exception:
                time.sleep(0.2)
        else:
            raise AssertionError("Core API did not start")
        client = ReferenceClient.from_token_file(
            f"http://127.0.0.1:{port}", pathlib.Path(os.environ["PAIESTA_CORE_TOKEN_FILE"]),
            client_id="http-reference-client", adapter_id="custom",
        )
        client.connect()
        client.open_session(tool_profile="full")
        tools = client.discover_tools()
        result = client.call_tool("python_version", {})
        task = client.create_task("HTTP durable task")["task"]
        check("reference client connects, discovers and invokes",
              tools["count"] > 0 and result["ok"], {"tools": tools["count"], "result": result})
        check("reference client uses durable task API", task["task_id"].startswith("task-"), task)
        try:
            client._request("POST", "/v1/clients/register", {
                "client_id": "bad-version", "adapter_id": "custom", "contract_version": "9.9"
            })
            check("HTTP rejects unsupported contract", False, "accepted")
        except Exception as exc:
            check("HTTP rejects unsupported contract", getattr(exc, "status", 0) == 400, str(exc))
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def main():
    test_contracts()
    service = CoreService(WORK)
    session_id = test_adapters_and_sessions(service)
    test_tool_governance(service, session_id)
    episode_id = test_events(service, session_id)
    test_tasks(service, session_id, episode_id)
    test_skill_export(service)
    test_http_reference_client()
    print(f"ALL PASS: {CHECKS} beta2 checks")


if __name__ == "__main__":
    main()
