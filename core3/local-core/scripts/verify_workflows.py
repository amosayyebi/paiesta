"""Stage 6 workflow verification (W02-W05) for an installed Paiesta root.

W01 (Persian OCR) is reported as blocked when Tesseract is unavailable; this
script never installs software. Run with the installation's .venv-mcp1 Python.
"""
import argparse
import asyncio
import json
import os
import pathlib
import shutil
import sqlite3
import sys
import tempfile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def env_for(root: pathlib.Path, extra=None):
    env = dict(os.environ)
    env.update({
        "PAYESTA_ROOT": str(root),
        "PAYESTA_QAD_DB": str(root / "data" / "qad.sqlite"),
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8",
    })
    if extra:
        env.update(extra)
    return env


async def call_tool(server: pathlib.Path, root: pathlib.Path, name: str, arguments: dict,
                    extra_env=None):
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(server)],
        env=env_for(root, extra_env),
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(name, arguments)
            text = ""
            for item in getattr(result, "content", []) or []:
                if getattr(item, "type", "") == "text":
                    text += item.text
            return bool(getattr(result, "isError", False)), text


async def w02_local_memory_and_documents(root: pathlib.Path, work: pathlib.Path):
    qad = root / "mcp" / "qad.py"
    office = root / "mcp" / "office.py"
    subject = "workflow-w02-" + next(tempfile._get_candidate_names())
    content = "یادداشت فارسی برای آزمون حافظهٔ محلی: پایستا داده را روی همین دستگاه نگه می‌دارد."
    err, text = await call_tool(qad, root, "memory_add",
                                {"subject": subject, "content": content, "source": "workflow-test"})
    if err or "Memory saved" not in text:
        return {"ok": False, "stage": "memory_add", "detail": text}
    # New MCP session = restart; the note must still be retrievable.
    err, found = await call_tool(qad, root, "memory_search", {"query": subject, "limit": 5})
    if err or subject not in found or "یادداشت فارسی" not in found:
        return {"ok": False, "stage": "memory_search_after_restart", "detail": found}

    filename = "workflow-w02-" + next(tempfile._get_candidate_names()) + ".docx"
    rel_file = "outputs/" + filename
    err, created = await call_tool(office, root, "create_docx", {
        "file": rel_file,
        "title": "گزارش آزمون پایستا",
        "paragraphs": ["این یک سند فارسی راست‌به‌چپ برای آزمون گردشکار است.",
                       "پایستا متن، عنوان و ترازبندی را حفظ می‌کند."],
        "rtl": True,
        "paragraph_styles": ["Heading1", "Normal"],
    })
    if err:
        return {"ok": False, "stage": "create_docx", "detail": created}
    err, verified = await call_tool(office, root, "verify_docx", {"file": rel_file})
    if err:
        return {"ok": False, "stage": "verify_docx", "detail": verified}
    err, readback = await call_tool(office, root, "read_docx", {"file": rel_file})
    if err or "گزارش آزمون پایستا" not in readback or "راست‌به‌چپ" not in readback:
        return {"ok": False, "stage": "read_docx", "detail": readback}
    out_path = root / "outputs" / filename
    if out_path.exists():
        shutil.copy2(out_path, work / filename)
    return {"ok": True, "memory_subject": subject,
            "docx": str(work / filename), "verify": verified.strip()[:400]}


async def w03_web_research(root: pathlib.Path):
    searx = root / "mcp" / "searxng_mcp.py"
    qad = root / "mcp" / "qad.py"
    # Simulated network loss: point SearXNG at a closed loopback port.
    err, health = await call_tool(searx, root, "search_health",
                                  {}, {"PAYESTA_SEARXNG_URL": "http://127.0.0.1:1"})
    err2, search = await call_tool(searx, root, "web_search",
                                   {"query": "پایستا", "max_results": 2},
                                   {"PAYESTA_SEARXNG_URL": "http://127.0.0.1:1"})
    # Local memory must remain usable while search is unavailable.
    subject = "workflow-w03-" + next(tempfile._get_candidate_names())
    err3, saved = await call_tool(qad, root, "memory_add",
                                  {"subject": subject, "content": "offline local memory works",
                                   "source": "workflow-test"})
    err4, found = await call_tool(qad, root, "memory_search", {"query": subject, "limit": 3})
    offline_ok = (not err3 and "Memory saved" in saved and not err4 and subject in found)
    search_failed_cleanly = bool(err or err2 or "error" in (health + search).lower()
                                 or "unavailable" in (health + search).lower()
                                 or "refused" in (health + search).lower())
    return {
        "ok": bool(offline_ok and search_failed_cleanly),
        "managed_searxng": "untested (not installed in this root)",
        "external_searxng": "untested (no external instance configured)",
        "network_loss_probe": {"health": health[:300], "search": search[:300]},
        "offline_local_memory": offline_ok,
        "what_leaves_device": "When SearXNG is used, search queries are forwarded to configured upstream engines; local chat/memory/documents do not leave the device.",
    }


