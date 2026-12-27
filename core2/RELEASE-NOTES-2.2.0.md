# Paiesta Core 2.2.0 — standalone local release

Recovered from the Stage 8 development tree before the collaboration work in
3.0.0. The local React Workspace provides independent native chat, Model Hub,
hardware estimates, verified/resumable downloads, model import, selectable
single-assistant roles, local benchmarks, MCP resource management, tasks and
Mind learning with review. Optional external clients run separately.

The new Windows and Linux online installers provision Python dependencies,
the SHA-256-verified llama.cpp CPU runtime and default Bonsai 2B model. There
is no coordinated multi-agent execution, multi-user authentication, cloud
service, remote web access or mobile frontend. The local UI uses a loopback
API and a local bearer token. Install beside an earlier installation; the
installer refuses to overwrite completed installations.

Validation on Windows: production Workspace build, 40 automated tests (7
native chat, 3 Resource/Mind, 15 installer, 5 model-folder, 1 import, 9
Workspace), module controller checks, clean dependency/runtime provisioning,
and three actual CPU generation turns with a verified local Bonsai model.
Linux qualification on Ubuntu 24.04 x64 passed clean runtime and dependency
provisioning (model download skipped), followed by 19 native chat, Workspace
and Resource/Mind tests. Linux model inference and ARM64 have not been tested.
Physical GPU and vision inference, optional external integrations and complete
translation are outside the qualified configuration. Linux does not offer
Windows Office COM or the Windows Qt console.

See the [installation guide](https://github.com/amosayyebi/paiesta/blob/Paiesta-core/core2/INSTALL-2.2.md).
Download the Windows ZIP or Linux TAR.GZ below, extract it, and run the
platform-specific INSTALL-LOCAL script. Downloads require internet access.
