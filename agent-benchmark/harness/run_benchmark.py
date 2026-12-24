"""Paiesta 2.0.0 reference benchmark runner (V2-B03b / V2-E04).

Direct mode executes the frozen deterministic plans in benchmark/tasks.json
against the real MCP modules inside a disposable copy of payload/core, so the
user's installation and data are never touched.

Usage:
    python run_benchmark.py --package <payload/core> --tasks <tasks.json> \
        --out <result.json> [--mode direct] [--only DOMAIN] [--task ID]

Checks are evaluated exactly as declared in the task file:
    result_contains, result_error_contains, result_json,
    sql_scalar, sql_contains, file_contains.
Tasks that cannot run because a dependency or service is missing are reported
as blocked (not silently passed or failed).
"""
import argparse
import json
import os
import pathlib
import re
import shutil
import sqlite3
import sys
import tempfile

COPY_IGNORE = shutil.ignore_patterns(
    "__pycache__", "*.pyc", "*.pyo", "data", "outputs", "logs", "temp",
    ".venv", ".venv-mcp1", "build", ".git", "__PAYESTA_ROOT__", "*.paiesta-tmp")


def _prepare_root(package, work_base):
    work_base = pathlib.Path(work_base)
    work_base.mkdir(parents=True, exist_ok=True)
    root = pathlib.Path(tempfile.mkdtemp(prefix="bench-", dir=work_base))
    shutil.copytree(package, root, dirs_exist_ok=True, ignore=COPY_IGNORE)
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "outputs").mkdir(parents=True, exist_ok=True)
    os.environ["PAYESTA_ROOT"] = str(root)
    os.environ["PAYESTA_DATA_DIR"] = str(root / "data")
    os.environ["PAYESTA_QAD_DB"] = str(root / "data" / "qad.sqlite")
    os.environ["PAYESTA_CHRONICLE_DB"] = str(root / "data" / "chronicle.sqlite")
    os.environ["PAYESTA_SKILLBOOK_DB"] = str(root / "data" / "skillbook.sqlite")
    os.environ["PAYESTA_RESEARCH_AUDIT_DB"] = str(root / "outputs" / "searxng-research-audit.sqlite")
    os.environ.pop("PAIESTA_MIND", None)
    os.environ.pop("PAYESTA_TOOL_PROFILE", None)
    sys.path.insert(0, str(root / "mcp"))
    sys.path.insert(0, str(root / "scheduler"))
    return root


def _import_modules(root):
    modules = {}
    errors = {}
    for name in ("qad", "general", "office", "scheduler_mcp", "searxng_mcp"):
        try:
            modules[name] = __import__(name)
        except Exception as exc:  # noqa: BLE001 - report import failure per module
            errors[name] = f"{type(exc).__name__}: {exc}"
    return modules, errors


def _resolve(value, results):
    if isinstance(value, dict):
        if "$from_step" in value:
            step = int(value["$from_step"])
            regex = value.get("regex", r"(.+)")
            text = results[step].get("text", "")
            match = re.search(regex, text)
            if not match:
                raise ValueError(f"from_step {step} regex {regex!r} did not match")
            return match.group(1) if match.groups() else match.group(0)
        return {key: _resolve(item, results) for key, item in value.items()}
    if isinstance(value, list):
        return [_resolve(item, results) for item in value]
    return value


def _as_text(result):
    if isinstance(result, str):
        return result
    return json.dumps(result, ensure_ascii=False, default=str)


def _json_path(data, path):
    cur = data
    for part in path.split("."):
        if isinstance(cur, list):
            cur = cur[int(part)]
        else:
            cur = cur[part]
    return cur


def _run_step(module, step, results):
    tool = step["tool"]
    expect_error = bool(step.get("expect_error"))
    record = {"module": step["module"], "tool": tool, "expect_error": expect_error,
              "ok": False, "error": None, "text": "", "blocked": None}
    try:
        args = _resolve(step.get("arguments", {}), results)
    except Exception as exc:  # noqa: BLE001
        record["error"] = f"argument resolution failed: {exc}"
        return record
    if module is None:
        record["blocked"] = "module failed to import"
        return record
    fn = getattr(module, tool, None)
    if fn is None:
        record["error"] = f"tool {tool!r} not found in module"
        return record
    try:
        result = fn(**args)
    except ImportError as exc:
        record["blocked"] = f"missing dependency: {exc}"
        record["error"] = f"ImportError: {exc}"
        return record
    except Exception as exc:  # noqa: BLE001
        record["error"] = f"{type(exc).__name__}: {exc}"
        record["text"] = record["error"]
        record["ok"] = expect_error
        return record
    record["text"] = _as_text(result)
    if expect_error:
        record["error"] = "expected an error but the call succeeded"
        record["ok"] = False
    else:
        record["ok"] = True
    return record


