# Tool packages

Each subfolder is a local tool package described by `manifest.json`.

Required manifest fields: `package_id`, `contract_version` (currently `1`),
localized `labels`, `mcp.entry`, `dependencies`, `permissions`
(`read`/`write`/`outbound`), `network`, `timeout_seconds`, `health_check`, and
`disable_behavior`.

Reading a manifest never executes package code. Unsupported contract versions
are reported with a clear reason and are not activated. Disabled packages keep
no resident workers. Permission checks happen before execution; operation IDs
and outcomes are logged in `control/tool-operations.jsonl` without document
bodies.

The built-in sample is `word-count` (`paiesta.word-count`).
