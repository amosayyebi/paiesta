# Paiesta 2.1.1 Release Notes

Paiesta 2.1.1 is a **Control Center deployment** fix on top of 2.1.0. It makes
the installed Control Center the Qt 6 Control Center instead of the legacy
WinForms one. No new MCP tools are added.

## What was wrong

The 2.1.0 release package shipped the compiled Qt Control Center
(`qt-control/paiesta-control.exe` with its Qt DLLs and plugins), but the
installer never copied it into the install root and the launcher never started
it:

- `install_core.py` copied only `payload/core` and `payload/opencode` into the
  install root; `qt-control/` stayed in the extracted package.
- `OPEN-CONTROL.vbs` (which the desktop shortcut runs) started
  `control/Launch-Control.ps1` -> `control/Control.ps1`, the legacy WinForms
  Control Center, whose window title still read "Paiesta Core 0.1".

So a fresh 2.1.0 install opened the 0.1-era WinForms Control Center even though
the Qt Control Center was in the package and worked when run directly
(`qt-control\paiesta-control.exe --root <root>`).

## What changed in 2.1.1

- **Deploy the Qt Control Center**: `install_core.py` adds `deploy_qt_control`,
  which copies `paiesta-control.exe`, the `Qt6*.dll` libraries and the
  `platforms`, `imageformats`, `styles`, `iconengines`, `networkinformation`,
  `tls` and `generic` plugin folders into `<root>/qt-control` (the `src`,
  `tests` and `CMakeLists.txt` source files are not copied).
- **Launch the Qt Control Center**: `OPEN-CONTROL.vbs` runs
  `qt-control\paiesta-control.exe --root <root>` when the exe exists, so the
  desktop shortcut opens the Qt 6 Control Center. If the exe is missing it
  still falls back to the WinForms Control Center.
- **WinForms fallback title**: `control/Control.ps1` reads the installed
  `VERSION` for its window title instead of the hard-coded "Paiesta Core 0.1".
- **Tests**: `TEST-INSTALLERS.py` adds `QtControlDeploymentTests` (3 tests:
  deploy copies the runtime files and skips source, a missing exe is a no-op,
  `OPEN-CONTROL.vbs` launches `paiesta-control.exe` with `--root` and keeps the
  fallback). Self-test 25 pass / 3 skip / 0 fail; 14 regression suites green;
  Qt `tst_core` 46 passed. Version reported as 2.1.1.

---

# Paiesta 2.1.0 Release Notes (previous)

Paiesta 2.1.0 is a **model-experience** release on top of 2.0.2. It makes
Bonsai 2 the default and the recommended model, lets you drop local GGUF files
into a folder that Paiesta scans on every start, and fixes an installer failure
on a fresh machine. No new MCP tools are added.

## What changed in 2.1.0

- **Installer fix.** `install_core.py` ran the database migration
  (`scripts/mind_migrate.py`) in the system Python, which has no `mcp` package.
  `init_db` imported `qad.py`, which does `from mcp.server.fastmcp import
  FastMCP`, so a fresh Core install aborted with
  `INSTALL FAILED: No module named 'mcp.server'` (exit 1). `init_db` now runs
  the migration in the MCP virtual environment (`.venv-mcp1`) and closes the
  SQLite connection it opened, so the database is initialised without needing
  `mcp` in system Python.
- **Bonsai 2 is the default model.** The shipped `opencode.json` default is now
  `paiesta-local/bonsai-2`, and `models.ini` preloads `bonsai-2`
  (`Ternary-Bonsai-2-4B-Q2_0`), the best-scoring model in the agent benchmark
  (24/30, 80% on the 30-task suite). It replaces `Qwen3-4B-Instruct-2507` as
  the shipped default.
- **Hardware-fit recommendations now pick Bonsai.** `hardware.py` `MODELS` was
  `DeepSeek-R1-Distill-Qwen-1.5B` (ultralight/light), `Qwen2.5-3B` (balanced)
  and `Qwen2.5-7B` (large). On the 7.7 GiB reference machine
  (`usable_memory_gib` ~3.5 GiB) the installer and Control Center therefore
  suggested DeepSeek-R1. The table is now Bonsai 2 2B (ultralight), Bonsai 2 4B
  (light and balanced) and Bonsai 2 9B (large), so the same machine is offered
  `Ternary-Bonsai-2-4B-Q2_0`. The Qt Control Center `recommendations()` offers
  the same three Bonsai 2 sizes.
- **Local model folder.** Drop GGUF files into `models/inbox` (recursively) and
  Paiesta registers them on the next start. `scripts/model_folder.py` adds each
  `.gguf` to `models.ini` and `opencode.json`, attaches a matching `mmproj`
  file when present (vision), skips non-GGUF files and invalid headers, and is
  idempotent (a second scan adds nothing). The scan runs from the installer
  launcher, `llama-start.bat`, the Control Center (a new **Scan model folder**
  button on the Models tab) and the Core API (`scan-folder`). From the command
  line: `python scripts/model_folder.py --root <root>`.