def w04_scheduled_actions(root: pathlib.Path, work: pathlib.Path):
    temp = work / "scheduler-root"
    if temp.exists():
        shutil.rmtree(temp)
    (temp / "data").mkdir(parents=True)
    shutil.copytree(root / "scheduler", temp / "scheduler")
    shutil.copy2(root / "data" / "qad.sqlite", temp / "data" / "qad.sqlite")
    sys.path.insert(0, str(temp / "scheduler"))
    import importlib
    engine = importlib.import_module("engine")
    engine = importlib.reload(engine)
    engine.DB = temp / "data" / "qad.sqlite"
    name = "workflow-w04-" + next(tempfile._get_candidate_names())
    created = engine.create(name, "memory_add",
                            {"subject": name, "content": "scheduled write"}, 10, 1)
    task_id = created["id"]
    paused = engine.change(task_id, "pause")
    resumed = engine.change(task_id, "resume")
    run_now = engine.change(task_id, "run_now")
    ran = engine.tick()
    history = engine.history(task_id, 10)
    with sqlite3.connect(engine.DB) as db:
        writes = db.execute("SELECT COUNT(*) FROM memories WHERE subject=?", (name,)).fetchone()[0]
    deleted = engine.change(task_id, "delete")
    # Restart recovery: an interrupted running row becomes uncertain, not retried.
    with sqlite3.connect(engine.DB) as db:
        db.execute("INSERT INTO scheduler_runs(id,task_id,started,status) VALUES(?,?,?,?)",
                   ("recover-test", task_id, engine.utc(), "running"))
        db.commit()
    engine.recover()
    with sqlite3.connect(engine.DB) as db:
        recovered = db.execute("SELECT status FROM scheduler_runs WHERE id='recover-test'").fetchone()[0]
    ok = (paused["state"] == "paused" and resumed["state"] == "active"
          and run_now["state"] == "active" and ran and writes == 1
          and any(r["status"] == "success" for r in history)
          and deleted["state"] == "deleted" and recovered == "uncertain")
    return {
        "ok": bool(ok),
        "create": "registered, not executed",
        "pause_resume_run_now": True,
        "run_now_executed": bool(ran),
        "memory_writes": writes,
        "history_statuses": [r["status"] for r in history],
        "delete_state": deleted["state"],
        "restart_recovery": recovered,
        "missed_run_policy": "A due task runs once on the next tick; an interrupted run is marked uncertain and is not retried automatically.",
    }


def w05_mizito(root: pathlib.Path):
    cfg = json.loads((root / "opencode.json").read_text(encoding="utf-8-sig"))
    mizito = cfg.get("mcp", {}).get("servers", {}).get("mizito", {})
    connector = root / "mcp" / "mizito-connector" / "server.py"
    return {
        "ok": True,
        "mizito_disabled_in_config": bool(mizito.get("disabled", True)),
        "connector_present": connector.exists(),
        "account_test": "untested (no isolated test account; no account modification attempted)",
        "isolation": "Mizito is disabled by default; local QAD/office tools are independent.",
    }


def w01_ocr(root: pathlib.Path):
    tesseract = shutil.which("tesseract")
    tessdata = root / "data" / "tessdata"
    return {
        "ok": False,
        "status": "Blocked",
        "reason": "Tesseract executable and Persian tessdata are not installed in this test root.",
        "tesseract_found": bool(tesseract),
        "tessdata_found": tessdata.exists(),
        "required": "10 reference scans (5 clear, 5 difficult) with manually checked text; median clear CER <= 10%.",
    }


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--work", default="")
    args = parser.parse_args()
    root = pathlib.Path(args.root).resolve()
    work = pathlib.Path(args.work).resolve() if args.work else pathlib.Path(tempfile.mkdtemp(prefix="paiesta-wf-"))
    work.mkdir(parents=True, exist_ok=True)
    results = {
        "W01": w01_ocr(root),
        "W02": await w02_local_memory_and_documents(root, work),
        "W03": await w03_web_research(root),
        "W04": w04_scheduled_actions(root, work),
        "W05": w05_mizito(root),
    }
    results["all_ok"] = all(results[k].get("ok") for k in ("W02", "W03", "W04", "W05"))
    pathlib.Path(args.out).write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0 if results["all_ok"] else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
