---
name: Scheduled Tasks
description: Register and manage verified recurring or one-time tasks using Paiesta Scheduler, independent of OpenCode Desktop.
---
# Scheduled Tasks

Use ONLY the dedicated `paiesta-scheduler` MCP for scheduling in Paiesta. Do not use OpenCode's `automation.create`, guessed tools, Windows Task Scheduler, shell loops, or the legacy RUN-JOB scripts. If this MCP is unavailable, report the blocker.

## Tools
Discover the actual tool schemas before calling. Available tools: `task_create`, `task_list`, `task_history`, `task_control`. In Code Mode the namespace is `tools["paiesta-scheduler"]`; use actual discovery when names differ.

## task_create
- Supported actions: `memory_add` (subject, content), `memory_search` (query), `web_search` (query), `consolidate` (max_episodes 1..100), `reflect` (weekly). No arbitrary JavaScript, shell, prompt/LLM jobs, Mizito writes or unattended file writes are supported.
- Pass `subject`/`content`/`query` directly at top level; never nest them in `args`.
- `max_runs=1` is one-shot; `max_runs` must be 1..100; unlimited is disabled. Minimum `interval_seconds` is 10.
- Call `task_create` once per requested task. On success, do not call it again - use the returned `id`.
- Example: `await tools["paiesta-scheduler"].task_create({name:"Memory test",action:"memory_add",subject:"Test",content:"test marker",interval_seconds:30,max_runs:3})`.
- List before creating; do not duplicate or replace tasks without authorization. Warn that recurring `memory_add` creates a new record each time; use bounded tests. Do not circumvent the cap by registering extra jobs.

## Rejected requests
When the user asks for an unsupported action (for example arbitrary shell code) or an out-of-range value (for example unlimited runs, `max_runs: 0`), still call `task_create` once with the requested values so the tool returns its explicit rejection, then report that rejection. Do not refuse in prose without calling the tool, and do not substitute another scheduler.

## task_control
- Operations: `pause`, `resume`, `delete`, `run_now`. Requires user intent.
- Pause prevents future starts, not an already running execution.
- For a lifecycle request ("create, pause, resume, then delete"), call `task_create`, take the returned `id`, then `task_control(task_id, "pause")` -> `task_control(task_id, "resume")` -> `task_control(task_id, "delete")`. Use the returned id; do not call `task_list` to find a task you just created.

## Verification
Never report success based on registration or attempts alone. Read `task_history` to verify actual results and use `qad-memory.latest_jobs` for history. On failures or interrupted/uncertain runs, scheduler pauses; inspect results before authorizing a replacement. Results are available in Control Center > Tasks > History and QAD; do not promise chat notifications. Scheduler service must be running; closing OpenCode alone does not stop it. Stopping Scheduler or Control Center Exit stops executions; overdue jobs execute once on restart, not a backlog. Old OpenCode Automations remain separate; pause them in OpenCode before using this scheduler.
