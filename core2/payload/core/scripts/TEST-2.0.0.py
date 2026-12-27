"""Paiesta 2.0.0 acceptance suite: runtime control, durable worker, context, model layer."""
from __future__ import annotations

import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile

CORE = pathlib.Path(__file__).resolve().parents[1]
if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))

WORK_BASE = CORE.parents[3] / "validation"
WORK_BASE.mkdir(parents=True, exist_ok=True)
WORK = pathlib.Path(tempfile.mkdtemp(prefix="paiesta-200-", dir=WORK_BASE))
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

from integration import store, tool_governance  # noqa: E402
from integration.contracts import ContractError, new_id  # noqa: E402
from integration.reference_client import ReferenceClient  # noqa: E402
from integration.service import CoreService  # noqa: E402

CHECKS = 0


def check(name, condition, detail=None):
    global CHECKS
    CHECKS += 1
    if not condition:
        raise AssertionError(f"{name}: {detail}")
    print(f"PASS {CHECKS:02d} {name}")


def test_cancellation(service, session_id):
    pre = "corr-precancel-" + new_id()
    service.cancel_tool({"correlation_id": pre})
    pre_result = service.call_tool({"session_id": session_id, "tool": "python_version",
                                    "arguments": {}, "correlation_id": pre})
    check("pre-cancelled call is rejected",
          not pre_result["ok"] and pre_result["error"]["code"] == "cancelled", pre_result)
    store.clear_cancel_request(pre)

    started = threading.Event()
    original = tool_governance.mcp_bridge.call_tool

    def slow_call(tool, arguments=None, profile="memory-documents", timeout_seconds=30.0,
                  cancel_event=None):
        started.set()
        for _ in range(200):
            if cancel_event is not None and cancel_event.is_set():
                raise ContractError("cancelled", "cancelled by test", category="permanent")
            time.sleep(0.05)
        return {"text": "late", "content": ["late"], "is_error": False}

    tool_governance.mcp_bridge.call_tool = slow_call
    try:
        corr = "corr-livecancel-" + new_id()
        box: dict = {}

        def run():
            box["result"] = service.call_tool({
                "session_id": session_id, "tool": "python_version",
                "arguments": {}, "correlation_id": corr,
            })

        worker = threading.Thread(target=run)
        worker.start()
        started.wait(5)
        service.cancel_tool({"correlation_id": corr, "reason": "user pressed stop"})
        worker.join(10)
        result = box.get("result") or {}
        check("running call is cancelled promptly",
              not result.get("ok") and (result.get("error") or {}).get("code") == "cancelled",
              result)
    finally:
        tool_governance.mcp_bridge.call_tool = original


def test_approvals(service, session_id):
    session = service.create_session({
        "client_id": "client-a", "tool_profile": "memory-documents",
        "policy": {"require_approval": True},
    })["session"]
    sid = session["session_id"]
    corr = "corr-approval-" + new_id()
    args = {"path": "outputs/approval-target.txt", "text": "approved write"}
    blocked = service.call_tool({"session_id": sid, "tool": "write_text",
                                 "arguments": args, "correlation_id": corr})
    check("side effect blocked without approval",
          not blocked["ok"] and blocked["error"]["code"] == "approval_required"
          and blocked["error"]["details"].get("approval_id"), blocked)
    approval_id = blocked["error"]["details"]["approval_id"]
    pending = service.list_approvals(status="pending", session_id=sid)
    check("pending approval is listed",
          any(a["approval_id"] == approval_id for a in pending["approvals"]), pending)
    mismatch = service.call_tool({
        "session_id": sid, "tool": "write_text",
        "arguments": {"path": "outputs/other.txt", "text": "x"},
        "correlation_id": corr, "approval_id": approval_id,
    })
    check("approval mismatch is rejected",
          not mismatch["ok"] and mismatch["error"]["code"] == "approval_mismatch", mismatch)
    decided = service.decide_approval(approval_id, {"decision": "approved", "decided_by": "owner"})
    check("approval decision recorded", decided["approval"]["status"] == "approved", decided)
    allowed = service.call_tool({"session_id": sid, "tool": "write_text", "arguments": args,
                                 "correlation_id": corr, "approval_id": approval_id})
    check("approved side effect runs and verifies",
          allowed["ok"] and allowed["verification"]["verified"], allowed)

    corr2 = "corr-reject-" + new_id()
    args2 = {"path": "outputs/rejected.txt", "text": "no"}
    blocked2 = service.call_tool({"session_id": sid, "tool": "write_text",
                                  "arguments": args2, "correlation_id": corr2})
    approval2 = blocked2["error"]["details"]["approval_id"]
    service.decide_approval(approval2, {"decision": "rejected", "decided_by": "owner"})
    rejected = service.call_tool({"session_id": sid, "tool": "write_text", "arguments": args2,
                                  "correlation_id": corr2, "approval_id": approval2})
    check("rejected approval blocks execution",
          not rejected["ok"] and rejected["error"]["code"] == "approval_rejected", rejected)


