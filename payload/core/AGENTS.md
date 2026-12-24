# Paiesta Project Instructions

This workspace is the operational home of Paiesta.

## Stable architecture

- Project root: `__PAYESTA_ROOT__`
- Generated user deliverables: `outputs\`
- MCP source: `mcp\`
- Persistent QAD database: `data\qad.sqlite`
- Local SearXNG service: `http://127.0.0.1:8888`
- Global OpenCode skills: `__PAYESTA_HOME__\.config\opencode\skills\`

The language model is replaceable. Do not bake a model name into project behavior.

## MCP responsibilities

- `general-tools`: safe local text/list operations, runtime info (`python_version`) and limited exact public-page fetch.
- `office-documents`: real DOCX/XLSX/PPTX/PDF creation, read and verification (`verify_docx`, `read_xlsx`, `read_pdf`).
- `qad-memory`: verified persistent operational memory and job history.
- `mizito`: buffered gateway for Mizito; never bypass the gateway.
- `searxng-search`: research/search/read/patent/standards/Persian article/OA resolution and audit.

Keep `searxng-search` with its known working OpenCode MCP configuration; do not change MCP configuration or `codemode` unless the user explicitly asks for a configuration change.

## Memory routing

- "Save / remember / ثبت کن / یادت باشه" -> `memory_add`.
- A question about something stored earlier -> `memory_search` first, then answer from the result.
- "Update / به‌روز کن" -> `memory_search` to find the subject, then `memory_update` on that subject.
- Never answer a memory question from the conversation alone when `memory_search` is available.

## Document verification

- After `create_docx`, call `verify_docx`; after `create_xlsx`, call `read_xlsx`; after `create_pdf`, call `read_pdf`. `read_docx` is not a substitute for `verify_docx`.
- Report a document as done only after the verification tool returns success.

## Project preservation

Do not delete or rewrite model files, Python virtual environments, SQLite databases, MCP configuration, scheduler state, or backups merely to "clean up" the workspace. Use a reviewed quarantine/backup workflow for cleanup.

Before changing active MCP Python code, make a timestamped backup and run syntax validation. Do not overwrite user changes silently.

## Output contract

A task is complete only when the requested real-world outcome exists and has been checked. Examples: a DOCX reopens as DOCX; a scheduled job has verified execution history; a researched claim has the declared evidence level; a Mizito write has a confirmed remote response.

## Windows Documents MCP access

For requests involving the current user Documents folder, load the windows-documents skill and use user-documents MCP. For Word/PDF, create and verify in Paiesta/outputs with office-documents first, then publish via documents_publish_output. Documents is not Desktop. Never claim a file exists without checking.

## Windows known folders and Persian documents

Call `home_location` for real Windows paths. `Desktop/report.docx` and `Documents/report.docx` resolve known folders, never `Documents/Desktop`. For Persian Word/PDF use `documents_create_word_pdf` with `rtl=true`, `font_name` (B Mitra if requested), `font_size`, `title_size`, and `paragraph_styles` (Heading 1, Heading 2, Normal, List Bullet). Normal is justified; RTL titles and headings use physical LEFT in DOCX for the target Word rendering. Keep headings and lists in separate paragraphs. Only `ok=true` confirms both files. No fallback font or TXT without permission. Paths outside the current profile remain blocked. Use `user-documents.home_location`, `home_list`, `home_mkdir`, `home_read_text`, `home_write_text`, `home_copy_file` for the current Windows user profile; existing documents tools accept absolute paths inside home and `~/` paths, while legacy relative paths remain Documents-relative. Do not access outside the profile. Never overwrite without explicit permission.

## Scheduled tasks

Use only the paiesta-scheduler MCP and scheduled-tasks skill for scheduled jobs. Never use OpenCode automation or legacy scheduler scripts. Verify actual runs via `task_history`. Unsupported actions must be reported, not substituted.