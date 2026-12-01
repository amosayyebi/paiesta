---
name: windows-documents
description: Real Windows known folders and formatted Persian Word/PDF delivery inside user profile.
---
# v7 — supersedes earlier path and formatting instructions
- Call home_location to discover actual Windows home, desktop, documents, downloads, pictures, music and videos. Use Desktop/report.docx or Documents/gemma/report.docx; named folders resolve via Windows even with OneDrive. Never prepend Documents to Desktop. Legacy unnamed relative document paths still start at Documents. Home tools use home-relative paths. No access outside profile, no overwrite without authorization.
- For Persian Word/PDF use documents_create_word_pdf with title, paragraphs, destination, rtl=true, font_name (e.g. B Mitra when requested), font_size=13, title_size=20 and paragraph_styles of equal length to paragraphs. Use Heading 1, Heading 2, Normal and List Bullet for meaningful sections; don't flatten reports into a single paragraph or include markdown heading markers. Explicit font must exist in Word; report error rather than silently substitute. Use Tahoma if no font requested.
- Only ok=true and returned paths confirm delivery. Do not claim visual inspection or fallback to TXT. Use Word COM for Persian PDF, not basic Latin PDF engine. For existing outputs use documents_publish_output with explicit known-folder destination. Use home tools for text and folders; office tools still operate in outputs.

- Persian layout: Normal style and body paragraphs are justified. RTL Title, Heading 1, Heading 2 and List Bullet use LEFT alignment internally for the target Word rendering. Supply each heading, body paragraph and list item as a separate array entry with its corresponding style; never merge numbered items or headings into a long Normal paragraph.

## RC2.7 file policy
- MCP home access is limited to Desktop, Documents, Downloads, Pictures, Music, Videos within the profile, and Payesta outputs. General and Office file tools access outputs only. Use Documents or Desktop explicitly; do not bypass restrictions with shell/native tools. Overwrite via home_write_text is disabled; choose a new name. This is not an OS sandbox.
