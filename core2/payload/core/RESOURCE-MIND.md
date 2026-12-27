# Paiesta resource and Mind improvements

The Core gateway pools already-authorized MCP requests by module, profile,
data location and catalog digest. Connections are opened on demand, reused
during a measured idle interval, and evicted oldest first when capacity is
needed. Available RAM determines the connection limit and retention period.
Windows and Linux memory probes replace the previous fixed Linux fallback.
The native UI provides tool search; tool execution remains governed by Core's
existing profiles, approval and verification. Diagnostics exposes connection
starts, reuse, capacity and available RAM. A stale catalog is regenerated from
the shipped MCP definitions before use.

Native Chat recalls a bounded selection of QAD facts as reference data when
Mind is enabled. Chronicle records completed reply status without retaining
additional copies of chat content. Pausing learning disables new learning and
recall. Consolidation recognizes verified modern outcome events and checks
inference slots instead of treating an idle loaded model as busy. Skill
compilation is bounded to recent task records; drafts require review. Active
skill snapshots are local to Paiesta, and external adapter export is explicit.

The Agents benchmark page supports a selected Skillbook candidate and compares
the same fixed text cases with a baseline. It measures answer correctness,
elapsed time and estimated token consumption. These tests do not execute tools,
and no measured comparison automatically activates a skill. Domain-specific
evaluation and real-model performance measurements remain necessary before
promoting a candidate for general use.

Validation: `TEST-RESOURCE-MIND.py`, `TEST-NATIVE-CHAT.py`,
`TEST-WORKSPACE.py`, `TEST-MODULE-CONTROLLER.py` and the Mind consolidation,
Skillbook, reflection, budget and end-to-end suites. Benchmarks use controlled
fixtures for correctness and the installed MCP interpreter for lifecycle tests.
