# Changelog

## v3.0.0 — Collaboration preview, 2026-12-27

- Native React Workspace, Model Hub, native chat, optional connectors, bounded tool resource pooling and Mind improvements.
- Authenticated multi-user collaboration, isolated workspaces, selectable assistant roles, bounded inference and durable history.
- Remote browser interface, Android/iOS source and private HTTPS/Cloudflare deployment guides.
- Verified Windows/Linux portable packages and in-place upgrade installer with backup and rollback.
- See [release notes](RELEASE-NOTES-3.0.0.md) for validated scope, pending qualifications and Beta 4 goals.

## v2.1.1 — Qt Control Center deployed and launched, 2026-12-25
- **The installed Control Center is now the Qt 6 Control Center, not the legacy WinForms one**: the 2.1.0 package shipped `qt-control/paiesta-control.exe` (with its Qt DLLs and plugins) but `install_core.py` only copied `payload/core` and `payload/opencode` into the install root, and `OPEN-CONTROL.vbs` (which the desktop shortcut runs) started `control/Launch-Control.ps1` -> `control/Control.ps1`, the legacy WinForms Control Center whose title still read "Paiesta Core 0.1". `install_core.py` now deploys the Qt runtime (`paiesta-control.exe`, `Qt6*.dll` and the `platforms`/`imageformats`/`styles`/`iconengines`/`networkinformation`/`tls`/`generic` plugins) to `<root>/qt-control`, and `OPEN-CONTROL.vbs` launches `qt-control\paiesta-control.exe --root <root>` when present, falling back to the WinForms Control Center only if the exe is missing.
- **WinForms fallback title** now reads the installed `VERSION` instead of the hard-coded "Paiesta Core 0.1".
- **Tests**: `TEST-INSTALLERS.py` adds `QtControlDeploymentTests` (deploy copies the runtime files and skips `src`/`tests`/`CMakeLists.txt`; a missing exe is a no-op; `OPEN-CONTROL.vbs` launches `paiesta-control.exe` with `--root` and keeps the fallback). Self-test 25 pass / 3 skip / 0 fail; 14 regression suites green; Qt `tst_core` 46 passed. Version reported as 2.1.1.

## v2.1.0 — Bonsai 2 default, hardware-fit recommendations, local model folder, installer fix, 2026-12-25
- **Installer no longer fails on a fresh machine**: `install_core.py` ran the database migration (`scripts/mind_migrate.py`) in the system Python, which has no `mcp` package, so `init_db` imported `qad.py` (`from mcp.server.fastmcp import FastMCP`) and the Core install aborted with `INSTALL FAILED: No module named 'mcp.server'` (exit 1). `init_db` now runs the migration in the MCP virtual environment (`.venv-mcp1`) and closes the SQLite connection it opened, so the database is initialised without needing `mcp` in system Python.
- **Bonsai 2 is the default and the recommendation**: `hardware.py` `MODELS` now recommends `Ternary-Bonsai-2-2B-Q2_0` (ultralight), `Ternary-Bonsai-2-4B-Q2_0` (light and balanced) and `Ternary-Bonsai-2-9B-Q2_0` (large) instead of DeepSeek-R1-Distill-Qwen-1.5B / Qwen2.5. On the 7.7 GiB reference machine (`usable_memory_gib` ~3.5 GiB) the old table selected `light` -> DeepSeek-R1; it now selects `light` -> `Ternary-Bonsai-2-4B-Q2_0`, the best-scoring model in the agent benchmark (24/30, 80%). `models.ini` and `opencode.json` now ship `bonsai-2` as the preloaded default and the `paiesta-local/bonsai-2` default model (was `Qwen3-4B-Instruct-2507`), and the Qt Control Center `recommendations()` offers Bonsai 2 2B/4B/9B instead of DeepSeek/Qwen2.5.
- **Local model folder**: a drop-in folder `models/inbox` is scanned on every Paiesta startup (installer launcher, `llama-start.bat`, the Control Center and the Core API `scan-folder` op). `scripts/model_folder.py` registers any `.gguf` in the folder (recursively) into `models.ini` and `opencode.json`, attaches a matching `mmproj` file when present (vision), skips non-GGUF files and invalid headers, and is idempotent. The Control Center Models tab has a **Scan model folder** button; `python scripts/model_folder.py --root <root>` runs the same scan from the command line.
- **Gemma 4 and Bonsai 2 / 2.5 model registry**: `model-compatibility.json` records Bonsai 2 2B/4B/9B, Bonsai 2.5 27B and Gemma 4 E2B (mmproj paths, tools, vision) on the standard bundled `llama-server`; PrismML-fork-only variants remain `unsupported-fork-required`.
- **Tests**: new `TEST-MODEL-FOLDER.py` (5 tests: scan registers a model with mmproj and is idempotent, ignores non-GGUF/invalid header, missing inbox is a no-op, default recommendation is Bonsai, ultralight recommendation is Bonsai 2B). Self-test 25 pass / 3 skip / 0 fail; 14 regression suites green; Qt `tst_core` 46 passed. Version reported as 2.1.0.