def test_retry(service, session_id):
    calls = {"n": 0}
    original = tool_governance.mcp_bridge.call_tool

    def flaky(tool, arguments=None, profile="memory-documents", timeout_seconds=30.0,
              cancel_event=None):
        calls["n"] += 1
        if calls["n"] == 1:
            raise ContractError("tool_reported_error", "temporary failure", category="recoverable")
        return {"text": "ok", "content": ["ok"], "is_error": False}

    tool_governance.mcp_bridge.call_tool = flaky
    try:
        result = service.call_tool({"session_id": session_id, "tool": "python_version",
                                    "arguments": {}, "max_attempts": 3,
                                    "backoff_base_seconds": 0.01})
        check("recoverable error is retried", result["ok"] and result["attempts"] == 2, result)
        attempts = store.list_attempts(result["operation_id"])
        check("retry attempts are audited",
              len(attempts) == 2 and attempts[0]["outcome"] == "retry", attempts)
    finally:
        tool_governance.mcp_bridge.call_tool = original

    def uncertain_call(tool, arguments=None, profile="memory-documents", timeout_seconds=30.0,
                       cancel_event=None):
        raise ContractError("tool_timeout", "timed out", category="uncertain")

    tool_governance.mcp_bridge.call_tool = uncertain_call
    try:
        result = service.call_tool({"session_id": session_id, "tool": "python_version",
                                    "arguments": {}, "max_attempts": 3,
                                    "backoff_base_seconds": 0.01})
        check("uncertain error is never retried",
              not result["ok"] and result["error"]["category"] == "uncertain"
              and result["attempts"] == 1, result)
    finally:
        tool_governance.mcp_bridge.call_tool = original


def test_worker(service, session_id):
    task = service.create_task({"title": "Worker task", "client_id": "client-a",
                                "session_id": session_id})["task"]
    tid = task["task_id"]
    steps = [
        {"tool": "write_text", "arguments": {"path": "outputs/worker-1.txt", "text": "one"}},
        {"tool": "write_text", "arguments": {"path": "outputs/worker-2.txt", "text": "two"}},
    ]
    result = service.run_task(tid, {"session_id": session_id, "steps": steps, "owner": "w1"})
    check("worker runs all steps and completes",
          result["ok"] and result["task"]["status"] == "completed"
          and len(result["steps"]) == 2, result)
    check("worker verified the task", result["task"]["verification_status"] == "verified",
          result["task"])

    task2 = service.create_task({"title": "Resume task", "client_id": "client-a",
                                 "session_id": session_id})["task"]
    tid2 = task2["task_id"]
    service.transition_task(tid2, {"status": "running"})
    first = service.call_tool({
        "session_id": session_id, "tool": "write_text",
        "arguments": {"path": "outputs/worker-resume-1.txt", "text": "r1"},
        "idempotency_key": f"{tid2}:step:0", "task_id": tid2,
    })
    check("first step executed before simulated crash", first["ok"], first)
    service.checkpoint_task(tid2, {"state": "step_done", "note": "step 0 done",
                                   "data": {"index": 0, "tool": "write_text"}})
    steps2 = [
        {"tool": "write_text", "arguments": {"path": "outputs/worker-resume-1.txt", "text": "r1"}},
        {"tool": "write_text", "arguments": {"path": "outputs/worker-resume-2.txt", "text": "r2"}},
    ]
    resumed = service.run_task(tid2, {"session_id": session_id, "steps": steps2, "owner": "w2"})
    check("resume skips completed step without duplicate side effect",
          resumed["ok"] and len(resumed["steps"]) == 1 and resumed["steps"][0]["index"] == 1,
          resumed)

    task3 = service.create_task({"title": "Cancel task", "client_id": "client-a",
                                 "session_id": session_id})["task"]
    service.transition_task(task3["task_id"], {"status": "running"})
    cancelled = service.cancel_task(task3["task_id"])
    check("running task can be interrupted", cancelled["task"]["status"] == "cancelled", cancelled)


