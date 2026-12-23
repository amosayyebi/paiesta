# Paiesta Core client integration (beta 2)

Paiesta Core exposes a client-neutral integration layer so a client shell does
not have to be OpenCode. The contract is versioned; unsupported versions are
rejected explicitly.

## Contract and events

- Contract version: `1.0` (`GET /v1/contract`)
- Agent Event schema: `paiesta:agent-event:1.0`
- Event types: `user_request`, `assistant_turn`, `tool_request`, `tool_result`,
  `task_completed`, `task_failed`, `task_cancelled`
- Error categories: `recoverable`, `permanent`, `uncertain`
- `uncertain` outcomes are never marked retryable automatically.

Client-specific metadata belongs in the event `metadata` field. Portable task
facts belong in `payload`; Core learning uses the portable payload.

## Loopback Core API

Run with the MCP Python environment:

```powershell
& .\.venv-mcp1\Scripts\python.exe -X utf8 scripts\core_api.py
```

Defaults:

- Bind: `127.0.0.1:8892` (loopback only; non-loopback hosts are refused)
- Token file: `data/core-token`
- `GET /health` is unauthenticated; other routes require
  `Authorization: Bearer <token>` or `X-Paiesta-Token: <token>`.
- `--print-token` prints the local token; `--check` prints health, contract
  version and adapter list.

Main routes:

| Method | Route | Purpose |
|---|---|---|
| GET | `/health` | liveness and version |
| GET | `/v1/contract` | contract, event schema and session context |
| POST | `/v1/clients/register` | register a client and negotiate version |
| POST | `/v1/sessions` | create a session with a tool profile |
| GET | `/v1/sessions/{id}` | inspect a session |
| DELETE | `/v1/sessions/{id}` | close a session; durable tasks are preserved |
| GET | `/v1/tools?session_id=...` | discover tools allowed by the profile |
| POST | `/v1/tools/call` | governed tool invocation |
| POST | `/v1/events` | ingest a validated Agent Event |
| GET | `/v1/adapters` | adapter diagnostics |
| POST | `/v1/adapters/register` | register a custom adapter |
| POST | `/v1/adapters/{id}/{connect\|disconnect\|health}` | adapter lifecycle |
| POST | `/v1/skills/export` | export an active/trial skill via an adapter |
| GET/POST | `/v1/tasks` | list/create durable tasks |
| GET | `/v1/tasks/{id}` | inspect task, checkpoints, links and verification |
| POST | `/v1/tasks/{id}/transition` | change task state |
| POST | `/v1/tasks/{id}/checkpoint` | persist a checkpoint |
| POST | `/v1/tasks/{id}/verify` | record verification evidence |
| POST | `/v1/tasks/{id}/resume` | resume safely after interruption |
| POST | `/v1/tasks/{id}/dependencies` | add a dependency (cycle-checked) |

`integration/reference_client.py` and `scripts/reference_client.py` are
stdlib-only examples.

## Optional adapters

Adapters are replaceable and optional:

- `opencode`: detects `opencode.json`; exports `SKILL.md`.
- `openclaw`: detects its own config (`openclaw.json` or user config paths);
  exports `SKILL.md`; has separate conformance capabilities.
- `openai-compatible`: loopback-only documented subset; does not claim full
  remote-provider or streaming parity.
- custom adapters: registered through the API with explicit capabilities.

Core starts without `opencode.json` or an installed OpenCode client. Adapter
state is stored in `data/adapters.json`; skill export goes through the adapter
layer.

## Tool governance

The existing `mcp/module-catalog.json` and `mcp/tool-profiles.json` remain the
single tool router. The integration layer adds:

- session profile enforcement;
- operation and correlation IDs;
- bounded timeouts;
- idempotency keys with replay;
- structured error categories;
- post-execution verification for high-impact operations.

Verification reopens written files, checks Office ZIP parts or the PDF header,
or reads the real SQLite row for scheduler/memory/skill operations. If
verification fails, the result is `uncertain` and is not retried blindly.

## Durable tasks

Tasks are stored in `data/tasks.sqlite`. States include `created`, `running`,
`interrupted`, `paused`, `needs_attention`, `completed`, `failed` and
`cancelled`. A task records checkpoints, dependencies, retry counts, links to
tool operations and Chronicle episodes, and verification status.

Recovery rules:

- On restart, tasks left `running` become `interrupted`.
- `resume` requires no uncertain linked tool operation.
- An uncertain linked operation moves the task to `needs_attention`.
- `completed` requires `verification_status='verified'`.
- Uncertain outcomes are never retried automatically.