## v2.0.2 — Shell connection to the Paiesta kernel, 2026-12-25
- **Code Mode off for Paiesta MCP servers**: `payload/opencode/opencode.json` set `codemode: true` on six of eight Paiesta MCP servers, which routes a server's tools through an `execute` + `search` surface instead of offering them directly. With `codemode: false` (as the shell benchmark writes), OpenCode exposed 16 Paiesta memory tools for MEM-03 and the model called `qad-memory_memory_add` directly on its first turn and passed. Every Paiesta MCP server now ships `codemode: false`.
- **`shell` session profile**: the shipped shell config never set `PAIESTA_TOOL_PROFILE`, so the module controller returned the full catalog (53 module tools + 14 SearXNG tools, including the 11 Mizito registry tools `qad_*`). A new `shell` profile (42 tools, ~6,250 est tokens, budget 6,600) keeps every tool the shipped skills and `AGENTS.md` route to and drops the 11 registry tools; `opencode.json` and `install_core.py` set `PAIESTA_TOOL_PROFILE=shell` on every Paiesta MCP server.
- **Rebuilt module catalog**: the 2.0.1 package shipped `payload/core/mcp/module-catalog.json` with a stale digest (`eb52477c...` vs `258dc348...` computed from `mcp/*.py`), and `module_controller.manage()` returns early on a digest mismatch, so the controller path was disabled and `PAIESTA_TOOL_PROFILE` was ignored even when set (the same `memory-documents` request returned 16 tools on 2.0.1 and 4 on 2.0.2). 2.0.2 rebuilds the catalog so the digest matches and the session profile applies.
- **Tool-capable default model**: the shipped default was `DeepSeek-R1-Distill-Qwen-1.5B-Q8_0` with `capabilities.tools: false`; `install_core.py` now prefers a tool-capable model when it selects the default.
- **Shell connection checks**: `CHECK-OPENCODE.ps1` and `scripts/selftest.py` (new SVC-05) fail when a server has Code Mode on, has no/unknown tool profile, or the default model cannot call tools.
- **Agent-level benchmark split by shell**: a client-shell harness (`agent-benchmark/harness/run_benchmark_shell.py`) runs the same frozen tasks through OpenCode and OpenClaw and records results by shell. With the same model (`Ternary-Bonsai-2-4B-Q2_0`) and the 5-task subset: OpenClaw 1/5 on 2.0.1 -> **4/5 on 2.0.2** (only WEB-01 fails, because SearXNG was not running); OpenCode MEM-03 1/1 on both, with 4 Paiesta tools exposed on 2.0.2 instead of 16. Two bugs kept the session profile from applying in the 2.0.1 shell runs: the harness set `PAYESTA_TOOL_PROFILE` (typo; fixed on `main`) and the 2.0.1 catalog digest was stale (rebuilt in 2.0.2). Version reported as 2.0.2 by `payload/core/VERSION`, the Core API, the self-test and the Control Center (rebuilt).

