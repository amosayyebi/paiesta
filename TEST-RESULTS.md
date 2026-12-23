# Paiesta test results

> Real results from Paiesta self-test runs. Every number below comes directly from a `paiesta-selftest/1` JSON report produced by `scripts/selftest.py`; nothing is estimated or edited by hand.

## Latest run

**In one sentence:** On Windows 11 (13th Gen Intel(R) Core(TM) i3-1305U, 7.7 GiB RAM, cpu backend), Paiesta Core 2.0.0-beta.1 passed 27 of 30 self-test checks with 0 failures and 3 skips (deep mode, 2026-12-22 UTC).

| Field | Value |
|---|---|
| Version | 2.0.0-beta.1 |
| Generated (UTC) | 2026-12-22T02:54:27+00:00 |
| Mode | deep |
| Duration | 73.0 s |
| Platform | Windows-11-10.0.26300-SP0 |
| CPU | 13th Gen Intel(R) Core(TM) i3-1305U |
| RAM | 7.7 GiB |
| Backend | cpu |
| Report file | `test-results/runs/2026-12-22-beta1-deep.json` |

### Summary

| Total | Pass | Fail | Skip | Blocked |
|---:|---:|---:|---:|---:|
| 30 | 27 | 0 | 3 | 0 |

### By category

| Category | Total | Pass | Fail | Skip | Blocked |
|---|---:|---:|---:|---:|---:|
| catalog | 4 | 4 | 0 | 0 | 0 |
| data | 4 | 4 | 0 | 0 | 0 |
| deep | 3 | 2 | 0 | 1 | 0 |
| environment | 6 | 6 | 0 | 0 | 0 |
| mind | 7 | 7 | 0 | 0 | 0 |
| security | 2 | 2 | 0 | 0 | 0 |
| services | 4 | 2 | 0 | 2 | 0 |

### Checks

| ID | Category | Check | Status | Detail |
|---|---|---|---|---|
| ENV-01 | environment | Paiesta version | pass | 2.0.0-beta.1 |
| ENV-02 | environment | Python runtime | pass | 3.14.10 |
| ENV-03 | environment | SQLite runtime | pass | 3.50.4 |
| ENV-04 | environment | Operating system | pass | Windows-11-10.0.26300-SP0 |
| ENV-05 | environment | Hardware detection | pass | {"cpu": "13th Gen Intel(R) Core(TM) i3-1305U", "physical_cores": 5, "logical_cores": 6, "ram_gib": 7.7, "ram_free_gib": 3.15, "gpus": [{"name": "Intel(R) UHD Graphics", "vendor": "intel", "vram_gib": 0.0, "driver": "",… |
| ENV-06 | environment | Free memory | pass | 3242 MiB free |
| CAT-01 | catalog | Module catalog and tool profiles | pass | 6 modules, 52 tools; profiles: memory-documents=15 tools/2413 tok, search=16 tools/2534 tok, scheduler=19 tools/3019 tok, full=52 tools/8096 tok |
| CAT-02 | catalog | Session tool profile budget | pass | memory-documents 15 tools, 2413 est tokens (<= 2500) |
| CAT-03 | catalog | MCP catalog and DB smoke | pass | Offline MCP1 catalog and database checks passed. |
| CAT-04 | catalog | MCP module controller (auto/resident) | pass | 6 modules, 52 tools: general=5, qad=16, mind=4, office=10, user_documents=13, scheduler_mcp=4 |
| MIND-01 | mind | Mind store | pass | PASS: 29 checks. Data dir: <temp-dir> |
| MIND-02 | mind | Consolidation | pass | ALL PASS: 31 checks (Stage 2 consolidation) |
| MIND-03 | mind | Skillbook | pass | ALL PASS: 26 checks (Stage 3 skill engine) |
| MIND-04 | mind | Budgets and pressure | pass | ALL PASS: 24 checks (Stage 4 budgets and pressure) |
| MIND-05 | mind | Mind CLI | pass | ALL PASS: 21 checks (Stage 5 Mind CLI) |
| MIND-06 | mind | Reflection and proposals | pass | ALL PASS: 16 checks (Stage 6 reflection and proposals) |
| MIND-07 | mind | Self-development E2E | pass | ALL PASS: 16 checks (Stage 6 D04 end-to-end self-development) |
| DATA-01 | data | Integrity: qad.sqlite | pass | qad.sqlite: ok |
| DATA-02 | data | Integrity: chronicle.sqlite | pass | chronicle.sqlite: ok |
| DATA-03 | data | Integrity: skillbook.sqlite | pass | skillbook.sqlite: ok |
| DATA-04 | data | Mind database sizes | pass | qad.sqlite=116.0 KiB, chronicle.sqlite=0.0 KiB, skillbook.sqlite=0.0 KiB |
| SVC-01 | services | Scheduler service health | skip | scheduler service not running on 127.0.0.1:8891 |
| SVC-02 | services | llama-server router health | skip | llama-server not running on 127.0.0.1:9931 |
| SVC-03 | services | SearXNG health | pass | HTTP 200 |
| SVC-04 | services | OpenCode configuration | pass | 8 MCP servers configured |
| SEC-01 | security | File policy rejects traversal | pass | path traversal rejected |
| SEC-02 | security | Mind kill switch (PAIESTA_MIND=off) | pass | BLOCKED |
| DEEP-01 | deep | Live web search (SearXNG) | pass | result_count=3 |
| DEEP-02 | deep | Document create and verify | pass | docx verify ok=True |
| DEEP-03 | deep | llama-server model health | skip | llama-server not reachable on 127.0.0.1:9931 |

## Run history

| Date (UTC) | Version | Mode | Total | Pass | Fail | Skip | Blocked | Report |
|---|---|---|---:|---:|---:|---:|---:|---|
| 2026-12-22 | 2.0.0-beta.1 | deep | 30 | 27 | 0 | 3 | 0 | `test-results/runs/2026-12-22-beta1-deep.json` |

## How these results are produced

- The self-test is voluntary and local: **Diagnostics → Self-test** in the Qt Control Center, or `python scripts/selftest.py --deep --json` inside a Paiesta installation.
- It writes a `paiesta-selftest/1` JSON report to `data/selftest/` and `outputs/selftest/`; nothing is uploaded.
- To publish a new run, copy the report JSON into `test-results/runs/` and run `python test-results/update_results.py` (or pass the JSON path directly). This regenerates this file and `test-results/latest.json`.

## Honest notes

- `skip` means a service was not running or an optional dependency was unavailable; it is neither a pass nor a failure.
- Results come from one reference machine and are not product guarantees.
- The self-test covers environment, catalog and tool profiles, Mind unit suites, data integrity, security and optional deep web/document/model checks; it is not an agent-level benchmark.
