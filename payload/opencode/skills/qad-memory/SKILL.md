---
name: QAD Memory
description: Recall and save verified persistent Payesta context: user preferences, project decisions, configuration facts, prior outcomes and scheduled-job history.
---
# QAD persistent memory

Use `qad-memory` selectively when prior context can materially change the current task.

## Recall
- Search before recurring work, project/configuration questions, references to earlier decisions, stable preferences, prior fixes, or "continue where we left off" requests.
- Use focused queries. Do not dump all memory into context.
- `latest_jobs` is for deterministic scheduled-job history, not general memory.

## Save/update
- Save only verified, reusable facts or completed outcomes.
- Search for an existing matching memory before adding. Update stale facts instead of duplicating them.
- Keep entries compact: what changed, verified status, relevant path/ID/version, and source.
- Never mark a task complete in memory until the output/action was validated.

## Boundaries
Payesta's own static identity belongs in Agent/AGENTS instructions, not QAD. QAD is dynamic operational memory.

Never save passwords, API keys, service credentials, auth cookies, raw private messages, or speculative/unverified claims.

Read `references/memory-taxonomy.md` for consistent subjects.
