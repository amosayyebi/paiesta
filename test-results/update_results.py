#!/usr/bin/env python3
"""Regenerate TEST-RESULTS.md from Paiesta self-test JSON reports.

Usage:
    python test-results/update_results.py                  # scan runs/*.json
    python test-results/update_results.py report.json ...  # import then regenerate

Input schema: ``paiesta-selftest/1`` produced by ``scripts/selftest.py``
(``payload/core/scripts/selftest.py`` in the source tree). This script only
formats reports that were actually produced; it never invents results.
"""
from __future__ import annotations

import datetime
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
RUNS = HERE / "runs"
REPO_ROOT = HERE.parent
OUT_MD = REPO_ROOT / "TEST-RESULTS.md"
OUT_LATEST = HERE / "latest.json"
SCHEMA = "paiesta-selftest/1"

_WIN_PATH = re.compile(r"[A-Za-z]:[\\/][^\s\"']*")


def sanitize(value):
    if isinstance(value, str):
        return _WIN_PATH.sub("<install-root>", value)
    if isinstance(value, list):
        return [sanitize(v) for v in value]
    if isinstance(value, dict):
        return {k: sanitize(v) for k, v in value.items()}
    return value


def load_report(path: pathlib.Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if data.get("schema") != SCHEMA:
        raise ValueError(f"{path.name}: unsupported schema {data.get('schema')!r}")
    if not isinstance(data.get("checks"), list) or not isinstance(data.get("summary"), dict):
        raise ValueError(f"{path.name}: missing checks/summary")
    return sanitize(data)


def run_filename(report: dict) -> str:
    stamp = str(report.get("generated_utc", ""))[:10].replace("-", "") or "unknown"
    version = re.sub(r"[^A-Za-z0-9._-]+", "-", str(report.get("version", "unknown")))
    mode = re.sub(r"[^A-Za-z0-9._-]+", "-", str(report.get("mode", "standard")))
    return f"selftest-{stamp}-{version}-{mode}.json"


def import_reports(paths: list[str]) -> None:
    RUNS.mkdir(parents=True, exist_ok=True)
    existing = {}
    for path in RUNS.glob("*.json"):
        try:
            existing[str(load_report(path).get("generated_utc", ""))] = path
        except (ValueError, json.JSONDecodeError):
            continue
    for raw in paths:
        src = pathlib.Path(raw)
        report = load_report(src)
        stamp = str(report.get("generated_utc", ""))
        if stamp and stamp in existing:
            print(f"already present: {src.name} (as {existing[stamp].name})")
            continue
        target = RUNS / run_filename(report)
        target.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
            newline="\n",
        )
        existing[stamp] = target
        print(f"imported {src.name} -> {target.relative_to(REPO_ROOT)}")


def collect_runs() -> list[tuple[pathlib.Path, dict]]:
    if not RUNS.exists():
        return []
    runs = []
    for path in sorted(RUNS.glob("*.json")):
        try:
            runs.append((path, load_report(path)))
        except (ValueError, json.JSONDecodeError) as exc:
            print(f"skipping {path.name}: {exc}", file=sys.stderr)
    runs.sort(key=lambda item: str(item[1].get("generated_utc", "")))
    return runs


def md_cell(text, limit: int = 220) -> str:
    value = " ".join(str(text).split())
    if len(value) > limit:
        value = value[: limit - 1].rstrip() + "…"
    return value.replace("|", "\\|")


def short_platform(platform: str) -> str:
    parts = str(platform).split("-")
    if len(parts) >= 2 and parts[0].lower() == "windows":
        return f"Windows {parts[1]}"
    return str(platform) or "unknown"


def headline(report: dict) -> str:
    summary = report.get("summary", {})
    env = report.get("environment", {})
    hw = report.get("hardware", {}) or {}
    detected = hw.get("detected", {}) or {}
    cpu = detected.get("cpu", "unknown CPU")
    ram = detected.get("ram_gib")
    ram_text = f"{ram} GiB RAM" if ram else "RAM unknown"
    backend = hw.get("backend", "unknown")
    platform = short_platform(env.get("platform", ""))
    date = str(report.get("generated_utc", ""))[:10] or "unknown date"
    return (
        f"On {platform} ({cpu}, {ram_text}, {backend} backend), Paiesta Core "
        f"{report.get('version', 'unknown')} passed {summary.get('pass', 0)} of "
        f"{summary.get('total', 0)} self-test checks with {summary.get('fail', 0)} "
        f"failures and {summary.get('skip', 0)} skips "
        f"({report.get('mode', 'standard')} mode, {date} UTC)."
    )


