# Paiesta 2.0.0-beta.2 — Automated verification results

Recorded: 2026-12-23
Environment: Windows, Python 3.14.10, MCP 1.x validation interpreter

## Beta 2 acceptance

`scripts/TEST-BETA2.py` — **ALL PASS: 41 beta2 checks**

- Contract negotiation, unsupported-version rejection, event schema validation
- Optional adapters, custom registration, connect/disconnect state
- Client registration, sessions, profile discovery and profile denial
- Governed tool execution, operation/correlation IDs, idempotency replay
- High-impact verification, forced verification failure -> `uncertain`
- Uncertain operation not retried automatically
- Agent Event ingestion, metadata separation, secret rejection
- Durable task creation, transitions, checkpoints, tool links, verification gate
- Restart recovery (`interrupted`), deterministic resume, uncertain-operation block
- Adapter skill export
- HTTP Core API reference client and unsupported-version rejection

## Beta 1 regression suites on beta 2

- `TEST-MODULE-CONTROLLER.py` — pass (auto == resident tool lists; trace events)
- `scripts/core_smoke.py` — pass (catalog modules and SQLite integrity)
- `scripts/TEST-MIND-STORE.py` — 29 checks pass
- `scripts/TEST-MIND-CONSOLIDATE.py` — 31 checks pass
- `scripts/TEST-MIND-SKILLBOOK.py` — 26 checks pass
- `scripts/TEST-MIND-BUDGET.py` — 24 checks pass
- `scripts/TEST-MIND-CLI.py` — 21 checks pass
- `scripts/TEST-MIND-REFLECT.py` — 16 checks pass
- `scripts/TEST-MIND-E2E.py` — 16 checks pass
- `TEST-INSTALLERS.py` — 12 tests pass
- `TEST-MODEL-IMPORT.py` — 1 test pass
- Qt `tst_core` via CTest — 1/1 test executable pass (exit 0)
- Headless UI check — exit 0; 7 tabs, About version `2.0.0-beta.2`, self-test available

## Scope notes

- Durable tasks are verified through the Core API/task store; there is no
  dedicated durable-task screen in the Qt Control Center yet.
- Live OpenCode/OpenClaw hook conformance and agent-level model benchmarks were
  not rerun for beta 2 and remain open items.
