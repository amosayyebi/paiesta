# Paiesta Mind taxonomy

Three layers, three files, three tool families:

| Layer | File | Tools | Read by the agent? |
|---|---|---|---|
| Chronicle (episodic) | `data/chronicle.sqlite` | `chronicle_log` | Never (consolidation only) |
| QAD (semantic) | `data/qad.sqlite` | `memory_add`, `memory_search`, `memory_recall`, `memory_update` | Yes, bounded retrieval |
| Skillbook (procedural) | `data/skillbook.sqlite` | `skill_search`, `skill_save`, `skill_feedback` | Index always, body on use |

## QAD subjects

Use concise, stable subjects:

- `preference/<topic>` - stable user preferences.
- `paiesta/config/<component>` - verified local configuration facts.
- `project/<name>/<topic>` - project decisions and status.
- `integration/<service>/<topic>` - Mizito or other integration state.
- `outcome/<task>` - significant verified completion or fix.
- `lesson/<topic>` - a reusable lesson learned.
- `mistake/<topic>` - a lesson from a failed or uncertain episode.
- `digest/YYYY-MM-DD` - daily and weekly consolidation digests.
- `competence/<domain>` - what Paiesta knows and where it failed.

Before adding, search by the likely subject/topic. Update an existing stale record when it
represents the same fact. Avoid transient logs, full tool payloads, and secrets.

## Not QAD subjects

- Skills (procedures) belong to the Skillbook, not to QAD subjects.
- Raw episodes belong to the Chronicle, not to QAD.
- Paiesta's static identity and operating rules belong to AGENTS/agent instructions.
