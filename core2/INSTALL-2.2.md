# Paiesta Core 2.2.0 — local installation

This release derives from the Stage 8 local Workspace. It is single-user and
runs one local assistant at a time. Its interface runs on loopback only;
there is no remote web access, multi-user server, coordinated multi-agent
service, cloud account or mobile application.

## Windows x64

Verify the ZIP SHA-256 against the release checksum and extract it. Install
Python 3.12 or newer if missing, then run `INSTALL-LOCAL.bat` (or
`INSTALL-LOCAL.ps1`). The default installation is `~/Paiesta-2.2`.

## Linux x64 or ARM64

Verify and extract the TAR.GZ. On Ubuntu 24.04 or compatible Debian-family
systems, run `sh INSTALL-LOCAL.sh --root "$HOME/Paiesta-2.2"`.
The installer provisions the CPU runtime, Python dependencies, and a verified
Bonsai 2B GGUF model (about 547 MB). Use `--skip-model` (`-SkipModel` on Windows)
to manage models separately. Internet access and Python 3.12+ are required.

## Use the local Workspace

From the installed root, run `OPEN-WORKSPACE.ps1` on Windows or
`sh OPEN-WORKSPACE.sh` on Linux. Open `http://127.0.0.1:8892/` on the same machine.
In a separate terminal run the same launcher with `-PrintToken` (Windows) or
`--print-token` (Linux), then enter the local token. Select `bonsai-2-2b` in
Chat and start the model. Use Model Hub for other compatible GGUF models.

Install alongside an existing version; the installer refuses to overwrite a
completed installation. Keep the old installation and backups. Import model
files through Model Hub. The legacy Windows installer is retained as source
for optional legacy components; the cross-platform installer is recommended.
Microsoft Office COM features are Windows-only; OCR, SearXNG, GPU drivers and
external independent clients require separate setup. Physical GPU, vision and
optional integrations need additional testing.
