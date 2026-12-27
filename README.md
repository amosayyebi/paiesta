# Paiesta — Persistent AI of ESTA

**Paiesta** is a local-first, modular AI-agent framework initiated by **ESTA**, an Iranian knowledge-based company working across clean and renewable energy, engineering, design, and construction.

Paiesta is being developed to bring practical AI agents into engineering organizations and EPC environments: working with technical documents, supporting project workflows, connecting to approved tools and systems, and gradually extending into broader enterprise operations.

> **Project commitment:** Paiesta and its domain-specific spins remain free to use, and their source stays publicly available. No commercial edition of Paiesta is planned.

🌐 **Website:** [paiesta.com](https://paiesta.com)  
🏢 **ESTA:** [etsaco.ir](https://etsaco.ir)  
💻 **Repository:** [github.com/amosayyebi/paiesta](https://github.com/amosayyebi/paiesta)

## **Paiesta Mobile — now available in preview**

Take your Paiesta workspace with you. The lightweight mobile client connects
to your own Paiesta collaboration server; models and inference run on the server.

| Platform | Get Paiesta Mobile |
|---|---|
| **Android** | [Download the installable APK](https://github.com/amosayyebi/paiesta/releases/download/v3.0.0/paiesta-3.0.0-android-debug.apk) (debug-signed preview for testing) |
| **iPhone / iPad** | [PWA server update](https://github.com/amosayyebi/paiesta/releases/download/v3.0.0/paiesta-3.0.0-pwa.zip) — open the server's `/mobile/` page in Safari, then Add to Home Screen |
| **macOS** | Use the same web app with Safari's Add to Dock on supported macOS versions |
| **Browser** | Use the collaboration Workspace from your HTTPS server |

[Mobile deployment guide](https://github.com/amosayyebi/paiesta/blob/Paiesta-core/core3/PWA-DEPLOY.md) · [Mobile source](https://github.com/amosayyebi/paiesta/tree/Paiesta-core/core3/mobile)

The Android APK was built and its debug signature verified in GitHub Actions.
The PWA build and server API checks passed. A live hosted endpoint and device
testing remain pending; configure an HTTPS collaboration server to connect.
An App Store IPA and a local macOS Core installer are not yet available.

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
| **Paiesta Core** · [`core`](https://github.com/amosayyebi/paiesta/tree/Paiesta-core) | Native Workspace, local Core, Model Hub, tools, Mind; collaboration and remote clients in v3 | [v2.2.0 stable local](https://github.com/amosayyebi/paiesta/releases/tag/v2.2.0); [v3.0.0 preview](https://github.com/amosayyebi/paiesta/releases/tag/v3.0.0) |
| **Paiesta Green** | Intelligent management of industrial greenhouses, including sensor monitoring and smart control of actuators and greenhouse control systems | Planned |
| **Paiesta EPC** | Engineering and EPC workflows: technical knowledge, project documents, reports, correspondence, and execution follow-up | Product direction |
| **Paiesta Office** | General company operations: correspondence, archives, website operations, and planned finance, accounting, and tax assistance | Product direction |

The names above describe the intended product family. A branch or spin should be treated as available only when its own source, documentation, release notes, and licensing are published.

## Releases

### Paiesta Core v2.2.0 — stable local release

The current stable edition includes native chat, a local React Workspace,
Model Hub, MCP resource management, tasks and Mind. It is a single-user,
single-assistant edition without cloud, mobile or remote web access.

- [Release notes](https://github.com/amosayyebi/paiesta/releases/tag/v2.2.0)
- [Windows installer ZIP](https://github.com/amosayyebi/paiesta/releases/download/v2.2.0/paiesta-2.2.0-windows.zip) · [Linux installer TAR.GZ](https://github.com/amosayyebi/paiesta/releases/download/v2.2.0/paiesta-2.2.0-linux.tar.gz)
- [Installation guide](https://github.com/amosayyebi/paiesta/blob/Paiesta-core/core2/INSTALL-2.2.md) · [Checksums](https://github.com/amosayyebi/paiesta/releases/download/v2.2.0/SHA256SUMS.txt) · [Source](https://github.com/amosayyebi/paiesta/tree/Paiesta-core/core2)

The online installers download dependencies, a verified CPU runtime and the
default model. Install alongside earlier releases.

### Paiesta Core v3.0.0 — collaboration preview

Version 3 provides a native React Workspace, Model Hub, optional connectors,
bounded MCP resource pooling and Mind improvements. It adds authenticated
multi-user workspaces, multiple assistant roles, remote browser and mobile
clients, private HTTPS deployment guidance, and an installer-led upgrade path
that preserves existing data and models.

- [Release and release notes](https://github.com/amosayyebi/paiesta/releases/tag/v3.0.0)
- [Windows package](https://github.com/amosayyebi/paiesta/releases/download/v3.0.0/paiesta-3.0.0-preview-windows.zip) · [Linux package](https://github.com/amosayyebi/paiesta/releases/download/v3.0.0/paiesta-3.0.0-preview-linux.tar.gz)
- **[Paiesta Mobile Android APK](https://github.com/amosayyebi/paiesta/releases/download/v3.0.0/paiesta-3.0.0-android-debug.apk)** · **[iPhone and Mac PWA update](https://github.com/amosayyebi/paiesta/releases/download/v3.0.0/paiesta-3.0.0-pwa.zip)**
- [Android and iOS source archive](https://github.com/amosayyebi/paiesta/releases/download/v3.0.0/paiesta-mobile-3.0.0-source.zip)
- [Checksums](https://github.com/amosayyebi/paiesta/releases/download/v3.0.0/SHA256SUMS.txt) · [Update guide](https://github.com/amosayyebi/paiesta/blob/Paiesta-core/core3/UPDATE-GUIDE.md)
- [Source, installation and validation](https://github.com/amosayyebi/paiesta/tree/Paiesta-core/core3)

This release is for evaluation; 2.2.0 is the current stable local
edition. Mobile device testing, guest OS testing and real HTTPS deployment are
still pending.

### Historical stable release: Paiesta Core v2.1.1

**Paiesta Core v2.1.1** remains available as a historical release. It is a Control Center
deployment fix: the installed Control Center is now the Qt 6 Control Center
instead of the legacy WinForms one.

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

### Upcoming Beta 4: multi-server Paiesta

**Beta 4 will focus on multi-server Paiesta and collaborative processing to
improve uptime.** Trusted nodes will aim to distribute inference workloads
with capacity-aware routing, bounded queues, health monitoring, failover and
recovery when a node is unavailable. Node authentication, workspace isolation
and measured availability under simulated outages are design goals. These
capabilities are planned; 3.0.0 remains a single-server implementation.

## Test results

Real, honest self-test results from Paiesta installations are published in [`TEST-RESULTS.md`](TEST-RESULTS.md). The latest run (Paiesta Core 2.1.1, standard mode, 2026-12-25 UTC) passed 25 of 28 self-test checks with 0 failures and 3 skips on a Windows 11 reference machine (Intel i3-1305U, 7.7 GiB RAM, CPU backend) — 100% of runnable checks. The self-test measures machine and package health; the agent-level benchmark below measures how well a model actually uses Paiesta's tools.

- Full report and per-check details: [`TEST-RESULTS.md`](TEST-RESULTS.md)
- Raw `paiesta-selftest/1` JSON reports: [`test-results/`](test-results/)
- New reports are added by running `python test-results/update_results.py`, which regenerates the report from the JSON.

### Agent-level benchmark

Agent-level benchmark results — how well a local model actually uses Paiesta's tools — are published in [`AGENT-BENCHMARK.md`](AGENT-BENCHMARK.md). On the 30-task suite `tasks-v2.3.json`, the shipped default model `Ternary-Bonsai-2-4B-Q2_0` passes 24/30, `Qwen3-1.7B-Q5_K_M` 21/30, `Ternary-Bonsai-2-2B-Q2_0` 15/30, `Gemma 4 E2B Q3_K_S` 15/30 and `Qwen3-4B-Instruct-2507 Q3_K_S` 14/30. The same suite is also run through real client shells (`OpenCode`, `OpenClaw`) and recorded split by shell, so the effect of the client's own tool surface is visible.

- Method, task suite and harness: [`agent-benchmark/README.md`](agent-benchmark/README.md)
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

Paiesta Mind (the memory, skill and reflection engine) is the reason the v2
line exists.

## Architecture — version 3.0.0

```mermaid
flowchart TB
    subgraph L[Private local profile]
        W[React Workspace] --> C[Loopback Core API]
        C --> N[Native chat and Model Hub]
        C --> G[Tool gateway and bounded MCP pool]
        C --> M[Mind: Chronicle / QAD / Skillbook]
        C --> T[Durable tasks]
        G --> O[Approved local tools and optional connectors]
        N --> R[Replaceable local model runtime]
        M --> D[(Private Core SQLite)]
        T --> D
    end
    subgraph S[Collaboration service]
        B[Browser Workspace] --> P[Local access / operator HTTPS proxy]
        A[Android APK / iPhone and Mac PWA] --> P
        P --> H[Authenticated collaboration API]
        H --> Q[Workspace membership and assistant roles]
        Q --> I[Bounded inference slot]
        I --> V[Operator-managed model runtime]
        Q --> X[(Separate workspace SQLite)]
    end
    U[Verified installer and rollback] -.-> C
    U -.-> H
    S -. Beta 4 roadmap .-> F[Multi-server processing and failover]
```

The two profiles maintain separate data and trust boundaries. Collaboration
assistant roles are text-only and cannot operate the private Core tools or
files. Models remain replaceable, and future specialized spins can reuse
these foundations.

## Open source and sustainability

The long-term commitment is that the framework and its spins remain free to use, with their source publicly available. Individuals and organizations may use, modify and extend Paiesta for their own internal operations without paying the project owner. Selling a modified edition as a product or offering it to customers as a paid service is not permitted. Attribution to Paiesta (https://paiesta.com) must be retained wherever redistribution is allowed. No commercial edition of the software is planned.

**Licensing and release note:** Paiesta Core v2.2.0 (stable local) is source-available. Paiesta-owned code is licensed under PolyForm Internal Use 1.0.0; third-party components retain their own terms. Web search connects to a native SearXNG deployment and does not require Docker. Clean Windows installation was validated; Persian OCR on real scans remains pending validation.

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
