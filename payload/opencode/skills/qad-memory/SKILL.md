---
name: QAD Memory
description: Recall and save verified persistent Paiesta context (QAD), log episodes to the Chronicle and find learned skills in the Skillbook.
---
# Paiesta Mind: QAD, Chronicle and Skillbook

Paiesta Mind has three layers, each with its own file and its own tools:

- **QAD** (`qad-memory` server, `data/qad.sqlite`) - small, curated, versioned facts. The only layer you read while working.
- **Chronicle** (`paiesta-mind` server, `data/chronicle.sqlite`) - append-only record of what happened. Never read into context; consolidation reads it during idle time.
- **Skillbook** (`paiesta-mind` server, `data/skillbook.sqlite`) - learned procedures with a version, status and run history.

## Which tool when

| User intent | Call first |
|---|---|
| "remember", "save", "record", "note that", "یادت باشه", "ثبت کن", "به‌خاطر بسپار" | `memory_add` - do not just acknowledge in text |
| A question about a saved preference, decision, config or prior outcome | `memory_search` - then answer from the result |
| "update", "change", "correct" an existing fact | `memory_search` then `memory_update` |
| Prior context that could change the answer | `memory_recall` (bounded) |
| Append what happened after verified work | `chronicle_log` |
| Find a learned procedure | `skill_search` |

## Recall (QAD)
- Use `memory_recall(query, k, budget)` for prior context: preferences, project decisions, configuration, prior outcomes, lessons. It returns active versions only, within a token budget.
- When the user asks a direct question about something saved earlier (for example "خروجی‌های فارسی من چه فونتی باید داشته باشند؟"), call `memory_search` with that question first and answer from the returned record. Do not answer from memory and do not call `list_files` instead.
- Use focused queries. Do not dump all memory into context.
- `latest_jobs` is for deterministic scheduled-job history, not general memory.

## Save and update (QAD)
- Save only verified, reusable facts or completed outcomes with `memory_add`.
- A request to remember/record/save something is a tool call, not a reply: call `memory_add` immediately with a stable subject from `references/memory-taxonomy.md` (for example `preference/font`, `project/<name>/<topic>`, `paiesta/config/<component>`), then confirm what was stored.
- Search first. An identical active fact is a no-op; a changed fact with the same subject is superseded, not deleted.
- To update an existing fact: call `memory_search` first; if an active record exists, call `memory_update(memory_id, content)` with its id; if none exists, call `memory_add`. Never delete to update.
- `memory_update` keeps the previous version as `superseded`.
- Keep entries compact: what changed, verified status, relevant path/ID/version, and source.
- Never mark a task complete in memory until the output/action was validated.

## Chronicle
- After verified work, append one short episode with `chronicle_log(kind, content, tool, outcome, importance)`.
- The Chronicle is append-only: there is no update or delete tool. Never write secrets into it.

## Skillbook
- `skill_search(query)` finds learned skills (name, description, status). Load the skill body only when you use it.
- `skill_feedback(skill_id, outcome)` records whether a skill run succeeded.
- `skill_save` is for drafts; a skill becomes active only after it passes its regression gate.

## Boundaries
- Paiesta's own static identity belongs in Agent/AGENTS instructions, not in QAD.
- Never save passwords, API keys, service credentials, auth cookies, raw private messages, or speculative claims. The write-time filter rejects them.
- Skills are not QAD subjects; they belong to the Skillbook.

Read `references/memory-taxonomy.md` for consistent subjects.
