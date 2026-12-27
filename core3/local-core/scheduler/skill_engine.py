"""Paiesta 2 Stage 3 skill engine: compile proposals, regression gate, lifecycle, export.

Learned skills are instruction text only (no code execution). A procedure that
has succeeded at least three times becomes a draft proposal; the regression gate
activates it only with a 100% pass and fewer steps or tokens.
"""
import datetime
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
MCP = ROOT / "mcp"
if str(MCP) not in sys.path:
    sys.path.insert(0, str(MCP))

import mind_core  # noqa: E402

MIN_SUCCESSES = 3
INDEX_BUDGET_TOKENS = 200
BODY_BUDGET_TOKENS = 800
UNUSED_DAYS = 30


def _clip_tokens(text, budget):
    if mind_core.est_tokens(text) <= budget:
        return text
    return text[:budget * 4].rstrip()


def _slug(name):
    tokens = [token.replace("_", "-") for token in mind_core.content_tokens(name)[:3]]
    return "-".join(tokens) or "procedure"


def _build_body(name, tool, successes, failures):
    lines = [f"# {name}", "", "## When to use",
             f"Use this procedure when the task needs the `{tool}` tool.", "", "## Steps"]
    for index, (episode_id, content, _outcome) in enumerate(successes[:6], 1):
        lines.append(f"{index}. {content[:180]} (episode {episode_id})")
    if failures:
        lines += ["", "## Pitfalls"]
        for episode_id, content, _outcome in failures[:4]:
            lines.append(f"- Avoid: {content[:160]} (episode {episode_id})")
    return _clip_tokens("\n".join(lines), BODY_BUDGET_TOKENS)


def compile_proposals(min_successes=MIN_SUCCESSES):
    """Turn procedures that succeeded >= min_successes times into draft skill proposals."""
    if not mind_core.skillbook_enabled():
        return {"ok": False, "disabled": True}
    c = mind_core.chronicle_connect()
    try:
        episodes = c.execute(
            "SELECT id, tool, content, outcome, kind, portable_json, correlation_id FROM episodes WHERE tool<>'' "
            "AND kind IN ('outcome','task','task_completed','task_failed') ORDER BY id DESC LIMIT 2000").fetchall()
    finally:
        c.close()
    by_tool = {}
    seen = set()
    for episode_id, tool, content, outcome, kind, portable_json, correlation_id in reversed(episodes):
        if kind in ('task_completed', 'task_failed'):
            try:
                portable = json.loads(portable_json)
            except (ValueError, TypeError):
                continue
            if not isinstance(portable, dict) or not portable.get('summary') or (outcome == 'success' and portable.get('verified') is not True):
                continue
            content = str(portable['summary'])
        if mind_core.secret_reason(content) or mind_core.code_reason(content):
            continue
        identity = (tool, correlation_id) if correlation_id else (tool, episode_id)
        if identity in seen:
            continue
        seen.add(identity)
        by_tool.setdefault(tool, []).append((episode_id, content, outcome))
    existing = {skill["name"] for skill in mind_core.skill_list()}
    proposals = []
    for tool, eps in by_tool.items():
        count = sum(entry[2] == 'success' for entry in eps)
        if count < min_successes:
            continue
        name = "learned-" + _slug(tool)
        if name in existing:
            continue
        eps = by_tool.get(tool, [])
        successes = [e for e in eps if e[2] == "success"]
        failures = [e for e in eps if e[2] in ("failed", "uncertain")]
        body = _build_body(name, tool, successes, failures)
        saved = mind_core.skill_save(
            name, f"Procedure for {tool} that succeeded {count} times.", body,
            source_episodes=",".join(str(e[0]) for e in successes), status="draft")
        proposals.append(saved)
    return {"ok": True, "count": len(proposals), "proposals": proposals}


