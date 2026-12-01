# Private publication status — RC2.7.1

As of 2026-12-01. The integrated source is derived from RC2.6 Runtime Preview plus the RC2.7 File Policy patch and RC2.7.1 Path Hotfix. Original patch inputs matched the base source byte-for-byte, and the final file-policy module matches the hotfix. PyMuPDF is retained. The source candidate is intended for private review on `develop`, not a public release or tag.

Validation: 6 runtime tests, 12 scheduler/network tests, 6 version/resolver tests and 10 file-policy tests pass on Linux with synthetic fixtures and mocked interfaces where applicable. Owner-reported Windows validation of the staged components: Python 3.14.10, llama.cpp build 12708, 57 core tools, QAD, Persian Word/PDF, scheduler and 9 of 10 file-policy tests (symlink skipped). The newly integrated package itself has not yet been installed on a clean Windows machine. RC2.6 dependency audit reported zero known findings for scanned packages, excluding the local SearXNG/Mizito source distributions.

Open public-release gates: exact upstream SearXNG and Mizito revisions, third-party notices and corresponding source obligations, final original-code license decision, Windows link/Junction and race protection, native OpenCode permissions, independent user authorization, full dependency hash lock, runtime advisories and provenance, and fresh Windows installation. No guarantee of complete product security. Keep the repository private; no public tag or release until these are resolved.

The repository must not contain actual user databases, credential files, model weights, runtime binaries or private test documents. Pattern-based screening is not proof of absence of secrets. Prior audit files are historical evidence, not current clearance.
