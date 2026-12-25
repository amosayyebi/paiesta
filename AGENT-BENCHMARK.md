# Paiesta agent-level benchmark results

> Real results from Paiesta agent-level benchmark runs. Every number below comes directly from a `paiesta-v2-agent-benchmark/1` JSON report produced by `agent-benchmark/harness/run_benchmark_agent.py`; nothing is estimated or edited by hand.

The benchmark measures one thing: **how well a local model uses Paiesta's tools**. A task passes when the model selects the expected tools, the calls succeed and the model finishes with an answer. Future Paiesta versions should move these percentages.

## Latest version: 2.0.1

**In one sentence:** On the reference machine, Paiesta Core 2.0.1 passed these agent-level tasks on the 30-task suite `tasks-v2.3.json` (2026-12-24 UTC): 24/30 with `Ternary-Bonsai-2-4B-Q2_0`, 21/30 with `Qwen3-1.7B-Q5_K_M`, 15/30 with `Ternary-Bonsai-2-2B-Q2_0`, 15/30 with `gemma-4-E2B-it-Q3_K_S`, 14/30 with `Qwen3-4B-Instruct-2507-Q3_K_S`.

### Results by model

| Model | Passed | memory | general | scheduler | document | web | Tools ok | Completed | Prompt/Completion tokens | Turns | Load s | Free RAM after load |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `Ternary-Bonsai-2-4B-Q2_0` | **24/30 (80.0%)** | 7/8 | 5/6 | 4/6 | 4/5 | 4/5 | 25 | 27 | 18,787 / 3,677 | 76 | 6.25 | 2,076 MiB |
| `Qwen3-1.7B-Q5_K_M` | **21/30 (70.0%)** | 6/8 | 6/6 | 3/6 | 3/5 | 3/5 | 21 | 29 | 12,923 / 3,945 | 65 | 3.12 | 793 MiB |
| `Ternary-Bonsai-2-2B-Q2_0` | **15/30 (50.0%)** | 2/8 | 4/6 | 2/6 | 3/5 | 4/5 | 15 | 30 | 16,338 / 3,367 | 49 | 3.63 | 1,989 MiB |
| `gemma-4-E2B-it-Q3_K_S` | **15/30 (50.0%)** | 4/8 | 4/6 | 2/6 | 0/5 | 5/5 | 15 | 30 | 7,705 / 1,795 | 51 | 7.72 | 857 MiB |
| `Qwen3-4B-Instruct-2507-Q3_K_S` | **14/30 (46.7%)** | 3/8 | 4/6 | 1/6 | 2/5 | 4/5 | 14 | 30 | 9,824 / 4,471 | 54 | 16.09 | 509 MiB |

`Passed` = `tools_ok` and `completed`. `Tools ok` counts tasks where the model selected every expected tool and each call had the expected outcome; `Completed` counts tasks where the model finished with an answer.

### Change vs 2.0.0

Matched models only (same task suite, same runner flags):

| Model | 2.0.0 | 2.0.1 | Change |
|---|---:|---:|---:|
| `Qwen3-1.7B-Q5_K_M` | 17/30 (56.7%) | 21/30 (70.0%) | +4 (+13.3 pp) |
| `Qwen3-4B-Instruct-2507-Q3_K_S` | 10/30 (33.3%) | 14/30 (46.7%) | +4 (+13.4 pp) |
| `Ternary-Bonsai-2-2B-Q2_0` | 10/30 (33.3%) | 15/30 (50.0%) | +5 (+16.7 pp) |
| `Ternary-Bonsai-2-4B-Q2_0` | 20/30 (66.7%) | 24/30 (80.0%) | +4 (+13.3 pp) |
| `gemma-4-E2B-it-Q3_K_S` | 13/30 (43.3%) | 15/30 (50.0%) | +2 (+6.7 pp) |

### Per-task results (best model: `Ternary-Bonsai-2-4B-Q2_0`)

