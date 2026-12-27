# Paiesta Core 3.0.0 — collaboration preview

Version 3 introduces a separate collaboration service alongside the private local Core. The stable 2.1.1 release remains the validated recovery option.

## Changes since 2.1.1

- **Native Workspace:** React/TypeScript interface for native chat, Model Hub, Agents, Tasks, Mind, Resources, Modules, Connectors, Diagnostics and Updates. External clients are optional integrations.
- **Model Hub:** discovery, local imports, downloads, hardware estimates and vision companion management.
- **Tool resources:** bounded warm MCP worker reuse, lifecycle counters and user-directed tool governance. Existing local task and memory infrastructure is preserved.
- **Mind:** bounded recall in native chat, opt-in learning, reviewed candidate skills and baseline/candidate text comparisons. Collaboration notes are account- and workspace-specific; shared rooms do not recall private notes.
- **Multi-user and multi-agent:** hashed passwords, expiring sessions, membership-controlled rooms, durable histories, selectable assistant roles responding in order, a bounded inference slot, cancellation and restart recovery. Shared roles are text-only and cannot access private Core files or tools.
- **Remote clients:** responsive browser interface, Android/iOS React and Capacitor source, native HTTP transport and server-side inference. Private HTTPS and Cloudflare pilot guides are included; no hosted service or billing is enabled.
- **Portable delivery:** Windows ZIP and Linux TAR.GZ containing Python application and built browser interfaces. Python, compatible inference runtime, models and optional MCP dependencies are supplied by the operator. Mobile source is separate; signed APK/IPA builds remain pending.
- **Upgrades:** the installer accepts verified archives and extracted directories, recognizes legacy full-source and installed layouts, previews changes, snapshots application files and known SQLite databases, preserves user state, and supports rollback. Signed-index support exists; this preview index is unsigned.

## Installation

See [Core 3 README](core3/README.md), [mobile source](core3/mobile/README.md) and [update guide](core3/UPDATE-GUIDE.md). Select the existing install root when upgrading; verify the archive first. Local and collaboration data remain separate.

## Validation

Eleven collaboration tests and six installer tests passed on Windows (the optional cryptography environment verified signed indexes). Both React builds and both archive-format upgrades and rollback passed, including a disposable historical 2.1.1 source layout. Real two-account, two-assistant inference was verified on Windows CPU. The PowerShell installer plan/install/rollback entry point passed.

Windows Sandbox and WSL guest execution, full local MCP integration, live HTTPS cloud deployment, and signed Android/iOS device builds remain outstanding. macOS has no native package. See [qualification report](core3/RELEASE-TEST-PLAN.md). This release is a public preview rather than a production availability guarantee.

## Beta 4

The next beta will focus on multi-server Paiesta and collaborative processing to improve uptime. Goals include authenticated trusted nodes, capacity-aware routing, health checks, workload recovery and failover, with measured availability and workspace isolation. These are planned capabilities.
