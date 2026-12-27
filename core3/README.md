# Paiesta 3.0.0 — Collaboration preview

Paiesta 3 introduces authenticated multi-user workspaces and several native
assistant roles that collaborate through an operator-managed local model.
It is a development preview of 3.0.0, with the existing 2.2.0 local architecture
kept separately for local tools, model management and Mind.

For a new installation or an in-place upgrade from an older full-source
installation, see [Installation and updates](UPDATE-GUIDE.md) before extracting
anything over an existing Paiesta directory.

## Windows

Extract the ZIP, install Python 3.10 or later, and open PowerShell in the
extracted directory:

```powershell
.\START-PAIESTA.ps1
```

The first run asks for your username and a new password. Open
`http://127.0.0.1:18893/` in your browser and sign in. An account receives a
private workspace by default. Additional users are created locally:

```powershell
.\START-PAIESTA.ps1 -CreateAccount colleague
```

Use the Members page to add an existing account to a workspace you own.
Select one or more agents in Chat; the chosen agents respond in order.

The Mind page stores account-specific notes within the selected workspace.
Relevant notes can be recalled in a one-member workspace. A shared workspace
does not use private notes for generation; inviting someone shares the existing
conversation history. Mobile clients benefit from the same server-side recall.

If an inference service is not already available on loopback port 19933,
start the model using your installed llama.cpp executable and GGUF file:

```powershell
.\START-PAIESTA.ps1 -LlamaServer 'C:\path\to\llama-server.exe' -Model 'C:\path\to\model.gguf'
```

You may alternatively point `-InferencePort` at a compatible local runtime.
The package does not bundle Python, model weights or inference binaries.
CPU inference is the default. An operator can supply an already-running
accelerated llama.cpp runtime.

## Linux

Extract the TAR.GZ file, install Python 3.10 or later, and run:

```sh
sh START-PAIESTA.sh
sh ADD-ACCOUNT.sh colleague
```

Start with a locally installed model using
`sh START-PAIESTA.sh --llama-server /path/to/llama-server --gguf /path/to/model.gguf`.
Both archives contain the compiled browser UI and Python application; Node.js
is only needed to rebuild the UI from source.

## Local Core compatibility

The separate `local-core` directory contains the preserved Paiesta 2.2.0
local-mode source and built Workspace. It retains the existing Model Hub,
native Chat, optional Connectors, user-directed MCP tool gateway and Mind UI.
Chat uses native inference exclusively; external clients operate separately.
The local tool gateway reuses warm MCP connections within memory limits and
reports lifecycle counters in Diagnostics. Native Chat recalls existing Mind
memories while learning is enabled. Agents offers a text-only comparison of
baseline inference against a selected Skillbook candidate, without automatic
activation. See [Resource and Mind design](local-core/RESOURCE-MIND.md).
Use its platform-specific Workspace launcher after configuring local
dependencies, models and optional MCP environments. It binds to loopback
and uses its own data directory. The collaboration service does not
expose local-mode tool privileges, model installation, files or memory.
Do not copy existing private local Core data into the shared database.

## Cloud

See [the private cloud deployment guide](deploy/README.md). Private remote
access uses the same shared service through an operator-configured HTTPS
reverse proxy. No cloud account or hosting has been provisioned.
The [Cloudflare pilot guide](deploy/CLOUDFLARE.md) describes using the existing
web interface and a private remote deployment with Cloudflare's edge services.

## Mobile

The [Paiesta Mobile client](mobile/README.md) provides a shared Android and
iPhone interface for the collaboration service: server login, workspaces,
assistant/model selection and remote chat. Generated Android and iOS projects
are in `mobile/android` and `mobile/ios`; native device builds and signing
are separate from the desktop packages.

## Validation and limits

- Passwords are salted and hashed; sessions are expiring bearer tokens.
- Workspace membership is checked on every shared read and operation, and only
  the owner can change membership. Log out revokes the current session.
- The four agents run a bounded, user-selected text conversation. They do not
  run tools, shell commands, or background workflows in the shared service.
- Workspaces have private, durable histories; one local model generation
  occupies the shared inference slot at a time.
- Windows and Linux archives are portable application packages, not native
  installers. A live Linux and cloud installation still need verification.

Run development tests with `python -m unittest discover -s tests -v`.
Build the browser app with `npm ci` and `npm run build` inside `workspace`.
