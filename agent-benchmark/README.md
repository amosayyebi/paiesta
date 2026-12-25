# Agent-level benchmark

This folder holds the method, task suite, harness and raw results of the
Paiesta agent-level benchmark, and the updater that regenerates
[`../AGENT-BENCHMARK.md`](../AGENT-BENCHMARK.md).

The benchmark measures one thing: **how well a local model uses Paiesta's
tools**. A task passes when the model selects the expected tools, the calls
succeed and the model finishes with an answer. Future Paiesta versions should
move these percentages, not only add features.

## Layout

| Path | Purpose |
|---|---|
| `tasks-v2.3.json` | Frozen 30-task suite (memory 8, general 6, scheduler 6, document 5, web 5). Do not edit in place; a changed suite is a new experiment. |
| `tasks-v2.3.sha256` | SHA-256 of the frozen suite. |
| `tasks-v2.3.shell-subset5.json` | Stratified 5-task subset of the frozen suite (one task per domain: MEM-03, GEN-01, SCH-01, DOC-01, WEB-01) used for shell-mode runs, where a full 30-task sweep is not practical. Task bodies are copied verbatim. |
| `tasks-v2.3.shell-subset5.sha256` | SHA-256 of the shell subset. |
| `harness/run_benchmark_agent.py` | Agent-level runner: starts `llama-server`, offers a session tool profile, executes the model's tool calls against the real MCP modules in a disposable root, records results. |
| `harness/run_benchmark_shell.py` | Shell-mode runner: same suite, but the agent loop is run by OpenCode or OpenClaw against the MCP modules (see "Shell mode"). |
| `harness/bench_mcp_wrap.py` | MCP wrapper used in shell mode to record real tool calls at the MCP boundary. |
| `harness/run_benchmark.py` | Direct-mode runner and shared helpers (disposable root, text extraction). |
| `harness/small_model_probe.py` | Model probe helpers (HTTP, health wait, available RAM). |
| `runs/*.json` | One `paiesta-v2-agent-benchmark/1` report per version and model. |
| `update_results.py` | Regenerates `../AGENT-BENCHMARK.md` from `runs/*.json`. |

## What the runner does

For each task in `tasks-v2.3.json`:

1. Copies `payload/core` to a disposable work root (the user's installation
   and data are never touched).
2. Starts the bundled `llama-server` with the model and flags below and waits
   for `/health`.
3. Builds the tool schemas for the task's domain profile
   (`memory-documents`, `scheduler`, `search`) from `mcp/module-catalog.json`
   and `mcp/tool-profiles.json`, plus the SearXNG tools.
4. Sends the task prompt with `tool_choice: "auto"`, temperature 0 and
   `max_tokens: 256`, up to `--max-steps 5` turns. Tool calls are executed
   against the real MCP modules and the results are fed back to the model.
5. A task **passes** when the model called every expected tool, each call had
   the expected outcome (an error only where the task expects one) and the
   model finished with a non-empty answer. `tools_ok` is the tool-selection
   part, `completed` is the answer part, `ok` is `tools_ok and completed`.

## Reference run

Environment: Windows 11, Intel Core i3-1305U, 7.7 GiB RAM, Intel UHD
Graphics via Vulkan, bundled `llama-server` b12708, Python 3.14 with the
MCP 1.30.0 venv, local SearXNG on `127.0.0.1:8888`.

Recorded versions: `2.0.0-beta.1` (2 models), `2.0.0` (5 models) and `2.0.1`
(5 models). 2.0.1 changes only the session tool profiles (it adds `verify_docx`
and `python_version` to the default profiles), so the `2.0.0 -> 2.0.1` change
column is a clean measure of that one change.