def _eval_check(check, steps, root):
    kind = check["type"]
    kind_ok = True
    detail = ""
    try:
        if kind == "result_contains":
            step = steps[int(check["step"])]
            kind_ok = check["text"] in step["text"]
            detail = f"step {check['step']} contains {check['text']!r}"
        elif kind == "result_error_contains":
            step = steps[int(check["step"])]
            kind_ok = bool(step.get("error")) and check["text"] in (step.get("error") or "")
            detail = f"step {check['step']} error contains {check['text']!r}"
        elif kind == "result_json":
            step = steps[int(check["step"])]
            data = json.loads(step["text"])
            kind_ok = _json_path(data, check["path"]) == check["equals"]
            detail = f"step {check['step']} json {check['path']} == {check['equals']!r}"
        elif kind == "sql_scalar":
            db = root / "data" / "qad.sqlite"
            with sqlite3.connect(db) as conn:
                row = conn.execute(check["query"], check.get("params", [])).fetchone()
            value = row[0] if row else None
            kind_ok = value == check["equals"]
            detail = f"sql scalar {value!r} == {check['equals']!r}"
        elif kind == "sql_contains":
            db = root / "data" / "qad.sqlite"
            with sqlite3.connect(db) as conn:
                rows = conn.execute(check["query"], check.get("params", [])).fetchall()
            kind_ok = any(any(check["text"] in str(cell) for cell in row) for row in rows)
            detail = f"sql rows contain {check['text']!r}"
        elif kind == "file_contains":
            target = root / check["path"]
            kind_ok = target.is_file() and check["text"] in target.read_text(encoding="utf-8")
            detail = f"file {check['path']} contains {check['text']!r}"
        else:
            kind_ok = False
            detail = f"unknown check type {kind!r}"
    except Exception as exc:  # noqa: BLE001
        kind_ok = False
        detail = f"check raised {type(exc).__name__}: {exc}"
    return {"type": kind, "ok": bool(kind_ok), "detail": detail,
            "gap_probe": check.get("baseline") == "fail"}


def _run_task(task, modules, root):
    steps = []
    for step in task["direct"]["steps"]:
        module = modules.get(step["module"])
        steps.append(_run_step(module, step, steps))
    checks = [_eval_check(check, steps, root) for check in task["direct"]["checks"]]
    blocked = next((s["blocked"] for s in steps if s.get("blocked")), None)
    if blocked is None and any(s.get("error") and "missing dependency" in (s.get("error") or "")
                              for s in steps):
        blocked = "missing dependency"
    task_ok = (blocked is None) and all(c["ok"] for c in checks)
    return {
        "id": task["id"], "domain": task["domain"], "language": task.get("language"),
        "repeatable": task.get("repeatable"), "title": task["title"],
        "blocked": blocked,
        "ok": task_ok,
        "steps": [{k: s[k] for k in ("module", "tool", "expect_error", "ok", "error")} |
                  {"text": s["text"][:400]} for s in steps],
        "checks": checks,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", required=True)
    parser.add_argument("--tasks", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--mode", default="direct", choices=["direct"])
    parser.add_argument("--only", default="")
    parser.add_argument("--task", default="")
    parser.add_argument("--keep-root", action="store_true")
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

    root = _prepare_root(package, args.work_base)
    modules, import_errors = _import_modules(root)

    if "qad" in modules:
        modules["qad"].connect()

    web_blocked = None
    if "searxng_mcp" in modules:
        try:
            health = json.loads(modules["searxng_mcp"].search_health())
            if not health.get("ok", False):
                web_blocked = "SearXNG not reachable on 127.0.0.1:8888"
        except Exception as exc:  # noqa: BLE001
            web_blocked = f"search_health failed: {type(exc).__name__}: {exc}"
    else:
        web_blocked = import_errors.get("searxng_mcp", "searxng_mcp unavailable")

    results = []
    for task in tasks:
        if task["domain"] == "web" and web_blocked:
            results.append({
                "id": task["id"], "domain": task["domain"], "language": task.get("language"),
                "repeatable": task.get("repeatable"), "title": task["title"],
                "blocked": web_blocked, "ok": False, "steps": [],
                "checks": [{"type": c["type"], "ok": False, "detail": "blocked",
                            "gap_probe": c.get("baseline") == "fail"}
                           for c in task["direct"]["checks"]],
            })
            continue
        results.append(_run_task(task, modules, root))

    by_domain = {}
    for item in results:
        bucket = by_domain.setdefault(item["domain"], {"total": 0, "passed": 0, "blocked": 0})
        bucket["total"] += 1
        if item["blocked"]:
            bucket["blocked"] += 1
        elif item["ok"]:
            bucket["passed"] += 1
    gap_total = sum(1 for r in results for c in r["checks"] if c["gap_probe"])
    gap_passed = sum(1 for r in results for c in r["checks"] if c["gap_probe"] and c["ok"])
    summary = {
        "tasks_total": len(results),
        "tasks_passed": sum(1 for r in results if r["ok"]),
        "tasks_blocked": sum(1 for r in results if r["blocked"]),
        "tasks_failed": sum(1 for r in results if not r["ok"] and not r["blocked"]),
        "gap_probes_total": gap_total,
        "gap_probes_passed": gap_passed,
        "by_domain": by_domain,
    }
    report = {
        "schema": "paiesta-v2-benchmark-result/1",
        "mode": args.mode,
        "package": str(package),
        "tasks_file": str(pathlib.Path(args.tasks).resolve()),
        "tasks_sha256": __import__("hashlib").sha256(
            pathlib.Path(args.tasks).read_bytes()).hexdigest(),
        "import_errors": import_errors,
        "summary": summary,
        "results": results,
    }
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if not args.keep_root:
        shutil.rmtree(root, ignore_errors=True)
    return 0 if summary["tasks_failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
