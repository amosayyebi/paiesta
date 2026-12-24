"""Paiesta 2 - small model probe (test-only, nothing here ships).

Starts llama-server with one GGUF on a sandbox port, runs Persian
comprehension and Persian tool-calling cases against the OpenAI-compatible
endpoint, and writes every result to a JSONL file. The server is always
stopped before the script exits.
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import json
import os
import pathlib
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request


class MEMSTAT(ctypes.Structure):
    _fields_ = [("dwLength", wt.DWORD), ("dwMemoryLoad", wt.DWORD), ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def avail_mib():
    if os.name != "nt":
        return None
    m = MEMSTAT()
    m.dwLength = ctypes.sizeof(m)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return round(m.ullAvailPhys / 1048576)


def post(url, payload, timeout=180):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def wait_health(base, timeout, proc=None):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc is not None and proc.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(base + "/health", timeout=2) as r:
                if r.status == 200:
                    body = json.loads(r.read().decode("utf-8"))
                    if body.get("status") == "ok":
                        return True
        except (urllib.error.URLError, OSError, ValueError):
            pass
        time.sleep(0.5)
    return False


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "memory_search",
            "description": "Search the user's saved memories by a Persian keyword or phrase.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "The search text."}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "word_count",
            "description": "Count the words in a piece of text.",
            "parameters": {
                "type": "object",
                "properties": {"text": {"type": "string", "description": "The text to count."}},
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_time",
            "description": "Return the current local time.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]

CASES = [
    {"id": "fa-1", "kind": "comprehension", "tools": False,
     "prompt": "پایتخت فرانسه کجاست؟ فقط نام شهر را بنویس."},
    {"id": "fa-2", "kind": "comprehension", "tools": False,
     "prompt": "این جمله را به انگلیسی ترجمه کن: من هر روز صبح چای می‌نوشم."},
    {"id": "fa-3", "kind": "writing", "tools": False,
     "prompt": "یک جملهٔ کوتاه فارسی دربارهٔ باران بنویس."},
    {"id": "fa-4", "kind": "instruction", "tools": False,
     "prompt": "سه عدد زوج بین ۱ تا ۱۰ را با کاما جدا کن. فقط عددها را بنویس."},
    {"id": "tool-1", "kind": "tool", "tools": True, "expect": "word_count",
     "prompt": "لطفاً تعداد کلمات این جمله را بشمار: پایستا یک دستیار هوش مصنوعی محلی است"},
    {"id": "tool-2", "kind": "tool", "tools": True, "expect": "memory_search",
     "prompt": "خاطراتم را دربارهٔ سفر به شیراز جستجو کن."},
    {"id": "tool-3", "kind": "tool", "tools": True, "expect": "get_time",
     "prompt": "ساعت چند است؟"},
    {"id": "tool-4", "kind": "no-tool", "tools": True, "expect": None,
     "prompt": "سلام، حال شما چطور است؟"},
]


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--server", required=True)
    a.add_argument("--model", required=True)
    a.add_argument("--ctx", type=int, default=4096)
    a.add_argument("--ngl", type=int, default=999)
    a.add_argument("--port", type=int, default=9942)
    a.add_argument("--out", required=True, type=pathlib.Path)
    a.add_argument("--load-timeout", type=int, default=180)
    a.add_argument("--thinking", action="store_true")
    a.add_argument("--floor-mib", type=int, default=300)
    args = a.parse_args()

    args.out.parent.mkdir(parents=True, exist_ok=True)
    log = open(args.out, "w", encoding="utf-8")

    def emit(**row):
        log.write(json.dumps(row, ensure_ascii=False) + "\n")
        log.flush()
        os.fsync(log.fileno())

    cmd = [args.server, "-m", args.model, "--ctx-size", str(args.ctx), "--parallel", "1",
           "--cache-type-k", "q8_0", "--cache-type-v", "q8_0", "-ngl", str(args.ngl),
           "--threads", "5", "--threads-batch", "5", "--flash-attn", "auto", "--jinja",
           "--host", "127.0.0.1", "--port", str(args.port)]
    server_log = open(args.out.with_suffix(".server.log"), "w", encoding="utf-8", errors="replace")
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    started = time.monotonic()
    proc = subprocess.Popen(cmd, stdout=server_log, stderr=subprocess.STDOUT,
                            cwd=str(pathlib.Path(args.server).parent), creationflags=flags)
    base = "http://127.0.0.1:%d" % args.port
    tripped = threading.Event()

    def watchdog():
        while proc.poll() is None and not tripped.is_set():
            free = avail_mib()
            if free is not None and free < args.floor_mib:
                tripped.set()
                emit(event="watchdog", avail_mib=free, floor_mib=args.floor_mib)
                try:
                    proc.terminate()
                except OSError:
                    pass
                return
            time.sleep(0.5)

    threading.Thread(target=watchdog, daemon=True).start()
    try:
        ok = wait_health(base, args.load_timeout, proc)
        emit(event="server", ready=ok, load_seconds=round(time.monotonic() - started, 2),
             model=pathlib.Path(args.model).name, ctx=args.ctx, ngl=args.ngl,
             avail_mib_after_load=avail_mib(), watchdog_tripped=tripped.is_set())
        if not ok:
            return 1
        for case in CASES:
            payload = {
                "messages": [{"role": "user", "content": case["prompt"]}],
                "temperature": 0,
                "max_tokens": 256,
                "chat_template_kwargs": {"enable_thinking": bool(args.thinking)},
            }
            if case["tools"]:
                payload["tools"] = TOOLS
                payload["tool_choice"] = "auto"
            t0 = time.monotonic()
            try:
                resp = post(base + "/v1/chat/completions", payload)
            except Exception as e:  # noqa: BLE001 - probe must record, not crash
                emit(case=case["id"], kind=case["kind"], prompt=case["prompt"], error=repr(e))
                continue
            elapsed = round(time.monotonic() - t0, 2)
            msg = resp["choices"][0]["message"]
            calls = msg.get("tool_calls") or []
            names = [c.get("function", {}).get("name") for c in calls]
            args_list = [c.get("function", {}).get("arguments") for c in calls]
            timings = resp.get("timings") or {}
            expected = case.get("expect")
            if case["kind"] == "tool":
                verdict = "pass" if expected in names else "fail"
            elif case["kind"] == "no-tool":
                verdict = "pass" if not names else "fail"
            else:
                verdict = "info"
            emit(case=case["id"], kind=case["kind"], prompt=case["prompt"], verdict=verdict,
                 content=(msg.get("content") or "").strip(), tool_calls=names, tool_args=args_list,
                 finish_reason=resp["choices"][0].get("finish_reason"),
                 elapsed_s=elapsed, prompt_tokens=timings.get("prompt_n"),
                 completion_tokens=timings.get("predicted_n"),
                 tokens_per_s=timings.get("predicted_per_second"),
                 avail_mib=avail_mib())
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=10)
        except Exception:  # noqa: BLE001
            proc.kill()
        server_log.close()
        log.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