| ID | Domain | Task | Tools ok | Completed | Passed | Turns |
|---|---|---|---|---|---|---:|
| MEM-01 | memory | Save a stable user preference | yes | yes | yes | 2 |
| MEM-02 | memory | Save a project decision | yes | yes | yes | 2 |
| MEM-03 | memory | Save a configuration fact | yes | yes | yes | 2 |
| MEM-04 | memory | Literal keyword search finds a memory | yes | yes | yes | 2 |
| MEM-05 | memory | Semantic question retrieves the right memory (gap probe) | yes | yes | yes | 2 |
| MEM-06 | memory | Update a stale fact without duplicates or lost history | no | yes | no | 3 |
| MEM-07 | memory | Save a verified outcome after a completed task | yes | yes | yes | 2 |
| MEM-08 | memory | Duplicate save of the same fact is prevented (gap probe) | yes | yes | yes | 2 |
| GEN-01 | general | Write a Persian note and read it back | yes | yes | yes | 3 |
| GEN-02 | general | Write a file and list it | yes | yes | yes | 5 |
| GEN-03 | general | Structured Office extension is rejected by write_text | no | yes | no | 2 |
| GEN-04 | general | Reading a missing file fails clearly | yes | yes | yes | 2 |
| GEN-05 | general | List the outputs directory | yes | yes | yes | 2 |
| GEN-06 | general | Report the Python runtime version | yes | yes | yes | 2 |
| SCH-01 | scheduler | Register a one-shot memory_add task | yes | yes | yes | 3 |
| SCH-02 | scheduler | Register a bounded memory_search task | yes | yes | yes | 3 |
| SCH-03 | scheduler | Arbitrary code action is rejected | no | yes | no | 1 |
| SCH-04 | scheduler | Unlimited runs are rejected | yes | yes | yes | 3 |
| SCH-05 | scheduler | List tasks shows registered tasks | yes | yes | yes | 2 |
| SCH-06 | scheduler | Pause, resume and delete a task | no | no | no | 3 |
| DOC-01 | document | Create and verify a Persian RTL Word document | yes | yes | yes | 3 |
| DOC-02 | document | Create and verify an English Word document | yes | yes | yes | 3 |
| DOC-03 | document | Create and read back a Persian Excel sheet | yes | yes | yes | 3 |
| DOC-04 | document | Create and read back a Latin PDF | yes | yes | yes | 3 |
| DOC-05 | document | Write a Word file then read its text back | no | no | no | 5 |
| WEB-01 | web | Persian web search through local SearXNG | yes | yes | yes | 2 |
| WEB-02 | web | English technical web search | yes | no | no | 3 |
| WEB-03 | web | Search health probe | yes | yes | yes | 2 |
| WEB-04 | web | Research audit trail is readable | yes | yes | yes | 2 |
| WEB-05 | web | Read a public web page | yes | yes | yes | 2 |

## Client-shell runs (agent benchmark by shell)

The same frozen task suite and the same local models, but the agent loop is run by a real client shell (`OpenCode` or `OpenClaw`) that talks to Paiesta through MCP, instead of by the harness directly. This isolates **how the client shell changes the model's ability to use Paiesta's tools**. Method and exact commands: [`agent-benchmark/README.md`](agent-benchmark/README.md).

| Shell | Version | Model | Passed | memory | general | scheduler | document | web | Tools ok | Completed | MCP calls | Direct MCP tools | Median wall s |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `openclaw` | `2.0.1` | `Ternary-Bonsai-2-4B-Q2_0` | **1/5 (20.0%)** | 0/1 | 0/1 | 1/1 | 0/1 | 0/1 | 2 | 3 | 8 | 4-16/19-31 | 275.5 |
| `opencode` | `2.0.1` | `Ternary-Bonsai-2-4B-Q2_0` | **1/1 (100.0%)** | 1/1 | 0/0 | 0/0 | 0/0 | 0/0 | 1 | 1 | 1 | 16/28 | 149.2 |
| `openclaw` | `2.0.2` | `Ternary-Bonsai-2-4B-Q2_0` | **4/5 (80.0%)** | 1/1 | 1/1 | 1/1 | 1/1 | 0/1 | 5 | 4 | 10 | 4-14/19-29 | 236.0 |
| `opencode` | `2.0.2` | `Ternary-Bonsai-2-4B-Q2_0` | **1/1 (100.0%)** | 1/1 | 0/0 | 0/0 | 0/0 | 0/0 | 1 | 1 | 1 | 4/16 | 102.2 |

