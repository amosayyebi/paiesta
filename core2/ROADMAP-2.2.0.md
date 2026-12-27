# Paiesta Core 2.2.0 — Unified Workspace and Model Hub

## Product direction

Paiesta 2.2.0 is a local-first, single-user release and a stepping stone toward
Paiesta 3's multi-agent, multi-user and remote access goals. Continuous learning
and measurable agent competence remain the purpose of the v2 line. The shared
Core must support future Green, EPC and Office spins without requiring divergent
copies of the model manager or UI.

## Architecture decisions

- React and TypeScript for the bilingual Workspace; Python Core serves the
  built static assets on loopback. Qt remains an optional native service console.
- Native Python conversation and inference service is the primary shell.
  External clients are optional connectors for specialist workflows; see
  [the native shell decision](NATIVE-SHELL.md).
- Additive versioned Core API operations; reuse the existing integration,
  governance, task and Mind layers. No direct filesystem access in the browser.
- The llama.cpp model presets remain authoritative during migration.
  Preserve existing data, model paths, client configuration and tool profiles.
- Distinguish file presence, integrity, dependencies, runtime fit and test evidence.
  Estimates carry uncertainty; unknown data must not become a compatibility claim.
- Keep remote access disabled until the v3 identity, authorization and isolation
  architecture is implemented. Design stable workspace, user and agent scopes.

## Milestones

| Step | Deliverable | State |
|---|---|---|
| 0 | Extract and preserve 2.1.1 baseline; document architecture | Complete |
| 1 | Workspace shell, Model Hub API and existing registry inspection | Implemented in alpha |
| 2 | Import, migration, local storage settings and registry consistency | In-place import implemented; migration and settings pending |
| 3 | Hardware assessment, curated catalog, HF discovery and quantization comparison | CPU/RAM, NVIDIA memory and repository file comparison implemented; broader fit estimates pending |
| 4 | Resumable durable downloads, file verification and companion dependencies | Single-worker queue implemented; automatic dependency selection pending |
| 5 | Validated GGUF vision, runtime controls and model-specific context | CPU runtime verified; adjustable context, accelerator device discovery, GPU offload selection, projector pairing and native image submission implemented. Real GPU and vision tests pending |
| 6 | Chat, Connectors, Agents, Tasks, Modules and Mind approval workflows | Native and optional OpenCode text chat, persistent history, connector installers, governed MCP tool use within Chat, explicit tool-result handoff, Mind learning switch and proposal review implemented |
| 7 | Local benchmarks, roles and measurable agent learning improvements | Four native assistant roles, repeatable 12-case local text benchmark and persistent case-level scores implemented; baseline measured. Score summaries enter Chronicle when learning is enabled. Original 30-task suite comparison and improvement evidence pending |
| 8 | Windows and Linux packaging, rollback, translations and regression gates | Windows source regression checks passed, Linux preview launcher added. Clean installs, rollback rehearsal against a representative installation and complete translation remain release gates |

## Release gates

The release must support migration without data loss; offline installed-model
management; live hardware and compatibility evidence; safe recovery after
download interruption; verified text, vision and tool-capable model tests;
responsive English/Persian UI; and actual clean installations on Windows and
Linux. Re-run the existing self-tests and 30-task agent benchmark against the
same model/hardware baseline, recording skips and failures. Mind proposals
continue to require human approval. No v3 multi-user or cloud claims.

## Alpha preview

From the extracted development tree:

```powershell
cd workspace
npm.cmd ci
npm.cmd run build
cd ../payload/core
.\OPEN-WORKSPACE.ps1 -Port 18892 -Preview
```

Open http://127.0.0.1:18892/ in a browser. In a separate terminal from
`payload/core`, run `.\OPEN-WORKSPACE.ps1 -Preview -PrintToken` and enter the
local token. The preview reads the template presets; it does not download or
start any model. The existing Qt launcher remains available unchanged.

For a real installation, build before running the existing installer. The
installer copies the production assets under `payload/core/workspace-ui`.

On Linux, after provisioning a compatible Python environment and llama.cpp
runtime, launch the same built Workspace with `sh OPEN-WORKSPACE.sh --preview --port 18892`
from `payload/core`. Use `sh OPEN-WORKSPACE.sh --preview --print-token` to retrieve
its token. The Linux launcher is not a full Linux installer.

## Alpha validation record

- Production React/TypeScript build completed successfully.
- Seven Workspace tests passed, including HTTP authentication, asset serving,
  model registry integrity states, in-place import, catalog caching, and
  verified download recovery using synthetic files.
- All five existing model-folder and all fifteen installer tests passed.
- The compiled Workspace was opened in the local browser and rendered.
- Alpha 2 native chat tests passed against an isolated streaming HTTP
  inference fixture, including persistent Persian text, follow-up context,
  cancellation, interruption recovery, API authorization and external process
  preservation. Real GGUF inference is still unverified.
- Native Bonsai 2B Q2_0 inference was confirmed on the Windows CPU runtime.
- December 26, 2026: the local `paiesta-local-text-v1` suite scored 8/12 with
  Bonsai 2B Q2_0, CPU, 4096-token context. All twelve cases completed in
  approximately 11 seconds; four strict-answer cases failed. This suite is not
  the catalog's historical 30-task agent benchmark and its scores are not
  comparable. See Agents → Local model benchmark for the case-level results.
- A second run returned the same 8/12 score, retained both run records and
  added one confirmed Chronicle episode with learning enabled.
- 35 regression tests passed (native chat, Workspace, installers, model folder
  and model import), plus the existing MCP module controller checks. Image
  request formatting and role persistence were tested with a local HTTP fixture.
- The installed CPU runtime reports no accelerator devices and no registered
  model has a valid vision projector. Physical GPU offload, visual interpretation,
  actual multi-gigabyte downloads, measurable learning improvement, full
  translation and clean Linux installation remain unverified.
- This is a development milestone, not the 2.2.0 stable release.
