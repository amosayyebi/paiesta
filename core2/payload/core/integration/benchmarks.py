"""Fixed local inference tasks; no tools, network targets or learned answers."""
from __future__ import annotations

import json
import threading
import time
from uuid import uuid4

from .contracts import ContractError, now_utc

SUITE = "paiesta-local-text-v1"
CASES = (
    ("arithmetic", "What is 17 + 25? Reply only with the number.", "42"),
    ("multiply", "What is 6 times 7? Reply only with the number.", "42"),
    ("extract", "From 'Project: Cedar; owner: Lina; budget: 300', copy only the owner name.", "Lina"),
    ("sorting", "Sort these ascending: 9, 2, 5. Reply only comma-separated numbers.", "2,5,9"),
    ("classification", "Classify an apple as fruit or vegetable. Reply with one word.", "fruit"),
    ("format", "Reply with the lowercase word ready, and nothing else.", "ready"),
    ("conversion", "How many centimeters are in 2 meters? Reply only with the number.", "200"),
    ("negation", "Which is not a color: blue, red, chair? Reply with one word.", "chair"),
    ("persian", "فقط عدد حاصل از جمع ۲ و ۳ را بنویس.", "5"),
    ("translation", "Translate 'book' into Persian. Reply with only the Persian word.", "کتاب"),
    ("context", "A box contains a green pen and a red pencil. What color is the pencil? Reply with one word.", "red"),
    ("sequence", "What number follows 2, 4, 6, 8? Reply only with the number.", "10"),
)


def normalize(value):
    return value.strip().casefold().translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")).replace(" ", "").strip(".!،")


class Benchmark:
    def __init__(self, data, runtime, on_completed=None):
        self.path = data / "local-benchmarks.json"
        self.runtime = runtime
        self.lock = threading.RLock()
        self.cancelled = threading.Event()
        self.worker = None
        self.current = None
        self.on_completed = on_completed

    def history(self):
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []

    def status(self):
        with self.lock:
            return {"ok": True, "suite": SUITE, "total": len(CASES),
                    "current": dict(self.current) if self.current else None, "runs": self.history()}

    def busy(self):
        return self.worker is not None and self.worker.is_alive()

    def start(self, model, candidate=None):
        if self.busy():
            raise ContractError("benchmark_busy", "A benchmark is already running")
        if not isinstance(model, str) or model not in self.runtime.models():
            raise ContractError("model_unavailable", "Start a local model before running the benchmark")
        if not self.runtime.owns_process:
            raise ContractError("runtime_unavailable", "Start a Paiesta-owned model before benchmarking")
        with self.lock:
            self.current = {"id": uuid4().hex, "suite": SUITE, "model": model, "backend": "native",
                            "accelerator": self.runtime.accelerator, "context": self.runtime.context,
                            "started_utc": now_utc(), "state": "running", "completed": 0,
                            "total": len(CASES), "passed": 0}
            if candidate:
                self.current.update(suite="paiesta-skill-text-comparison-v1", total=len(CASES) * 2,
                                    skill_id=candidate["id"], skill_version=candidate["version"], skill_name=candidate["name"])
            self.cancelled = threading.Event()
            self.worker = threading.Thread(target=self.run, args=(candidate,), daemon=True)
            self.worker.start()
        return self.status()

    def run(self, candidate=None):
        cases = []
        phases = [("baseline", ""), ("candidate", candidate["body_md"])] if candidate else [("baseline", "")]
        work = [(phase, guidance, name, prompt, expect) for phase, guidance in phases for name, prompt, expect in CASES]
        for phase, guidance, name, prompt, expect in work:
            if self.cancelled.is_set():
                break
            start = time.monotonic()
            answer, error = "", ""
            try:
                messages = ([{"role": "system", "content": "Text-only candidate guidance for evaluation: " + guidance}] if guidance else []) + [{"role": "user", "content": prompt}]
                answer = "".join(self.runtime.stream(self.current["model"], messages,
                                                     self.cancelled, max_tokens=48, temperature=0.0))
            except Exception as exc:
                error = str(exc)[:300]
            passed = not error and not self.cancelled.is_set() and normalize(answer) == normalize(expect)
            cases.append({"case": name, "phase": phase, "expected": expect, "answer": answer[:1000], "passed": passed,
                          "estimated_tokens": (len((guidance + prompt + answer).encode('utf-8')) + 3) // 4,
                          "seconds": round(time.monotonic() - start, 3), "error": error})
            with self.lock:
                self.current["completed"] = len(cases)
                self.current["passed"] += int(passed)
        with self.lock:
            self.current.update(state="cancelled" if self.cancelled.is_set() else "complete",
                                finished_utc=now_utc(), cases=cases)
            if candidate:
                comparison = {}
                for phase, _ in phases:
                    observed = [item for item in cases if item['phase'] == phase]
                    comparison[phase] = {"completed": len(observed), "passed": sum(item['passed'] for item in observed),
                                         "seconds": round(sum(item['seconds'] for item in observed), 3),
                                         "estimated_tokens": sum(item['estimated_tokens'] for item in observed)}
                self.current["comparison"] = comparison
            try:
                temp = self.path.with_suffix(".tmp")
                temp.write_text(json.dumps([self.current, *self.history()][:10], ensure_ascii=False, indent=2), encoding="utf-8")
                temp.replace(self.path)
            except OSError as exc:
                self.current.update(state="failed", error=str(exc)[:300])
            completed = dict(self.current)
        if completed["state"] == "complete" and self.on_completed:
            self.on_completed(completed)

    def cancel(self):
        if self.busy():
            self.cancelled.set()
            self.runtime.interrupt()
        return self.status()