## v2.0.1 — Agent tool availability and profile budgets, 2026-12-24
- **Tool profiles expose the tools the tasks need**: the default `memory-documents` session profile adds `verify_docx` and `python_version` (17 tools, ~2,656 estimated tokens, budget 2,900). `search` adds the same (18 tools, budget 3,000); `scheduler` adds them alongside the bounded scheduler tools (21 tools, budget 3,500). Before 2.0.1 a model could not verify a DOCX or read the runtime Python version, so those task classes were impossible to pass.
- **Self-describing profile budgets**: each profile declares `max_est_tokens`; `scripts/selftest.py` (CAT-02) and `scripts/TEST-MIND-BUDGET.py` now fail if any profile exceeds its declared budget instead of a single hard-coded 2,500-token ceiling.
- **Consolidated project instructions**: `payload/core/AGENTS.md` collapses the overlapping v2-v7 blocks into one current document with explicit memory routing and document-verification rules (`create_docx` then `verify_docx`).
- **Brand/naming consistency**: user-visible "Payesta" text, messages, UI labels, docstrings and User-Agent strings corrected to "Paiesta"; machine identifiers and real paths (`PAYESTA_*`, the `Local\PayestaControl-` mutex, `PayestaProgressNative`, the `~/Payesta` fallback) are intentionally unchanged.
- **Agent-level benchmark improved on every tested model** (same `tasks-v2.3.json`, same runner and flags): Bonsai-2-4B 20 -> 24/30, Qwen3-1.7B 17 -> 21/30, Qwen3-4B 10 -> 14/30, Bonsai-2-2B 10 -> 15/30, Gemma-4-E2B 13 -> 15/30. All models 70/150 -> 89/150 (+19, +12.7 pp). GEN-06 0 -> 5/5 and DOC-02 0 -> 4/5. Version reported as 2.0.1 by `payload/core/VERSION`, the Core API, the self-test and the Control Center.
## v2.0.0 — Stable release: runtime control plane, durable worker, context assembly, Gemma 4 and Bonsai, 2026-12-23
- **Runtime control plane**: cooperative cancellation for in-flight tool calls (pre-cancel and live cancel through the Core API, MCP bridge and tool governance), approval gates for high-impact operations (`approval_required` with session/tool/args digest verification, `approval_rejected` and `approval_mismatch` errors), bounded retry with exponential backoff and jitter for `recoverable` errors only, and a per-attempt audit trail (`operation_attempts`). `uncertain` results are never retried.
- **Durable worker**: `tasks/worker.py` claims a task lease, resumes from the last completed step, uses per-step idempotency keys, heartbeats the lease, checkpoints `step_done`/`step_failed`, verifies completion and releases or reclaims stale leases. Core API adds `POST /v1/tasks/{id}/run` and `POST /v1/tasks/{id}/cancel`; stale leases are reclaimed on serve.
- **Context assembly**: `POST /v1/context/assemble` builds a bounded context from QAD memory recall, the Skillbook index and session state, with an `agent` tool profile (`payload/core/mcp/tool-profiles.json`) that keeps the tool schema within budget.
- **Model layer**: `payload/core/models/model-compatibility.json` is the capability registry for Gemma 4 (tools, parallel tools, JSON schema, vision) and Bonsai 2 / Bonsai 2.5 on the standard bundled `llama-server`. PrismML-fork-only variants are recorded as `unsupported-fork-required` and are never attempted silently. `opencode.json` and `models.ini` add Gemma 4 tool/vision capabilities and Bonsai 2 / 2.5 entries.
- **Vision / mmproj management**: model settings show whether the mmproj file is downloaded, offer a Download button, and provide a Vision enabled checkbox to toggle vision off (restarting llama-server without the mmproj) when memory is tight. Implemented in both the PowerShell control scripts and the Qt Control Center, with `list-mmproj` support in `control/model_ops.py`.
- **Observability**: Core API adds `GET /v1/audit` and `GET /v1/metrics`; tool governance records attempts, retries, cancellations and approvals.
- **Tests**: new `scripts/TEST-2.0.0.py` (36 checks) covers cancellation, approvals, retry/uncertain handling, the durable worker, context assembly, the agent profile, verification coverage, audit/metrics and HTTP routes. Beta 2 regression suite (41 checks) and the Beta 1 suites remain green.

