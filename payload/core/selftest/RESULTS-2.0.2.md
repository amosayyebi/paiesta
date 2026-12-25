# Paiesta 2.0.2 — Automated verification results

Recorded: 2026-12-25
Environment: Windows, Python 3.14.10, MCP 1.x validation interpreter

## What 2.0.2 changes

2.0.2 adds no features. It fixes how a client shell (OpenCode, OpenClaw)
connects to the Paiesta kernel:

- `codemode: false` on every Paiesta MCP server in the shipped `opencode.json`.
- A `shell` session profile (42 tools, ~6,253 est tokens, budget 6,600) and
  `PAIESTA_TOOL_PROFILE=shell` on every Paiesta MCP server.
- The shipped default model is tool-capable (`Qwen3-4B-Instruct-2507`), and the
  installer switches to a tool-capable model whenever one is available.
- `CHECK-OPENCODE.ps1` and `scripts/selftest.py` (new SVC-05) check all three.
- `payload/core/mcp/module-catalog.json` is rebuilt: the 2.0.1 digest was stale
  (`eb52477c...` vs `258dc348...` computed from `mcp/*.py`), which disabled the
  module controller and made it ignore `PAIESTA_TOOL_PROFILE`.

## Self-test (non-deep)

`scripts/selftest.py --json` — 25 pass, 3 skip (services), 0 fail; version 2.0.2.

- `CAT-01` catalog: 6 modules, 53 tools; profiles memory-documents=17/2656,
  search=18/2777, scheduler=21/3262, agent=10/1361, **shell=42/6253**,
  full=53/8212 est tokens.
- `CAT-02` profile budget: pass, no profile over its declared budget.
- `SVC-04` OpenCode configuration: pass, 8 MCP servers configured.
- `SVC-05` Shell connection: pass — `codemode-on=none; no-profile=none;
  unknown-profile=none; default=Qwen3-4B-Instruct-2507 tools=True`.
- Skips: `SVC-01` scheduler, `SVC-02` llama-server and `SVC-03` SearXNG were not
  running (services, not failures).

The structured report ships as `results-selftest-20261225.json`.

## Regression suites on 2.0.2

- `scripts/TEST-2.0.0.py` — 36 checks pass
- `scripts/TEST-BETA2.py` — 41 checks pass
- `scripts/TEST-MIND-BUDGET.py` — 33 checks pass (includes the `shell` profile budget)
- `scripts/core_smoke.py` — pass
- `scripts/TEST-MIND-STORE.py` — 29 checks pass
- `scripts/TEST-MIND-CONSOLIDATE.py` — 31 checks pass
- `scripts/TEST-MIND-SKILLBOOK.py` — 26 checks pass
- `scripts/TEST-MIND-CLI.py` — 21 checks pass
- `scripts/TEST-MIND-REFLECT.py` — 16 checks pass
- `scripts/TEST-MIND-E2E.py` — 16 checks pass
- `TEST-MODULE-CONTROLLER.py` — pass
- `TEST-INSTALLERS.py` — 12 tests OK
- `TEST-MODEL-IMPORT.py` — 1 test OK
- Qt `tst_core` — 46 passed, 0 failed (Control Center rebuilt for 2.0.2)

## Shell connection verified directly

- `module_controller` with `PAIESTA_TOOL_PROFILE=memory-documents` on the qad
  server lists 4 tools (`memory_add`, `memory_search`, `memory_update`,
  `memory_recall`); with `shell` it lists 5 (adds `latest_jobs`); unset lists
  all 16 (including the 11 `qad_*` registry tools).

## Agent-level benchmark split by shell (2.0.1 -> 2.0.2)

Same frozen 5-task subset (`tasks-v2.3.shell-subset5.json`), same local model
(`Ternary-Bonsai-2-4B-Q2_0`), same `llama-server`; the agent loop is run by the
real client shell.

| Shell | 2.0.1 | 2.0.2 | Direct MCP tools (2.0.1 -> 2.0.2) |
|---|---:|---:|---|
| OpenClaw | 1/5 | **4/5** | 4-16 of 19-31 -> 4-14 of 19-29 |
| OpenCode (MEM-03 only) | 1/1 | 1/1 | 16 of 28 -> 4 of 16 |

- OpenClaw 2.0.2: MEM-03, GEN-01, SCH-01 and DOC-01 pass with the Paiesta tools
  (`memory_add`, `write_text`/`read_text`, `task_create`, `create_docx` +
  `verify_docx`). WEB-01 times out because SearXNG was not running.
- OpenCode 2.0.2: MEM-03 passes with the `memory-documents` profile applied.
  The rest of the OpenCode sweep was not repeated (Vulkan `device lost` crashes
  on this machine).
- Two bugs kept the session profile from applying in the 2.0.1 shell runs: the
  harness set `PAYESTA_TOOL_PROFILE` (typo; fixed on `main`) and the 2.0.1
  package shipped a stale `module-catalog.json` digest (`eb52477c...` vs
  `258dc348...`), which made `module_controller.manage()` return early and
  ignore `PAIESTA_TOOL_PROFILE` even when set. 2.0.2 rebuilds the catalog, so
  the 2.0.2 rows were produced with both fixes. The 2.0.1 rows match 2.0.1
  behaviour (a stock 2.0.1 install set no profile and could not have applied
  one).

## Scope notes

- Numbers are single samples from one reference machine; the OpenCode rows are
  MEM-03 only. They are not product guarantees.
- The 30-task direct agent benchmark is unchanged from 2.0.1 (2.0.2 does not
  change the direct tool surface).
