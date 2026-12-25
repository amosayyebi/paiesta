# Paiesta 2.1.1 — Automated verification results

Recorded: 2026-12-25
Environment: Windows, Python 3.14.10, MCP 1.x validation interpreter

## What 2.1.1 changes

2.1.1 is a Control Center deployment fix on top of 2.1.0. It adds no MCP tools:

- **Deploy the Qt Control Center**: `install_core.py` adds `deploy_qt_control`,
  which copies `paiesta-control.exe`, the `Qt6*.dll` libraries and the
  `platforms`/`imageformats`/`styles`/`iconengines`/`networkinformation`/`tls`/
  `generic` plugins into `<root>/qt-control` (source files are not copied).
- **Launch the Qt Control Center**: `OPEN-CONTROL.vbs` runs
  `qt-control\paiesta-control.exe --root <root>` when present, so the desktop
  shortcut opens the Qt 6 Control Center; the WinForms Control Center is the
  fallback only.
- **WinForms fallback title** reads the installed `VERSION` instead of the
  hard-coded "Paiesta Core 0.1".

## Self-test (non-deep)

`scripts/selftest.py` — 25 pass, 3 skip (services), 0 fail; version 2.1.1.

- Skips: `SVC-01` scheduler, `SVC-02` llama-server and `SVC-03` SearXNG were not
  running (services, not failures).
- `SVC-05` shell connection: pass — default model `paiesta-local/bonsai-2`
  is tool-capable; Code Mode is off on every Paiesta MCP server; the `shell`
  profile applies.

The structured report ships as `results-selftest-20261225-2.1.1.json`.

## Regression suites on 2.1.1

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
- `TEST-INSTALLERS.py` — 15 tests OK (includes the new
  `QtControlDeploymentTests`: deploy copies runtime files and skips source, a
  missing exe is a no-op, `OPEN-CONTROL.vbs` launches `paiesta-control.exe`
  with `--root` and keeps the fallback)
- `TEST-MODEL-IMPORT.py` — 1 test OK
- `TEST-MODEL-FOLDER.py` — 5 tests OK
- Qt `tst_core` — 46 passed, 0 failed (Control Center rebuilt for 2.1.1)

## Control Center verified directly

- `qt-control\paiesta-control.exe --version` reports `PaiestaControl 2.1.1`.
- `qt-control\paiesta-control.exe --root <root> --ui-check <log>` exits 0 and
  reports 7 tabs (Home, Models, Agent, Tasks, Settings, Diagnostics, Mind).

## Scope notes

- Numbers are single samples from one reference machine; they are not product
  guarantees.
- The 30-task agent-level benchmark is unchanged from 2.0.1: 2.1.1 does not
  change the tool surface.
