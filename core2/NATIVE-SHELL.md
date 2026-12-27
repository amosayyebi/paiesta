# Paiesta's native shell

## Decision

Workspace is the first-party user interface, and Python Core owns conversation
state, inference requests and the eventual governed agent runtime. OpenCode and
OpenClaw remain optional adapters for their specialist workflows. They are not
required to run native text chat or import local models.

    Browser (compiled React Workspace)
      -> loopback Core API (Python, bearer token)
        -> native conversation service (SQLite)
          -> one local llama.cpp inference endpoint

No Node.js process, external shell, or extra inference engine is started for
normal operation. The native implementation uses Python's standard library.
An existing compatible local llama.cpp instance can serve Workspace too. Actual
memory and performance gains versus other shells still need measurement.

## Running it

The normal installed launcher is `payload/core/OPEN-WORKSPACE.ps1`.
The development preview uses `-Preview -Port 18892`, with inference isolated on
port 19931. Use `-RuntimePort 9931` only when intentionally sharing an existing
local inference engine. Enter the corresponding Core API token in Workspace.

Choose Chat, select a running model, and send a message. Alternatively import an
installed GGUF in Model Hub and select Start model from Chat once the local
llama.cpp executable is installed. Core launches CPU inference with a bounded
context for the initial native milestone; accelerated runtime configuration
is a subsequent milestone. An occupied inference port is not replaced, and
Stop runtime affects only a process started by this Core process.

Conversation records are stored locally in the data directory
(`native-chat.sqlite`). The preview uses `data/preview`. New conversations,
model selection, streaming output, cancellation and recovery from interrupted
generation are supported. Conversation text is separate from Paiesta Mind:
chat history is not currently ingested as durable semantic memory.

## API

- GET /v1/chat/runtime — available local model IDs and owned runtime status.
- POST /v1/chat/runtime/start or /stop — explicit owned runtime controls.
- GET or POST /v1/chat/conversations — list or create.
- GET /v1/chat/conversations/{id} — conversation and current reply state.
- POST /v1/chat/conversations/{id}/send or /cancel — bounded text generation.

The browser polls the current reply only while generation is active. The
backend consumes the inference server's streaming response and persists the
reply at bounded intervals. Only one generation is permitted at a time.
The initial implementation does not execute model-generated tools or commands.

## Optional connector installation

In Workspace, open Connectors and choose Install OpenCode or Install OpenClaw.
The user confirms the pinned npm package, and Core installs it to its own data
directory, with an installation log and progress status. Node.js with npm is a
prerequisite; npm checks the package engine requirements. No global installation,
automatic agent launch, existing MCP configuration change or automatic setup is
performed. A system CLI already on PATH is detected separately. Configuration,
MCP access from external clients and agent session integration with Workspace
remain subsequent gates. The Connectors page can verify the installed local CLI
version. OpenCode 1.19.6 was installed and verified in the Windows preview.

## Native chat

Paiesta Chat sends all messages directly to the local inference runtime.
Existing conversations, including those previously created with OpenCode,
retain their history and continue through native inference. OpenCode and
OpenClaw are optional standalone clients in Connectors. MCP tools remain
explicitly selectable through the Core gateway.

## User-directed MCP tools

The Modules page now opens a Core tool session and discovers tools from the
existing memory-documents profile. Users explicitly choose a tool, enter its
arguments and run it. Core records and verifies operations; requested writes
must be reviewed and approved before execution. The Windows preview uses the
existing isolated `.venv-mcp1` requirements. A live `python_version` call and
the write approval gate were verified through the authenticated Core API.
Chat now embeds the same governed tool runner. Successful results can be copied
into the conversation draft by the user; they are never sent automatically.

The native assistant offers General, Writer, Analyst and Tutor roles. These are
fixed conversation instructions, with the selected role stored alongside the
conversation. They do not start background agents or grant permissions.

The Agents page runs a fixed 12-case text benchmark against the currently
running Paiesta-owned model. It stores per-case answers, scores and durations in
`data/local-benchmarks.json` and can cancel an ongoing run. Chat and benchmarks
share the single inference slot. Completed scores enter Mind's Chronicle when
learning is enabled, without automatically applying any improvement proposal.

Chat supports CPU operation by default and GPU offload when the installed
runtime lists accelerator devices. Context is bounded by the registered model
preset. Vision requires a registered GGUF projector and an explicitly started
vision runtime. PNG/JPEG attachments of up to 1 MB are used for one reply; only
the fact that an image was attached is stored in chat history.

## Windows reference smoke test

On the development machine, the pinned llama.cpp CPU runtime (build b12708)
loaded the verified Bonsai 2B Q2_0 model (521 MiB on disk) in 3.6 seconds.
The isolated native conversation returned `READY` in 5.2 seconds. The preview
Core process had a working set of approximately 34 MiB with no model running.
These are one-machine observations, independent of browser and inference memory,
not comparative benchmarks.

## Next gates

- Repeat real model inference on reference Windows and Linux machines using
  `python SMOKE-NATIVE-CHAT.py <installed-model-id>` (isolated temporary chat and port).
- Verify physical GPU offload and real vision inference on compatible hardware
  and registered model/projector pairs.
- Re-run the historical 30-task agent benchmark on its reference setup and
  compare learning outcomes using the same evaluation protocol.
- Carry stable user, workspace, agent and conversation scopes into Paiesta 3;
  the current single-user identifiers are not an authorization boundary.
