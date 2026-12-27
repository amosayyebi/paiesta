# Paiesta 2.0.0-beta.1 — Detailed test results (reference machine)

> Historical beta 1 reference results. Beta 2 automated acceptance and
> regression results are recorded in `RESULTS-BETA2.md`.

This document records the detailed test run that was used to qualify the
2.0.0-beta.1 package. It is packaged next to `TEST-PLAN.md` so that the plan
and the observed results travel together. The structured machine-readable
report from the automated self-test is `results-selftest-20261222.json`.

## Reference hardware and environment

| Item | Value |
|---|---|
| Operating system | Windows 11 (10.0.26300) |
| CPU | 13th Gen Intel Core i3-1305U (5 physical / 6 logical cores) |
| RAM | 7.7 GiB total (≈ 3.0–3.2 GiB free during tests) |
| GPU | Intel UHD Graphics (integrated), Vulkan runtime present, no discrete VRAM |
| Free disk | 33.36 GiB |
| Python (MCP 1) | 3.14.10, `mcp` 1.30.0 |
| SQLite | 3.50.4 |
| Qt | 6.8.3, MSVC 2022 x64, Release |
| llama.cpp | b12708, Vulkan build |
| Models tested | Qwen3-1.7B Q5_K_M; Qwen3-4B-Instruct-2507 Q3_K_S |

> Hardware note: models larger than ~2 GiB are not loaded on this machine
> because they exhaust RAM and freeze the desktop. This is a hardware limit,
> not a package defect.

## Suite summary

| Suite | Result | Notes |
|---|---|---|
| Automated self-test (deep) | 27 pass / 0 fail / 3 skip (30 total) | `scripts/selftest.py --deep`, installed layout |
| Mind unit suites | 163 checks pass | 29 + 31 + 26 + 24 + 21 + 16 + 16 |
| Qt core tests (`tst_core`) | 45 passed, 0 failed | includes `SelfTestBridge` |
| MCP catalog / module controller | 6 modules, 52 tools | auto == resident |
| Direct tool benchmark | 30 / 30 pass | `tasks-v2.3.json`, local SearXNG |
| Gap probes | 3 / 3 pass | retrieval and tool selection |
| Agent benchmark (1.7B) | 17 / 30 | tool selection + execution + answer |
| Agent benchmark (4B Q3_K_S) | 9 / 30 | smaller quant degrades tool use |
| Model tool-use probes | 4 / 4 each | 1.7B and 4B |
| Migration rehearsal | 17 / 17 | 1.0.0 → 2.0.0-beta.1 → rollback |
| Installer tests | 12 passed | `TEST-INSTALLERS.py` |
| Model import test | 1 passed | `TEST-MODEL-IMPORT.py` |
| SearXNG clean install | 5 / 5 pass | web trust and JSON output |

## Automated self-test — per-check results

Run from the installed layout with `scripts/selftest.py --deep`. `skip` means
a service was not running or an upstream engine was unavailable; it is not a
defect.

| ID | Category | Check | Status | Detail |
|---|---|---|---|---|
| ENV-01 | environment | Paiesta version | pass | 2.0.0-beta.1 |
| ENV-02 | environment | Python runtime | pass | 3.14.10 |
| ENV-03 | environment | SQLite runtime | pass | 3.50.4 |
| ENV-04 | environment | Operating system | pass | Windows-11-10.0.26300-SP0 |
| ENV-05 | environment | Hardware detection | pass | i3-1305U, 7.7 GiB RAM, Intel UHD, backend cpu |
| ENV-06 | environment | Free memory | pass | 3242 MiB free |
| CAT-01 | catalog | Module catalog and tool profiles | pass | 6 modules, 52 tools; 4 profiles |
| CAT-02 | catalog | Session tool profile budget | pass | memory-documents 15 tools, 2413 est tokens (≤ 2500) |
| CAT-03 | catalog | MCP catalog and DB smoke | pass | core_smoke passed |
| CAT-04 | catalog | MCP module controller (auto/resident) | pass | general=5, qad=16, mind=4, office=10, user_documents=13, scheduler_mcp=4 |
| MIND-01 | mind | Mind store | pass | 29 checks |
| MIND-02 | mind | Consolidation | pass | 31 checks |
| MIND-03 | mind | Skillbook | pass | 26 checks |
| MIND-04 | mind | Budgets and pressure | pass | 24 checks |
| MIND-05 | mind | Mind CLI | pass | 21 checks |
| MIND-06 | mind | Reflection and proposals | pass | 16 checks |
| MIND-07 | mind | Self-development E2E | pass | 16 checks |
| DATA-01 | data | Integrity: qad.sqlite | pass | ok |
| DATA-02 | data | Integrity: chronicle.sqlite | pass | ok |
| DATA-03 | data | Integrity: skillbook.sqlite | pass | ok |
| DATA-04 | data | Mind database sizes | pass | qad 116 KiB, chronicle 0 KiB, skillbook 0 KiB (fresh test data) |
| SVC-01 | services | Scheduler service health | skip | scheduler not running on 127.0.0.1:8891 |
| SVC-02 | services | llama-server router health | skip | llama-server not running on 127.0.0.1:9931 |
| SVC-03 | services | SearXNG health | pass | HTTP 200 |
| SVC-04 | services | OpenCode configuration | pass | 8 MCP servers configured |
| SEC-01 | security | File policy rejects traversal | pass | path traversal rejected |
| SEC-02 | security | Mind kill switch (PAIESTA_MIND=off) | pass | BLOCKED |
| DEEP-01 | deep | Live web search (SearXNG) | pass | result_count=3 |
| DEEP-02 | deep | Document create and verify | pass | docx verify ok=True |
| DEEP-03 | deep | llama-server model health | skip | llama-server not reachable on 127.0.0.1:9931 |

