# Preliminary third-party notices

- React, React DOM and Scheduler: MIT license; the bundled browser interfaces include these libraries. Full notices are provided in `third-party-licenses/`. See the mobile source archive for its additional third-party notices.

This inventory is not complete and does not replace component licenses.

- SearXNG: GNU AGPL-3.0-or-later; downloaded at install time from the upstream project by the native Windows deployment scripts.
- Mizito connector: MIT, copyright 2026 Erfouni; see `payload/core/mcp/mizito-connector/LICENSE`.
- LLVM OpenMP: see `payload/core/LICENSE-LLVM-OpenMP`.
- External downloaded/installed components: llama.cpp, optional CUDA runtime, PDFium/pypdfium2, ReportLab, Tesseract OCR engine and language data, OpenCode Desktop and search plugin, model weights, Microsoft Word and B Mitra font. Their respective licenses apply; do not infer a right to redistribute them from this package.
- Exact revisions and transitive notices remain to be verified before distribution.

- Native Windows SearXNG deployment scripts: `Kerberos255/searxng-windows`, MIT License. Downloaded at install time from the pinned `v0.2.7` tag; upstream SearXNG source is pinned to commit `41017942909eb759cf3f0ed820d7b8001582ef0a`; SearXNG itself remains AGPL-3.0-or-later. See https://github.com/Kerberos255/searxng-windows.
- Tesseract language models (`eng.traineddata`, `fas.traineddata`): `tesseract-ocr/tessdata_fast`, Apache-2.0; downloaded to the local Paiesta data directory at install time.
- Qt 6.8.3 (Qt Widgets, Qt Core, Qt Gui, Qt Network, Qt Sql and Qt platform plugins shipped with `paiesta-control.exe`): GNU Lesser General Public License v3 (LGPL-3.0). The Qt libraries are dynamically linked and remain replaceable; source is available from https://download.qt.io/ and https://code.qt.io/. Qt is a trademark of The Qt Company Ltd.
- Python 3.14 runtime and standard library: Python Software Foundation License 2.0.
- Paiesta Mind (2.0.0): the Chronicle, QAD and Skillbook layers use only the Python standard library (`sqlite3` with FTS5). No embedding model or new third-party runtime dependency is added by 2.0.0.
- Python packages installed into the managed environments at install time: `psutil` (BSD-3-Clause), `mcp` (MIT), `python-docx` (MIT), `openpyxl` (MIT), `python-pptx` (MIT), `pypdfium2` (Apache-2.0/BSD-3-Clause), `reportlab` (BSD-3-Clause), `uv` (Apache-2.0/MIT). Their licenses and transitive notices apply to the installed environments.
