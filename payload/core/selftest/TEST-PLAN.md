# Paiesta 2.0.0 — Pre-release test plan

Companion to `PAIESTA-V2-ROADMAP-EN.md`. This plan covers every component,
setting and behaviour in the 2.0.0 package so that the code can be
checked and debugged before publication. It is written against the package
tree `<package-root>` and the release artifact
`paiesta-2.0.0-release.zip`.

> **Packaged copy.** This file ships inside the Paiesta package at
> `selftest/TEST-PLAN.md`. The results of the detailed test run on the
> reference machine are in `selftest/RESULTS.md`, and the structured
> self-test report is in `selftest/results-selftest-20261222.json`.
> A user can run an automated subset of this plan from the Control Center:
> **Diagnostics → Self-test**, by ticking the voluntary consent box. That
> run writes `data/selftest/latest.json` and `outputs/selftest/latest.json`
> locally; nothing is uploaded.

The `Status` column is filled during execution with `Pass`, `Fail`, `Blocked`,
`Partial` or `Untested`. A release candidate is not published while any `P0`
row is `Fail` or `Untested`.

---

## 0. How to use this plan

### 0.1 Priority

| Priority | Meaning |
|---|---|
| **P0** | Release blocker. Data loss, security, install/upgrade, memory integrity, or a core path that does not work. |
| **P1** | Must pass before publication; a documented exception with a written decision is allowed. |
| **P2** | Quality, polish and coverage. Can be deferred with a note in the release decision record. |

### 0.2 Evidence format (roadmap section 18)

