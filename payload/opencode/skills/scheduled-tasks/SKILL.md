---
name: Scheduled Tasks
description: Register and manage verified recurring or one-time tasks using Payesta Scheduler, independent of OpenCode Desktop.
---
# Scheduled Tasks (RC2.5 Preview)
Use ONLY the dedicated `payesta-scheduler` MCP for scheduling in Payesta. Do not use OpenCode's `automation.create`, guessed tools, Windows Task Scheduler, shell loops, or the legacy RUN-JOB scripts. If this MCP is unavailable, report the blocker.

Discover actual tool schemas before calling. Available tools: `task_create`, `task_list`, `task_history`, `task_control`. In Code Mode the namespace is `tools["payesta-scheduler"]`; use actual discovery when names differ.

Example: `await tools["payesta-scheduler"].task_create({name:"Memory test",action:"memory_add",subject:"Test",content:"test marker",interval_seconds:30,max_runs:3})`.

Supported actions: `memory_add` (subject, content), `memory_search` (query), `web_search` (query). No arbitrary JavaScript, shell, prompt/LLM jobs, Mizito writes or unattended file writes are supported in this initial scheduler. Explain this limitation rather than substitute another scheduler. `max_runs=1` is one-shot; `max_runs` must be 1..100; unlimited is disabled. Pass subject/content/query directly at top level; never nest them in args. Do not circumvent the cap by registering extra jobs. Minimum interval 10 seconds. List before creating; do not duplicate or replace tasks without authorization. Warn that recurring memory_add creates a new record each time; use bounded tests. `task_control` supports `pause`, `resume`, `delete`, `run_now`. Pause prevents future starts, not an already running execution. Never report success based on registration or attempts alone. Read `task_history` to verify actual results and use `qad-memory.latest_jobs` for history. On failures or interrupted/uncertain runs, scheduler pauses; inspect results before authorizing a replacement. Results are available in Control Center > Tasks > History and QAD; do not promise chat notifications. Scheduler service must be running; closing OpenCode alone does not stop it. Stopping Scheduler or Control Center Exit stops executions; overdue jobs execute once on restart, not a backlog. Old OpenCode Automations remain separate; pause them in OpenCode before using this scheduler.