def render(runs: list[tuple[pathlib.Path, dict]]) -> str:
    latest_path, latest = runs[-1]
    summary = latest.get("summary", {})
    env = latest.get("environment", {})
    hw = latest.get("hardware", {}) or {}
    detected = hw.get("detected", {}) or {}
    duration_s = round(float(latest.get("duration_ms", 0)) / 1000.0, 1)

    lines: list[str] = []
    lines.append("# Paiesta test results")
    lines.append("")
    lines.append(
        "> Real results from Paiesta self-test runs. Every number below comes "
        "directly from a `paiesta-selftest/1` JSON report produced by "
        "`scripts/selftest.py`; nothing is estimated or edited by hand."
    )
    lines.append("")
    lines.append("## Latest run")
    lines.append("")
    lines.append(f"**In one sentence:** {headline(latest)}")
    lines.append("")
    lines.append("| Field | Value |")
    lines.append("|---|---|")
    lines.append(f"| Version | {md_cell(latest.get('version', 'unknown'))} |")
    lines.append(f"| Generated (UTC) | {md_cell(latest.get('generated_utc', 'unknown'))} |")
    lines.append(f"| Mode | {md_cell(latest.get('mode', 'standard'))} |")
    lines.append(f"| Duration | {duration_s} s |")
    lines.append(f"| Platform | {md_cell(env.get('platform', 'unknown'))} |")
    lines.append(f"| CPU | {md_cell(detected.get('cpu', 'unknown'))} |")
    lines.append(f"| RAM | {md_cell(str(detected.get('ram_gib', 'unknown')) + ' GiB')} |")
    lines.append(f"| Backend | {md_cell(hw.get('backend', 'unknown'))} |")
    lines.append(f"| Report file | `{latest_path.relative_to(REPO_ROOT).as_posix()}` |")
    lines.append("")
    lines.append("### Summary")
    lines.append("")
    lines.append("| Total | Pass | Fail | Skip | Blocked |")
    lines.append("|---:|---:|---:|---:|---:|")
    lines.append(
        f"| {summary.get('total', 0)} | {summary.get('pass', 0)} | "
        f"{summary.get('fail', 0)} | {summary.get('skip', 0)} | "
        f"{summary.get('blocked', 0)} |"
    )
    lines.append("")
    lines.append("### By category")
    lines.append("")
    lines.append("| Category | Total | Pass | Fail | Skip | Blocked |")
    lines.append("|---|---:|---:|---:|---:|---:|")
    by_category = summary.get("by_category", {}) or {}
    for name in sorted(by_category):
        bucket = by_category[name]
        lines.append(
            f"| {md_cell(name)} | {bucket.get('total', 0)} | {bucket.get('pass', 0)} | "
            f"{bucket.get('fail', 0)} | {bucket.get('skip', 0)} | {bucket.get('blocked', 0)} |"
        )
    lines.append("")
    lines.append("### Checks")
    lines.append("")
    lines.append("| ID | Category | Check | Status | Detail |")
    lines.append("|---|---|---|---|---|")
    for check in latest.get("checks", []):
        lines.append(
            f"| {md_cell(check.get('id', ''))} | {md_cell(check.get('category', ''))} | "
            f"{md_cell(check.get('name', ''))} | {md_cell(check.get('status', ''))} | "
            f"{md_cell(check.get('detail', ''))} |"
        )
    lines.append("")
    lines.append("## Run history")
    lines.append("")
    lines.append("| Date (UTC) | Version | Mode | Total | Pass | Fail | Skip | Blocked | Report |")
    lines.append("|---|---|---|---:|---:|---:|---:|---:|---|")
    for path, report in reversed(runs):
        s = report.get("summary", {})
        lines.append(
            f"| {md_cell(str(report.get('generated_utc', ''))[:10])} | "
            f"{md_cell(report.get('version', 'unknown'))} | "
            f"{md_cell(report.get('mode', 'standard'))} | {s.get('total', 0)} | "
            f"{s.get('pass', 0)} | {s.get('fail', 0)} | {s.get('skip', 0)} | "
            f"{s.get('blocked', 0)} | `{path.relative_to(REPO_ROOT).as_posix()}` |"
        )
    lines.append("")
    lines.append("## How these results are produced")
    lines.append("")
    lines.append(
        "- The self-test is voluntary and local: **Diagnostics → Self-test** in the "
        "Qt Control Center, or `python scripts/selftest.py --deep --json` inside a "
        "Paiesta installation."
    )
    lines.append(
        "- It writes a `paiesta-selftest/1` JSON report to `data/selftest/` and "
        "`outputs/selftest/`; nothing is uploaded."
    )
    lines.append(
        "- To publish a new run, copy the report JSON into `test-results/runs/` and run "
        "`python test-results/update_results.py` (or pass the JSON path directly). "
        "This regenerates this file and `test-results/latest.json`."
    )
    lines.append("")
    lines.append("## Honest notes")
    lines.append("")
    lines.append(
        "- `skip` means a service was not running or an optional dependency was "
        "unavailable; it is neither a pass nor a failure."
    )
    lines.append(
        "- Results come from one reference machine and are not product guarantees."
    )
    lines.append(
        "- The self-test covers environment, catalog and tool profiles, Mind unit "
        "suites, data integrity, security and optional deep web/document/model "
        "checks; it is not an agent-level benchmark."
    )
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    if argv:
        import_reports(argv)
    runs = collect_runs()
    if not runs:
        print("no self-test reports found under test-results/runs/", file=sys.stderr)
        return 1
    OUT_MD.write_text(render(runs), encoding="utf-8", newline="\n")
    latest = runs[-1][1]
    OUT_LATEST.write_text(
        json.dumps(latest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
        newline="\n",
    )
    s = latest.get("summary", {})
    print(
        f"wrote {OUT_MD.name} from {len(runs)} run(s); latest: "
        f"{latest.get('version')} {s.get('pass')}/{s.get('total')} pass, "
        f"{s.get('fail')} fail, {s.get('skip')} skip"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
