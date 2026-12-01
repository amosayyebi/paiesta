# RC2.7.1 — private source candidate

Prepared 2026-12-01 for the proposed v0.1.0-beta.1 release. This commit records preparation and validation only; the full source snapshot is not yet in this branch.

## Prepared source archive

- File: Payesta-Core-RC271-GitHub-Source.zip
- SHA-256: `bafc6606b16b6fb668c64a1bef4386c5cc9b199555159139a28f7a513eed09c7`
- 1,232 files; 1,230 manifest entries (the two manifest files themselves excluded).
- Integrated RC2.6 Runtime Preview, RC2.7 file-policy patch, and RC2.7.1 path hotfix. All original patch inputs matched the base source. PyMuPDF retained.
- 34 local tests passed; 515 Python files parsed. Owner reported successful Windows component validation including nine file-policy tests (symlink test skipped) and Persian document creation.
- No user QAD or Mizito database, model weights, runtime binaries or populated credential file in the screened source archive.

## Release gates

Keep the repository private. No public release, tag, or blanket Apache-2.0 grant is authorized by this record. Original-code licensing is pending; preserve existing AGPL/MIT and other third-party terms. SearXNG/Mizito upstream revisions, independent authorization, native OpenCode permissions, Windows link/Junction and race protection, full dependency hash lock, runtime provenance and a clean Windows install remain open gates. The final integrated archive is not yet tested on a clean Windows machine. A zero-finding Python dependency audit is not proof of complete product security.

The full archive must be imported separately into develop; this document is not a substitute for source code.