## v2.0.0-beta.2 — Client-neutral Core, adapters, governance and durable tasks, 2026-12-23
- Client Integration Contract `1.0`: version negotiation with explicit rejection of unsupported versions, client-neutral Agent Event schema `1.0`, standard error categories (`recoverable`, `permanent`, `uncertain`) and session context contract.
- Loopback-only Core API (`scripts/core_api.py`, default `127.0.0.1:8892`, bearer token in `data/core-token`) with client registration, sessions, tool discovery/invocation, event ingestion, adapter diagnostics, skill export and durable task endpoints. A stdlib reference client is included.
- Replaceable optional adapters: OpenCode, OpenClaw (separate detection/config), loopback-only OpenAI-compatible subset and custom adapter registration. Core starts without `opencode.json` or OpenCode installed; skill export goes through the adapter layer.
- Tool governance: existing module catalog and session profiles remain the single tool router; added operation/correlation IDs, timeouts, idempotency replay, structured errors, and post-execution verification for high-impact writes/Office/PDF/scheduler/memory/skill operations. Unverified success is reported as `uncertain` and never blindly retried.
- Memory and learning: Chronicle schema version 2 adds event/client/adapter/correlation metadata and portable payload separation; `agent_event` ingests client-neutral events with secret filtering; QAD recall scoring now includes confidence.
- Durable task continuity: `data/tasks.sqlite` stores task state, checkpoints, dependencies with cycle detection, tool-operation and Chronicle links, retry counts, verification status and safe resume. Restart marks running tasks `interrupted`; uncertain linked operations block resume and move tasks to `needs_attention`; completion requires verified status.
- Module Controller integration: MCP servers now enter the Adaptive Module Controller startup path and emit optional JSONL trace events (`PAIESTA_CONTROLLER_TRACE`). Beta 2 acceptance suite adds 41 checks; Beta 1 regression suites remain green.
- Qt Control Center: version `2.0.0`, Agent-tab summary of Core integration adapter state and Core API endpoint. Durable task inspection remains API-level in this beta.

## v2.0.0-beta.1 — Paiesta Mind, persistent learning and self-development, 2026-12-21
- Paiesta Mind three-layer memory: **Chronicle** (رویدادنامه, append-only episodic events in `data/chronicle.sqlite`), **QAD** (semantic memory in `data/qad.sqlite`, now schema version 2 with supersede history, evidence links and FTS5) and **Skillbook** (مهارت‌نامه, procedural skills in `data/skillbook.sqlite`). The old "quick access database" label now applies only to the outer QAD layer.
- Versioned migration from 1.0.0 with a consistent SQLite backup and one-command rollback; `mind_migrate.py` is idempotent and never deletes user data.
- Offline consolidation ("sleep"): bounded `consolidate` scheduler action with an idle gate, deterministic ADD/SUPERSEDE/NOOP extraction, daily and weekly digests, lessons from failures, atomic transactions and a kill switch. It never runs during an active model request and never retries an interrupted run automatically.
- Skill engine: procedures with at least three successful episodes become draft skills; a regression gate requires 100% pass, fewer steps or tokens, and no permission violation before activation. Active skills export to the OpenCode skills folder, keep versions with one-command rollback, retire when unused, and use progressive disclosure (200-token index, 800-token body, instruction text only, no code execution).
- Bounded memory and context: recall is capped at 5 results and 600 estimated tokens, active memories per subject at 10, recency uses a 30-day half-life, and low-score memories are archived. Per-session tool profiles (`memory-documents`, `search`, `scheduler`, `full`) keep tool schemas within budget.
- Control Center Mind tab: QAD, Skillbook, Chronicle, Proposals and Learning sub-tabs with search, edit, delete, activate, retire, rollback, approve/reject, backup, export and wipe. Backed by `scripts/mind_cli.py`; backup uses the SQLite backup API and restore is explicit.
- Reflection and self-development: a competence map built from skill runs and outcomes, weekly reflection, and a proposal queue. Proposals are never applied automatically; approval writes a versioned override that can be rolled back.
- Release tooling: version `2.0.0-beta.1` read from `payload/core/VERSION` in About, window title, installer and package metadata; migration rehearsal, clean package inventory with SHA-256, and a release decision record. Version 1.0.0 remains the recovery route.
- Web trust and validation: `searxng_mcp.py` builds the `web_read` TLS context from `truststore` (Windows store) when available, else the `certifi` CA bundle, else the interpreter default, with certificate validation still enabled; a clean native SearXNG (`searxng-windows` v0.2.7, commit `41017942`) was provisioned on `127.0.0.1:8888` and the 5 web benchmark tasks pass. Agent-level benchmark recorded with real loaded models: Qwen3-1.7B Q5_K_M 17/30, Qwen3-4B-Instruct-2507 Q3_K_S 9/30.
- Diagnostics self-test and packaged test evidence: a new **Diagnostics → Self-test** sub-tab runs a voluntary, consent-gated local self-test (`scripts/selftest.py`, optional `--deep`) and writes a structured JSON report to `data/selftest` and `outputs/selftest` (no upload). The package ships `selftest/TEST-PLAN.md`, `selftest/RESULTS.md` with detailed per-check results and the reference hardware, and a structured self-test report. The Control Center now has 45 `tst_core` tests (added `SelfTestBridge`).

