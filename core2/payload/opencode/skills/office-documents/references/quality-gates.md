# Office quality gates

An artifact is deliverable only after the matching validation succeeds.

- DOCX: `.docx` extension + valid OOXML ZIP + `python-docx` reopen (`verify_docx`).
- XLSX: `.xlsx` extension + `openpyxl` reopen/read.
- PPTX: `.pptx` extension + `python-pptx` reopen/read.
- PDF: `%PDF-`/reader open + expected text where searchable.

Use a new filename if the destination exists; do not overwrite unless the tool and user intent explicitly allow it. Preserve input files.

For Persian documents, use RTL settings. If a requested font may not be installed, do not claim rendering has been visually confirmed. Complex images, tables, tracked changes, charts, or exact layout require a tool/script that actually implements them.
