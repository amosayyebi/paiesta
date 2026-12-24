---
name: Office Documents
description: Create, read, convert and verify real Word DOCX, Excel XLSX, PowerPoint PPTX and PDF artifacts in Paiesta; use for any request to make an Office file.
---
# Office documents — create, verify, then deliver

Use the `office-documents` MCP for structured documents. Never use a generic text writer to create Office/PDF extensions.

## Word
1. Convert the user's content into a clear title/paragraph/heading structure without dropping material.
2. Call `create_docx` with a `.docx` path under `outputs/`; for Persian use `rtl=true`.
3. Mandatory next call: `verify_docx` on the same path. `read_docx` is not a substitute for `verify_docx` - it only extracts text. Do not stop after `create_docx` and do not report success before `verify_docx` returns ok.
4. If verification fails, the task failed; report the error. If `verify_docx` is not in the current tool list, say that verification could not be run.
5. Use `read_docx` only when content fidelity needs confirmation, after `verify_docx`.
6. Report the actual tool-returned path and verification result. Do not equate package validity with visual perfection in Microsoft Word.

## Excel
Use `create_xlsx`; preserve numeric types. Then call `read_xlsx` on the same path to read the rows back - do not stop after `create_xlsx`. Do not claim formulas were calculated merely because they were stored.

## PowerPoint
Use `create_pptx`, then `read_pptx` to verify textual content. The current tool is basic title/body generation; do not claim complex design features that were not created.

## PDF
For Persian formatted PDF, create and verify DOCX first, then use `docx_to_pdf` and verify with `read_pdf`. The basic `create_pdf` is for simple Latin text only. Scanned PDFs may require OCR and cannot be treated as extracted text if OCR was not performed.

Read `references/quality-gates.md` before complex artifact work.
