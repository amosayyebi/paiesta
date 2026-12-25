#!/usr/bin/env python3
"""Regenerate AGENT-BENCHMARK.md from Paiesta agent-level benchmark JSON reports.

Usage:
    python agent-benchmark/update_results.py                              # scan runs/*.json
    python agent-benchmark/update_results.py --version 2.1.0 report.json  # import then regenerate

Input schema: ``paiesta-v2-agent-benchmark/1`` produced by
``agent-benchmark/harness/run_benchmark_agent.py``. This script only formats
reports that were actually produced; it never invents results.
"""
from __future__ import annotations

import argparse
import datetime
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
RUNS = HERE / "runs"
REPO_ROOT = HERE.parent
OUT_MD = REPO_ROOT / "AGENT-BENCHMARK.md"
SCHEMA = "paiesta-v2-agent-benchmark/1"
DOMAINS = ("memory", "general", "scheduler", "document", "web")
MCP_SERVERS = ("general-tools", "qad-memory", "paiesta-mind", "office-documents",
               "user-documents", "paiesta-scheduler", "searxng-search")

_WIN_PATH = re.compile(r"[A-Za-z]:[\\/][^\s\"']*")


def sanitize(value):
    if isinstance(value, str):
        return _WIN_PATH.sub("<local-path>", value)
    if isinstance(value, list):
        return [sanitize(v) for v in value]
    if isinstance(value, dict):
        return {k: sanitize(v) for k, v in value.items()}
    return value


def strip_raw(report: dict) -> dict:
    """Drop raw tool output text and final answers before publishing."""
    for row in report.get("results", []):
        row.pop("final_content", None)
        row.pop("shell_stderr", None)
        for call in row.get("executed", []) or []:
            call.pop("text", None)
    return report


def load_report(path: pathlib.Path, require_version: bool = True) -> dict:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if data.get("schema") != SCHEMA:
        raise ValueError(f"{path.name}: unsupported schema {data.get('schema')!r}")
    if not isinstance(data.get("summary"), dict) or not isinstance(data.get("results"), list):
        raise ValueError(f"{path.name}: missing summary/results")
    if require_version and not data.get("version"):
        raise ValueError(f"{path.name}: missing version")
    return strip_raw(sanitize(data))


def version_key(version: str):
    base, _, pre = str(version).partition("-")
    nums = tuple(int(x) for x in re.findall(r"\d+", base)) or (0,)
    if not pre:
        return (nums, 1, ())
    kind, _, rest = pre.partition(".")
    rank = {"alpha": 0, "beta": 1, "rc": 2}.get(kind.lower(), 1)
    return (nums, 0, (rank,) + tuple(int(x) for x in re.findall(r"\d+", rest)))


def model_stem(name: str) -> str:
    stem = pathlib.Path(str(name)).name
    return stem[:-5] if stem.lower().endswith(".gguf") else stem


def run_filename(report: dict, date: str | None = None) -> str:
    stamp = (date or str(report.get("generated_utc", ""))[:10]).replace("-", "") or "unknown"
    version = re.sub(r"[^A-Za-z0-9._-]+", "-", str(report.get("version", "unknown")))
    model = re.sub(r"[^A-Za-z0-9._-]+", "-", model_stem(report.get("model", "unknown")))
    if report.get("mode") == "shell" and report.get("shell"):
        shell = re.sub(r"[^A-Za-z0-9._-]+", "-", str(report.get("shell")))
        return f"{stamp}--{version}--{shell}--{model}.json"
    return f"{stamp}--{version}--{model}.json"


