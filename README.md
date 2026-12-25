# Paiesta — Persistent AI of ESTA

**Paiesta** is a local-first, modular AI-agent framework initiated by **ESTA**, an Iranian knowledge-based company working across clean and renewable energy, engineering, design, and construction.

Paiesta is being developed to bring practical AI agents into engineering organizations and EPC environments: working with technical documents, supporting project workflows, connecting to approved tools and systems, and gradually extending into broader enterprise operations.

> **Project commitment:** Paiesta and its domain-specific spins remain free to use, and their source stays publicly available. No commercial edition of Paiesta is planned.

🌐 **Website:** [paiesta.com](https://paiesta.com)  
🏢 **ESTA:** [etsaco.ir](https://etsaco.ir)  
💻 **Repository:** [github.com/amosayyebi/paiesta](https://github.com/amosayyebi/paiesta)


## The core of version 2: a system that learns and improves itself

**Paiesta Core v2 is built around continuous learning, growth and
self-development.** This is the main feature of the version 2 line, not an
add-on: Paiesta remembers what it does, turns repeated successful work into
reusable skills, reflects on its own performance, and proposes changes to its
own instructions and skills — always with human approval, never silently. From
v2 onward, a Paiesta release is expected to make the agent *measurably better at
using its own infrastructure*, not only to add features.

---

## One framework, multiple domain spins

Paiesta is designed as a shared foundation with specialized versions—known as **spins**—for different industries and work environments. Each spin can add its own domain tools, interfaces, integrations, and workflows while reusing the common foundation.

| Spin / branch | Purpose | Status |
|---|---|---|
| **Paiesta Core** · [`core`](https://github.com/amosayyebi/paiesta/tree/Paiesta-core) | General local AI-agent foundation: agent runtime, Control Center, MCP tools, document workflows, QAD memory, search, and scheduling | [v2.1.1 stable](https://github.com/amosayyebi/paiesta/releases/tag/v2.1.1) · [v2.1.0 previous](https://github.com/amosayyebi/paiesta/releases/tag/v2.1.0) |
| **Paiesta Green** | Intelligent management of industrial greenhouses, including sensor monitoring and smart control of actuators and greenhouse control systems | Planned |
| **Paiesta EPC** | Engineering and EPC workflows: technical knowledge, project documents, reports, correspondence, and execution follow-up | Product direction |
| **Paiesta Office** | General company operations: correspondence, archives, website operations, and planned finance, accounting, and tax assistance | Product direction |

The names above describe the intended product family. A branch or spin should be treated as available only when its own source, documentation, release notes, and licensing are published.

## Releases

### Stable release: Paiesta Core v2.1.1

**Paiesta Core v2.1.1** is the current stable release. It is a Control Center
deployment fix on top of 2.1.0: the installed Control Center is now the Qt 6
Control Center instead of the legacy WinForms one.

- Release page: [github.com/amosayyebi/paiesta/releases/tag/v2.1.1](https://github.com/amosayyebi/paiesta/releases/tag/v2.1.1)
- Release package (ZIP, includes Qt 6 Control Center): [paiesta-2.1.1-release.zip](https://github.com/amosayyebi/paiesta/releases/download/v2.1.1/paiesta-2.1.1-release.zip)
- Checksums: [paiesta-2.1.1-release.zip.sha256](https://github.com/amosayyebi/paiesta/releases/download/v2.1.1/paiesta-2.1.1-release.zip.sha256)
- Source archive (ZIP): [paiesta-2.1.1.zip](https://github.com/amosayyebi/paiesta/archive/refs/tags/v2.1.1.zip)
- Source branch: [`Paiesta-core`](https://github.com/amosayyebi/paiesta/tree/Paiesta-core)
- Installation and requirements: see the [`Paiesta-core` README](https://github.com/amosayyebi/paiesta/blob/Paiesta-core/README.md)

Highlights of 2.1.1:

- The installer now deploys the Qt 6 Control Center (`qt-control\paiesta-control.exe`, its Qt DLLs and plugins) into the install root instead of leaving it only in the package.
- `OPEN-CONTROL.vbs` (and the desktop shortcut) launches `qt-control\paiesta-control.exe --root <root>`; the WinForms Control Center is the fallback only when the exe is missing.
- The WinForms fallback window title reads the installed `VERSION` instead of the hard-coded "Paiesta Core 0.1".

### Previous stable release: Paiesta Core v2.1.0

**Paiesta Core v2.1.0** is the previous stable release. It is a model-experience
release on top of 2.0.2: Bonsai 2 is now the default and recommended model,
local GGUF files can be dropped into a folder that Paiesta scans on every
start, and a fresh-machine installer failure is fixed.

- Release page: [github.com/amosayyebi/paiesta/releases/tag/v2.1.0](https://github.com/amosayyebi/paiesta/releases/tag/v2.1.0)
- Release package (ZIP, includes Qt 6 Control Center): [paiesta-2.1.0-release.zip](https://github.com/amosayyebi/paiesta/releases/download/v2.1.0/paiesta-2.1.0-release.zip)
- Checksums: [paiesta-2.1.0-release.zip.sha256](https://github.com/amosayyebi/paiesta/releases/download/v2.1.0/paiesta-2.1.0-release.zip.sha256)
- Source archive (ZIP): [paiesta-2.1.0.zip](https://github.com/amosayyebi/paiesta/archive/refs/tags/v2.1.0.zip)
- Source branch: [`Paiesta-core`](https://github.com/amosayyebi/paiesta/tree/Paiesta-core)
- Installation and requirements: see the [`Paiesta-core` README](https://github.com/amosayyebi/paiesta/blob/Paiesta-core/README.md)

Highlights of 2.1.0:

- Bonsai 2 is the default and recommended model: `Ternary-Bonsai-2-4B-Q2_0` (24/30, 80% in the agent benchmark) replaces `Qwen3-4B-Instruct-2507` as the shipped default, and hardware recommendations offer Bonsai 2 2B/4B/9B instead of DeepSeek-R1 / Qwen2.5.
- A local model folder: drop GGUF files into `models/inbox` and Paiesta registers them on every start (installer launcher, `llama-start.bat`, the Control Center **Scan model folder** button and the Core API `scan-folder`), attaching a matching `mmproj` when present.
- Installer fix: the database migration runs in the MCP virtual environment, so a fresh install no longer fails with `No module named 'mcp.server'`.
- Gemma 4 and Bonsai 2 / 2.5 entries in the model compatibility registry on the standard bundled `llama-server`.

### Earlier stable release: Paiesta Core v2.0.2

**Paiesta Core v2.0.2** is the previous stable release. It is a focused
shell-connection release on top of 2.0.1: it fixes how a client shell (OpenCode,
OpenClaw) connects to the Paiesta kernel and records the agent-level benchmark
split by shell.

- Release page: [github.com/amosayyebi/paiesta/releases/tag/v2.0.2](https://github.com/amosayyebi/paiesta/releases/tag/v2.0.2)
- Release package (ZIP, includes Qt 6 Control Center): [paiesta-2.0.2-release.zip](https://github.com/amosayyebi/paiesta/releases/download/v2.0.2/paiesta-2.0.2-release.zip)
- Checksums: [paiesta-2.0.2-release.zip.sha256](https://github.com/amosayyebi/paiesta/releases/download/v2.0.2/paiesta-2.0.2-release.zip.sha256)
- Source archive (ZIP): [paiesta-2.0.2.zip](https://github.com/amosayyebi/paiesta/archive/refs/tags/v2.0.2.zip)
- Source branch: [`Paiesta-core`](https://github.com/amosayyebi/paiesta/tree/Paiesta-core)
- Installation and requirements: see the [`Paiesta-core` README](https://github.com/amosayyebi/paiesta/blob/Paiesta-core/README.md)

Highlights of 2.0.2:

- Code Mode off for every Paiesta MCP server in the shipped `opencode.json`, so a client shell sees Paiesta's tools directly.
- A `shell` session profile (42 tools, ~6,250 est tokens) applied by the shipped config and installer, without the 11 Mizito registry tools.
- A tool-capable default model (`Qwen3-4B-Instruct-2507`), and the installer switches to a tool-capable model whenever one is available.
- The module catalog is rebuilt so its digest matches `mcp/*.py` and the session profile is actually applied.
- `CHECK-OPENCODE.ps1` and self-test SVC-05 verify the shell connection.
- Agent-level benchmark split by shell: OpenClaw 4/5 on 2.0.2 vs 1/5 on 2.0.1 with the same model; OpenCode MEM-03 1/1 on both. See [`AGENT-BENCHMARK.md`](AGENT-BENCHMARK.md).

### Earlier stable release: Paiesta Core v2.0.1

**Paiesta Core v2.0.1** is the previous stable release. It keeps the 2.0.0
feature set and makes Paiesta's tools easier for a local agent to use, with
measured agent-level benchmark gains.

- Release page: [github.com/amosayyebi/paiesta/releases/tag/v2.0.1](https://github.com/amosayyebi/paiesta/releases/tag/v2.0.1)
- Release package (ZIP, includes Qt 6 Control Center): [paiesta-2.0.1-release.zip](https://github.com/amosayyebi/paiesta/releases/download/v2.0.1/paiesta-2.0.1-release.zip)
- Checksums: [paiesta-2.0.1-release.zip.sha256](https://github.com/amosayyebi/paiesta/releases/download/v2.0.1/paiesta-2.0.1-release.zip.sha256)
- Source archive (ZIP): [paiesta-2.0.1.zip](https://github.com/amosayyebi/paiesta/archive/refs/tags/v2.0.1.zip)
- Source branch: [`Paiesta-core`](https://github.com/amosayyebi/paiesta/tree/Paiesta-core)
- Installation and requirements: see the [`Paiesta-core` README](https://github.com/amosayyebi/paiesta/blob/Paiesta-core/README.md)

Highlights of 2.0.1:

- Session tool profiles add `verify_docx` and `python_version` to the default profiles, so the agent can verify a Word document and read the runtime Python version.
- Per-profile `max_est_tokens` budgets, enforced by the catalog self-tests.
- Consolidated `payload/core/AGENTS.md` and consistent "Paiesta" branding.
- Agent-level benchmark improved on every tested model (89/150 vs 70/150); see [`AGENT-BENCHMARK.md`](AGENT-BENCHMARK.md).

### Earlier stable release: Paiesta Core v2.0.0

**Paiesta Core v2.0.0** remains available as an earlier stable release.

- Release page: [github.com/amosayyebi/paiesta/releases/tag/v2.0.0](https://github.com/amosayyebi/paiesta/releases/tag/v2.0.0)
- Release package (ZIP, includes Qt 6 Control Center): [paiesta-2.0.0-release.zip](https://github.com/amosayyebi/paiesta/releases/download/v2.0.0/paiesta-2.0.0-release.zip)
- Checksums: [paiesta-2.0.0-release.zip.sha256](https://github.com/amosayyebi/paiesta/releases/download/v2.0.0/paiesta-2.0.0-release.zip.sha256)
- Source archive (ZIP): [paiesta-2.0.0.zip](https://github.com/amosayyebi/paiesta/archive/refs/tags/v2.0.0.zip)
- Source branch: [`Paiesta-core`](https://github.com/amosayyebi/paiesta/tree/Paiesta-core)
- Installation and requirements: see the [`Paiesta-core` README](https://github.com/amosayyebi/paiesta/blob/Paiesta-core/README.md)

Highlights of 2.0.0:

- Paiesta Mind: three-layer memory (Chronicle, QAD, Skillbook), offline consolidation, learned skills with a regression gate, bounded recall and a Mind tab in the Qt 6 Control Center.
- Client-neutral Core with a versioned integration contract, loopback-only Core API and replaceable client adapters.
- Tool governance: verification, idempotency, approval gates, cancellation, bounded retry and audit/metrics.
- Durable task worker with lease, heartbeat, resume and stale-lease reclaim; bounded context assembly and the `agent` tool profile.
- Gemma 4 and Bonsai 2 / 2.5 support through the model compatibility registry, plus vision (mmproj) download and enable/disable controls in model settings.
- Voluntary Diagnostics self-test with packaged test plan and reference results.

### Earlier stable release: Paiesta Core v1.0.0

**Paiesta Core v1.0.0** remains available as an earlier release and recovery route.

- Release page: [github.com/amosayyebi/paiesta/releases/tag/v1.0.0](https://github.com/amosayyebi/paiesta/releases/tag/v1.0.0)
- Release package (ZIP, includes Qt 6 Control Center): [paiesta-1.0.0-release.zip](https://github.com/amosayyebi/paiesta/releases/download/v1.0.0/paiesta-1.0.0-release.zip)
- Source archive (ZIP): [paiesta-1.0.0.zip](https://github.com/amosayyebi/paiesta/archive/refs/tags/v1.0.0.zip)

### Archived pre-release: Paiesta Core v2.0.0-beta.1

**Paiesta Core 2.0.0-beta.1** is kept for reference only; use stable v2.0.0 for everyday work.

- Release page: [github.com/amosayyebi/paiesta/releases/tag/v2.0.0-beta.1](https://github.com/amosayyebi/paiesta/releases/tag/v2.0.0-beta.1)
- Source branch: [`Paiesta-core-beta`](https://github.com/amosayyebi/paiesta/tree/Paiesta-core-beta) (kept for the next beta iteration)

## Test results

Real, honest self-test results from Paiesta installations are published in [`TEST-RESULTS.md`](TEST-RESULTS.md). The latest run (Paiesta Core 2.1.1, standard mode, 2026-12-25 UTC) passed 25 of 28 self-test checks with 0 failures and 3 skips on a Windows 11 reference machine (Intel i3-1305U, 7.7 GiB RAM, CPU backend) — 100% of runnable checks, with no regression against 2.1.0. The self-test measures machine and package health; the agent-level benchmark below measures how well a model actually uses Paiesta's tools.

- Full report and per-check details: [`TEST-RESULTS.md`](TEST-RESULTS.md)
- Raw `paiesta-selftest/1` JSON reports: [`test-results/`](test-results/)
- New reports are added by running `python test-results/update_results.py`, which regenerates the report from the JSON.

### Agent-level benchmark

Agent-level benchmark results — how well a local model actually uses Paiesta's tools — are published in [`AGENT-BENCHMARK.md`](AGENT-BENCHMARK.md). The 2.0.1 run (30 tasks, `tasks-v2.3.json`) passed 24/30 with Ternary-Bonsai-2-4B-Q2_0, 21/30 with Qwen3-1.7B-Q5_K_M, 15/30 with Ternary-Bonsai-2-2B-Q2_0, 15/30 with Gemma 4 E2B Q3_K_S and 14/30 with Qwen3-4B-Instruct-2507 Q3_K_S — 89/150 overall against 70/150 on 2.0.0 (+19, +12.7 pp). Every model improved once the default profiles exposed `verify_docx` and `python_version`. On the 2.0.2 shell-connection release the direct 30-task benchmark is unchanged, and the same 5-task subset run through real client shells with the same model went from 1/5 to 4/5 on OpenClaw (OpenCode MEM-03 1/1 on both). Paiesta Core 2.1.0 makes that best-scoring model (Bonsai 2 4B) the shipped default; the direct benchmark is unchanged from 2.0.1.

- Method, task suite and harness: [`agent-benchmark/README.md`](agent-benchmark/README.md)
- The same suite is also run through real client shells (`OpenCode`, `OpenClaw`) and recorded split by shell, so the effect of the client's own tool surface is visible.
- Raw `paiesta-v2-agent-benchmark/1` JSON reports: [`agent-benchmark/runs/`](agent-benchmark/runs/)
- New results are added by running `python agent-benchmark/update_results.py --version <version> report.json ...`, which regenerates `AGENT-BENCHMARK.md` from the JSON.

## What Paiesta is being built to do

- Run AI-agent workflows with a local-first approach and replaceable language models.
- Work with engineering and administrative documents.
- Connect models to explicit tools and controlled workflows.
- Support project-oriented and EPC work.
- Provide a foundation for industrial integrations, including sensors and actuators in future domain spins.
- Expand into enterprise administration, correspondence, website management, document archiving, and finance-related assistance as modules mature.

Capabilities vary by spin and release. Do not assume that a roadmap item is already implemented or production-ready.

## Continuous learning and self-development

Continuous learning is the flagship capability of Paiesta Core v2. It is
local-first and fully inspectable, and it never changes Paiesta's own code,
`AGENTS.md` or `opencode.json` without the user approving the change.

- **Persistent memory (three layers).** Chronicle (episodic, append-only), QAD
  (durable facts with supersede history) and Skillbook (procedural skills) are
  stored locally in SQLite, so what Paiesta learned survives restarts.
- **Skills with a regression gate.** When a procedure succeeds repeatedly it
  becomes a reusable skill; a skill is activated only if it passes a regression
  check (100% pass, fewer steps or tokens, and no permission violation).
- **Offline consolidation ("sleep").** While idle, Paiesta turns episodes into
  memories and lessons, archives low-value memories and keeps recall bounded.
- **Reflection and proposals.** A competence map built from real skill runs
  produces proposals — including changes to Paiesta's own instructions and
  skills. Proposals are never applied automatically: the user approves or
  rejects each one, and approved overrides are versioned and reversible.
- **Growth is measured, not claimed.** The agent-level benchmark in
  [`AGENT-BENCHMARK.md`](AGENT-BENCHMARK.md) tracks how well local models
  actually use Paiesta's tools, so each release's progress is verifiable.

Paiesta Mind (the memory, skill and reflection engine) landed in v2 with
`2.0.0-beta.1` and is the reason the v2 line exists.

## Architecture direction

```text
                    Paiesta ecosystem
                           |
                 Shared Paiesta Core
                           |
       +-------------------+-------------------+
       |                   |                   |
   Agent runtime       Memory & tools      Control layer
       |                   |                   |
       +-------------------+-------------------+
                           |
             Domain-specific Paiesta spins
                           |
       +-----------+-----------+-----------+-----------+
       |           |           |           |           |
      Core       Green        EPC        Office     Future spins
```

The model is replaceable: Paiesta's product behavior should not depend on one specific model vendor or model family.

## Open source and sustainability

The long-term commitment is that the framework and its spins remain free to use, with their source publicly available. Individuals and organizations may use, modify and extend Paiesta for their own internal operations without paying the project owner. Selling a modified edition as a product or offering it to customers as a paid service is not permitted. Attribution to Paiesta (https://paiesta.com) must be retained wherever redistribution is allowed. No commercial edition of the software is planned.

**Licensing and release note:** Paiesta Core v2.1.1 (stable) is source-available; v2.1.0 remains the previous release and v2.0.0-beta.1 is archived. Paiesta-owned code is licensed under PolyForm Internal Use 1.0.0; third-party components retain their own terms. Web search connects to a native SearXNG deployment and does not require Docker. Clean Windows installation was validated in the release sandbox; Persian OCR on real scans remains pending validation.

## Development and contribution

Paiesta is an evolving project. Before using or contributing to a particular spin:

1. Read that branch's README and release notes.
2. Check its publication and security status.
3. Review its license and third-party notices.
4. Use only versions explicitly marked for public release.

For questions about installation, support, integration, or customization, contact the project through the [ESTA website](https://etsaco.ir).

---

**Paiesta — Persistent AI of ESTA**  
*Local intelligence for engineering, energy, and industry.*
