"""Paiesta Mind MCP server: Chronicle (episodic) and Skillbook (procedural) tools.

QAD tools stay in qad.py (server name qad-memory). This server owns
chronicle.sqlite and skillbook.sqlite.
"""
import json

from mcp.server.fastmcp import FastMCP

import mind_core as core

mcp = FastMCP('paiesta-mind')


@mcp.tool()
def agent_event(event: dict) -> str:
    """Ingest one client-neutral Agent Event (schema 1.0) into the append-only Chronicle."""
    if not core.chronicle_enabled():
        raise ValueError('The Chronicle is switched off (PAIESTA_MIND=off or PAIESTA_CHRONICLE=off)')
    episode_id = core.ingest_agent_event(event)
    return json.dumps({'episode_id': episode_id, 'event_id': event.get('event_id')}, ensure_ascii=False)


@mcp.tool()
def chronicle_log(kind: str, content: str, tool: str = '', outcome: str = '',
                  importance: float = 0.5) -> str:
    """Append one episode to the Chronicle: what happened, the tool, the outcome."""
    if not core.chronicle_enabled():
        raise ValueError('The Chronicle is switched off (PAIESTA_MIND=off or PAIESTA_CHRONICLE=off)')
    reason = core.secret_reason(content)
    if reason:
        raise ValueError(f'Rejected: the text looks like it contains a {reason}.')
    episode_id = core.chronicle_append(kind, content, tool=tool, outcome=outcome,
                                       importance=max(0.0, min(float(importance), 1.0)))
    return json.dumps({'episode_id': episode_id}, ensure_ascii=False)


@mcp.tool()
def skill_search(query: str, k: int = 5) -> str:
    """Find learned skills; returns name, description and status."""
    if not core.skillbook_enabled():
        raise ValueError('The Skillbook is switched off (PAIESTA_MIND=off or PAIESTA_SKILLBOOK=off)')
    return json.dumps(core.skill_search(query, k), ensure_ascii=False)


@mcp.tool()
def skill_save(name: str, description: str, body: str, source_episodes: str = '') -> str:
    """Save a draft skill (instruction text only, no code)."""
    if not core.skillbook_enabled():
        raise ValueError('The Skillbook is switched off (PAIESTA_MIND=off or PAIESTA_SKILLBOOK=off)')
    reason = core.secret_reason(description) or core.secret_reason(body)
    if reason:
        raise ValueError(f'Rejected: the text looks like it contains a {reason}.')
    code = core.code_reason(body)
    if code:
        raise ValueError(f'Rejected: a learned skill is instruction text only, not {code}.')
    if core.est_tokens(body) > 800:
        raise ValueError('Rejected: a skill body must stay within 800 estimated tokens.')
    saved = core.skill_save(name, description, body, source_episodes, status='draft')
    return json.dumps(saved, ensure_ascii=False)


@mcp.tool()
def skill_feedback(skill_id: int, outcome: str, task: str = '', steps: int = 0,
                   tokens: int = 0) -> str:
    """Record a skill run outcome (success or fail); outcome=rollback returns to the previous version."""
    if not core.skillbook_enabled():
        raise ValueError('The Skillbook is switched off (PAIESTA_MIND=off or PAIESTA_SKILLBOOK=off)')
    if outcome == 'rollback':
        import pathlib
        import sys
        scheduler = str(pathlib.Path(__file__).resolve().parents[1] / 'scheduler')
        if scheduler not in sys.path:
            sys.path.insert(0, scheduler)
        import skill_engine
        return json.dumps(skill_engine.rollback(skill_id), ensure_ascii=False)
    if outcome not in ('success', 'fail'):
        raise ValueError("outcome must be 'success', 'fail' or 'rollback'")
    core.skill_record_run(skill_id, outcome, task=task, steps=steps, tokens=tokens)
    return json.dumps({'skill_id': skill_id, 'outcome': outcome}, ensure_ascii=False)


if __name__ == '__main__':
    import module_controller
    module_controller.manage(__file__)
    mcp.run(transport='stdio')