- **Gemma 4 and Bonsai 2 / 2.5 registry.** `model-compatibility.json` records
  Bonsai 2 2B/4B/9B, Bonsai 2.5 27B and Gemma 4 E2B (mmproj paths, tools,
  vision) on the standard bundled `llama-server`; PrismML-fork-only variants
  stay `unsupported-fork-required`.
- **Version** is reported as 2.1.0 by `payload/core/VERSION`, the Core API, the
  self-test and the Control Center (the Control Center executable was rebuilt).

## Verification on 2.1.0

- Self-test (`scripts/selftest.py`, non-deep): **25 pass, 3 skip, 0 fail**
  (version 2.1.0); the 3 skips are the services that were not running
  (scheduler, llama-server, SearXNG).
- 14 regression suites green: `TEST-2.0.0` (36), `TEST-BETA2` (41),
  `TEST-MIND-BUDGET` (33), `core_smoke`, `TEST-MIND-STORE` (29),
  `TEST-MIND-CONSOLIDATE` (31), `TEST-MIND-SKILLBOOK` (26), `TEST-MIND-CLI`
  (21), `TEST-MIND-REFLECT` (16), `TEST-MIND-E2E` (16),
  `TEST-MODULE-CONTROLLER`, `TEST-INSTALLERS` (12), `TEST-MODEL-IMPORT` (1),
  and the new `TEST-MODEL-FOLDER` (5).
- Qt `tst_core`: 46 passed, 0 failed (Control Center rebuilt for 2.1.0).
- The 30-task agent-level benchmark was not re-run for 2.1.0; the model layer
  and tool surface are unchanged from 2.0.1, and the 2.0.1 numbers stand
  (Bonsai 2 4B 24/30).

---

# Paiesta 2.0.2 Release Notes (previous)

Paiesta 2.0.2 is a focused **shell-connection** release on top of 2.0.1. It
adds no features: it fixes how a client shell (OpenCode, OpenClaw) connects to
the Paiesta kernel, and it records the agent-level benchmark split by shell.

## What changed in 2.0.2

- **Code Mode is off for Paiesta's MCP servers.** The shipped
  `payload/opencode/opencode.json` set `codemode: true` on six of the eight
  Paiesta MCP servers. With Code Mode on, OpenCode reaches a server's tools
  through an `execute` + `search` surface instead of offering them to the
  model directly. The shell benchmark (which writes `codemode: false`) shows
  what the direct surface buys: for MEM-03 OpenCode exposed 16 Paiesta memory
  tools (28 tools in total) and the model called `qad-memory_memory_add`
  directly on its first turn and passed the task. 2.0.2 sets
  `codemode: false` on every Paiesta MCP server, so a stock install gets that
  direct surface.
