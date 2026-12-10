# Changelog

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