def test_context_assembly(service, session_id):
    mcp_dir = str(CORE / "mcp")
    if mcp_dir not in sys.path:
        sys.path.insert(0, mcp_dir)
    import mind_core
    import qad
    qad.memory_add("beta3-deploy", "Deployment uses the standard llama-server router on port 9931")
    mind_core.skill_save("beta3-skill", "Deployment helper skill", "# Steps\n1. Verify router",
                         status="active")
    context = service.assemble_context({"session_id": session_id, "query": "deployment router"})
    check("context assembly returns memory within budget",
          context["ok"]
          and context["budget"]["recall_tokens_used"] <= context["budget"]["recall_budget_tokens"],
          context)
    check("context assembly includes active skill index",
          any(s["name"] == "beta3-skill" for s in context["skills"]["items"]), context["skills"])
    check("context assembly returns session policy",
          context["policy"]["tool_profile"] == "memory-documents", context["policy"])


def test_agent_profile(service):
    session = service.create_session({"client_id": "client-a", "tool_profile": "agent"})["session"]
    tools = service.discover_tools(session["session_id"])
    names = {tool["name"] for tool in tools["tools"]}
    check("agent profile exposes agent_event", "agent_event" in names, names)
    check("agent profile hides scheduler tools", "task_create" not in names, names)
    profiles = json.loads((CORE / "mcp" / "tool-profiles.json").read_text(encoding="utf-8"))
    check("agent profile declares a schema budget",
          profiles["profiles"]["agent"]["max_est_tokens"] <= 3000,
          profiles["profiles"]["agent"])


def test_verification_coverage():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="paiesta-verify-", dir=WORK))
    text_file = tmp / "note.txt"
    text_file.write_text("hello", encoding="utf-8")
    pdf_file = tmp / "doc.pdf"
    pdf_file.write_bytes(b"%PDF-1.4 minimal")
    docx_file = tmp / "doc.docx"
    with zipfile.ZipFile(docx_file, "w") as archive:
        archive.writestr("word/document.xml", "<w:document/>")

    def verified(tool, payload, arguments=None):
        return tool_governance.verify_result(tool, arguments or {}, payload)["verified"]

    check("home_write_text verified", verified(
        "home_write_text", {"text": json.dumps({"ok": True, "path": str(text_file)})},
        {"text": "hello"}))
    check("documents_write_text verified",
          verified("documents_write_text", {"text": str(text_file)}))
    check("home_copy_file verified", verified(
        "home_copy_file", {"text": json.dumps({"ok": True, "path": str(text_file)})}))
    check("documents_publish_output verified",
          verified("documents_publish_output", {"text": str(text_file)}))
    check("docx_to_pdf verified", verified("docx_to_pdf", {"text": str(pdf_file)}))
    check("documents_create_word_pdf verified", verified(
        "documents_create_word_pdf",
        {"text": json.dumps({"ok": True, "docx": str(docx_file), "pdf": str(pdf_file)})}))


def test_audit_and_metrics(service):
    audit = service.audit(limit=10)
    check("audit returns operations", audit["ok"] and audit["count"] >= 1, audit["count"])
    metrics = service.metrics()
    check("metrics reports operations, tasks and approvals",
          metrics["ok"] and "operations" in metrics and "tasks" in metrics
          and "approvals" in metrics, metrics)


def _free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_http_new_routes():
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
            client_id="http-200-client", adapter_id="custom",
        )
        client.connect()
        client.open_session(tool_profile="full")
        context = client.assemble_context("deployment")
        check("HTTP context assemble", context["ok"] and "budget" in context, context)
        check("HTTP metrics", client.metrics()["ok"])
        check("HTTP approvals list", client.list_approvals()["ok"])
        task = client.create_task("HTTP worker task")["task"]
        run = client.run_task(task["task_id"], [
            {"tool": "write_text", "arguments": {"path": "outputs/http-worker.txt", "text": "h"}}])
        check("HTTP worker runs task", run["ok"] and run["task"]["status"] == "completed", run)
        check("HTTP cancel endpoint", client.cancel_tool("corr-http-cancel")["ok"])
        check("HTTP audit endpoint", client.audit()["ok"])
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def main():
    service = CoreService(WORK)
    service.register_client({"client_id": "client-a", "adapter_id": "custom",
                             "name": "Test client", "version": "1",
                             "contract_version": "1.0",
                             "capabilities": {"tools": True, "events": True}})
    session_id = service.create_session({
        "client_id": "client-a", "tool_profile": "memory-documents"})["session"]["session_id"]
    test_cancellation(service, session_id)
    test_approvals(service, session_id)
    test_retry(service, session_id)
    test_worker(service, session_id)
    test_context_assembly(service, session_id)
    test_agent_profile(service)
    test_verification_coverage()
    test_audit_and_metrics(service)
    test_http_new_routes()
    print(f"ALL PASS: {CHECKS} paiesta 2.0.0 checks")


if __name__ == "__main__":
    main()
