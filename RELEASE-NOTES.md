# Paiesta 0.1.0 Release Notes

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
