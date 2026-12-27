# Paiesta self-test and release test evidence

This folder ships inside the Paiesta 2.1.1 package. It contains the
pre-release test plan, the detailed results from the reference machine, and a
structured self-test report.

| File | Purpose |
|---|---|
| `TEST-PLAN.md` | Full pre-release test plan: components, settings, behaviours, 187 test rows and 19 matrices (A–S). |
| `RESULTS.md` | Historical detailed results of the beta 1 reference-machine run, including the exact hardware and per-check outcomes. |
| `RESULTS-BETA2.md` | Beta 2 automated acceptance and regression results recorded in this environment. |
| `RESULTS-2.0.0.md` | Paiesta 2.0.0 stable automated acceptance, regression and Qt results recorded in this environment. |
| `RESULTS-2.0.1.md` | Paiesta 2.0.1 automated acceptance, regression and agent-benchmark results recorded in this environment. |
| `RESULTS-2.0.2.md` | Paiesta 2.0.2 automated acceptance, regression and shell-connection results recorded in this environment. |
| `RESULTS-2.1.0.md` | Paiesta 2.1.0 automated acceptance, regression and local-model-folder results recorded in this environment. |
| `RESULTS-2.1.1.md` | Paiesta 2.1.1 automated acceptance, regression and Qt Control Center deployment results recorded in this environment. |
| `results-selftest-20261222.json`, `results-selftest-20261224.json`, `results-selftest-20261225.json`, `results-selftest-20261225-2.1.0.json`, `results-selftest-20261225-2.1.1.json` | Structured JSON reports from the automated self-test (schema `paiesta-selftest/1`). |

## Running the self-test on your machine

Open the Control Center, go to **Diagnostics → Self-test**, tick the voluntary
consent box, optionally enable **deep checks**, and press **Run self-test**.
The run is local and asynchronous. It writes:

- `data/selftest/selftest-<timestamp>.json` and `data/selftest/latest.json`
- `outputs/selftest/latest.json` (the copy Paiesta can read)

Nothing is uploaded. You can also run the script directly:

```powershell
& .\.venv-mcp1\Scripts\python.exe -X utf8 scripts\selftest.py --deep --json
```

Exit code `0` means no check failed; exit code `2` means the report was written
but at least one check failed. `skip` means a service was not running or an
upstream dependency was unavailable; it is not a failure.

## Report schema

```json
{
  "schema": "paiesta-selftest/1",
  "version": "2.0.0",
  "mode": "standard | deep",
  "hardware": { "detected": { }, "backend": "cpu | vulkan | cuda" },
  "environment": { "python": "", "sqlite": "", "platform": "", "root": "", "free_mib": 0 },
  "summary": { "total": 0, "pass": 0, "fail": 0, "skip": 0, "blocked": 0, "by_category": { } },
  "checks": [
    { "id": "ENV-01", "category": "environment", "name": "", "status": "pass",
      "detail": "", "priority": "P0", "duration_ms": 0.0 }
  ]
}
```
