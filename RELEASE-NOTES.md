# Paiesta 1.0.0 Release Notes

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