- **A `shell` session profile.** The shipped shell config never set
  `PAIESTA_TOOL_PROFILE`, so the module controller returned each server's full
  catalog: 53 module tools plus 14 SearXNG tools (67), including the 11 Mizito
  registry tools (`qad_*`) that a shell never uses. In the OpenClaw run the
  model saw 19-31 tools per task (4-16 of them Paiesta MCP tools, including
  the 11 registry tools for MEM-03) alongside 15 OpenClaw built-ins, and it
  picked a shell tool instead of a Paiesta tool on two of five tasks
  (`progress_card` for MEM-03; OpenClaw's built-in `write`/`read` for GEN-01).
  2.0.2 adds a `shell` profile (42 tools, ~6,250 est tokens, budget 6,600):
  every tool the shipped skills and `AGENTS.md` route to, without the 11
  registry tools. The shipped `opencode.json` and `install_core.py` set
  `PAIESTA_TOOL_PROFILE=shell` on every Paiesta MCP server.
- **The module catalog is rebuilt so the controller actually runs.** The
  2.0.1 package shipped `payload/core/mcp/module-catalog.json` with a digest
  (`eb52477c...`) that did not match the `mcp/*.py` sources (`258dc348...`).
  `module_controller.manage()` returns early on a digest mismatch, so the
  controller path was disabled and `PAIESTA_TOOL_PROFILE` was ignored even
  when it was set: the same `memory-documents` request returned 16 tools on
  2.0.1 and 4 tools on 2.0.2. 2.0.2 rebuilds the catalog so the digest matches
  and the session profile is applied.
- **The default shell model can call tools.** The shipped `opencode.json`
  defaulted to `DeepSeek-R1-Distill-Qwen-1.5B-Q8_0`, whose
  `capabilities.tools` is `false`, so a fresh install had no tool path at all.
  The shipped default is now `Qwen3-4B-Instruct-2507` (tool-capable, and the
  model `models.ini` preloads), and the installer switches to a tool-capable
  model whenever one is available.
- **The shell connection is checkable.** `CHECK-OPENCODE.ps1` now also fails
  when any server has Code Mode on, when a server has no or an unknown tool
  profile, or when the default model cannot call tools. `scripts/selftest.py`
  adds SVC-05 for the same three conditions.
- **Version** is reported as 2.0.2 by `payload/core/VERSION`, the Core API, the
  self-test and the Control Center (the Control Center executable was rebuilt).

## Agent-level benchmark split by shell (2.0.1 -> 2.0.2)

The same frozen tasks, the same local model (`Ternary-Bonsai-2-4B-Q2_0`) and
the same `llama-server`, but the agent loop is run by a real client shell that
talks to Paiesta through MCP. A stratified 5-task subset of `tasks-v2.3.json`
is used (one task per domain: MEM-03, GEN-01, SCH-01, DOC-01, WEB-01),
because a shell re-sends its whole system prompt and tool schemas on every
task (~11k prompt tokens).

| Shell | Version | Passed | Direct MCP tools | Notes |
|---|---|---:|---:|---|
| OpenClaw | 2.0.1 | **1/5** | 4-16 of 19-31 | MEM-03 called `progress_card`; GEN-01 called `write`/`read`; SCH-01 passed; DOC-01 and WEB-01 hit the 300 s task timeout |
| OpenClaw | 2.0.2 | **4/5** | 4-14 of 19-29 | MEM-03, GEN-01, SCH-01 and DOC-01 passed with the Paiesta tools (`memory_add`, `write_text`/`read_text`, `task_create`, `create_docx` + `verify_docx`); WEB-01 timed out because SearXNG was not running |
| OpenCode | 2.0.1 | **1/1** (MEM-03) | 16 of 28 | MEM-03 passed: the model called `memory_add` directly on its first turn; the rest of the sweep was invalidated by a Vulkan `device lost` crash |
| OpenCode | 2.0.2 | **1/1** (MEM-03) | 4 of 16 | MEM-03 passed with the `memory-documents` profile applied: 4 Paiesta tools exposed instead of 16 |

What the split shows:

- **The shell connection, not the model, decided the score.** The same model
  went from 1/5 to 4/5 on OpenClaw once 2.0.2 exposed the `shell` profile
  (4 Paiesta tools per task instead of up to 16, including the 11 registry
  tools) and turned Code Mode off. On 2.0.1 the model picked a shell tool
  (`progress_card`, `write`/`read`) on two of five tasks; on 2.0.2 it picked
  the Paiesta tool on all five.
- **The only 2.0.2 failure is infrastructure.** WEB-01 calls `web_search`
  correctly but cannot finish because SearXNG was not running on
  `127.0.0.1:8888`; it fails identically on 2.0.1.
- **Two bugs kept the session profile from applying in the 2.0.1 shell runs.**
  The benchmark harness set `PAYESTA_TOOL_PROFILE` (a typo) instead of
  `PAIESTA_TOOL_PROFILE`, and the 2.0.1 package shipped a stale
  `module-catalog.json` digest that disabled the module controller, so the
  profile was ignored even when the variable was right. The harness typo is
  fixed on `main` and the catalog is rebuilt in 2.0.2, so the 2.0.2 rows were
  produced with both fixes. The 2.0.1 rows match 2.0.1 behaviour (a stock 2.0.1
  install set no profile and could not have applied one), so they stand as the
  "before" measurement.
- These are single samples from one reference machine and the OpenCode rows are
  MEM-03 only; the numbers are not product guarantees. The full shell results
  and method are in `agent-benchmark/README.md` and `AGENT-BENCHMARK.md` on the
  `main` branch.

---

# Paiesta 2.0.1 Release Notes (previous)

Paiesta 2.0.1 is a focused capability release on top of the 2.0.0 stable Core.
It does not add features; it makes the existing infrastructure easier for a
local agent to use, and it measures that change with the agent-level benchmark.

## What changed in 2.0.1

- **Session tool profiles now expose the tools the tasks actually need.** The
  default `memory-documents` profile adds `verify_docx` and `python_version`
  (17 tools, ~2,656 est tokens, budget 2,900); `search` adds the same
  (18 tools, budget 3,000) and `scheduler` adds them alongside the bounded
  scheduler tools (21 tools, budget 3,500). Before this release a model could
  not verify a DOCX or ask for the runtime Python version, so two whole task
  classes (the DOC-01/02 verify step and GEN-06 runtime info) were impossible
  to pass regardless of model quality. The `agent` and `full` profiles are
  unchanged.
- **Profile budgets are now self-describing and enforced per profile.** Each
  profile declares `max_est_tokens`; `scripts/selftest.py` (CAT-02) and
  `scripts/TEST-MIND-BUDGET.py` fail if any profile exceeds its declared
  budget instead of hard-coding a single 2,500-token ceiling.
- **Project instructions consolidated.** `payload/core/AGENTS.md` had five
  overlapping v2-v7 blocks that contradicted each other; it is now a single
  current document with explicit memory routing ("remember" -> `memory_add`,
  a memory question -> `memory_search`) and document verification rules
  (`create_docx` then `verify_docx`).
- **Brand and naming consistency.** The remaining "Payesta" spelling was
  corrected to "Paiesta" in user-visible text, messages, UI labels, docstrings
  and User-Agent strings. Machine identifiers and real on-disk paths
  (`PAYESTA_*` environment variables, the `Local\PayestaControl-` mutex, the
  `PayestaProgressNative` class and the legacy `~/Payesta` data fallback) were
  deliberately left unchanged so existing installs keep working.
- **Version** is reported as 2.0.1 by `payload/core/VERSION`, the Core API,
  the self-test and the Control Center.

## Agent-level benchmark (2.0.1 vs 2.0.0)

Same machine, same `tasks-v2.3.json` (30 tasks: memory 8, general 6, scheduler
6, document 5, web 5), same runner and flags (`--ctx 4096 --ngl 999 --threads
5`, 5-step loop, temperature 0). The only deliberate change is the session
tool profiles the model is offered.

| Model (GGUF) | 2.0.0 | 2.0.1 | Change |
|---|---:|---:|---:|
| Ternary-Bonsai-2-4B-Q2_0 | 20/30 (67%) | **24/30 (80%)** | +4 (+13.3 pp) |
| Qwen3-1.7B-Q5_K_M | 17/30 (57%) | **21/30 (70%)** | +4 (+13.3 pp) |
| Qwen3-4B-Instruct-2507-Q3_K_S | 10/30 (33%) | **14/30 (47%)** | +4 (+13.3 pp) |
| Ternary-Bonsai-2-2B-Q2_0 | 10/30 (33%) | **15/30 (50%)** | +5 (+16.7 pp) |
| gemma-4-E2B-it-Q3_K_S | 13/30 (43%) | **15/30 (50%)** | +2 (+6.7 pp) |
| **All models** | **70/150 (47%)** | **89/150 (59%)** | **+19 (+12.7 pp)** |

Per domain, summed over the five models:

| Domain | 2.0.0 | 2.0.1 | Change |
|---|---:|---:|---:|
| memory | 18/40 | 22/40 | +4 |
| general | 15/30 | 23/30 | +8 |
| scheduler | 9/30 | 12/30 | +3 |
| document | 7/25 | 12/25 | +5 |
| web | 21/25 | 20/25 | -1 |

Every model improved, and the gain is largest exactly where the tooling was
missing: GEN-06 (runtime Python version) went from 0/5 to 5/5 and DOC-02
(create a Word document and verify it) from 0/5 to 4/5. DOC-01 (Persian RTL
Word + verify) went from 0/5 to 1/5; the remaining failures are model behaviour
(small models stop after `create_docx`), not a missing tool. The web total
moved within run-to-run noise (-1).

### Honest caveats

- These are single samples from one reference machine (Windows 11, Intel
  Core i3-1305U, 7.7 GiB RAM, Intel UHD via Vulkan, bundled `llama-server`
  b12708). The 1.7B model alone varied by +/-4 tasks between repeated runs of
  the same package, so treat small per-model deltas as noise and the per-domain
  direction and the 0->5 structural fixes as the signal.
- Adding tools to a profile is a trade-off: more tools can reduce a very small
  model's selection accuracy. A first attempt that added the full office chain
  (`create_pptx`/`read_pptx`/`docx_to_pdf` too) was rejected because it made
  the 1.7B model *worse* (15/30); the shipped profiles add only the two tools
  the benchmark needs.
- Under low free RAM the bundled server can drop a request mid-run; affected
  web tasks were re-run and merged, as noted for 2.0.0.
# Paiesta 2.0.0 Release Notes (previous)

Paiesta 2.0.0 is the stable release of the client-neutral Core. It builds on
Paiesta Mind (beta 1) and the integration contract, adapters, governance and
durable tasks (beta 2) and adds the runtime control plane, a durable task
worker, bounded context assembly, Gemma 4 and Bonsai 2/2.5 model support, and
vision (mmproj) management in the Control Center.

## Runtime control plane
- **Cancellation**: in-flight tool calls can be cancelled before or during
  execution through the Core API, the MCP bridge and tool governance. A
  cancelled call terminates its MCP subprocess and returns a permanent
  `cancelled` error.
- **Approvals**: high-impact operations (file writes, Office/PDF creation,
  copies and publish steps) require approval when the session policy asks for
  it. A pending approval is created and returned as `approval_required`; the
  decision verifies the session, tool and argument digest, and rejects with
  `approval_rejected` or `approval_mismatch`.
- **Retry policy**: only `recoverable` errors are retried, with bounded
  attempts (1-5) and exponential backoff plus jitter. `uncertain` results are
  never retried. Every attempt is recorded in `operation_attempts`.
- **Core API additions**: `POST /v1/tools/cancel`, `POST /v1/context/assemble`,
  `GET /v1/approvals`, `POST /v1/approvals/{id}/decision`, `GET /v1/audit`,
  `GET /v1/metrics`, `POST /v1/operations/{id}/cancel`, `POST /v1/tasks/{id}/run`
  and `POST /v1/tasks/{id}/cancel`.

## Durable task worker
- `tasks/worker.py` claims a task lease, resumes from the last completed step,
  uses per-step idempotency keys, heartbeats the lease, checkpoints
  `step_done`/`step_failed`, verifies completion and releases the lease.
- Stale leases are reclaimed on serve; a cancelled task is interrupted and
  released cleanly.

## Context assembly and tool profiles
- `POST /v1/context/assemble` builds a bounded context from QAD memory recall,
  the Skillbook index and session state.
- A new `agent` tool profile keeps the tool schema within budget for agent
  sessions.

## Model layer: Gemma 4 and Bonsai 2 / 2.5
- `payload/core/models/model-compatibility.json` is the capability registry.
  Gemma 4 entries declare tools, parallel tool calls, JSON schema and vision.
  Bonsai 2 and Bonsai 2.5 are supported on the bundled standard `llama-server`
  (PrismML provenance). PrismML-fork-only variants are listed as
  `unsupported-fork-required` and are never attempted silently.
- `opencode.json` and `models.ini` add Gemma 4 tool/vision capabilities and
  Bonsai 2 / 2.5 entries.

## Vision / mmproj management
- Model settings show whether the mmproj file is downloaded, offer a Download
  button, and provide a Vision enabled checkbox. Disabling vision removes the
  mmproj from `models.ini` so llama-server restarts without image processing
  when memory is tight.
- Implemented in both the PowerShell control scripts and the Qt Control
  Center; `control/model_ops.py` gains `list-mmproj`.

## Verification
- `scripts/TEST-2.0.0.py` (36 checks) covers cancellation, approvals,
  retry/uncertain handling, the durable worker, context assembly, the agent
  profile, verification coverage, audit/metrics and HTTP routes.
- Beta 2 regression suite (41 checks) and the Beta 1 suites remain green.

## Agent-level benchmark and capability results (2026-12-24)

Measured on the reference machine (Windows 11, Intel Core i3-1305U, 7.7 GiB
RAM, Intel UHD Graphics via Vulkan, bundled `llama-server` b12708) with the
30-task agent-level suite `tasks-v2.3.json` (memory 8, general 6, scheduler 6,
document 5, web 5), a 5-step agent loop, `--ctx 4096 --ngl 999 --threads 5`,
temperature 0 and a local SearXNG on `127.0.0.1:8888`. A task passes when the
model selects the expected tools, the calls succeed and the model finishes
with an answer. Single sample; numbers are not product guarantees.

### Agent-level benchmark (Paiesta 2.0.0)

| Model (GGUF) | Passed | memory | general | scheduler | document | web | Tools ok | Completed | Prompt/Completion tokens | Turns | Load s | Free RAM after load |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Ternary-Bonsai-2-4B-Q2_0 | **20/30 (67%)** | 7/8 | 3/6 | 4/6 | 2/5 | 4/5 | 22 | 26 | 18,826 / 3,857 | 80 | 3.05 | 1,804 MiB |
| Qwen3-1.7B-Q5_K_M | 17/30 (57%) | 4/8 | 4/6 | 2/6 | 2/5 | 5/5 | 17 | 29 | 11,421 / 3,756 | 58 | 4.57 | 538 MiB |
| gemma-4-E2B-it-Q3_K_S | 13/30 (43%) | 4/8 | 3/6 | 1/6 | 0/5 | 5/5 | 13 | 30 | 7,588 / 2,145 | 49 | 8.70 | 911 MiB |
| Qwen3-4B-Instruct-2507-Q3_K_S | 10/30 (33%) | 2/8 | 2/6 | 1/6 | 1/5 | 4/5 | 10 | 30 | 9,203 / 3,895 | 48 | 7.27 | 521 MiB |
| Ternary-Bonsai-2-2B-Q2_0 | 10/30 (33%) | 1/8 | 3/6 | 1/6 | 2/5 | 3/5 | 11 | 29 | 15,744 / 3,483 | 49 | 2.62 | 2,818 MiB |

Model artifacts (SHA-256 verified):

| Model | Size | SHA-256 |
|---|---:|---|
| `Ternary-Bonsai-2-4B-Q2_0.gguf` | 1,212,103,520 B | `64a5183b44921bdb5ac4a6f5f92007821d6ebe5c66997d3c147fd214ab9433d4` |
| `Ternary-Bonsai-2-2B-Q2_0.gguf` | 546,689,504 B | `c2893fa6f951daee8b7263d5f49b455e57989ef56417a22125b03566dc560650` |
| `gemma-4-E2B-it-Q3_K_S.gguf` | 2,445,652,064 B | `80d155f647d3a896669b1d1605b494b97ee9dbd1dcafd27957394134c280d270` |

### Change vs 2.0.0-beta.1

Same `tasks-v2.3.json`, same runner and flags:

| Model | 2.0.0-beta.1 | 2.0.0 | Change |
|---|---:|---:|---:|
| Qwen3-1.7B-Q5_K_M | 17/30 (57%) | 17/30 (57%) | 0 (0.0 pp) |
| Qwen3-4B-Instruct-2507-Q3_K_S | 9/30 (30%) | 10/30 (33%) | +1 task (+3.3 pp) |

The 2.0.0 changes are in the module controller, `agent_event` / Chronicle v2,
recall confidence ranking and tool-profile enforcement, not in the tool
schemas offered to the model (19 / 20 / 23 tool schemas per domain in both
versions). The agent-level benchmark therefore shows no material change for
the two shared models; the new capabilities are measured by the capability
checks below.

### Capability checks (2.0.0 vs 2.0.0-beta.1)

20 checks covering `agent_event` and Chronicle v2 event fields, memory recall
confidence ranking, and the module controller (catalog digest, trace, profile
filtering, retention thresholds, JSON-RPC `tools/list` and tool execution):

| Version | Passed |
|---|---:|
| 2.0.0 | **20/20** |
| 2.0.0-beta.1 | 7/14 |

2.0.0-beta.1 has no `agent_event`, ignores confidence in recall ranking, and
has no controller trace or `apply_profile` filtering.

### Benchmark notes and caveats

- **Bonsai 2 4B web re-run.** The first 25 tasks (memory, general, scheduler,
  document) passed 16/25. The 5 web tasks hit a Vulkan `device lost` crash
  mid-run (0 prompt tokens). After a machine reboot the web tasks were re-run
  and passed 4/5 (WEB-02 called `web_search` three times but did not produce a
  final answer within the 5-step budget). Merged result: 16 + 4 = 20/30.
- **Bonsai 2.5 not benchmarked.** Only the 27B artifact exists (7.3 GB) and it
  does not fit the 7.7 GiB reference machine. Bonsai 2 9B (2.4 GB) was not
  benchmarked.
- **Memory pressure.** Free RAM after loading the Qwen models was 521-538 MiB;
  Bonsai 2 2B left 2,818 MiB free. A low-memory run of Bonsai 2 4B
  (659 MiB free after load) crashed during the second web task and was
  repeated with more free RAM.
- **Gemma 4 tool calls confirmed.** Gemma 4 E2B Q3_K_S ran with the bundled
  `llama-server` and the tool schemas; it passed 5/5 web tasks and 13/30
  overall. Vision (mmproj) was not exercised in this benchmark.

## Known limitations and open items
- **Live client conformance is partial.** OpenCode and OpenClaw adapters are
  optional and tested for detection, registration, state and skill export;
  automatic hook capture and compaction behavior against installed client
  versions were not verified in this environment.
- **OpenAI-compatible adapter is a documented subset.** It is loopback-only
  and does not claim full remote-provider compatibility or streaming parity.
- **Bonsai 2 / 2.5 artifacts.** The standard llama-server variants are wired
  through the registry. Bonsai 2 4B and 2B Q2_0 artifacts were downloaded,
  SHA-256 verified and benchmarked (see the benchmark section); Bonsai 2.5
  27B does not fit the 7.7 GiB reference machine. Fork-required variants are
  out of scope for 2.0.0.
- **Gemma 4 template check.** Gemma 4 E2B Q3_K_S tool calls were confirmed
  against the bundled llama.cpp build (13/30 agent tasks, 5/5 web); vision
  requires the mmproj file and was not exercised in this benchmark.
- **Persian OCR remains blocked** in this environment (Tesseract and Persian
  `tessdata` are not installed).
- **No automatic changes to core code, `AGENTS.md` or `opencode.json`.**
  Learning writes only to Mind databases and learned-skills folders; operating
  file changes require user approval through the proposal queue.

---

# Paiesta 2.0.0-beta.1 Release Notes (previous)

This beta introduces **Paiesta Mind**, the persistent learning layer: a
three-layer memory, offline consolidation, learned skills with a regression
gate, bounded recall and a Mind tab in the Qt 6 Control Center. It is a beta:
the tool-level checks pass, while the agent-level benchmark and the OpenCode
hook check remain open and are listed under known limitations. Version 1.0.0
remains the recovery route if you need to roll back.

## Paiesta Mind: three memory layers
- **Chronicle** (رویدادنامه): append-only episodic events in
  `data/chronicle.sqlite`, with no update or delete trigger. It records what
  happened; it is not read wholesale into the model context.
- **QAD**: semantic memory in `data/qad.sqlite`, schema version 2, with
  supersede history, confidence/importance, evidence links, FTS5 and Persian
  normalization. "Quick access database" now refers only to this outer layer.
- **Skillbook** (مهارت‌نامه): procedural skills in `data/skillbook.sqlite`,
  with versions, trial/active/retired states and run history.
- Migration from 1.0.0 is versioned and idempotent: it takes a consistent
  SQLite backup first and can restore all three files together.

## Learning and self-development
- Offline consolidation ("sleep") runs as the bounded `consolidate` action:
  idle gate, deterministic extraction, daily/weekly digests, lessons from
  failures, one atomic transaction and a kill switch. An interrupted run is
  marked uncertain and is not retried automatically.
- The skill engine compiles a draft after at least three successful episodes.
  The regression gate activates a skill only with 100% pass, fewer steps or
  tokens, and no permission violation. Active skills export to the OpenCode
  skills folder and can be rolled back in one command.
- Skills are instruction text only; fenced code and shebang scripts are
  rejected. Progressive disclosure keeps the index within 200 estimated tokens
  and a skill body within 800.
- Weekly reflection builds a competence map and queues proposals. Proposals
  are never applied automatically: the user approves or rejects them, and an
  approved override can be rolled back.

## Budgets and context
- Recall is capped at 5 results and 600 estimated tokens; active memories per
  subject are capped at 10; recency uses a 30-day half-life; low-score
  memories are archived.
- Per-session tool profiles (`memory-documents`, `search`, `scheduler`,
  `full`) keep the tool schema within budget. The full catalog is 52 tools;
  the default memory/documents profile is 15 tools and about 2,413 estimated
  tokens.

## Control Center and operations
- New **Mind** tab with QAD, Skillbook, Chronicle, Proposals and Learning
  sub-tabs: search, edit, delete, activate, retire, roll back, approve/reject,
  backup, export and wipe.
- `scripts/mind_cli.py` provides the same operations as JSON for automation
  and tests. Backup uses the SQLite backup API; restore is explicit.
- Version `2.0.0-beta.1` is read from `payload/core/VERSION` by About, the
  window title, the installer and package metadata.
- **Diagnostics → Self-test** sub-tab: the user can voluntarily run the full
  local self-test on their machine (optional deep checks for live web,
  document round-trip and model health). A structured JSON report is written
  to `data/selftest/latest.json` and `outputs/selftest/latest.json` for
  Paiesta to read; nothing is uploaded.
- The package ships `selftest/TEST-PLAN.md`, `selftest/RESULTS.md` (detailed
  per-check results with the reference hardware) and a structured self-test
  report, so operational test feedback can drive improvements.

## Known limitations and open items
- **A tool-capable reference model is required.** In the sandbox, Qwen3-0.6B,
  Qwen3-1.7B Q5_K_M and Qwen3-4B-Instruct-2507 Q3_K_S load on this machine.
  With a real loaded model and a session tool profile, Qwen3-1.7B Q5_K_M
  passed 17/30 agent-level tasks and Qwen3-4B-Instruct-2507 Q3_K_S passed
  9/30; both pass the 3-tool probe 4/4. The 9/10 Persian tool-selection gate
  is not met by these small models; a larger or higher-bit tool-capable model
  is recommended. Learning quality is lower with a weak model.
- **Agent-level benchmark is partial (V2-B03b, V2-E04).** The 30-task direct
  benchmark passes 30/30 on `tasks-v2.3.json` with a local SearXNG; the
  agent-level runner is measured for 1.7B and 4B Q3_K_S above, and the
  three-point efficiency curve was not captured. Numbers are from one machine
  and are not product guarantees.
- **Web search validated locally.** A clean native SearXNG
  (`searxng-windows` v0.2.7) was provisioned on `127.0.0.1:8888` and the 5 web
  tasks pass. `web_read` now trusts the Windows store via `truststore`, else
  the `certifi` CA bundle, else the interpreter default, with validation still
  enabled. Without SearXNG running the web tasks are blocked, not failed.
- **OpenCode hook check is partial (V2-B04).** The skills path is known, but
  automatic episode capture and compaction behavior were not verified against
  the installed OpenCode version.
- **Persian OCR** remains blocked in this test environment (Tesseract and
  Persian `tessdata` are not installed).
- **No automatic changes to core code, `AGENTS.md` or `opencode.json`.**
  Learning writes only to the Mind databases and the learned-skills folder;
  changes to operating files require user approval through the proposal queue.
- **Pre-release status.** This is an experimental beta published for testing;
  Paiesta Core 1.0.0 remains the stable release and the recovery route.

---

# Paiesta 1.0.0 Release Notes (previous)

This release delivers the Qt 6 Control Center, the adaptive module controller,
client adapters, tool packages, verified workflows and release tooling. The
0.1.0 release remains available as the previous version and recovery route.

## Control Center (Qt 6.8.3)
- Compiled Qt Control Center (`paiesta-control.exe`) with Home, Models, Agent,
  Tasks, Settings and Diagnostics (Services, Resources, Logs).
- English/Persian RTL, keyboard focus, Enter/Escape dialog defaults and
  100/125/150% scaling checks. Legacy WinForms Control Center stays as a
  read-only fallback.
- Window title, About, installer and package metadata read one version source
  (`payload/core/VERSION` = 1.0.0).

## Models, hardware and configuration
- Model library with stable IDs, ownership (managed copy or external
  reference), recommendations, CPU/Vulkan comparison, memory policy and
  acquisition (copy, reference-in-place, resume, digest verification).
- `ConfigStore` transactions validate, back up, verify and roll back model
  settings across `models.ini`, `opencode.json`, `llama-start.bat` and
  `installation.json`.

## Agent, tool packages and adaptive modules
- Agent tab: OpenCode Desktop, OpenCode Web and generic local API adapters;
  detection, preview, connect/disconnect, validation and per-client
  verification states that invalidate on change.
- Tool packages: contract v1 manifests, five profiles, independent
  enable/disable, read/write/outbound permissions, operation log and the local
  Persian `word_count` MCP example.
- Adaptive Module Controller (`module_controller.py`, `module-catalog.json`)
  ships in `payload/core/mcp`.

## Workflows and release readiness
- `verify_workflows.py` exercises local memory/documents, offline web
  research, scheduled actions and Mizito isolation.
- `backup_inventory.py` records installed version, free space, database
  integrity/row counts, external model references, client profiles and task
  state, and creates a SQLite-consistent backup without copying model weights.
- `rollback_rehearsal.py` stages the candidate beside the previous install,
  validates copied data, simulates an interrupted migration, restores
  application and matching data together, and discloses schema differences
  before preserving post-upgrade writes separately.

## Known limitations (unchanged or environment-dependent)
- Persian OCR (W01) is blocked in this test environment: Tesseract and Persian
  `tessdata` are not installed. Ten reference scans and manual CER review are
  still required.
- The beta gate's agent-mediated 9/10 Persian tool-selection check is not met
  by the 1.5B Q4_K_M test model; direct MCP invocation passes. A tool-capable
  model and an authenticated OpenCode session are required.
- Managed/external SearXNG and the Mizito isolated test account were not
  available; network-loss behavior and disabled-by-default isolation were
  verified.
- NVIDIA CUDA and the oldest supported Windows version were not tested on this
  machine (Windows 11 CPU + Intel Vulkan only).

---

# Paiesta 0.1.0 Release Notes (previous)

This release fixes a Control Center responsiveness bug and lays the
foundation for a multi-OS process supervisor.

## Control Center
- The Control Center no longer freezes when opening the OpenCode agent.
  The click handler previously ran a full-system process-table scan before
  launching; it now reads a lightweight on-disk record instead, with
  liveness still verified.
- The periodic 15-second status refresh dropped from up to 5 full-system
  process scans per tick to 1, shared across every tracked service.

## Installer
- The shipped `models/models.ini` preset and `llama-start.bat` are now the
  authored defaults. When models are supplied at install time, the
  installer keeps each preset section's `ctx-size`, `ngl`, `threads` and
  the `[*]` KV-cache type as written, instead of recomputing them from the
  detected hardware; hardware sizing is only filled into sections that do
  not set their own values. The generated launcher always passes the preset
  thread counts and `--flash-attn auto`.

## New: process-supervisor foundation (not yet active)
- Added `payload/core/supervisor/engine.py`, a Python service (using
  `psutil` instead of WMI) intended to become the single owner of
  service/agent/model lifecycle management, independent of any specific
  GUI. This is groundwork for running Paiesta spins on Linux and macOS,
  not just Windows.
- This module ships inactive in 0.1.0 - the Control Center does not call
  it yet. It is included for review and for the next development pass.

## Known limitations
- The Control Center's remaining synchronous work (per-service health
  checks over HTTP, `nvidia-smi` calls on the Resources tab) still runs on
  the UI thread; this release removes unnecessary process-table scanning,
  it does not yet make every refresh fully asynchronous.
- The hang fix and the new supervisor module were exercised against
  synthetic/mocked services during development, but not yet against real
  llama.cpp/SearXNG/OpenCode processes on a Windows installation. Validate
  on a supported Windows system before relying on this build.
- The supervisor's macOS/Linux OpenCode install-path detection is an
  unverified placeholder pending an actual install on those OSes.
