# Paiesta Core

**v0.1.0-beta.1 — public beta. Clean Windows installation with Docker and real Persian OCR are pending validation.**

Paiesta (پایستا) is a Windows local-first AI agent platform. OpenCode Desktop is the interaction layer, llama.cpp hosts compatible local GGUF models, and 57 core MCP tools provide document, file, QAD memory, search and scheduling operations. The Control Center manages services, models, resources and tasks. Optional Mizito integration is disabled by default; read-only project retrieval was previously tested.

## Installation and testing

**Web-search MCP requirements:** Run a JSON-enabled SearXNG instance at `http://127.0.0.1:8888`, or install and start Docker in Linux containers mode so Paiesta can download and configure SearXNG with your consent. Use `-InstallSearch` to request this in unattended mode, or `-SkipSearch` to install without web search. Docker is optional for the rest of Core.

**Scanned PDF requirements:** Install Tesseract with the Persian (`fas`) and English (`eng`) language data for local OCR. If needed, set `PAYESTA_TESSERACT` to its executable path.

Prerequisites: Windows x64, official Python 3.14.10 x64, OpenCode Desktop, trusted existing GGUF models, internet access for dependencies/runtime. Microsoft Word desktop is needed for the verified Persian Word/PDF workflow; install B Mitra separately if desired. Neither fonts, Office, model weights, user databases, credentials nor runtime binaries are included. CUDA 12.4 / llama.cpp build 12708 was tested with GTX 1080 Ti. See `RC26-RUNTIME.md` for the tested runtime and installation procedure; its older phase labels are historical. The integrated RC2.7.1 payload includes the two subsequent file-policy patches and does not require applying them separately.

Use a new empty target, stop other Paiesta installations first (shared local ports), and run from the source directory in Windows PowerShell:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\INSTALL-CORE.ps1 `
  -Root "$env:USERPROFILE\Paiesta"
```

Enter a folder of trusted GGUF files to copy them into the installation, press Enter to skip, or type `:download` to download a model. On integrated graphics the installer offers Vulkan or CPU. Vulkan requires a compatible graphics driver. For unattended installation, pass `-NonInteractive -ModelsSource <folder> -RuntimeKind vulkan` (or `cpu`); omit the folder to skip models, or explicitly choose a download profile such as `-ModelProfile ultralight`.

Start the new Control Center via `OPEN-CONTROL.vbs` and Start All. Run `TEST-CORE.ps1`, `TEST-SCHEDULER.ps1` and `CHECK-OPENCODE.ps1`. Use a separate test installation, not an existing data directory.

If your configured package mirror cannot resolve a pinned dependency, try the official PyPI index by setting `$env:PIP_INDEX_URL = 'https://pypi.org/simple'` in the current PowerShell session and retry into a new empty directory.

## Safety and release status

Scheduler actions are memory_add, memory_search and web_search; 1–100 runs per task, at least 10 seconds between runs, at most 10 active/paused tasks. Unlimited tasks are disabled. Keep the scheduler service running; arbitrary agent/code automation and automatic chat notifications are not implemented. Scheduled web search is not fully validated. MCP file access is restricted to approved known folders and outputs; it is not an OS sandbox. Symlink/Junction, native OpenCode permissions and independent user authorization remain open security gates. See SECURITY.md and PUBLICATION-STATUS.md.

## Licensing

The owner selected PolyForm Internal Use 1.0.0 for eligible Paiesta-owned code. Third-party components retain their own licenses, including AGPL-3.0 for the independent SearXNG service and MIT for the Mizito connector. See LICENSE-DECISION.md, LICENSE.md and THIRD-PARTY-NOTICES.md.

[فارسی](README-FA.md)