```powershell
$base = "<paiesta-sandbox>"
$py   = "$base\validation\.venv-mcp1\Scripts\python.exe"
$env:PYTHONUTF8 = "1"; $env:PYTHONPATH = "$base\pdf-deps"
& $py -X utf8 agent-benchmark\harness\run_benchmark_agent.py `
  --package "$base\v4-release\paiesta-<version>\payload\core" `
  --tasks   agent-benchmark\tasks-v2.3.json `
  --out     "$base\v4-work\bench-200-agent-<model>.json" `
  --server  "$base\runtime-cache\b12708\vulkan\llama-server.exe" `
  --model   "<model>.gguf" `
  --ctx 4096 --ngl 999 --port 9942 --threads 5 --max-steps 5 `
  --floor-mib 300 --load-timeout 180 --work-base "$base\v4-work\bench-work"
```

- `--only web` re-runs one domain; `--task WEB-02` re-runs one task.
- The web tasks need the local SearXNG on `127.0.0.1:8888`; without it they
  are blocked, not failed.
- Free RAM matters: keep at least ~2.5 GiB free before loading a model. A
  Vulkan `device lost` crash or memory pressure invalidates a run; re-run the
  affected tasks after a reboot and merge the rows.
- The model files are not shipped here. Record the SHA-256 of every GGUF used
  in the release notes.

## Shell mode (OpenCode / OpenClaw)

`harness/run_benchmark_shell.py` runs the **same** frozen tasks but lets a real
client shell drive the agent loop, so results can be split by shell. It starts
one `llama-server`, puts a small normalising proxy in front of it (the shells
do not bound generation, so the proxy injects `max_tokens` and
`chat_template_kwargs.enable_thinking=false`), and points the shell at a
disposable copy of `payload/core` through MCP. The report is the same
`paiesta-v2-agent-benchmark/1` schema plus `mode: "shell"`, `shell`, and per-row
`mcp_servers`, `tool_source`, `mcp_calls`, `exposed_direct_tools`, `wall_seconds`.

Key detail: **both shells can compact a large tool catalog.** An OpenCode MCP
server with `codemode: true` hides its tools behind an `execute` + `search`
surface; OpenClaw offers `tool_search`/`dispatch_action` alongside the direct
tools. If a shell is offered every Paiesta
MCP server at once (63 tools) the catalog exceeds what a small model can carry,
and the model never reaches the Paiesta tools. The runner therefore offers each
task **only the MCP servers its expected tools belong to** (web tasks also get
SearXNG). That keeps the catalog small, so both shells expose the Paiesta tools
**directly** and the run measures tool use rather than catalog discovery.

```powershell
$base = "<paiesta-sandbox>"
$py   = "$base\validation\.venv-mcp1\Scripts\python.exe"
$env:PYTHONUTF8 = "1"
& $py -X utf8 agent-benchmark\harness\run_benchmark_shell.py `
  --shell openclaw --shell-exe "<openclaw.cmd>" `   # or: --shell opencode --shell-exe "<opencode.exe>"
  --package "$base\v4-release\paiesta-2.0.1\payload\core" `
  --tasks   agent-benchmark\tasks-v2.3.shell-subset5.json `
  --out     "$base\v5-work\claw-4b-full.json" `
  --server  "$base\runtime-cache\b12708\vulkan\llama-server.exe" `
  --model   "<model>.gguf" --model-id "<model-id>" `
  --python  $py --ctx 16384 --port 9965 --proxy-port 9966 --task-timeout 300 `
  --work-base "$base\v5-work\bench-work" --version 2.0.1