def import_reports(paths: list[str], version: str | None, date: str | None) -> None:
    RUNS.mkdir(parents=True, exist_ok=True)
    for raw in paths:
        src = pathlib.Path(raw)
        report = load_report(src, require_version=False)
        if version:
            report["version"] = version
        if not report.get("version"):
            raise ValueError(f"{src.name}: no version; pass --version")
        if not report.get("generated_utc"):
            if date:
                report["generated_utc"] = f"{date}T00:00:00Z"
            else:
                report["generated_utc"] = datetime.datetime.now(
                    datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        report.setdefault("suite", "tasks-v2.3.json")
        target = RUNS / run_filename(report, date)
        target.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8", newline="\n",
        )
        print(f"imported {src.name} -> {target.relative_to(REPO_ROOT).as_posix()}")


def collect_runs() -> list[tuple[pathlib.Path, dict]]:
    if not RUNS.exists():
        return []
    runs = []
    for path in sorted(RUNS.glob("*.json")):
        try:
            runs.append((path, load_report(path)))
        except (ValueError, json.JSONDecodeError) as exc:
            print(f"skipping {path.name}: {exc}", file=sys.stderr)
    runs.sort(key=lambda item: (
        version_key(item[1].get("version", "0")),
        str(item[1].get("generated_utc", "")),
        model_stem(item[1].get("model", "")),
    ))
    return runs


def _pct(part, whole) -> float:
    return round(100.0 * part / whole, 1) if whole else 0.0


def _md(text, limit: int = 120) -> str:
    value = " ".join(str(text).split())
    if len(value) > limit:
        value = value[: limit - 1].rstrip() + "..."
    return value.replace("|", "\\|")


def _hardware_text(report: dict) -> str:
    hw = report.get("hardware") or {}
    parts = []
    if hw.get("platform"):
        parts.append(str(hw["platform"]))
    if hw.get("cpu"):
        parts.append(str(hw["cpu"]))
    if hw.get("ram_gib"):
        parts.append(f"{hw['ram_gib']} GiB RAM")
    if hw.get("gpu"):
        parts.append(str(hw["gpu"]))
    if hw.get("llama_server"):
        parts.append(f"llama-server {hw['llama_server']}")
    return ", ".join(parts) or "the reference machine"


def _model_row(report: dict) -> str:
    s = report.get("summary", {})
    load = report.get("load", {}) or {}
    by_domain = s.get("by_domain", {}) or {}
    total = s.get("tasks_total", 0)
    passed = s.get("tasks_passed", 0)
    cells = [
        f"`{_md(model_stem(report.get('model', 'unknown')), 80)}`",
        f"**{passed}/{total} ({_pct(passed, total)}%)**",
    ]
    for domain in DOMAINS:
        bucket = by_domain.get(domain, {}) or {}
        cells.append(f"{bucket.get('passed', 0)}/{bucket.get('total', 0)}")
    cells.append(str(s.get("tool_selection_passed", 0)))
    cells.append(str(s.get("completed", 0)))
    cells.append(f"{s.get('total_prompt_tokens', 0):,} / {s.get('total_completion_tokens', 0):,}")
    cells.append(str(s.get("total_turns", 0)))
    load_s = load.get("load_seconds")
    cells.append(f"{load_s}" if load_s is not None else "n/a")
    free = load.get("avail_mib_after_load")
    cells.append(f"{free:,} MiB" if free is not None else "n/a")
    return "| " + " | ".join(cells) + " |"


def _median(values):
    values = sorted(v for v in values if isinstance(v, (int, float)))
    if not values:
        return None
    n = len(values)
    mid = n // 2
    return values[mid] if n % 2 else round((values[mid - 1] + values[mid]) / 2, 1)