## Mind unit suites — per-suite detail

| Suite | Checks | Result |
|---|---|---|
| `TEST-MIND-STORE.py` | 29 | pass |
| `TEST-MIND-CONSOLIDATE.py` | 31 | pass |
| `TEST-MIND-SKILLBOOK.py` | 26 | pass |
| `TEST-MIND-BUDGET.py` | 24 | pass |
| `TEST-MIND-CLI.py` | 21 | pass |
| `TEST-MIND-REFLECT.py` | 16 | pass |
| `TEST-MIND-E2E.py` | 16 | pass |

## Benchmarks and model probes

### Direct tool benchmark (`tasks-v2.3.json`, local SearXNG)

- 30 tasks: **30 passed, 0 blocked, 0 failed**.
- Gap probes: **3 / 3**.

### Agent-level benchmark (real models)

| Model | Quant | Score | Notes |
|---|---|---|---|
| Qwen3-1.7B | Q5_K_M | 17 / 30 | web 5/5, memory 4/8, general 4/6, scheduler 2/6, document 2/5 |
| Qwen3-4B-Instruct-2507 | Q3_K_S | 9 / 30 | web 4/5, memory 2/8, general 2/6, scheduler 1/6, document 0/5 |

### Model load and tool-use probes

| Model | Load time | Throughput | Tool cases |
|---|---|---|---|
| Qwen3-1.7B Q5_K_M | 6.19 s | ≈ 16.7 tok/s | 4 / 4 |
| Qwen3-4B-Instruct-2507 Q3_K_S | 7.79 s | ≈ 6.1 tok/s | 4 / 4 |

## Efficiency measurements (Stage 7)

| Metric | Value |
|---|---|
| Retrieval accuracy (before → after) | 0.0 → 0.9 (retrieval), 0.3 → 1.0 (focused) |
| Recall latency p50 / p95 | 12.96 ms / 19.01 ms |
| Memory pressure p95 | 14.04 ms |
| Full tool profile | 52 tools, 8,096 estimated tokens |
| memory-documents profile | 15 tools, 2,413 estimated tokens (≤ 2,500) |
| Mind DB sizes | qad 588 KiB, chronicle 1,224 KiB, skillbook 28 KiB |

## Migration, installers and distribution

- Migration rehearsal: **17 / 17** checks true (1.0.0 → 2.0.0-beta.1 → 1.0.0);
  memories and scheduler task preserved; QAD schema v2; Chronicle and Skillbook
  created and removed on rollback; integrity ok; post-upgrade write not merged.
- `TEST-INSTALLERS.py`: **12 passed**.
- `TEST-MODEL-IMPORT.py`: **1 passed**.
- SearXNG clean install: **5 / 5** pass (managed native SearXNG on
  127.0.0.1:8888, JSON output, `truststore → certifi → default` TLS chain).
- Package: clean tree without user data, model weights, caches or build output;
  per-file SHA-256 list and zip hash verified.

## Known limits

- Agent-level benchmark with the tiny models available on this machine is
  partial (17/30 and 9/30). Tool-level correctness is 30/30; the remaining gap
  is model reasoning and tool-selection quality, not the MCP layer.
- The three-point efficiency curve was not measured at Stages 2/3.
- Live web search depends on upstream engine availability. In the installed
  layout run it passed with 3 results; when engines return CAPTCHA or time
  out, the self-test reports `skip` with the engine reason instead of a false
  failure.
- Models larger than ~2 GiB were not loaded on the 7.7 GiB reference machine.

## Reproduce

```powershell
$PY = ".venv-mcp1\Scripts\python.exe"
& $PY -X utf8 scripts\selftest.py --deep --json
& $PY -X utf8 scripts\core_smoke.py
& $PY -X utf8 scripts\TEST-MIND-STORE.py
& $PY -X utf8 scripts\TEST-MIND-CONSOLIDATE.py
& $PY -X utf8 scripts\TEST-MIND-SKILLBOOK.py
& $PY -X utf8 scripts\TEST-MIND-BUDGET.py
& $PY -X utf8 scripts\TEST-MIND-CLI.py
& $PY -X utf8 scripts\TEST-MIND-REFLECT.py
& $PY -X utf8 scripts\TEST-MIND-E2E.py
```