```

- `--only web` / `--task WEB-02` narrow the run.
- The shell runs published in `../AGENT-BENCHMARK.md` use the stratified 5-task
  subset `tasks-v2.3.shell-subset5.json`, not the full 30-task suite: a shell
  re-sends its whole system prompt and tool schemas on every task (~11k prompt
  tokens), so a full sweep is not practical on the reference machine. The subset
  keeps one task per domain so the shape of the failure modes is still visible.
- `--shell-config '<json>'` merges extra shell config (e.g. OpenClaw
  `{"tools":{"profile":"minimal"}}`); `--openclaw-flags "--local-model-lean"`
  adds extra `openclaw agent exec` flags. Both are recorded in `flags`.
- Shell runs are far more expensive than direct runs: each task sends the
  shell's system prompt and tool schemas (~6-15k prompt tokens), so expect
  ~2-4 minutes per task on the reference machine.
- MCP tool calls are captured at the MCP boundary by `harness/bench_mcp_wrap.py`
  (a wrapper the disposable root runs instead of `module_controller.py`), so a
  run records what actually executed, independent of the shell's own reporting.

### Recorded shell runs

The shell table lives in [`../AGENT-BENCHMARK.md`](../AGENT-BENCHMARK.md)
(section "Client-shell runs"); the raw reports are
`runs/<date>--<version>--<shell>--<model>.json`. Recorded 2026-12-25 with
`Ternary-Bonsai-2-4B-Q2_0`:

- **OpenClaw, 2.0.1** — 1/5 on the 5-task subset (SCH-01 passed). It exposed
  4-16 Paiesta MCP tools next to 15 OpenClaw built-ins; on MEM-03 and GEN-01
  the model picked a shell tool (`progress_card`, `write`/`read`) instead of
  the Paiesta tool. DOC-01 and WEB-01 hit the 300 s task timeout (SearXNG was
  not running for WEB-01).
- **OpenClaw, 2.0.2** — 4/5. With `PAIESTA_TOOL_PROFILE=shell` applied and
  `codemode: false`, MEM-03, GEN-01, SCH-01 and DOC-01 pass with the Paiesta
  tools (`memory_add`, `write_text`/`read_text`, `task_create`, `create_docx` +
  `verify_docx`). WEB-01 still times out because SearXNG was not running.
- **OpenCode, 2.0.1** — 1/1 (MEM-03 only). It exposed 16 Paiesta memory tools
  (28 in total) and the model called `memory_add` directly on its first turn.
  The rest of the sweep was invalidated by a Vulkan `device lost` crash, so it
  is a partial run, not a 5-task score.
- **OpenCode, 2.0.2** — 1/1 (MEM-03 only). With the `memory-documents` profile
  applied it exposed 4 Paiesta tools (16 in total) and `memory_add` was called
  directly.

Two bugs kept the session profile from applying in the 2.0.1 shell runs: the
runner set `PAYESTA_TOOL_PROFILE` (a typo) instead of `PAIESTA_TOOL_PROFILE`,
and the 2.0.1 package shipped a stale `payload/core/mcp/module-catalog.json`
digest (`eb52477c...` vs `258dc348...` computed from `mcp/*.py`), which made
`module_controller.manage()` return early and ignore the profile even when the
variable was right. Both are fixed for 2.0.2 (runner on `main`, catalog rebuilt
in the package). The 2.0.1 rows match 2.0.1 behaviour (a stock 2.0.1 install
set no profile and could not have applied one), which is why they are kept as
the "before" measurement; the 2.0.2 rows use both fixes.

## Adding a new version's results

1. Run the benchmark for each model against the new package.
2. Import the JSON reports (they are sanitized and tagged with the version):

   ```bash
   python agent-benchmark/update_results.py --version 2.1.0 report-1.json report-2.json
   ```

   The updater writes `runs/<date>--<version>--<model>.json` and regenerates
   `AGENT-BENCHMARK.md`. `--date YYYY-MM-DD` overrides the run date. Local
   paths are replaced with placeholders, and raw tool output text and final
   answers are stripped; the full report stays local.
3. Commit the new `runs/*.json` files and the regenerated `AGENT-BENCHMARK.md`.

## Report fields

| Field | Meaning |
|---|---|
| `version` | Paiesta version under test (`2.0.0`, `2.0.0-beta.1`, ...). |
| `generated_utc` | Run timestamp (UTC). |
| `model` | GGUF file name. |
| `suite` | Task suite file used. |
| `hardware`, `flags` | Reference machine and runner flags. |
| `load` | `ready`, `load_seconds`, `avail_mib_after_load`, `watchdog_tripped`. |
| `summary` | `tasks_passed`, `tool_selection_passed`, `completed`, `by_domain`, token and turn totals. |
| `results[]` | Per task: `expected_tools`, `called_tools`, `tools_ok`, `completed`, `ok`, `turns`, tokens, `executed[]` (`tool`, `ok`, `args`). Raw tool output text and final answers are stripped before publishing. |