def _report_ref(path: pathlib.Path) -> str:
    try:
        return path.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def _shell_row(report: dict) -> str:
    s = report.get("summary", {})
    rows = report.get("results", []) or []
    by_domain = s.get("by_domain", {}) or {}
    total = s.get("tasks_total", 0)
    passed = s.get("tasks_passed", 0)
    mcp_calls = sum(len(r.get("mcp_calls") or []) for r in rows)
    mcp_counts = [_mcp_tool_count(r.get("exposed_tool_names") or []) for r in rows]
    exposed_counts = [r.get("exposed_direct_tools") or 0 for r in rows]
    direct = _span(mcp_counts)
    exposed = _span(exposed_counts)
    median_wall = _median([r.get("wall_seconds") for r in rows])
    cells = [
        f"`{_md(report.get('shell', 'unknown'), 12)}`",
        f"`{_md(str(report.get('version', 'unknown')), 12)}`",
        f"`{_md(model_stem(report.get('model', 'unknown')), 60)}`",
        f"**{passed}/{total} ({_pct(passed, total)}%)**",
    ]
    for domain in DOMAINS:
        bucket = by_domain.get(domain, {}) or {}
        cells.append(f"{bucket.get('passed', 0)}/{bucket.get('total', 0)}")
    cells += [
        str(s.get("tool_selection_passed", 0)),
        str(s.get("completed", 0)),
        str(mcp_calls),
        f"{direct}/{exposed}",
        f"{median_wall}" if median_wall is not None else "n/a",
    ]
    return "| " + " | ".join(cells) + " |"


def _mcp_tool_count(names) -> int:
    """Count the exposed tool names that are Paiesta MCP tools, not shell tools."""
    count = 0
    for name in names or []:
        text = str(name)
        if "__" in text or any(text.startswith(server + "_") for server in MCP_SERVERS):
            count += 1
    return count


def _span(values) -> str:
    """Render a per-task count as ``n`` or ``lo-hi``."""
    numbers = [v for v in values if isinstance(v, int)]
    if not numbers:
        return "0"
    lo, hi = min(numbers), max(numbers)
    return str(lo) if lo == hi else f"{lo}-{hi}"


def _task_coverage(shell_runs) -> str:
    """One line per shell/model: which subset tasks it actually ran."""
    parts = []
    for _, report in sorted(shell_runs, key=lambda item: (
            version_key(item[1].get("version", "0")),
            str(item[1].get("shell", "")), model_stem(item[1].get("model", "")))):
        ids = [str(r.get("id", "")) for r in report.get("results", []) or []]
        parts.append(
            f"`{report.get('shell')}` {report.get('version')} x "
            f"`{model_stem(report.get('model', ''))}`: "
            f"{len(ids)} task(s) ({', '.join(ids) or 'none'})"
        )
    return "; ".join(parts)


def render_shell_section(shell_runs: list[tuple[pathlib.Path, dict]]) -> list[str]:
    """Client-shell section: the same task suite, driven by a real client shell."""
    lines: list[str] = []
    lines.append("## Client-shell runs (agent benchmark by shell)")
    lines.append("")
    lines.append(
        "The same frozen task suite and the same local models, but the agent loop is "
        "run by a real client shell (`OpenCode` or `OpenClaw`) that talks to Paiesta "
        "through MCP, instead of by the harness directly. This isolates **how the "
        "client shell changes the model's ability to use Paiesta's tools**. Method and "
        "exact commands: [`agent-benchmark/README.md`](agent-benchmark/README.md)."
    )
    lines.append("")
    lines.append(
        "| Shell | Version | Model | Passed | memory | general | scheduler | document | web "
        "| Tools ok | Completed | MCP calls | Direct MCP tools | Median wall s |"
    )
    lines.append("|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for _, report in sorted(shell_runs, key=lambda item: (
            version_key(item[1].get("version", "0")),
            str(item[1].get("shell", "")),
            model_stem(item[1].get("model", "")))):
        lines.append(_shell_row(report))
    lines.append("")
    lines.append(
        "`MCP calls` is the number of real Paiesta MCP tool calls the shell executed across "
        "the suite (captured at the MCP boundary, not inferred). `Direct MCP tools` is "
        "`MCP/total`: across the tasks of the run, the number of Paiesta MCP tool schemas "
        "the shell offered the model directly, out of the total tools (MCP plus the shell's "
        "own) it exposed. A range means the count differed between tasks because each task "
        "is offered only the MCP servers it needs."
    )
    lines.append("")
    lines.append("Task coverage: " + _task_coverage(shell_runs) + ".")
    lines.append("")
    changes = _shell_change_lines(shell_runs)
    if changes:
        lines.append("Same shell and model across versions:")
        lines.append("")
        lines.extend(changes)
        lines.append("")
    lines.append(
        "Shell runs use a stratified **5-task subset** (`tasks-v2.3.shell-subset5.json`, one "
        "task per domain) instead of the full 30-task suite: a shell sends its whole system "
        "prompt and tool schemas on every task (~11k prompt tokens), so a full shell sweep is "
        "not practical on the reference machine. Web tasks need a local SearXNG on "
        "`127.0.0.1:8888`; when it is not running those tasks fail identically for every shell "
        "and model (infrastructure, not the shell), and the JSON records that per task."
    )
    lines.append("")
    lines.append("Reports (one per shell/model): " + ", ".join(
        f"`{_report_ref(path)}`"
        for path, _ in sorted(shell_runs, key=lambda item: str(item[0]))
    ))
    lines.append("")
    lines.append("### Tool surface seen by the model")
    lines.append("")
    lines.append(
        "Both shells can compact a large tool catalog: an OpenCode MCP server with "
        "`codemode: true` hides its tools behind an `execute` + `search` surface, and "
        "OpenClaw offers `tool_search`/`dispatch_action` alongside the direct tools. The "
        "runner offers each task only the MCP servers its expected tools belong to and "
        "writes `codemode: false`, so the catalog stays small and the Paiesta tools are "
        "exposed **directly**; the runs above therefore measure tool use, not catalog "
        "discovery."
    )
    lines.append("")
    return lines


