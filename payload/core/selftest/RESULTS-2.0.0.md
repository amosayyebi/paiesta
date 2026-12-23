# Paiesta 2.0.0 — Automated verification results

Recorded: 2026-12-23
Environment: Windows, Python 3.14.10, MCP 1.x validation interpreter

## 2.0.0 acceptance

`scripts/TEST-2.0.0.py` — **ALL PASS: 36 paiesta 2.0.0 checks**

- Pre-execution and live cancellation of in-flight tool calls; cancelled MCP
  subprocess is terminated and a permanent `cancelled` error is returned
- Approval gate: pending approval returned as `approval_required`, list,
  argument-digest mismatch, approve, reject and rejected-approval block
- Retry policy: recoverable error retried with backoff and audited; uncertain
  error never retried
- Durable worker: run all steps, verify completion, resume without duplicate
  side effects, interrupt a running task
- Context assembly: memory within budget, active skill index, session policy
- `agent` tool profile: exposes `agent_event`, hides scheduler tools, declares a
  schema budget
- Post-execution verification for `home_write_text`, `documents_write_text`,
  `home_copy_file`, `documents_publish_output`, `docx_to_pdf` and
  `documents_create_word_pdf`
- Audit and metrics endpoints; HTTP routes for context assembly, metrics,
  approvals, worker run, cancel and audit

## Regression suites on 2.0.0

- `scripts/TEST-BETA2.py` — 41 checks pass
- `TEST-MODULE-CONTROLLER.py` — pass
- `scripts/core_smoke.py` — pass
- `scripts/TEST-MIND-STORE.py` — 29 checks pass
- `scripts/TEST-MIND-CONSOLIDATE.py` — 31 checks pass
- `scripts/TEST-MIND-SKILLBOOK.py` — 26 checks pass
- `scripts/TEST-MIND-BUDGET.py` — 26 checks pass
- `scripts/TEST-MIND-CLI.py` — 21 checks pass
- `scripts/TEST-MIND-REFLECT.py` — 16 checks pass
- `scripts/TEST-MIND-E2E.py` — 16 checks pass
- `TEST-INSTALLERS.py` — 12 tests pass
- `TEST-MODEL-IMPORT.py` — pass
- Qt `tst_core` — 46 passed, 0 failed (includes vision status/toggle test)
- Headless UI check — exit 0; 7 tabs, About version `2.0.0`, 72 accessible
  named controls, self-test available
- Clean package acceptance: `TEST-2.0.0.py` 36/36 and `TEST-BETA2.py` 41/41
  pass from the release tree; deployed `paiesta-control.exe` reports version
  `2.0.0`

## Scope notes

- Vision/mmproj management is available in both the PowerShell control scripts
  and the Qt Control Center (status, Download button, Vision enabled toggle).
- Bonsai 2 / 2.5 standard llama-server variants are wired through
  `models/model-compatibility.json`; exact GGUF names, repos and SHA-256 digests
  are recorded on download. PrismML-fork-only variants remain out of scope.
- Live OpenCode/OpenClaw hook conformance and agent-level model benchmarks
  remain open items.
