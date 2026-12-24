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
| `harness/run_benchmark_agent.py` | Agent-level runner: starts `llama-server`, offers a session tool profile, executes the model's tool calls against the real MCP modules in a disposable root, records results. |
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