## v1.0.0 — Qt 6 Control Center, adaptive modules, connections, workflows and release readiness, 2026-12-19
- Replace the WinForms Control Center with a compiled Qt 6.8.3 Control Center (`paiesta-control.exe`) covering Home, Models, Agent, Tasks, Settings and Diagnostics (Services/Resources/Logs), with English/Persian RTL, keyboard dialog defaults and 100/125/150% scaling checks. The legacy WinForms Control Center remains available as a read-only fallback.
- Stage 1 correctness fixes: F01–F03 (fresh download response, first model added after install, delayed Persian scheduler output) plus F04–F09 (status colors, download cancellation, interrupted configuration writes, and related defects) verified against a frozen fixture set.
- Models and hardware: model library with stable IDs and ownership, three-choice recommendations, sequential CPU/Vulkan backend comparison, memory policy (one simultaneous model, zero/one startup selection, 32K context preserved), acquisition (copy/reference-in-place, resume, digest verification), and single-record configuration through `ConfigStore` with expected-hash checks, backup and rollback journal.
- Agent layer: renamed the former Connections tab to Agent. Client adapters for OpenCode Desktop, OpenCode Web and a generic local OpenAI-compatible API with detection, preview, connect/disconnect, validation and independent verification states that invalidate when the client, model or engine changes.
- Tool packages: manifest contract v1 (metadata-only reads, no code execution), five profiles (chat-only, documents/OCR, web research, QAD/scheduling, Mizito), independent enable/disable, read/write/outbound permission enforcement, operation log without document bodies, and a local Persian word-count MCP example.
- Adaptive Module Controller: `module_controller.py` and `module-catalog.json` now ship in `payload/core/mcp`; Off/Auto/Resident policy, memory-band retention and worker lifecycle tests pass with MCP 1.30.0.
- Stage 6 workflow verification script `payload/core/scripts/verify_workflows.py` covers local memory/documents, offline web research, scheduled actions and Mizito isolation. Persian OCR remains blocked without Tesseract; the agent-mediated 9/10 tool-selection gate is not met by the 1.5B test model.
- Stage 7 release tooling: `backup_inventory.py` (inventory + SQLite-consistent backup), `rollback_rehearsal.py`, one version source (`payload/core/VERSION` = 1.0.0) used by About, window title, installer and package metadata, updated English/Persian guides and notices.

## v0.1.0 — Control Center hang fix and process-supervisor foundation, 2026-12-14
- Fix Control Center freezing when opening the OpenCode agent: the click handler no longer runs a full-system process enumeration before launching; it reads the lightweight on-disk agent-ownership record instead, with liveness still verified via the existing per-PID check.
- Reduce the periodic 15-second status refresh from up to 5 full-system process-table scans per tick to 1, shared across every tracked service and the agent tree.
- Add `payload/core/supervisor/engine.py`: a new Python/`psutil`-based HTTP service intended to become the single owner of all managed-process lifecycle logic (services, agent, models, resources), replacing direct WMI/process-table access from the GUI. This is foundation work for multi-OS "spins" built on Core - it ships in this release but is **not yet called by the Control Center**, which still manages processes directly as before (aside from the two fixes above).
- Add `psutil` to the `.venv-mcp1` dependency set (`requirements-mcp1.txt`) for the module above.
- Ship the authored `models/models.ini` preset and `llama-start.bat` tuning as the installer default: the installer now preserves the `ctx-size`, `ngl`, `threads` and `[*]` KV-cache type written in the shipped preset instead of recomputing them from detected hardware, and the launcher always passes the preset thread counts and `--flash-attn auto`. Hardware sizing is only filled into preset sections that do not set their own values.
- Known limitation: the Control Center's remaining synchronous work (per-service health checks, `nvidia-smi` calls on the Resources tab) is not yet moved off the UI thread; this release removes redundant/unnecessary process scanning, it does not yet make every refresh asynchronous.
- Note: the hang fix and the new supervisor module have been exercised against synthetic/mocked services in a non-Windows development sandbox, but not yet against real llama.cpp/SearXNG/OpenCode processes on a Windows installation. Validate on a supported Windows system before relying on this build.

