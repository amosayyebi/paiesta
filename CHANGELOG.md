# Changelog

## v0.1.0-beta.1
- Import trusted local GGUF models or opt in to model downloads.
- Offer Vulkan for integrated GPUs and retain a CPU-only option.
- Connect web-search MCP to an existing local SearXNG on port 8888, or install and configure it separately with Docker after consent.
- Replace PyMuPDF with PDFium and ReportLab; add local Persian/English OCR via Tesseract.
- Clean Windows installation with Docker and real Persian OCR validation are pending.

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
