# Paiesta test results

> Real results from Paiesta self-test runs. Every number below comes directly from a `paiesta-selftest/1` JSON report produced by `scripts/selftest.py`; nothing is estimated or edited by hand.

## Latest run

**In one sentence:** On Windows 11 (13th Gen Intel(R) Core(TM) i3-1305U, 7.7 GiB RAM, cpu backend), Paiesta Core 2.1.1 passed 25 of 28 self-test checks with 0 failures and 3 skips (standard mode, 2026-12-25 UTC).

| Field | Value |
|---|---|
| Version | 2.1.1 |
| Generated (UTC) | 2026-12-25T10:23:23+00:00 |
| Mode | standard |
| Duration | 91.7 s |
| Platform | Windows-11-10.0.26300-SP0 |
| CPU | 13th Gen Intel(R) Core(TM) i3-1305U |
| RAM | 7.7 GiB |
| Backend | cpu |
| Report file | `test-results/runs/selftest-20261225-2.1.1-standard.json` |

### Summary

| Total | Pass | Fail | Skip | Blocked |
|---:|---:|---:|---:|---:|
| 28 | 25 | 0 | 3 | 0 |

### By category

| Category | Total | Pass | Fail | Skip | Blocked |
|---|---:|---:|---:|---:|---:|
| catalog | 4 | 4 | 0 | 0 | 0 |
| data | 4 | 4 | 0 | 0 | 0 |
| environment | 6 | 6 | 0 | 0 | 0 |
| mind | 7 | 7 | 0 | 0 | 0 |
| security | 2 | 2 | 0 | 0 | 0 |
| services | 5 | 2 | 0 | 3 | 0 |

### Checks

