# QAD memory taxonomy

Use concise, stable subjects where practical:
- `preference/<topic>` — stable user preferences.
- `payesta/config/<component>` — verified local configuration facts.
- `project/<name>/<topic>` — project decisions/status.
- `integration/<service>/<topic>` — Mizito or other integration state.
- `outcome/<task>` — significant verified completion/fix.

Before adding, search by the likely subject/topic. Update an existing stale record when it represents the same fact. Avoid transient logs, full tool payloads, and secrets.