## v0.1.0-beta.2 — Control Center stability and release preparation, 2026-12-10
- Reduce service-status polling frequency from 5 seconds to 15 seconds and skip periodic service polling while the Control Center window is hidden.
- Prevent overlapping status refresh operations.
- Reduce automatic Models-tab refresh frequency from 8 seconds to 30 seconds.
- Prevent re-entrant resource telemetry refreshes.
- Bound the visible Control Center log textbox (retain the complete log on disk).
- Update release documentation and package metadata for Beta 2.
- Note: this is a stability mitigation pass, not the completed background-worker redesign; synchronous WMI/HTTP/process-tree work remains and should be validated on supported Windows systems.


## v0.1.0-beta.1 — Context synchronization, 2026-12-10
- Synchronize the selected model context from Control Center to both `models/models.ini` (`ctx-size`) and the matching model's `limit.context` in the project `opencode.json`.
- Back up both configuration files before writing; validate both targets first and attempt rollback if either write fails.
- Restart the llama Router and OpenCode Agent after changing a model context.

## v0.1.0-beta.1 — Tasks tab usability update, 2026-12-10
- Add a readable Description column to Control Center Tasks, derived from each task action and its saved parameters (search query, memory subject/content, or other arguments).
- Show the full description as a tooltip when the displayed text is truncated; show human-readable action names while preserving task IDs and existing task controls.

## v0.1.0-beta.1
- Import trusted local GGUF models or opt in to model downloads.
- Offer Vulkan for integrated GPUs and retain a CPU-only option.
- Connect web-search MCP to an existing local SearXNG on port 8888, or install the community-maintained native Windows deployment without Docker after consent. A separate Python 3.12 x64 runtime is used for that service.
- Replace PyMuPDF with PDFium and ReportLab; provision system Tesseract (not via pip), verify Persian/English language data, and record its executable path for local OCR.
- Clean Windows installation, native SearXNG startup, and real Persian OCR execution still require validation on a Windows 10/11 machine.

## RC2.7.1 — private candidate, 2026-12-01
- Integrated RC2.7 file-policy patch and RC2.7.1 raw Windows path validation hotfix.
- Retain PyMuPDF, Word COM, all 57 core MCP tools, QAD and independent scheduler.
- File access restricted to approved known folders and outputs; reject reserved names, sensitive paths, links and overwrites as implemented. Not an OS sandbox.
- Owner-reported Windows tests: 9 file-policy passes, 1 symlink skip; Persian Word/PDF creation and font correction succeeded.

## RC2.6
- Python 3.14.10; llama.cpp build 12708 / CUDA 12.4 tested on GTX 1080 Ti.
- Owner reported three successful smoke tests and actual model/QAD use; four Python environment scans reported zero known findings, excluding local source distributions.

## RC2.5
- Targeted fixes for reported dependency advisories; bounded scheduler policy and network destination checks.

## RC2.4
- Independent scheduler, atomic QAD write/history, Tasks tab, pause/resume and restart persistence.

### Installer reliability update
- Register every discovered local GGUF model in the Paiesta local provider catalog, including models that reuse an existing `models.ini` preset section.
- Keep exactly one model marked `load-on-startup`; llama-server continues to use `--models-max 1` so child models are available without loading all models into memory.
- Default pip and uv to the official PyPI simple index when no custom index is configured, and increase network timeout/retry settings for dependency resolution.
- Print a model discovery/registration summary during installation.

## Control Center stability pass (pre-release)

- Reduced service-status polling from 5s to 15s and skip periodic service polling while the window is hidden.
- Reduced automatic Models-tab refresh from 8s to 30s.
- Added a re-entry guard around resource telemetry refresh.
- Bounded the visible log textbox to prevent unbounded UI text growth while preserving the full disk log.
- These are load-reduction safeguards, not the final asynchronous polling redesign; WMI, HTTP, and process-tree checks still need to be moved off the WinForms UI thread and validated on Windows.