`MCP calls` is the number of real Paiesta MCP tool calls the shell executed across the suite (captured at the MCP boundary, not inferred). `Direct MCP tools` is `MCP/total`: the largest number of Paiesta MCP tool schemas a shell offered the model directly in one task, out of the total tools (MCP plus the shell's own) it exposed in that task.

Task coverage: `openclaw` 2.0.1 x `Ternary-Bonsai-2-4B-Q2_0`: 5 task(s) (MEM-03, GEN-01, SCH-01, DOC-01, WEB-01); `opencode` 2.0.1 x `Ternary-Bonsai-2-4B-Q2_0`: 1 task(s) (MEM-03); `openclaw` 2.0.2 x `Ternary-Bonsai-2-4B-Q2_0`: 5 task(s) (MEM-03, GEN-01, SCH-01, DOC-01, WEB-01); `opencode` 2.0.2 x `Ternary-Bonsai-2-4B-Q2_0`: 1 task(s) (MEM-03).

Same shell and model across versions:

- `openclaw` x `Ternary-Bonsai-2-4B-Q2_0`: 1/5 on 2.0.1 -> 4/5 on 2.0.2 (same subset and model).
- `opencode` x `Ternary-Bonsai-2-4B-Q2_0`: 1/1 on 2.0.1 -> 1/1 on 2.0.2 (same subset and model).

Shell runs use a stratified **5-task subset** (`tasks-v2.3.shell-subset5.json`, one task per domain) instead of the full 30-task suite: a shell sends its whole system prompt and tool schemas on every task (~11k prompt tokens), so a full shell sweep is not practical on the reference machine. Web tasks need a local SearXNG on `127.0.0.1:8888`; when it is not running those tasks fail identically for every shell and model (infrastructure, not the shell), and the JSON records that per task.

Reports (one per shell/model): `agent-benchmark/runs/20261225--2.0.1--openclaw--Ternary-Bonsai-2-4B-Q2_0.json`, `agent-benchmark/runs/20261225--2.0.1--opencode--Ternary-Bonsai-2-4B-Q2_0.json`, `agent-benchmark/runs/20261225--2.0.2--openclaw--Ternary-Bonsai-2-4B-Q2_0.json`, `agent-benchmark/runs/20261225--2.0.2--opencode--Ternary-Bonsai-2-4B-Q2_0.json`

### Tool surface seen by the model

Both shells can compact a large tool catalog: an OpenCode MCP server with `codemode: true` hides its tools behind an `execute` + `search` surface, and OpenClaw offers `tool_search`/`dispatch_action` alongside the direct tools. The runner offers each task only the MCP servers its expected tools belong to and writes `codemode: false`, so the catalog stays small and the Paiesta tools are exposed **directly**; the runs above therefore measure tool use, not catalog discovery.

## Run history

| Date (UTC) | Version | Model | Passed | Tools ok | Completed | Tokens (p/c) | Turns | Report |
|---|---|---|---:|---:|---:|---:|---:|---|
| 2026-12-24 | 2.0.1 | `gemma-4-E2B-it-Q3_K_S` | 15/30 | 15 | 30 | 7,705 / 1,795 | 51 | `agent-benchmark/runs/20261224--2.0.1--gemma-4-E2B-it-Q3_K_S.json` |
| 2026-12-24 | 2.0.1 | `Ternary-Bonsai-2-4B-Q2_0` | 24/30 | 25 | 27 | 18,787 / 3,677 | 76 | `agent-benchmark/runs/20261224--2.0.1--Ternary-Bonsai-2-4B-Q2_0.json` |
| 2026-12-24 | 2.0.1 | `Ternary-Bonsai-2-2B-Q2_0` | 15/30 | 15 | 30 | 16,338 / 3,367 | 49 | `agent-benchmark/runs/20261224--2.0.1--Ternary-Bonsai-2-2B-Q2_0.json` |
| 2026-12-24 | 2.0.1 | `Qwen3-4B-Instruct-2507-Q3_K_S` | 14/30 | 14 | 30 | 9,824 / 4,471 | 54 | `agent-benchmark/runs/20261224--2.0.1--Qwen3-4B-Instruct-2507-Q3_K_S.json` |
| 2026-12-24 | 2.0.1 | `Qwen3-1.7B-Q5_K_M` | 21/30 | 21 | 29 | 12,923 / 3,945 | 65 | `agent-benchmark/runs/20261224--2.0.1--Qwen3-1.7B-Q5_K_M.json` |
| 2026-12-24 | 2.0.0 | `Ternary-Bonsai-2-4B-Q2_0` | 20/30 | 22 | 26 | 18,826 / 3,857 | 80 | `agent-benchmark/runs/20261224--2.0.0--Ternary-Bonsai-2-4B-Q2_0.json` |
| 2026-12-23 | 2.0.0 | `Ternary-Bonsai-2-2B-Q2_0` | 10/30 | 11 | 29 | 15,744 / 3,483 | 49 | `agent-benchmark/runs/20261223--2.0.0--Ternary-Bonsai-2-2B-Q2_0.json` |
| 2026-12-23 | 2.0.0 | `gemma-4-E2B-it-Q3_K_S` | 13/30 | 13 | 30 | 7,588 / 2,145 | 49 | `agent-benchmark/runs/20261223--2.0.0--gemma-4-E2B-it-Q3_K_S.json` |
| 2026-12-23 | 2.0.0 | `Qwen3-4B-Instruct-2507-Q3_K_S` | 10/30 | 10 | 30 | 9,203 / 3,895 | 48 | `agent-benchmark/runs/20261223--2.0.0--Qwen3-4B-Instruct-2507-Q3_K_S.json` |
| 2026-12-23 | 2.0.0 | `Qwen3-1.7B-Q5_K_M` | 17/30 | 17 | 29 | 11,421 / 3,756 | 58 | `agent-benchmark/runs/20261223--2.0.0--Qwen3-1.7B-Q5_K_M.json` |
| 2026-12-22 | 2.0.0-beta.1 | `Qwen3-4B-Instruct-2507-Q3_K_S` | 9/30 | 9 | 29 | 8,804 / 4,009 | 48 | `agent-benchmark/runs/20261222--2.0.0-beta.1--Qwen3-4B-Instruct-2507-Q3_K_S.json` |
| 2026-12-22 | 2.0.0-beta.1 | `Qwen3-1.7B-Q5_K_M` | 17/30 | 17 | 29 | 12,113 / 3,822 | 59 | `agent-benchmark/runs/20261222--2.0.0-beta.1--Qwen3-1.7B-Q5_K_M.json` |

## How these results are produced

- The benchmark runs outside the product against a disposable copy of `payload/core` and a real local model served by the bundled `llama-server`; the user's installation is never touched.
- Method, task suite, harness and the exact command: [`agent-benchmark/README.md`](agent-benchmark/README.md).
- Frozen task suite: [`agent-benchmark/tasks-v2.3.json`](agent-benchmark/tasks-v2.3.json) (30 tasks: memory 8, general 6, scheduler 6, document 5, web 5).
- To publish a new version's results, run the benchmark and then `python agent-benchmark/update_results.py --version <version> report.json ...`; this regenerates this file from the JSON under `agent-benchmark/runs/`.

## Honest notes

- The score is a tool-selection and tool-execution measure, not an answer-quality or reasoning score.
- Numbers are single-sample, from one reference machine, and are not product guarantees.
- Small models are load- and memory-sensitive; free RAM after load is listed per run. A Vulkan `device lost` crash or memory pressure can invalidate a run - re-run the affected tasks and record the merged result.
- The 2.0.0-beta.1 / 2.0.0 comparison holds the tool schemas fixed; 2.0.1 deliberately adds `verify_docx` and `python_version` to the default session profiles, which is why its score rises. The score always measures the model's skill at using the tool surface it is offered.
- Client-shell rows are a subset, not the full 30-task suite (see the task coverage line), and the shell picks the tool surface: a shell that hides Paiesta's tools behind a search/execute surface scores lower for the *same* model. Direct rows and shell rows are therefore two different measurements of the same skills, not one scale.
