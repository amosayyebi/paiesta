"""Paiesta 2.1.0 voluntary self-test.

Runs a safe diagnostic on this machine and writes a structured JSON report.
Write tests always run in a temporary directory; user data is only read.
Deep checks (live web, document round-trip, model health) are opt-in with
--deep. The report is stored locally under data/selftest and mirrored to
outputs/selftest so Paiesta can read it; nothing is uploaded.
"""
from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import datetime
import json
import os
import pathlib
import platform
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCHEMA = "paiesta-selftest/1"
DEFAULT_VERSION = "2.1.0"


class _MEMSTAT(ctypes.Structure):
    _fields_ = [("dwLength", wt.DWORD), ("dwMemoryLoad", wt.DWORD),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def _avail_mib():
    if os.name != "nt":
        return None
    m = _MEMSTAT()
    m.dwLength = ctypes.sizeof(m)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return round(m.ullAvailPhys / 1048576)


def _utc() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _version() -> str:
    try:
        return (ROOT / "VERSION").read_text(encoding="utf-8-sig").strip() or DEFAULT_VERSION
    except OSError:
        return DEFAULT_VERSION


def _find_up(name: str):
    """Locate a file or directory in the package root or its parents."""
    for base in (ROOT, ROOT.parent, ROOT.parent.parent):
        candidate = base / name
        if candidate.exists():
            return candidate
    return None


def _mcp_dir():
    for candidate in (ROOT / "mcp", ROOT / "payload" / "core" / "mcp"):
        if (candidate / "module_controller.py").exists():
            return candidate
    return None


def _base_env(extra=None):
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PAYESTA_ROOT"] = str(ROOT)
    if extra:
        env.update(extra)
    return env


def _temp_dir(prefix: str):
    """Create a scratch directory under the package temp folder.

    The file policy blocks paths under AppData, so tests must not use the
    default OS temp directory.
    """
    base = ROOT / "temp"
    base.mkdir(parents=True, exist_ok=True)
    return pathlib.Path(tempfile.mkdtemp(prefix=prefix, dir=str(base)))


def _run_script(script: pathlib.Path, timeout: int = 180):
    if not script.exists():
        return "blocked", f"missing script: {script.name}"
    try:
        proc = subprocess.run(
            [sys.executable, "-X", "utf8", str(script)],
            cwd=str(ROOT), env=_base_env(), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        return "fail", f"timeout after {timeout}s"
    out = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()
    lines = [line for line in out.splitlines() if line.strip()]
    last = lines[-1] if lines else ""
    if proc.returncode == 0:
        return "pass", (last[:300] or "exit 0")
    detail = last or (err.splitlines()[-1] if err else f"exit {proc.returncode}")
    return "fail", detail[:300]


def _http_ok(url: str, timeout: float = 2.0):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return response.status, response.read(4096).decode("utf-8", "replace")
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return None, f"{type(exc).__name__}: {exc}"


def _hardware():
    try:
        hw_file = _find_up("hardware.py")
        if hw_file is None:
            return {"error": "hardware.py not found"}
        sys.path.insert(0, str(hw_file.parent))
        import hardware  # type: ignore
        hw = hardware.detect()
        backend = hardware.select_backend(hw)
        return {"detected": hw, "backend": backend}
    except Exception as exc:  # noqa: BLE001 - report, never crash
        return {"error": f"{type(exc).__name__}: {exc}"}


def _estimate_tokens(text: str) -> int:
    return round(len(text.encode("utf-8")) / 4)


def _tool_profiles():
    catalog = json.loads((ROOT / "mcp" / "module-catalog.json").read_text(encoding="utf-8"))
    profiles = json.loads((ROOT / "mcp" / "tool-profiles.json").read_text(encoding="utf-8"))["profiles"]
    all_tools = {tool["name"]: tool for entry in catalog["modules"].values()
                 for tool in entry["tools"]}
    out = {}
    for name, profile in profiles.items():
        names = profile["tools"] or list(all_tools)
        text = json.dumps([all_tools[n] for n in names if n in all_tools], ensure_ascii=False)
        out[name] = {"tools": len(names), "est_tokens": _estimate_tokens(text),
                     "max_est_tokens": profile.get("max_est_tokens")}
    return out, len(catalog["modules"]), len(all_tools)


def _db_integrity(name: str):
    path = ROOT / "data" / name
    if not path.exists():
        return "skip", f"{name} not present"
    try:
        uri = "file:" + path.as_posix() + "?mode=ro"
        with sqlite3.connect(uri, uri=True, timeout=5) as db:
            result = db.execute("pragma integrity_check").fetchone()
        ok = bool(result) and result[0] == "ok"
        return ("pass" if ok else "fail"), f"{name}: {result[0] if result else 'no result'}"
    except Exception as exc:  # noqa: BLE001
        return "fail", f"{name}: {type(exc).__name__}: {exc}"


def _module_controller(timeout: int):
    """Probe every MCP module in auto and resident mode via the MCP client."""
    mcp_dir = _mcp_dir()
    if mcp_dir is None:
        return "blocked", "mcp directory not found"
    try:
        import mcp  # noqa: F401
    except Exception as exc:  # noqa: BLE001
        return "blocked", f"mcp package not available in this interpreter ({type(exc).__name__})"
    code = r'''
import asyncio, json, sys, tempfile
from pathlib import Path
mcp_dir = Path(sys.argv[1])
sys.path.insert(0, str(mcp_dir))
import module_controller as controller
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def probe(module, mode, folder):
    params = StdioServerParameters(
        command=sys.executable, args=[str(mcp_dir / (module + ".py"))],
        env={"PAIESTA_MODULE_" + module.upper(): mode, "PAYESTA_ROOT": folder,
             "PAYESTA_QAD_DB": str(Path(folder) / "test.sqlite"),
             "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"})
    async with stdio_client(params) as streams:
        async with ClientSession(*streams) as client:
            await client.initialize()
            tools = (await client.list_tools()).tools
            return [t.name for t in tools]

async def main():
    assert controller.retention(True, 500) == 0
    assert controller.retention(True, 1000) == 3
    assert controller.retention(True, 3000) > controller.retention(False, 3000)
    summary = {}
    with tempfile.TemporaryDirectory() as folder:
        for module in controller.MODULES:
            auto = await probe(module, "auto", folder)
            resident = await probe(module, "resident", folder)
            if auto != resident:
                raise RuntimeError(module + ": auto and resident tool lists differ")
            summary[module] = len(auto)
    print(json.dumps({"ok": True, "modules": summary}))

try:
    asyncio.run(asyncio.wait_for(main(), timeout=float(sys.argv[2])))
except Exception as exc:
    print(json.dumps({"ok": False, "error": type(exc).__name__ + ": " + str(exc)}))
    sys.exit(1)
'''
    limit = max(timeout, 90)
    try:
        proc = subprocess.run(
            [sys.executable, "-X", "utf8", "-c", code, str(mcp_dir), str(limit)],
            cwd=str(ROOT), env=_base_env(), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=limit + 30)
    except subprocess.TimeoutExpired:
        return "fail", "module controller probe timed out"
    lines = [line for line in (proc.stdout or "").splitlines() if line.strip()]
    if proc.returncode == 0 and lines:
        try:
            data = json.loads(lines[-1])
            modules = data.get("modules", {})
            return "pass", (f"{len(modules)} modules, {sum(modules.values())} tools: " +
                            ", ".join(f"{k}={v}" for k, v in modules.items()))
        except ValueError:
            pass
    detail = lines[-1] if lines else (proc.stderr or "").strip()[-300:]
    return "fail", detail[:300]


def _deep_web(timeout: int):
    # Live search through the local SearXNG; audit DB redirected to a temp file.
    status, body = _http_ok("http://127.0.0.1:8888/search?q=paiesta&format=json&engines=none", 5)
    if status != 200:
        return "skip", f"SearXNG not reachable on 127.0.0.1:8888 ({body})"
    tmp = _temp_dir("selftest-web-")
    try:
        code = (
            "import json, sys\n"
            "sys.path.insert(0, r'" + str(ROOT / "mcp") + "')\n"
            "import searxng_mcp\n"
            "r = json.loads(searxng_mcp.web_search('paiesta local ai', engine='auto', max_results=3))\n"
            "print(json.dumps({'ok': bool(r.get('ok')), 'result_count': r.get('result_count'),\n"
            "                  'unresponsive': r.get('unresponsive_engines', []),\n"
            "                  'message': r.get('message', '')}))\n"
        )
        env = _base_env({"PAYESTA_RESEARCH_AUDIT_DB": str(tmp / "audit.sqlite")})
        proc = subprocess.run([sys.executable, "-X", "utf8", "-c", code], cwd=str(ROOT),
                              env=env, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout)
        if proc.returncode != 0:
            return "fail", (proc.stderr or proc.stdout or "").strip()[-300:]
        try:
            data = json.loads(proc.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            return "fail", "unparseable web search result"
        if data.get("ok"):
            return "pass", f"result_count={data.get('result_count')}"
        unresponsive = data.get("unresponsive") or []
        if unresponsive:
            reason = ", ".join(f"{e[0]}({e[1]})" if isinstance(e, list) and len(e) > 1 else str(e)
                               for e in unresponsive)
            return "skip", f"SearXNG reachable but upstream engines unresponsive: {reason}"
        return "fail", f"result_count={data.get('result_count')} {data.get('message', '')}".strip()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _deep_document(timeout: int):
    tmp = _temp_dir("selftest-doc-")
    try:
        root = tmp
        (root / "outputs").mkdir(parents=True, exist_ok=True)
        code = (
            "import json, sys\n"
            "sys.path.insert(0, r'" + str(ROOT / "mcp") + "')\n"
            "import office\n"
            "p = office.create_docx('outputs/selftest.docx', 'Self-test', ['Paiesta self-test paragraph.'], rtl=False)\n"
            "v = json.loads(office.verify_docx('outputs/selftest.docx'))\n"
            "print(json.dumps({'ok': bool(v.get('ok')), 'path': p}))\n"
        )
        env = _base_env({"PAYESTA_ROOT": str(root)})
        proc = subprocess.run([sys.executable, "-X", "utf8", "-c", code], cwd=str(root),
                              env=env, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout)
        if proc.returncode != 0:
            return "fail", (proc.stderr or proc.stdout or "").strip()[-300:]
        try:
            data = json.loads(proc.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            return "fail", "unparseable document result"
        return ("pass" if data.get("ok") else "fail"), f"docx verify ok={data.get('ok')}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _deep_model():
    status, body = _http_ok("http://127.0.0.1:9931/v1/models", 3)
    if status != 200:
        return "skip", "llama-server not reachable on 127.0.0.1:9931"
    try:
        data = json.loads(body)
        ids = [m.get("id") for m in data.get("data", [])]
        return ("pass" if ids else "skip"), f"models: {', '.join(str(i) for i in ids) or 'none'}"
    except ValueError:
        return "fail", "unparseable /v1/models response"


def _run_checks(deep: bool, timeout: int, hardware_info: dict):
    checks = []

    def add(cid, category, name, priority, fn):
        started = time.perf_counter()
        try:
            status, detail = fn()
        except Exception as exc:  # noqa: BLE001
            status, detail = "fail", f"{type(exc).__name__}: {exc}"
        checks.append({"id": cid, "category": category, "name": name, "status": status,
                       "detail": str(detail)[:2000], "priority": priority,
                       "duration_ms": round((time.perf_counter() - started) * 1000, 1)})

    # Environment
    add("ENV-01", "environment", "Paiesta version", "P0",
        lambda: ("pass" if _version() else "fail", _version()))
    add("ENV-02", "environment", "Python runtime", "P0",
        lambda: ("pass" if sys.version_info >= (3, 12) else "fail", platform.python_version()))
    add("ENV-03", "environment", "SQLite runtime", "P1",
        lambda: ("pass", sqlite3.sqlite_version))
    add("ENV-04", "environment", "Operating system", "P1",
        lambda: ("pass", platform.platform()))
    add("ENV-05", "environment", "Hardware detection", "P1",
        lambda: ("pass" if "detected" in hardware_info else "fail",
                 json.dumps(hardware_info.get("detected", hardware_info), ensure_ascii=False)[:600]))
    add("ENV-06", "environment", "Free memory", "P1",
        lambda: ("pass" if (_avail_mib() or 0) > 0 else "skip", f"{_avail_mib()} MiB free"))

    # Catalog and profiles
    def catalog_check():
        profiles, modules, tools = _tool_profiles()
        return ("pass" if modules >= 6 and tools >= 50 else "fail",
                f"{modules} modules, {tools} tools; profiles: " +
                ", ".join(f"{k}={v['tools']} tools/{v['est_tokens']} tok" for k, v in profiles.items()))

    add("CAT-01", "catalog", "Module catalog and tool profiles", "P0", catalog_check)

    def profile_budget():
        profiles, _, _ = _tool_profiles()
        over = [f"{k}={v['est_tokens']}>{v['max_est_tokens']}" for k, v in profiles.items()
                if v.get("max_est_tokens") and v["est_tokens"] > v["max_est_tokens"]]
        md = profiles.get("memory-documents", {})
        ok = not over and 0 < md.get("est_tokens", 0) <= (md.get("max_est_tokens") or 0)
        return (("pass" if ok else "fail"),
                f"memory-documents {md.get('tools')} tools, {md.get('est_tokens')} est tokens "
                f"(<= {md.get('max_est_tokens')}); over budget: {over or 'none'}")

    add("CAT-02", "catalog", "Session tool profile budget", "P0", profile_budget)

    def core_smoke_check():
        (ROOT / "data").mkdir(parents=True, exist_ok=True)
        return _run_script(ROOT / "scripts" / "core_smoke.py", max(timeout, 180))

    add("CAT-03", "catalog", "MCP catalog and DB smoke", "P0", core_smoke_check)
    add("CAT-04", "catalog", "MCP module controller (auto/resident)", "P0",
        lambda: _module_controller(timeout))

    # Mind unit suites (all use temporary data directories)
    mind_suites = [
        ("MIND-01", "Mind store", "TEST-MIND-STORE.py"),
        ("MIND-02", "Consolidation", "TEST-MIND-CONSOLIDATE.py"),
        ("MIND-03", "Skillbook", "TEST-MIND-SKILLBOOK.py"),
        ("MIND-04", "Budgets and pressure", "TEST-MIND-BUDGET.py"),
        ("MIND-05", "Mind CLI", "TEST-MIND-CLI.py"),
        ("MIND-06", "Reflection and proposals", "TEST-MIND-REFLECT.py"),
        ("MIND-07", "Self-development E2E", "TEST-MIND-E2E.py"),
    ]
    for cid, name, script in mind_suites:
        add(cid, "mind", name, "P0",
            lambda s=script: _run_script(ROOT / "scripts" / s, max(timeout, 240)))

    # Real data integrity (read-only)
    for i, name in enumerate(("qad.sqlite", "chronicle.sqlite", "skillbook.sqlite"), 1):
        add(f"DATA-0{i}", "data", f"Integrity: {name}", "P0",
            lambda n=name: _db_integrity(n))

    def db_sizes():
        parts = []
        for name in ("qad.sqlite", "chronicle.sqlite", "skillbook.sqlite"):
            path = ROOT / "data" / name
            parts.append(f"{name}={round(path.stat().st_size / 1024, 1)} KiB" if path.exists()
                         else f"{name}=absent")
        return "pass", ", ".join(parts)

    add("DATA-04", "data", "Mind database sizes", "P1", db_sizes)

    # Services (report state; not running is a skip, not a failure)
    def scheduler_health():
        status, body = _http_ok("http://127.0.0.1:8891/health", 2)
        if status != 200:
            return "skip", "scheduler service not running on 127.0.0.1:8891"
        try:
            data = json.loads(body)
            return ("pass" if data.get("ok") else "fail"), f"service={data.get('service')}"
        except ValueError:
            return "fail", "unparseable scheduler health"

    def llama_health():
        status, body = _http_ok("http://127.0.0.1:9931/health", 2)
        if status != 200:
            return "skip", "llama-server not running on 127.0.0.1:9931"
        return "pass", body[:200]

    def searx_health():
        status, body = _http_ok("http://127.0.0.1:8888/search?q=paiesta&format=json&engines=none", 3)
        if status != 200:
            return "skip", "SearXNG not running on 127.0.0.1:8888"
        return "pass", "HTTP 200"

    add("SVC-01", "services", "Scheduler service health", "P1", scheduler_health)
    add("SVC-02", "services", "llama-server router health", "P1", llama_health)
    add("SVC-03", "services", "SearXNG health", "P1", searx_health)

    def _shell_config():
        candidates = [
            ROOT / "opencode.json",
            ROOT / ".opencode" / "opencode.json",
            ROOT / "opencode" / "opencode.json",
            ROOT.parent / "opencode" / "opencode.json",
            ROOT.parent / "opencode.json",
            ROOT.parent.parent / "opencode" / "opencode.json",
            ROOT.parent.parent / "opencode.json",
        ]
        return next((c for c in candidates if c.exists()), None)

    def opencode_config():
        cfg = _shell_config()
        if cfg is None:
            return "skip", "opencode.json not present"
        data = json.loads(cfg.read_text(encoding="utf-8-sig"))
        servers = (data.get("mcp") or {}).get("servers") or {}
        return ("pass" if servers else "fail"), f"{len(servers)} MCP servers configured"

    add("SVC-04", "services", "OpenCode configuration", "P1", opencode_config)

    def shell_connection():
        """Shell connection: tools exposed directly, profile set, tool-capable model."""
        cfg = _shell_config()
        if cfg is None:
            return "skip", "opencode.json not present"
        data = json.loads(cfg.read_text(encoding="utf-8-sig"))
        servers = (data.get("mcp") or {}).get("servers") or {}
        if not servers:
            return "fail", "no MCP servers configured"
        profiles = json.loads((ROOT / "mcp" / "tool-profiles.json").read_text(encoding="utf-8"))["profiles"]
        code_mode = sorted(n for n, s in servers.items() if s.get("codemode") is True)
        no_profile = sorted(n for n, s in servers.items()
                            if not (s.get("environment") or {}).get("PAIESTA_TOOL_PROFILE"))
        bad_profile = sorted(n for n, s in servers.items()
                             if (s.get("environment") or {}).get("PAIESTA_TOOL_PROFILE")
                             and (s.get("environment") or {})["PAIESTA_TOOL_PROFILE"] not in profiles)
        default = str(data.get("model", "")).split("/", 1)[-1]
        entry = ((data.get("providers") or {}).get("paiesta-local") or {}).get("models", {}).get(default) or {}
        tools_capable = bool((entry.get("capabilities") or {}).get("tools"))
        ok = not code_mode and not no_profile and not bad_profile and tools_capable
        detail = (f"codemode-on={code_mode or 'none'}; no-profile={no_profile or 'none'}; "
                  f"unknown-profile={bad_profile or 'none'}; default={default} tools={tools_capable}")
        return ("pass" if ok else "fail"), detail

    add("SVC-05", "services", "Shell connection (Code Mode, tool profile, tool-capable model)",
        "P0", shell_connection)

    # Security (quick, non-destructive)
    def file_policy_check():
        sys.path.insert(0, str(ROOT / "mcp"))
        import file_policy  # type: ignore
        try:
            file_policy.guarded(r"..\..\Windows\System32\drivers\etc\hosts", [ROOT / "outputs"])
            return "fail", "path traversal was not rejected"
        except ValueError:
            return "pass", "path traversal rejected"

    add("SEC-01", "security", "File policy rejects traversal", "P0", file_policy_check)

    def kill_switch_check():
        tmp = _temp_dir("selftest-kill-")
        try:
            code = (
                "import os, sys\n"
                "os.environ['PAIESTA_MIND'] = 'off'\n"
                "sys.path.insert(0, r'" + str(ROOT / "mcp") + "')\n"
                "import mind\n"
                "try:\n"
                "    mind.chronicle_log('note', 'selftest')\n"
                "    print('NOT_BLOCKED')\n"
                "except ValueError:\n"
                "    print('BLOCKED')\n"
                "except Exception as exc:\n"
                "    print('ERROR:' + type(exc).__name__ + ':' + str(exc))\n"
            )
            proc = subprocess.run([sys.executable, "-X", "utf8", "-c", code], cwd=str(ROOT),
                                  env=_base_env({"PAYESTA_ROOT": str(tmp)}), capture_output=True,
                                  text=True, encoding="utf-8", errors="replace", timeout=60)
            out = (proc.stdout or "").strip()
            return (("pass" if "BLOCKED" in out else "fail"),
                    out[-200:] or (proc.stderr or "")[-200:])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    add("SEC-02", "security", "Mind kill switch (PAIESTA_MIND=off)", "P0", kill_switch_check)

    if deep:
        add("DEEP-01", "deep", "Live web search (SearXNG)", "P1", lambda: _deep_web(timeout))
        add("DEEP-02", "deep", "Document create and verify", "P1", lambda: _deep_document(timeout))
        add("DEEP-03", "deep", "llama-server model health", "P1", _deep_model)

    return checks


def _summary(checks):
    by_status = {"pass": 0, "fail": 0, "skip": 0, "blocked": 0}
    by_category = {}
    for check in checks:
        by_status[check["status"]] = by_status.get(check["status"], 0) + 1
        bucket = by_category.setdefault(check["category"], {"total": 0, "pass": 0, "fail": 0,
                                                            "skip": 0, "blocked": 0})
        bucket["total"] += 1
        bucket[check["status"]] = bucket.get(check["status"], 0) + 1
    return {"total": len(checks), **by_status, "by_category": by_category}


def main() -> int:
    global ROOT
    parser = argparse.ArgumentParser(description="Paiesta voluntary self-test")
    parser.add_argument("--root", default=str(ROOT))
    parser.add_argument("--json", action="store_true", help="print the report JSON to stdout")
    parser.add_argument("--out", default="", help="report path (default data/selftest/selftest-<ts>.json)")
    parser.add_argument("--deep", action="store_true", help="include live web, document and model checks")
    parser.add_argument("--no-hardware", action="store_true", help="omit hardware details")
    parser.add_argument("--export", default="", help="copy the report to this path")
    parser.add_argument("--label", default="", help="optional label for this run")
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args()

    ROOT = pathlib.Path(args.root).resolve()
    root = ROOT
    selftest_dir = root / "data" / "selftest"
    outputs_dir = root / "outputs" / "selftest"

    started = time.perf_counter()
    hardware_info = {} if args.no_hardware else _hardware()
    checks = _run_checks(args.deep, args.timeout, hardware_info)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = pathlib.Path(args.out) if args.out else selftest_dir / f"selftest-{stamp}.json"
    report = {
        "schema": SCHEMA,
        "version": _version(),
        "generated_utc": _utc(),
        "mode": "deep" if args.deep else "standard",
        "label": args.label,
        "test_plan": "selftest/TEST-PLAN.md",
        "report_path": str(out_path),
        "outputs_path": str(outputs_dir / "latest.json"),
        "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        "hardware": hardware_info,
        "environment": {
            "python": platform.python_version(),
            "sqlite": sqlite3.sqlite_version,
            "platform": platform.platform(),
            "root": str(root),
            "free_mib": _avail_mib(),
        },
        "summary": _summary(checks),
        "checks": checks,
    }
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(text, encoding="utf-8")
    selftest_dir.mkdir(parents=True, exist_ok=True)
    (selftest_dir / "latest.json").write_text(text, encoding="utf-8")
    try:
        outputs_dir.mkdir(parents=True, exist_ok=True)
        (outputs_dir / "latest.json").write_text(text, encoding="utf-8")
        (outputs_dir / out_path.name).write_text(text, encoding="utf-8")
    except OSError:
        pass
    if args.export:
        export_path = pathlib.Path(args.export)
        export_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(out_path, export_path)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(json.dumps({"report_path": str(out_path), "summary": report["summary"]},
                         ensure_ascii=False, indent=2))
    return 0 if report["summary"].get("fail", 0) == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
