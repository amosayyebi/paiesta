# Paiesta Core 2.2.0 — local Workspace

**Standalone single-user release.** See [installation and launch instructions](INSTALL-2.2.md) and [the 2.2.0 release notes](RELEASE-NOTES-2.2.0.md). The React Workspace and inference runtime listen only on loopback. Coordinated multi-agent processing, remote web access, cloud service, accounts and mobile clients are exclusive to the separate 3.0.0 preview. The 2.1.1 legacy documentation below is retained for reference.

**v3.0.0 — collaboration preview.** The new source and built Workspace are in [core3](core3/README.md). Download Windows, Linux or mobile source from the [v3.0.0 release](https://github.com/amosayyebi/paiesta/releases/tag/v3.0.0). See [release notes](RELEASE-NOTES-3.0.0.md), [فارسی](RELEASE-NOTES-3.0.0-FA.md), and [installation/upgrade guide](core3/UPDATE-GUIDE.md).

The root-level installer and payload below are the historical 2.1.1 Windows implementation. For new 3.0.0 installs and upgrades, use the verified 3.0.0 package. The v2.1.1 release tag remains the stable recovery route.

---

## Historical v2.1.1 documentation

**v2.1.1 — the installed Control Center is now the Qt 6 Control Center (deployed and launched by the installer), on top of 2.1.0's Bonsai 2 default, hardware-fit recommendations and local model folder. See RELEASE-NOTES.md for verified scope and known limitations.**

Paiesta (پایستا) is a Windows local-first AI agent platform. OpenCode Desktop remains the default interaction layer, but Core no longer requires it to start; llama.cpp hosts compatible local GGUF models, and 53 core MCP tools provide document, file, Paiesta Mind memory, search and scheduling operations. Paiesta Mind keeps episodic events in the append-only Chronicle, semantic memories in QAD and learned procedures in the Skillbook; per-session tool profiles keep the context budget bounded. The Control Center manages services, models, resources, tasks and Mind. Optional Mizito integration is disabled by default; read-only project retrieval was previously tested.

Beta 2 adds a local, loopback-only HTTP/JSON Core API (`scripts/core_api.py`, default `127.0.0.1:8892`, bearer token in `data/core-token`), a versioned Agent Event schema, optional OpenCode/OpenClaw/OpenAI-compatible adapters, tool governance with post-execution verification and idempotency, and a durable `data/tasks.sqlite` task store with checkpoints and safe resume. See `payload/core/integration/README.md` for endpoints, token handling and adapter/task semantics.

## Installation and testing

**Web-search MCP requirements:** Run a JSON-enabled SearXNG instance at `http://127.0.0.1:8888`, or let Paiesta install the community-maintained native Windows deployment (no Docker). The native deployment currently requires a separate Python 3.12 x64 runtime (installed with winget if missing); Paiesta Core itself continues to use Python 3.14.10. Use `-InstallSearch` to request this in unattended mode, or `-SkipSearch` to install without web search. Docker is not required. The SearXNG service listens on loopback, but search queries are forwarded to configured upstream search engines; do not submit secrets as search terms.

**Scanned PDF requirements:** By default the installer provisions the Tesseract OCR engine as a system dependency (not with pip), then verifies Persian (`fas`) and English (`eng`) language data. Use `-SkipOCR` to omit OCR setup. If winget is unavailable and Tesseract is not already installed, install the UB Mannheim engine manually first. The detected executable path is recorded in `ocr.json`; the pinned `tessdata_fast` language files are stored under `data/tessdata`, and `PAYESTA_TESSERACT` can override the executable.

Prerequisites: Windows x64, official Python 3.14.10 x64, OpenCode Desktop, trusted existing GGUF models, internet access for dependencies/runtime. Microsoft Word desktop is needed for the verified Persian Word/PDF workflow; install B Mitra separately if desired. Neither fonts, Office, model weights, user databases, credentials nor runtime binaries are included. CUDA 12.4 / llama.cpp build 12708 was tested with GTX 1080 Ti.

Use a new empty target, stop other Paiesta installations first (shared local ports), and run from the source directory in Windows PowerShell:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\INSTALL-CORE.ps1 `
  -Root "$env:USERPROFILE\Paiesta"
```

Enter a folder of trusted GGUF files to copy them into the installation, press Enter to skip, or type `:download` to download a model. On integrated graphics the installer offers Vulkan or CPU. Vulkan requires a compatible graphics driver. For unattended installation, pass `-NonInteractive -ModelsSource <folder> -RuntimeKind vulkan` (or `cpu`); omit the folder to skip models, or explicitly choose a download profile such as `-ModelProfile ultralight`.

Start the new Control Center via `OPEN-CONTROL.vbs` and Start All. Run `TEST-CORE.ps1`, `TEST-SCHEDULER.ps1` and `CHECK-OPENCODE.ps1`. Use a separate test installation, not an existing data directory.

**Voluntary self-test and packaged test evidence:** open the Control Center, go to **Diagnostics → Self-test**, tick the consent box (optionally enable deep checks) and press **Run self-test**. It runs local checks asynchronously and writes a structured report to `data/selftest/latest.json` and `outputs/selftest/latest.json`; nothing is uploaded. The package includes `selftest/TEST-PLAN.md` (the full pre-release plan), `selftest/RESULTS.md` (detailed results with the reference hardware) and a structured self-test JSON report.

If your configured package mirror cannot resolve a pinned dependency, try the official PyPI index by setting `$env:PIP_INDEX_URL = 'https://pypi.org/simple'` in the current PowerShell session and retry into a new empty directory.

## Safety and known limitations

Scheduler actions are memory_add, memory_search and web_search; 1–100 runs per task, at least 10 seconds between runs, at most 10 active/paused tasks. Unlimited tasks are disabled. Keep the scheduler service running; arbitrary agent/code automation and automatic chat notifications are not implemented. Scheduled web search is not fully validated. MCP file access is restricted to approved known folders and outputs; it is not an OS sandbox. Symlink/Junction behavior, native OpenCode permissions and process-level isolation have limitations; MCP path checks are not an operating-system sandbox. Review SECURITY.md before deployment.

## Licensing

Paiesta-owned source is covered by the project license in LICENSE.md. Third-party components retain their respective licenses and notices; see THIRD-PARTY-NOTICES.md. Do not assume that the project license replaces or overrides third-party terms.

[فارسی](README-FA.md)