| ID | Category | Check | Status | Detail |
|---|---|---|---|---|
| ENV-01 | environment | Paiesta version | pass | 2.1.1 |
| ENV-02 | environment | Python runtime | pass | 3.14.10 |
| ENV-03 | environment | SQLite runtime | pass | 3.50.4 |
| ENV-04 | environment | Operating system | pass | Windows-11-10.0.26300-SP0 |
| ENV-05 | environment | Hardware detection | pass | {"cpu": "13th Gen Intel(R) Core(TM) i3-1305U", "physical_cores": 5, "logical_cores": 6, "ram_gib": 7.7, "ram_free_gib": 1.6, "gpus": [{"name": "Intel(R) UHD Graphics", "vendor": "intel", "vram_gib": 0.0, "driver": "", "… |
| ENV-06 | environment | Free memory | pass | 1671 MiB free |
| CAT-01 | catalog | Module catalog and tool profiles | pass | 6 modules, 53 tools; profiles: memory-documents=17 tools/2656 tok, search=18 tools/2777 tok, scheduler=21 tools/3262 tok, agent=10 tools/1361 tok, shell=42 tools/6253 tok, full=53 tools/8212 tok |
| CAT-02 | catalog | Session tool profile budget | pass | memory-documents 17 tools, 2656 est tokens (<= 2900); over budget: none |
| CAT-03 | catalog | MCP catalog and DB smoke | pass | Offline MCP1 catalog and database checks passed. |
| CAT-04 | catalog | MCP module controller (auto/resident) | pass | 6 modules, 53 tools: general=5, qad=16, mind=5, office=10, user_documents=13, scheduler_mcp=4 |
| MIND-01 | mind | Mind store | pass | PASS: 29 checks. Data dir: <install-root> |
| MIND-02 | mind | Consolidation | pass | ALL PASS: 31 checks (Stage 2 consolidation) |
| MIND-03 | mind | Skillbook | pass | ALL PASS: 26 checks (Stage 3 skill engine) |
| MIND-04 | mind | Budgets and pressure | pass | ALL PASS: 33 checks (Stage 4 budgets and pressure) |
| MIND-05 | mind | Mind CLI | pass | ALL PASS: 21 checks (Stage 5 Mind CLI) |
| MIND-06 | mind | Reflection and proposals | pass | ALL PASS: 16 checks (Stage 6 reflection and proposals) |
| MIND-07 | mind | Self-development E2E | pass | ALL PASS: 16 checks (Stage 6 D04 end-to-end self-development) |
| DATA-01 | data | Integrity: qad.sqlite | pass | qad.sqlite: ok |
| DATA-02 | data | Integrity: chronicle.sqlite | pass | chronicle.sqlite: ok |
| DATA-03 | data | Integrity: skillbook.sqlite | pass | skillbook.sqlite: ok |
| DATA-04 | data | Mind database sizes | pass | qad.sqlite=116.0 KiB, chronicle.sqlite=0.0 KiB, skillbook.sqlite=0.0 KiB |
| SVC-01 | services | Scheduler service health | skip | scheduler service not running on 127.0.0.1:8891 |
| SVC-02 | services | llama-server router health | skip | llama-server not running on 127.0.0.1:9931 |
| SVC-03 | services | SearXNG health | skip | SearXNG not running on 127.0.0.1:8888 |
| SVC-04 | services | OpenCode configuration | pass | 8 MCP servers configured |
| SVC-05 | services | Shell connection (Code Mode, tool profile, tool-capable model) | pass | codemode-on=none; no-profile=none; unknown-profile=none; default=bonsai-2 tools=True |
| SEC-01 | security | File policy rejects traversal | pass | path traversal rejected |
| SEC-02 | security | Mind kill switch (PAIESTA_MIND=off) | pass | BLOCKED |

## Estimated change vs previous run

Directional estimate from the self-test only — **not a controlled benchmark**. The self-test measures correctness and health, not agent throughput or answer quality.

| Metric | 2.1.0 | 2.1.1 | Change |
|---|---:|---:|---:|
| Pass rate, all checks | 89.3% (25/28) | 89.3% (25/28) | 0.0 pp |
| Pass rate, runnable checks | 100.0% (25/25) | 100.0% (25/25) | 0.0 pp |
| Failures | 0 | 0 | 0 |
| Skips | 3 | 3 | 0 |
| Duration | 65.1 s | 91.7 s | +40.9% |
| Tools in catalog | 53 | 53 | 0 |
| Tool profiles | 6 | 6 | 0 |
| Mind budget checks | 33 | 33 | 0 |

**Estimated performance improvement: ~0% measurable by the self-test.** Both runs pass 100% of runnable checks with 0 failures, so the self-test shows no regression and no measurable gain. The self-test is a health and correctness check, not an agent-level benchmark; new capabilities are covered by dedicated suites (`TEST-2.0.0.py` 36/36, `TEST-BETA2.py` 41/41, Qt `tst_core` 46/46) and are not reflected in this score.

## Run history

| Date (UTC) | Version | Mode | Total | Pass | Fail | Skip | Blocked | Report |
|---|---|---|---:|---:|---:|---:|---:|---|
| 2026-12-25 | 2.1.1 | standard | 28 | 25 | 0 | 3 | 0 | `test-results/runs/selftest-20261225-2.1.1-standard.json` |
| 2026-12-25 | 2.1.0 | standard | 28 | 25 | 0 | 3 | 0 | `test-results/runs/selftest-20261225-2.1.0-standard.json` |
| 2026-12-25 | 2.0.2 | standard | 28 | 25 | 0 | 3 | 0 | `test-results/runs/selftest-20261225-2.0.2-standard.json` |
| 2026-12-24 | 2.0.1 | standard | 27 | 23 | 0 | 4 | 0 | `test-results/runs/selftest-20261224-2.0.1-standard.json` |
| 2026-12-23 | 2.0.0 | deep | 30 | 25 | 0 | 5 | 0 | `test-results/runs/selftest-20261223-2.0.0-deep.json` |
| 2026-12-22 | 2.0.0-beta.1 | deep | 30 | 27 | 0 | 3 | 0 | `test-results/runs/2026-12-22-beta1-deep.json` |

## How these results are produced

- The self-test is voluntary and local: **Diagnostics → Self-test** in the Qt Control Center, or `python scripts/selftest.py --deep --json` inside a Paiesta installation.
- It writes a `paiesta-selftest/1` JSON report to `data/selftest/` and `outputs/selftest/`; nothing is uploaded.
- To publish a new run, copy the report JSON into `test-results/runs/` and run `python test-results/update_results.py` (or pass the JSON path directly). This regenerates this file and `test-results/latest.json`.

## Honest notes

- `skip` means a service was not running or an optional dependency was unavailable; it is neither a pass nor a failure. A `skip` can also be environmental (a service was slow or unreachable at run time) rather than a product regression.
- Results come from one reference machine and are not product guarantees.
- The self-test covers environment, catalog and tool profiles, Mind unit suites, data integrity, security and optional deep web/document/model checks; it is not an agent-level benchmark.
