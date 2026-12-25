# Paiesta 2.1.0 — Automated verification results

Recorded: 2026-12-25
Environment: Windows, Python 3.14.10, MCP 1.x validation interpreter

## What 2.1.0 changes

2.1.0 is a model-experience release on top of 2.0.2. It adds no MCP tools:

- **Installer fix**: `install_core.py` `init_db` runs the database migration in
  the MCP virtual environment (`.venv-mcp1`) instead of system Python, so a
  fresh install no longer fails with `No module named 'mcp.server'`.
- **Bonsai 2 default**: the shipped `opencode.json` default model is
  `paiesta-local/bonsai-2` and `models.ini` preloads `bonsai-2`
  (`Ternary-Bonsai-2-4B-Q2_0`, 24/30 in the 2.0.1 benchmark).
- **Hardware-fit recommendations**: `hardware.py` `MODELS` and the Qt
  `recommendations()` now offer Bonsai 2 2B/4B/9B instead of
  DeepSeek-R1-Distill-Qwen-1.5B / Qwen2.5, so a 7.7 GiB machine is offered
  Bonsai 2 4B rather than DeepSeek-R1.
- **Local model folder**: `models/inbox` is scanned on every startup
  (installer launcher, `llama-start.bat`, Control Center **Scan model folder**
  button, Core API `scan-folder`) by `scripts/model_folder.py`, which registers
  `.gguf` files into `models.ini` and `opencode.json`, attaches a matching
  `mmproj` when present, and is idempotent.
- **Model registry**: `model-compatibility.json` records Bonsai 2 2B/4B/9B,
  Bonsai 2.5 27B and Gemma 4 E2B on the standard bundled `llama-server`.

## Self-test (non-deep)

`scripts/selftest.py` — 25 pass, 3 skip (services), 0 fail; version 2.1.0.

- Skips: `SVC-01` scheduler, `SVC-02` llama-server and `SVC-03` SearXNG were not
  running (services, not failures).
- `SVC-05` shell connection: pass — default model `paiesta-local/bonsai-2`
  is tool-capable; Code Mode is off on every Paiesta MCP server; the `shell`
  profile applies.

The structured report ships as `results-selftest-20261225-2.1.0.json`.

## Regression suites on 2.1.0

- `scripts/TEST-2.0.0.py` — 36 checks pass
- `scripts/TEST-BETA2.py` — 41 checks pass
- `scripts/TEST-MIND-BUDGET.py` — 33 checks pass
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
- `TEST-MODEL-FOLDER.py` — 5 tests OK (new: scan registers a model with
  mmproj and is idempotent, ignores non-GGUF/invalid header, missing inbox is
  a no-op, default recommendation is Bonsai, ultralight is Bonsai 2B)
- Qt `tst_core` — 46 passed, 0 failed (Control Center rebuilt for 2.1.0)

## Scope notes

- Numbers are single samples from one reference machine; they are not product
  guarantees.
- The 30-task agent-level benchmark is unchanged from 2.0.1: 2.1.0 does not
  change the tool surface, and the shipped default model now matches the
  best-scoring model in that benchmark (Bonsai 2 4B, 24/30, 80%).