def evaluate_gate(trial_results, baseline):
    """Regression gate: 100% pass, fewer steps or tokens, no permission violation."""
    if not trial_results:
        return {"pass": False, "reason": "no trial results"}
    if any(r.get("permission_violation") for r in trial_results):
        return {"pass": False, "reason": "permission violation"}
    passed = sum(1 for r in trial_results if r.get("passed"))
    if passed != len(trial_results):
        return {"pass": False, "reason": f"{passed}/{len(trial_results)} passed; gate requires 100%"}
    steps = sum(int(r.get("steps", 0)) for r in trial_results)
    tokens = sum(int(r.get("tokens", 0)) for r in trial_results)
    base_steps = baseline.get("steps")
    base_tokens = baseline.get("tokens")
    fewer = ((base_steps is not None and steps < base_steps)
             or (base_tokens is not None and tokens < base_tokens))
    if not fewer:
        return {"pass": False, "reason": "no reduction in steps or tokens",
                "steps": steps, "tokens": tokens}
    if (base_steps is not None and steps > base_steps) or (base_tokens is not None and tokens > base_tokens):
        return {"pass": False, "reason": "resource regression", "steps": steps, "tokens": tokens}
    return {"pass": True, "reason": "100% pass and fewer steps or tokens",
            "steps": steps, "tokens": tokens}


def export_skill(skill_id):
    """Write a native, versioned text snapshot. Adapter exports are explicit."""
    skill = mind_core.skill_get(skill_id)
    if not skill:
        raise ValueError("skill not found")
    name = skill["name"]
    if not re.fullmatch(r"[\w-]{1,100}", name):
        raise ValueError("Invalid skill name")
    destination = mind_core.learned_skills_dir() / name / "SKILL.md"
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(".tmp")
    temporary.write_text(skill['body_md'], encoding="utf-8")
    temporary.replace(destination)
    return str(destination)


def _activate(skill_id):
    skill = mind_core.skill_get(skill_id)
    path = export_skill(skill_id)
    for other in mind_core.skill_list():
        if other["name"] == skill["name"] and other["id"] != skill_id and other["status"] == "active":
            mind_core.skill_set_status(other["id"], "retired")
    mind_core.skill_set_status(skill_id, "active")
    return path


def run_gate(skill_id, trial_results, baseline):
    """Put a skill in trial, evaluate the gate, activate or return it to draft."""
    if not mind_core.skillbook_enabled():
        return {"ok": False, "disabled": True}
    skill = mind_core.skill_get(skill_id)
    if not skill:
        raise ValueError("skill not found")
    mind_core.skill_set_status(skill_id, "trial")
    verdict = evaluate_gate(trial_results, baseline)
    if verdict["pass"]:
        verdict["export"] = _activate(skill_id)
        verdict["status"] = "active"
    else:
        mind_core.skill_set_status(skill_id, "draft")
        verdict["status"] = "draft"
    verdict["skill_id"] = skill_id
    return verdict


def rollback(skill_id):
    """Return to the previous version of a skill in one command."""
    skill = mind_core.skill_get(skill_id)
    if not skill:
        raise ValueError("skill not found")
    previous_id = skill.get("supersedes")
    if not previous_id:
        raise ValueError("no previous version to return to")
    previous = mind_core.skill_get(previous_id)
    if not previous:
        raise ValueError("previous version missing")
    mind_core.skill_set_status(skill_id, "retired")
    _activate(previous_id)
    return {"rolled_back_from": skill_id, "active": previous_id, "name": previous["name"],
            "version": previous["version"]}


def retire_unused(days=UNUSED_DAYS, now=None):
    """Retire active skills that have not run for `days` (score decay, not deletion)."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    cutoff = now - datetime.timedelta(days=days)
    retired = []
    for summary in mind_core.skill_list(status="active"):
        skill = mind_core.skill_get(summary["id"])
        runs = mind_core.skill_runs(summary["id"])
        last = max((r["ts"] for r in runs), default=None) or skill["updated_utc"]
        try:
            last_dt = datetime.datetime.fromisoformat(last)
        except ValueError:
            continue
        if last_dt.tzinfo is None:
            last_dt = last_dt.replace(tzinfo=datetime.timezone.utc)
        if last_dt < cutoff:
            mind_core.skill_set_status(summary["id"], "retired")
            retired.append(summary["id"])
    return {"retired": retired, "count": len(retired)}


def skill_index(max_tokens=INDEX_BUDGET_TOKENS):
    """Progressive disclosure: active skills as name + one line, within the token budget."""
    items = []
    used = 0
    for skill in mind_core.skill_list(status="active"):
        description = skill["description"].strip().split("\n")[0][:120]
        cost = mind_core.est_tokens(f"{skill['name']}: {description}")
        if used + cost > max_tokens:
            break
        items.append({"name": skill["name"], "description": description})
        used += cost
    return {"items": items, "used_tokens": used, "budget_tokens": max_tokens}