def _shell_change_lines(shell_runs) -> list[str]:
    """Compare the two most recent versions of the same shell + model."""
    groups: dict[tuple[str, str], dict[str, dict]] = {}
    for _, report in shell_runs:
        key = (str(report.get("shell", "")), model_stem(report.get("model", "")))
        groups.setdefault(key, {})[str(report.get("version", ""))] = report
    lines: list[str] = []
    for (shell, model), versions in sorted(groups.items()):
        ordered = sorted(versions, key=version_key)
        if len(ordered) < 2:
            continue
        prev, cur = versions[ordered[-2]], versions[ordered[-1]]
        p, c = prev.get("summary", {}), cur.get("summary", {})
        lines.append(
            f"- `{shell}` x `{model}`: {p.get('tasks_passed', 0)}/{p.get('tasks_total', 0)} "
            f"on {ordered[-2]} -> {c.get('tasks_passed', 0)}/{c.get('tasks_total', 0)} "
            f"on {ordered[-1]} (same subset and model)."
        )
    return lines


def render(runs: list[tuple[pathlib.Path, dict]]) -> str:
    shell_runs = [(p, r) for p, r in runs if r.get("mode") == "shell"]
    runs = [(p, r) for p, r in runs if r.get("mode") != "shell"]
    if not runs:
        head = ["# Paiesta agent-level benchmark results", ""]
        head.extend(render_shell_section(shell_runs))
        return "\n".join(head)
    by_version: dict[str, list[tuple[pathlib.Path, dict]]] = {}
    for path, report in runs:
        by_version.setdefault(str(report.get("version")), []).append((path, report))
    versions = sorted(by_version, key=version_key)
    latest = versions[-1]
    previous = versions[-2] if len(versions) > 1 else None
    latest_runs = sorted(by_version[latest], key=lambda item: (
        -item[1]["summary"].get("tasks_passed", 0),
        model_stem(item[1].get("model", "")),
    ))
    best = latest_runs[0][1]
    total = best["summary"].get("tasks_total", 0)
    scored = ", ".join(
        f"{r['summary'].get('tasks_passed', 0)}/{total} with `{model_stem(r.get('model', ''))}`"
        for _, r in latest_runs
    )
    headline = (
        f"On {_hardware_text(best)}, Paiesta Core {latest} passed these agent-level "
        f"tasks on the {total}-task suite `{best.get('suite', 'tasks-v2.3.json')}` "
        f"({str(best.get('generated_utc', ''))[:10]} UTC): {scored}."
    )

    lines: list[str] = []
    lines.append("# Paiesta agent-level benchmark results")
    lines.append("")
    lines.append(
        "> Real results from Paiesta agent-level benchmark runs. Every number below "
        "comes directly from a `paiesta-v2-agent-benchmark/1` JSON report produced by "
        "`agent-benchmark/harness/run_benchmark_agent.py`; nothing is estimated or "
        "edited by hand."
    )
    lines.append("")
    lines.append("The benchmark measures one thing: **how well a local model uses "
                 "Paiesta's tools**. A task passes when the model selects the expected "
                 "tools, the calls succeed and the model finishes with an answer. "
                 "Future Paiesta versions should move these percentages.")
    lines.append("")
    lines.append(f"## Latest version: {latest}")
    lines.append("")
    lines.append(f"**In one sentence:** {headline}")
    lines.append("")
    lines.append("### Results by model")
    lines.append("")
    lines.append(
        "| Model | Passed | memory | general | scheduler | document | web | Tools ok | "
        "Completed | Prompt/Completion tokens | Turns | Load s | Free RAM after load |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for _, report in latest_runs:
        lines.append(_model_row(report))
    lines.append("")
    lines.append(
        "`Passed` = `tools_ok` and `completed`. `Tools ok` counts tasks where the model "
        "selected every expected tool and each call had the expected outcome; "
        "`Completed` counts tasks where the model finished with an answer."
    )
    lines.append("")

    if previous:
        prev_map = {model_stem(r.get("model", "")): r for _, r in by_version[previous]}
        latest_map = {model_stem(r.get("model", "")): r for _, r in by_version[latest]}
        matched = [m for m in latest_map if m in prev_map]
        if matched:
            lines.append(f"### Change vs {previous}")
            lines.append("")
            lines.append("Matched models only (same task suite, same runner flags):")
            lines.append("")
            lines.append(f"| Model | {previous} | {latest} | Change |")
            lines.append("|---|---:|---:|---:|")
            for model in matched:
                p = prev_map[model]["summary"]
                l = latest_map[model]["summary"]
                p_total = p.get("tasks_total", 0)
                l_total = l.get("tasks_total", 0)
                p_pass = p.get("tasks_passed", 0)
                l_pass = l.get("tasks_passed", 0)
                p_pct = _pct(p_pass, p_total)
                l_pct = _pct(l_pass, l_total)
                diff = l_pass - p_pass
                pp = round(l_pct - p_pct, 1)
                change = f"{diff:+d} ({pp:+.1f} pp)" if diff else "0 (0.0 pp)"
                lines.append(
                    f"| `{model}` | {p_pass}/{p_total} ({p_pct}%) | "
                    f"{l_pass}/{l_total} ({l_pct}%) | {change} |"
                )
            lines.append("")

    lines.append(f"### Per-task results (best model: `{model_stem(best.get('model', ''))}`)")
    lines.append("")
    lines.append("| ID | Domain | Task | Tools ok | Completed | Passed | Turns |")
    lines.append("|---|---|---|---|---|---|---:|")
    for row in best.get("results", []):
        lines.append(
            f"| {_md(row.get('id', ''), 12)} | {_md(row.get('domain', ''), 12)} | "
            f"{_md(row.get('title', ''), 80)} | {'yes' if row.get('tools_ok') else 'no'} | "
            f"{'yes' if row.get('completed') else 'no'} | "
            f"{'yes' if row.get('ok') else 'no'} | {row.get('turns', 0)} |"
        )
    lines.append("")

    if shell_runs:
        lines.extend(render_shell_section(shell_runs))

    lines.append("## Run history")
    lines.append("")
    lines.append(
        "| Date (UTC) | Version | Model | Passed | Tools ok | Completed | "
        "Tokens (p/c) | Turns | Report |"
    )
    lines.append("|---|---|---|---:|---:|---:|---:|---:|---|")
    for path, report in reversed(runs):
        s = report.get("summary", {})
        lines.append(
            f"| {_md(str(report.get('generated_utc', ''))[:10], 12)} | "
            f"{_md(report.get('version', 'unknown'), 20)} | "
            f"`{_md(model_stem(report.get('model', 'unknown')), 80)}` | "
            f"{s.get('tasks_passed', 0)}/{s.get('tasks_total', 0)} | "
            f"{s.get('tool_selection_passed', 0)} | {s.get('completed', 0)} | "
            f"{s.get('total_prompt_tokens', 0):,} / {s.get('total_completion_tokens', 0):,} | "
            f"{s.get('total_turns', 0)} | "
            f"`{path.relative_to(REPO_ROOT).as_posix()}` |"
        )
    lines.append("")
    lines.append("## How these results are produced")
    lines.append("")
    lines.append(
        "- The benchmark runs outside the product against a disposable copy of "
        "`payload/core` and a real local model served by the bundled `llama-server`; "
        "the user's installation is never touched."
    )
    lines.append(
        "- Method, task suite, harness and the exact command: "
        "[`agent-benchmark/README.md`](agent-benchmark/README.md)."
    )
    lines.append(
        "- Frozen task suite: [`agent-benchmark/tasks-v2.3.json`](agent-benchmark/tasks-v2.3.json) "
        "(30 tasks: memory 8, general 6, scheduler 6, document 5, web 5)."
    )
    lines.append(
        "- To publish a new version's results, run the benchmark and then "
        "`python agent-benchmark/update_results.py --version <version> report.json ...`; "
        "this regenerates this file from the JSON under `agent-benchmark/runs/`."
    )
    lines.append("")
    lines.append("## Honest notes")
    lines.append("")
    lines.append(
        "- The score is a tool-selection and tool-execution measure, not an "
        "answer-quality or reasoning score."
    )
    lines.append(
        "- Numbers are single-sample, from one reference machine, and are not "
        "product guarantees."
    )
    lines.append(
        "- Small models are load- and memory-sensitive; free RAM after load is listed "
        "per run. A Vulkan `device lost` crash or memory pressure can invalidate a run "
        "- re-run the affected tasks and record the merged result."
    )
    lines.append(
        "- The 2.0.0-beta.1 / 2.0.0 comparison holds the tool schemas fixed; 2.0.1 "
        "deliberately adds `verify_docx` and `python_version` to the default session "
        "profiles, which is why its score rises. The score always measures the model's "
        "skill at using the tool surface it is offered."
    )
    if shell_runs:
        lines.append(
            "- Client-shell rows are a subset, not the full 30-task suite (see the task "
            "coverage line), and the shell picks the tool surface: a shell that hides "
            "Paiesta's tools behind a search/execute surface scores lower for the *same* "
            "model. Direct rows and shell rows are therefore two different measurements of "
            "the same skills, not one scale."
        )
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", default=None, help="Paiesta version for imported reports")
    parser.add_argument("--date", default=None, help="Run date YYYY-MM-DD for imported reports")
    parser.add_argument("reports", nargs="*", help="agent benchmark JSON report(s) to import")
    args = parser.parse_args(argv)
    if args.reports:
        import_reports(args.reports, args.version, args.date)
    runs = collect_runs()
    if not runs:
        print("no agent benchmark reports found under agent-benchmark/runs/", file=sys.stderr)
        return 1
    OUT_MD.write_text(render(runs), encoding="utf-8", newline="\n")
    latest = runs[-1][1]
    s = latest.get("summary", {})
    print(
        f"wrote {OUT_MD.name} from {len(runs)} run(s); latest version: "
        f"{latest.get('version')} ({model_stem(latest.get('model', ''))} "
        f"{s.get('tasks_passed')}/{s.get('tasks_total')})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