Every executed check records: `check_id`, `build`, `machine`, `prerequisites`,
`action`, `expected`, `observed`, `resources`, `recovery`, `result` and
`evidence` (a path under `<evidence-dir>\`).
Checks read real state (SQLite rows, files, process list, HTTP responses),
never the model's own claim.

### 0.3 Shortcuts used below

```powershell
$PY   = "<paiesta-python>"   # mcp 1.30.0, Python 3.14.10
$REL  = "<release-test-python>"  # has reportlab + pypdfium2
$CORE = "<package-root>\payload\core"
$PKG  = "<clean-package-root>\payload\core"
$SRV  = "<llama-server.exe>"
$M17  = "<models>\Qwen3-1.7B-Q5_K_M.gguf"
$M4B  = "<models>\Qwen3-4B-Instruct-2507-Q3_K_S.gguf"
```

All Python invocations use `-X utf8`. Never run tests against the real
installation `<paiesta-install-root>`; use a disposable root or the sandbox
working copy.

---

## 1. Test environments

| Env | Purpose | Root | Notes |
|---|---|---|---|
| **E1 — working copy** | Most automated tests | `<package-root>` | Mutable; disposable data dirs. |
| **E2 — clean package** | Release verification | `<clean-package-root>` | Must match the zip exactly. |
| **E3 — clean install** | Installer, upgrade, rollback | new empty folder, e.g. `<clean-install-root>` | Run `INSTALL-CORE.ps1`; needs the 1.0.0 release for the upgrade test. |
| **E4 — 1.0.0 baseline** | Upgrade/rollback source | `<v1.0.0-reference-root>` | Read-only reference. |
| **E5 — real model** | Agent-level and tool-calling tests | llama-server b12708 on `127.0.0.1:9942` | One model at a time; 7.7 GiB RAM, watchdog floor 300 MiB. |

Test data: `benchmark/tasks-v2.3.json` (30 tasks), `benchmark/tasks.json`
(frozen), `fixtures/benchmark/past-questions.json` (10 "about the past"
questions), `fixtures/benchmark/tasks.json`, `fixtures/fixtures.sha256`.

---

## 2. Existing automated suite (run first, in this order)

Run from the working copy root unless noted. Every row must be `Pass` before
manual/exploratory testing.

| ID | Suite | Command | Expected | Prio |
|---|---|---|---|---|
| T-AUTO-01 | MCP catalog + DB smoke | `& $PY -X utf8 $CORE\scripts\core_smoke.py` | 6 modules, tools counted, DB files created, "checks passed" | P0 |
| T-AUTO-02 | Module controller | `& $PY -X utf8 <package-root>\TEST-MODULE-CONTROLLER.py` | exit 0; auto == resident tool lists | P0 |
| T-AUTO-03 | Mind store | `& $PY -X utf8 $CORE\scripts\TEST-MIND-STORE.py` | PASS: 29 checks | P0 |
| T-AUTO-04 | Consolidation | `& $PY -X utf8 $CORE\scripts\TEST-MIND-CONSOLIDATE.py` | ALL PASS: 31 checks | P0 |
| T-AUTO-05 | Skillbook | `& $PY -X utf8 $CORE\scripts\TEST-MIND-SKILLBOOK.py` | ALL PASS: 26 checks | P0 |
| T-AUTO-06 | Budgets & pressure | `& $PY -X utf8 $CORE\scripts\TEST-MIND-BUDGET.py` | ALL PASS: 24 checks | P0 |
| T-AUTO-07 | Mind CLI | `& $PY -X utf8 $CORE\scripts\TEST-MIND-CLI.py` | ALL PASS: 21 checks | P0 |
| T-AUTO-08 | Reflection & proposals | `& $PY -X utf8 $CORE\scripts\TEST-MIND-REFLECT.py` | ALL PASS: 16 checks | P0 |
| T-AUTO-09 | Self-development E2E | `& $PY -X utf8 $CORE\scripts\TEST-MIND-E2E.py` | ALL PASS: 16 checks | P0 |
| T-AUTO-10 | Qt core unit tests | `tst_core.exe` (built from `qt-control\tests\tst_core.cpp`) | 44 passed, 0 failed | P0 |
| T-AUTO-11 | Installer unit tests | `& $PY -X utf8 <package-root>\TEST-INSTALLERS.py` | 12 passed | P0 |
| T-AUTO-12 | Model import | `& $PY -X utf8 <package-root>\TEST-MODEL-IMPORT.py` | 1 passed | P1 |
| T-AUTO-13 | Migration rehearsal | `& $PY -X utf8 <scripts>\migration_rehearsal_v2.py --previous <v1.0.0-reference-root> --package <package-root> --work <work-dir> --out <evidence-dir>\stage7-migration.json` | 17/17 true | P0 |
| T-AUTO-14 | Direct benchmark | `& $REL -X utf8 <scripts>\run_benchmark.py --package $PKG --tasks <benchmark>\tasks-v2.3.json --out <evidence-dir>\stage7-benchmark-package.json` | 30 passed / 0 blocked / 0 failed; 3/3 gap probes | P0 |
| T-AUTO-15 | Measure v2 | `& $PY -X utf8 <scripts>\measure_baseline_v2.py --core $CORE --opencode <package-root>\payload\opencode --out <evidence-dir>\stage7-measure-v2.json --label v2-stage7` | retrieval 0.9/1.0; p95 <= 50 ms; profile <= 2,500 est tokens | P0 |
| T-AUTO-16 | Measure v1 style | `& $PY -X utf8 <scripts>\measure_baseline.py --core $CORE --opencode <package-root>\payload\opencode --out <evidence-dir>\stage7-measure-v1style.json --label v2-stage7` | model speed/TTFT within 5%/10% of baseline | P1 |
| T-AUTO-17 | Workflow verification | `& $PY -X utf8 $CORE\scripts\verify_workflows.py --root <installed-root> --out <json>` | W02–W05 pass; W01 OCR reported blocked if Tesseract absent | P1 |
| T-AUTO-18 | Scheduler service + MCP | `& $PY -X utf8 $CORE\scripts\test_scheduler.py` (service must be running on 8891) | health ok; 4 tools; list/history OK | P1 |
| T-AUTO-19 | Import check | `& $PY -X utf8 $CORE\scripts\test_imports.py` | Python MCP dependencies OK | P1 |
| T-AUTO-20 | UI check (headless) | `paiesta-control.exe --ui-check` with Qt `bin` on PATH and `-platform minimal` | 7 tabs incl. Mind; version 2.0.0 | P1 |
| T-AUTO-21 | Beta 2 acceptance | `& $PY -X utf8 $CORE\scripts\TEST-BETA2.py` | ALL PASS: 41 beta2 checks (contracts, adapters, governance, events, durable tasks, Core API) | P0 |

---

## 3. Component test matrices

### A. Installation, upgrade and rollback

| ID | Test | Method | Expected | Prio |
|---|---|---|---|---|
| T-INST-01 | Fresh unattended install | `INSTALL-CORE.ps1 -Root <empty> -NonInteractive -ModelsSource <folder> -RuntimeKind vulkan` | install completes; `installation.json`, `VERSION`, venvs, `opencode.json`, DBs created | P0 |
| T-INST-02 | Fresh install, no models | same without `-ModelsSource` | install completes; Models tab empty; no crash | P1 |
| T-INST-03 | Install with `-SkipSearch` / `-SkipOCR` | flags set | search/OCR marked disabled; no network call | P1 |
| T-INST-04 | Install with `-InstallSearch` | flag set | `search-mode.json` = `managed-native`; `settings.yml` bound to `127.0.0.1:8888`; JSON format enabled | P1 |
| T-INST-05 | Incomplete install guard | create `INSTALL-INCOMPLETE`, run `TEST-CORE.ps1` | throws "Installation incomplete" | P1 |
| T-INST-06 | Reinstall over existing root | run installer twice | refuses or safely updates; no data loss | P0 |
| T-INST-07 | Upgrade 1.0.0 -> 2.0.0 | `upgrade_to_v2.py --apply` on E4 copy | version 2.0.0; memories/tasks preserved; Chronicle+Skillbook created; `mind` server added | P0 |
| T-INST-08 | Rollback 2.0.0 -> 1.0.0 | `upgrade_to_v2.py --rollback` | app and data restored together; post-upgrade writes not merged; hashes match | P0 |
| T-INST-09 | Idempotent migration | run `mind_migrate.py` twice | second run is a no-op; no duplicate rows | P0 |
| T-INST-10 | Path rebase | install to a different drive/path | `opencode.json`, `models.ini`, launchers point to the new root | P0 |
| T-INST-11 | Version single source | read `VERSION`, About, window title, `installation.json` | all equal `2.0.0` | P1 |
| T-INST-12 | Runtime download / pin | `runtime_download.py` with a pinned build | SHA-256 matches `tested-runtime-sha256.json`; mismatch aborts | P1 |

### B. Paiesta Mind — Chronicle (episodic, append-only)

| ID | Test | Method | Expected | Prio |
|---|---|---|---|---|
| T-CHR-01 | Append-only write | `chronicle_log` via MCP | row inserted; no update/delete path exists in code | P0 |
| T-CHR-02 | Schema | inspect `data\chronicle.sqlite` | table `episodes` with the roadmap columns; `schema_version` present | P0 |
| T-CHR-03 | Never read into context | grep code paths; inspect tool profiles | Chronicle tools are not in any session tool profile | P0 |
| T-CHR-04 | Secret filter | log an episode containing a password/token | rejected with clear message; nothing stored | P0 |
| T-CHR-05 | Growth report | count rows/size after N episodes | size reported; no unbounded read | P1 |
| T-CHR-06 | Atomic watermark | simulate interruption during consolidation | rerun is idempotent; no duplicate memories | P0 |

### C. Paiesta Mind — QAD (semantic, versioned)

| ID | Test | Method | Expected | Prio |
|---|---|---|---|---|
| T-QAD-01 | Add + identical add | `memory_add` twice with same subject/content | second returns existing id "(unchanged)"; one active row | P0 |
| T-QAD-02 | Update = supersede | `memory_update` | old row `status='superseded'`, new active; history chain kept | P0 |
| T-QAD-03 | Stale case (PQ08) | `memory_recall` / search | only the new version returned | P0 |
| T-QAD-04 | Persian FTS5 normalization | search with yeh/kaf/ZWNJ/digit variants | matches normalized text | P0 |
| T-QAD-05 | Budgeted recall | `memory_recall(query,k,budget)` | <= 5 results, <= 600 est tokens, active only | P0 |
| T-QAD-06 | Active-per-subject cap | add > 10 active versions | cap enforced; low scorers archived | P1 |
| T-QAD-07 | Decay scoring | synthetic old/low-importance rows | recency x importance x relevance ordering | P1 |
| T-QAD-08 | Secret filter | `memory_add` with a secret | rejected; `sensitivity` label honoured | P0 |
| T-QAD-09 | Kill switch | `PAIESTA_MIND=off` | QAD writes/recalls refuse with clear message | P0 |
| T-QAD-10 | Categories | save `preference/`, `project/`, `lesson/`, `mistake/` | accepted and retrievable | P1 |
| T-QAD-11 | Retrieval quality | `measure_baseline_v2.py` on 10 questions | focused >= 8/10, typed >= 6/10 | P0 |
| T-QAD-12 | Latency | 100 retrievals over 5,000 memories | p95 <= 50 ms | P0 |

### D. Paiesta Mind — Skillbook (procedural)

| ID | Test | Method | Expected | Prio |
|---|---|---|---|---|
| T-SKL-01 | Registry schema | inspect `data\skillbook.sqlite` | `skills`, `skill_runs`, `skill_versions`; status draft/trial/active/retired | P0 |
| T-SKL-02 | Propose from episodes | 3 successful episodes | draft skill created with source episodes | P0 |
| T-SKL-03 | Regression gate | run gate on a bad skill | not activated; stays draft/trial | P0 |
| T-SKL-04 | Gate pass | good skill, 100% pass, fewer steps/tokens | activated + exported `SKILL.md` | P0 |
| T-SKL-05 | Progressive disclosure | `skill_index` / `skill_search` | index <= 200 est tokens; body only on use | P0 |
| T-SKL-06 | Fenced code / oversized body | save skill with code fence or huge body | rejected | P1 |
| T-SKL-07 | Retire unused | unused active skill after threshold | retired, not deleted | P1 |
| T-SKL-08 | Rollback | `skill_rollback` | previous version restored | P1 |
| T-SKL-09 | Kill switch | `PAIESTA_MIND=off` | compile/gate refuse | P0 |
| T-SKL-10 | No code execution | inspect gate/compile paths | no `exec`/subprocess of skill body | P0 |

### E. Offline consolidation ("sleep")

| ID | Test | Method | Expected | Prio |
|---|---|---|---|---|
| T-CON-01 | Full cycle | `consolidate` action on test data | episodes -> memories; daily/weekly digest; lessons from failures | P0 |
| T-CON-02 | Idle gate | trigger while a chat request is active / model loaded | deferred, not cancelled | P0 |
| T-CON-03 | Bounded | `max_episodes` limit | respects bound; resource use recorded | P0 |
| T-CON-04 | Deterministic ADD/SUPERSEDE/NOOP | same input twice | same decisions; no duplicates | P0 |
| T-CON-05 | Transaction/atomicity | interrupt mid-cycle | rerun idempotent; watermark consistent | P0 |
| T-CON-06 | No LLM on hot path | inspect code | consolidation is deterministic, no model call | P0 |
| T-CON-07 | Kill switch | `PAIESTA_MIND=off` | consolidation refuses | P0 |

### F. Reflection, competence map and proposals

| ID | Test | Method | Expected | Prio |
|---|---|---|---|---|
| T-REF-01 | Competence map | after skill runs | `competence/<domain>` memories updated | P1 |
| T-REF-02 | Weekly reflect | `reflect(period=week)` | proposal queued; only `week` accepted | P1 |
| T-REF-03 | Proposal approval | `proposal-decide --approve yes` | versioned, rollback-able change written | P0 |
| T-REF-04 | Proposal reject | `--approve no` | marked rejected; nothing applied | P1 |
| T-REF-05 | Proposal rollback | `proposal-rollback` | override removed; previous state restored | P0 |
| T-REF-06 | No automatic change | inspect code | core code / `AGENTS.md` / `opencode.json` never auto-written | P0 |
| T-REF-07 | Scheduler tick | tick runs reflect | reflect scheduled and executed | P1 |

### G. Scheduler

| ID | Test | Method | Expected | Prio |
|---|---|---|---|---|
| T-SCH-01 | Allowed actions | `task_create` for `memory_add`, `memory_search`, `web_search`, `consolidate`, `reflect` | accepted | P0 |
| T-SCH-02 | Rejected actions | arbitrary code / shell | `ValueError` with clear message | P0 |
| T-SCH-03 | Limits | `max_runs` 0, 101, unlimited; interval < 10 s; > 10 active tasks | rejected by policy | P0 |
| T-SCH-04 | Lifecycle | create -> pause -> resume -> delete | states correct; deleted task not run | P0 |
| T-SCH-05 | Execution | wait for due task | runs once; `scheduler_runs`/`job_runs` recorded | P0 |
| T-SCH-06 | Crash recovery | kill scheduler mid-run | task recovered, not orphaned; no duplicate write | P0 |
| T-SCH-07 | Service health | `GET 127.0.0.1:8891/health` | `ok`, service name, root match | P1 |
| T-SCH-08 | Scheduled web_search | `web_search` task with SearXNG up | result recorded; failure path recorded | P1 |
| T-SCH-09 | Consolidate/reflect workers | scheduled run | worker launched, result recorded, no orphan process | P1 |

### H. MCP modules, tool profiles and controller

| ID | Test | Method | Expected | Prio |
|---|---|---|---|---|
| T-MCP-01 | Module catalog | `core_smoke.py`; inspect `module-catalog.json` | 6 modules; expected tools present; `mind` in `MODULES` | P0 |
| T-MCP-02 | Tool profiles | inspect `tool-profiles.json` | `memory-documents` 17 tools <= 2,900 est tokens; `search` 18; `scheduler` 21; `agent` 10; `full` 53; each within its declared budget | P0 |
| T-MCP-03 | Profile isolation | start session with each profile | only profile tools exposed; Chronicle never exposed | P0 |
| T-MCP-04 | Module controller modes | `PAIESTA_MODULE_*` off/auto/resident | auto == resident; off always wins; retention policy | P0 |
| T-MCP-05 | File policy | path outside approved folders, reserved names, symlink | rejected with clear error | P0 |
| T-MCP-06 | `general` tools | write/read/list/python_version | correct results; Office extension rejected by `write_text` | P1 |
| T-MCP-07 | `office` tools | docx/xlsx/pdf create+verify+read | valid files; RTL docx verified | P0 |
| T-MCP-08 | `user_documents` tools | known-folder location, create word/pdf | responds; schema has font/paragraph fields | P1 |
| T-MCP-09 | `qad` tools | add/search/recall/update | see section C | P0 |
| T-MCP-10 | `mind` tools | chronicle_log, skill_search/save/feedback | see sections B/D | P0 |
| T-MCP-11 | `scheduler_mcp` tools | create/list/history/control | see section G | P0 |
| T-MCP-12 | `searxng_mcp` tools | web_search/read/audit/health | see section I | P0 |
| T-MCP-13 | Tool schema budget | `measure_baseline_v2.py` context section | new 2.0 schemas <= 800 est tokens | P1 |

### I. Web search (SearXNG)

| ID | Test | Method | Expected | Prio |
|---|---|---|---|---|
| T-WEB-01 | Clean provision | `search_install.provision` into a clean dir | `managed-native`; pinned commit; venv; `settings.yml` 127.0.0.1:8888 JSON | P0 |
| T-WEB-02 | Start / health | `scripts\start.ps1`; `search_health` | HTTP 200; per-engine status | P0 |
| T-WEB-03 | Persian search | `web_search` Persian query | JSON ok; results returned | P0 |
| T-WEB-04 | English search | `web_search` English query | JSON ok; results returned | P0 |
| T-WEB-05 | Page read + TLS | `web_read https://example.com` | `ok`, `evidence_level=page_text`; no SSLCertVerificationError | P0 |
| T-WEB-06 | TLS fallback chain | remove truststore / certifi in a test venv | falls back safely; validation still enabled | P1 |
| T-WEB-07 | Research audit | `research_audit` empty + with id | returns `research_ids`/`event_count`; trail readable | P1 |
| T-WEB-08 | Engine fallback | force duckduckgo CAPTCHA | auto profile falls back to bing | P1 |
| T-WEB-09 | Down service | stop SearXNG; run web tasks | blocked, not failed; clear error | P1 |
| T-WEB-10 | Stop / cleanup | `scripts\stop.ps1` | process stops; port 8888 free | P1 |

### J. Documents, PDF and OCR

| ID | Test | Method | Expected | Prio |
|---|---|---|---|---|
| T-DOC-01 | Persian RTL docx | `create_docx` + `verify_docx` | valid docx; RTL; verify ok | P0 |
| T-DOC-02 | English docx | create + verify + read back | text round-trips | P0 |
| T-DOC-03 | Persian xlsx | `create_xlsx` + `read_xlsx` | headers/rows round-trip with Persian text | P0 |
| T-DOC-04 | PDF create/read | `create_pdf` + `read_pdf` | valid PDF; text read back | P0 |
| T-DOC-05 | Office extension guard | `write_text` to `.docx` | rejected; directs to office MCP | P1 |
| T-DOC-06 | Persian OCR | `read_pdf` on a scanned Persian PDF | text extracted (or `Blocked` if Tesseract/tessdata absent, with note) | P1 |
| T-DOC-07 | Word COM workflow | `VERIFY-OFFICE-RTL.py` on a machine with Word | Persian Word/PDF generation verified | P2 |
| T-DOC-08 | Path policy | create outside approved folders | rejected | P0 |

### K. Models and runtime

| ID | Test | Method | Expected | Prio |
|---|---|---|---|---|
| T-MOD-01 | Model import | `TEST-MODEL-IMPORT.py`; import a GGUF folder | all models registered even with preset section | P1 |
| T-MOD-02 | `models.ini` | inspect after import | one startup model, unknown fields kept, limit/ctx correct | P1 |
| T-MOD-03 | Invalid model input | bad path, bad ctx, duplicate | rejected with clear message | P1 |
| T-MOD-04 | Model load (1.7B) | `small_model_probe.py --model $M17` | loads; 4/4 tool cases; watchdog not tripped | P0 |
| T-MOD-05 | Model load (4B) | `small_model_probe.py --model $M4B` | loads; 4/4 tool probe; watchdog not tripped | P1 |
| T-MOD-06 | Context size | ctx 4096 / 8192 | fits; free RAM reported; no freeze | P0 |
| T-MOD-07 | Backend selection | `hardware.py` Vulkan vs CPU | correct backend; Vulkan requires driver | P1 |
| T-MOD-08 | Router mode | llama-server `--router` with one model | `/v1/models` lists model; one model at a time | P1 |
| T-MOD-09 | Memory watchdog | lower floor artificially | server terminated before freeze | P0 |
| T-MOD-10 | Model speed / TTFT | `measure_baseline.py` v1 style | <= 5% slower; TTFT <= 10% later | P1 |

### L. Control Center (Qt 6)

| ID | Test | Method | Expected | Prio |
|---|---|---|---|---|
| T-UI-01 | Startup / tabs | launch `paiesta-control.exe` | 7 tabs incl. Mind; no heavy scan at startup | P0 |
| T-UI-02 | About / version | open About | "Installed version: 2.0.0" | P1 |
| T-UI-03 | Language switch | English <-> Persian | all labels switch; RTL layout correct | P1 |
| T-UI-04 | Mind tab — QAD | list, search, edit, delete | operations call `mind_cli.py`; results refresh | P0 |
| T-UI-05 | Mind tab — Skillbook | list, activate, retire, rollback | state changes reflected | P0 |
| T-UI-06 | Mind tab — Chronicle | list episodes | read-only view | P1 |
| T-UI-07 | Mind tab — Proposals | approve, reject, rollback | versioned change applied/reverted | P0 |
| T-UI-08 | Mind tab — Learning switch | toggle on/off | takes effect immediately; `mind_cli learning` state matches | P0 |
| T-UI-09 | Mind tab — Backup/Export/Wipe | run each | backup created; export file; wipe requires confirmation | P0 |
| T-UI-10 | Mind tab idle budget | measure idle CPU/RAM | within 1.0 UI budget; no background scan | P1 |
| T-UI-11 | Models tab | add/edit/remove, recommendations | policy enforced; restart postponed correctly | P1 |
| T-UI-12 | Agent tab | validate config, connect/disconnect | independent and reversible | P1 |
| T-UI-13 | Tasks tab | list rows, labels, descriptions | matches scheduler DB | P1 |
| T-UI-14 | Diagnostics / Resources | service states, telemetry off-thread | UI stays responsive | P1 |
| T-UI-15 | Mind CLI concurrency | trigger two Mind commands | second returns "already running" | P1 |

### M. Agent layer and OpenCode integration

| ID | Test | Method | Expected | Prio |
|---|---|---|---|---|
| T-AGT-01 | `opencode.json` | inspect | 6 MCP servers incl. `paiesta-mind`; `qad-memory` holds QAD only; paths absolute to root | P0 |
| T-AGT-02 | MCP server discovery | `CHECK-OPENCODE.ps1` with OpenCode running | all expected servers found under root; no foreign process | P1 |
| T-AGT-03 | Skills discovery | list `%USERPROFILE%\.config\opencode\skills` | base skills + learned skills visible | P1 |
| T-AGT-04 | `AGENTS.md` contract | inspect payload + root | no auto-edit; contract describes logging at end of verified work | P1 |
| T-AGT-05 | Hook/plugin capture (V2-B04) | inspect installed OpenCode version | automatic episode capture + compaction behaviour verified or documented as open | P1 |
| T-AGT-06 | Session tool profile | start a session | only profile tools offered; context fits | P0 |
| T-AGT-07 | Agent-level benchmark | `run_benchmark_agent.py` with 1.7B and 4B | numbers recorded; failures understood | P1 |

### N. Supervisor and services

| ID | Test | Method | Expected | Prio |
|---|---|---|---|---|
| T-SUP-01 | Start all | Control Center Start All | llama-server, scheduler, searxng, opencode start in order | P0 |
| T-SUP-02 | Stop all | Stop All | owned processes stopped; no orphans | P0 |
| T-SUP-03 | Ownership check | kill/stop a foreign process on a managed port | refuses to stop unowned/reused PID | P0 |
| T-SUP-04 | Crash recovery | kill a managed service | supervisor restarts or reports stopped; no duplicate | P1 |
| T-SUP-05 | Port conflicts | occupy 9931/8888/8891 | clear error; no silent bind failure | P1 |
| T-SUP-06 | Service state labels | inspect states | Healthy / Router ready / Stopped / Error accurate | P1 |

### O. Security and privacy

| ID | Test | Method | Expected | Prio |
|---|---|---|---|---|
| T-SEC-01 | Secret filter (QAD + Chronicle) | write passwords/tokens/cookies | rejected; sensitivity label | P0 |
| T-SEC-02 | File policy | traversal `..`, absolute outside, reserved names, symlink/junction | rejected | P0 |
| T-SEC-03 | Kill switches | `PAIESTA_MIND=off`, per-layer switches | all Mind writes/consolidation/skills refuse | P0 |
| T-SEC-04 | Wipe confirmation | `mind_cli wipe` without confirm | requires confirmation; data intact until confirmed | P0 |
| T-SEC-05 | Export scope | `mind_cli export` | exports Mind data only; no secrets leaked | P1 |
| T-SEC-06 | No arbitrary code | scheduler + skills + proposals | no shell/code execution path | P0 |
| T-SEC-07 | Network scope | `web_read` / `web_search` | loopback SearXNG; HTTPS validation on | P1 |
| T-SEC-08 | Logs | inspect logs | no secrets or full user text in logs | P1 |

### P. Data lifecycle

| ID | Test | Method | Expected | Prio |
|---|---|---|---|---|
| T-DAT-01 | Backup | `mind_cli backup` | consistent SQLite backup of all three files + skills folder | P0 |
| T-DAT-02 | Restore | `mind_cli restore <backup>` | counts match; explicit confirmation | P0 |
| T-DAT-03 | Export | `mind_cli export` | readable JSON; all layers | P1 |
| T-DAT-04 | Wipe | `mind_cli wipe` | all three files + learned skills cleared; base skills untouched | P0 |
| T-DAT-05 | Migration | see T-INST-07/08/09 | no data loss; rollback keeps later writes separate | P0 |
| T-DAT-06 | Integrity | `PRAGMA integrity_check` on all three DBs after each operation | `ok` | P0 |

### Q. Performance and efficiency budgets

| ID | Test | Method | Expected | Prio |
|---|---|---|---|---|
| T-PERF-01 | Recall p95 | `TEST-MIND-BUDGET.py` / `measure_baseline_v2.py` | <= 50 ms over 5,000 memories | P0 |
| T-PERF-02 | Pressure p95 | 10,000 episodes + 2,000 memories | <= 50 ms | P1 |
| T-PERF-03 | Context budget | `measure_baseline_v2.py` | memory-documents profile <= 2,500 est tokens; full 52 tools reported | P0 |
| T-PERF-04 | File sizes | sizes report | QAD bounded; Chronicle growth/day reported | P1 |
| T-PERF-05 | Model speed | v1 method | <= 5% slower; TTFT <= 10% later | P1 |
| T-PERF-06 | Idle overhead | idle Control Center + Mind | within 1.0 budget | P1 |

### R. Benchmark and evaluation

| ID | Test | Method | Expected | Prio |
|---|---|---|---|---|
| T-BEN-01 | 30-task direct | `run_benchmark.py` on `tasks-v2.3.json` | 30/30; 3/3 gap probes | P0 |
| T-BEN-02 | "About the past" (10 Q) | `measure_baseline_v2.py` | focused >= 8/10; typed >= 6/10; stale only new | P0 |
| T-BEN-03 | Agent-level | `run_benchmark_agent.py` 1.7B / 4B | numbers recorded; failures categorised | P1 |
| T-BEN-04 | Efficiency curve | three points (baseline, Stage 2, Stage 3) | improvement claimed only with numbers | P1 |
| T-BEN-05 | Repeat groups | 12 tasks in 4 repeat groups | steps/tokens >= 30% lower on repeat | P1 |
| T-BEN-06 | Wrong memories | manual review of 50 samples | <= 10% irrelevant/contradictory | P1 |
| T-BEN-07 | Fixture hashes | `benchmark.sha256`, `fixtures.sha256` | match; frozen files untouched | P0 |

### S. Release packaging

| ID | Test | Method | Expected | Prio |
|---|---|---|---|---|
| T-REL-01 | Clean package | inspect zip contents | no user data, models, caches, logs, build output, `.venv` | P0 |
| T-REL-02 | File list + hashes | compare zip vs `.sha256` | 227 entries; 0 bad/extra/missing | P0 |
| T-REL-03 | Zip hash | `sha256sum` zip vs inventory | matches `RELEASE-INVENTORY.json` | P0 |
| T-REL-04 | Notices | `THIRD-PARTY-NOTICES.md`, `LICENSING-POLICY.md` | current; no new runtime dependency unlisted | P1 |
| T-REL-05 | Version single source | see T-INST-11 | consistent | P1 |
| T-REL-06 | Package smoke | run T-AUTO-14 against `$PKG` | 30/30 | P0 |
| T-REL-07 | Decision record | `RELEASE-DECISION-RECORD-2.0.0.md` | evidence table complete; limits honest | P0 |
| T-REL-08 | Publication gate | V2-R06 | not published without owner approval | P0 |

---

## 4. Debug focus — known risks to attack first

These are the places most likely to hide bugs before release. Treat each as a
mandatory investigation, not only a checkbox.

1. **Agent-level tool selection with small models.** 1.7B Q5_K_M passed 17/30
   and 4B Q3_K_S 9/30 with 19 tools. Investigate: missing tool calls (model
   answers from memory), multi-step chaining, malformed tool-call JSON, and
   the 4B Q3_K_S weakness on Persian "remember/save". Check whether a
   smaller per-task tool subset or a stronger system prompt improves results.
2. **OpenCode hook/plugin (V2-B04).** Verify automatic episode capture and
   compaction against the installed OpenCode version; do not assume newer
   documentation features.
3. **Efficiency curve (V2-E04).** Capture the three-point curve or record the
   exception explicitly.
4. **SearXNG engine flakiness.** duckduckgo CAPTCHA, qwant timeout, bing
   throttling. Verify fallback and that a down service blocks rather than
   fails web tasks.
5. **TLS trust chain.** Verify `truststore -> certifi -> default` on a machine
   without `truststore` and without the Cloudflare root.
6. **Persian OCR.** Confirm whether Tesseract + `fas` tessdata are present;
   otherwise record `Blocked`.
7. **4B Q3_K_S tool-calling.** Confirm whether a higher-bit 4B fixes the
   intent-recognition failures; document the quantization caveat.
8. **Scheduler + consolidation concurrency.** Ensure idle gate, crash
   recovery and atomic watermark hold under interruption.
9. **Mind tab concurrency and wipe safety.** Two Mind commands at once; wipe
   must require confirmation and leave base skills intact.
10. **Installer/upgrade on a clean machine.** The sandbox has run the
    migration rehearsal, but a full `INSTALL-CORE.ps1` run on an empty folder
    and an upgrade of a real 1.0.0 install remain the highest-value P0 checks.

---

## 5. Release gate

Publication (V2-R06) is allowed only when:

- Every `P0` row is `Pass`.
- Every `P1` row is `Pass` or has a written exception in
  `RELEASE-DECISION-RECORD-2.0.0.md`.
- The 30-task direct benchmark is 30/30 on the shipped package.
- Migration and rollback rehearsal is 17/17 on the shipped package.
- The package hash list verifies (0 bad/extra/missing) and matches the
  inventory.
- No commit, push, tag or publication happens without the owner's explicit
  approval.

### Suggested execution order

1. Tier 0 automated suite (section 2): T-AUTO-01..20.
2. Clean install + upgrade + rollback on E3 (section A).
3. Mind layers, consolidation, reflection, scheduler (sections B–G).
4. MCP modules, web, documents, models (sections H–K).
5. Control Center and agent layer (sections L–M).
6. Supervisor, security, data lifecycle, performance (sections N–Q).
7. Benchmarks and release packaging (sections R–S).
8. Fill the evidence table and the release decision record.
