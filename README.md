# Payesta Core

**RC2.7.1 — private source candidate for v0.1.0-beta.1. Not cleared for public release.**

Payesta (پایستا) is a Windows local-first AI agent platform. OpenCode Desktop is the interaction layer, llama.cpp hosts compatible local GGUF models, and 57 core MCP tools provide document, file, QAD memory, search and scheduling operations. The Control Center manages services, models, resources and tasks. Optional Mizito integration is disabled by default; read-only project retrieval was previously tested.

## Installation and testing

Prerequisites: Windows x64, official Python 3.14.10 x64, OpenCode Desktop, trusted existing GGUF models, internet access for dependencies/runtime. Microsoft Word desktop is needed for the verified Persian Word/PDF workflow; install B Mitra separately if desired. Neither fonts, Office, model weights, user databases, credentials nor runtime binaries are included. CUDA 12.4 / llama.cpp build 12708 was tested with GTX 1080 Ti. See `RC26-RUNTIME.md` for the tested runtime and installation procedure; its older phase labels are historical. The integrated RC2.7.1 payload includes the two subsequent file-policy patches and does not require applying them separately.

Use a new empty target, stop other Payesta installations first (shared local ports), and run from the source directory in Windows PowerShell:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\INSTALL-CORE.ps1 `
  -Root "$env:USERPROFILE\Payesta-Core-RC271-Test" `
  -ModelsSource "$env:USERPROFILE\Payesta\models" `
  -DownloadRuntime
```

This still assumes existing compatible model files. It is not a validated clean-machine installation. Start the new Control Center via `OPEN-CONTROL.vbs` and Start All. Run `TEST-CORE.ps1`, `TEST-SCHEDULER.ps1`, open the agent in the new installation root, and run `CHECK-OPENCODE.ps1`. Test actual QAD, Word/PDF, search and bounded scheduler operations. Run `TEST-RC271.py --root <installed-root>` with the installed MCP1 Python and `AUDIT-RC26.ps1 -Root <installed-root>` from the source directory. Use a separate test installation, not an existing data directory.

## Safety and release status

Scheduler actions are memory_add, memory_search and web_search; 1–100 runs per task, at least 10 seconds between runs, at most 10 active/paused tasks. Unlimited tasks are disabled. Keep the scheduler service running; arbitrary agent/code automation and automatic chat notifications are not implemented. Scheduled web search is not fully validated. MCP file access is restricted to approved known folders and outputs; it is not an OS sandbox. Symlink/Junction, native OpenCode permissions and independent user authorization remain open security gates. See SECURITY.md and PUBLICATION-STATUS.md.

## Licensing

Original Payesta code: final license pending owner/legal review. The private candidate does not grant a new public license. PyMuPDF is retained; AGPL/commercial terms apply. SearXNG is AGPL-3.0; Mizito connector is MIT. Preserve the component license files. No blanket Apache-2.0 claim. See LICENSE-DECISION.md, LICENSE.md and THIRD-PARTY-NOTICES.md.

[فارسی](README-FA.md)
