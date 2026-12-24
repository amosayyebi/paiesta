# Paiesta 2.0.1 â€” Automated verification results

Recorded: 2026-12-24
Environment: Windows, Python 3.14.10, MCP 1.x validation interpreter

## What 2.0.1 changes

2.0.1 keeps the 2.0.0 feature set and makes the existing infrastructure easier
for a local agent to use:

- The default `memory-documents` session profile adds `verify_docx` and
  `python_version` (17 tools, ~2,656 estimated tokens, budget 2,900).
  `search` adds the same (18 tools, budget 3,000); `scheduler` adds them
  alongside the bounded scheduler tools (21 tools, budget 3,500). The `agent`
  and `full` profiles are unchanged.
- Each profile declares `max_est_tokens`; the catalog tests fail if any profile
  exceeds its declared budget.
- `payload/core/AGENTS.md` is consolidated into a single current document.
- User-visible "Payesta" text is corrected to "Paiesta"; machine identifiers and
  on-disk fallback paths are unchanged.

## Self-test (non-deep)

`scripts/selftest.py --json` â€” 23 pass, 4 skip (services), 0 fail; version 2.0.1.

- `CAT-01` catalog: 6 modules, 53 tools; profiles memory-documents=17/2656,
  search=18/2777, scheduler=21/3262, agent=10/1361, full=53/8212 est tokens.
- `CAT-02` profile budget: pass, no profile over its declared budget.

The structured report ships as `results-selftest-20261224.json`.

## Regression suites on 2.0.1

- `scripts/TEST-2.0.0.py` â€” 36 checks pass (unchanged acceptance suite)
- `scripts/TEST-BETA2.py` â€” 41 checks pass
- `scripts/TEST-MIND-BUDGET.py` â€” 30 checks pass (adds per-profile budget checks)
- `scripts/core_smoke.py` â€” pass
- `scripts/TEST-MIND-STORE.py` â€” 29 checks pass
- `scripts/TEST-MIND-CONSOLIDATE.py` â€” 31 checks pass
- `scripts/TEST-MIND-SKILLBOOK.py` â€” 26 checks pass
- `scripts/TEST-MIND-CLI.py` â€” 21 checks pass
- `scripts/TEST-MIND-REFLECT.py` â€” 16 checks pass
- `scripts/TEST-MIND-E2E.py` â€” 16 checks pass
- `TEST-MODULE-CONTROLLER.py` â€” pass

## Agent-level benchmark (2.0.1 vs 2.0.0)

Same 30-task suite, runner and flags; only the tool profiles changed:

| Model | 2.0.0 | 2.0.1 |
|---|---:|---:|
| Ternary-Bonsai-2-4B-Q2_0 | 20/30 | 24/30 |
| Qwen3-1.7B-Q5_K_M | 17/30 | 21/30 |
| Qwen3-4B-Instruct-2507-Q3_K_S | 10/30 | 14/30 |
| Ternary-Bonsai-2-2B-Q2_0 | 10/30 | 15/30 |
| gemma-4-E2B-it-Q3_K_S | 13/30 | 15/30 |
| All models | 70/150 | 89/150 (+19, +12.7 pp) |

GEN-06 (runtime Python version) went 0/5 -> 5/5 and DOC-02 (Word + verify)
0/5 -> 4/5. See the release notes and `agent-benchmark/` on `main` for the
full per-task records.

## Scope notes

- Vision/mmproj management and the model capability registry are unchanged from
  2.0.0.
- Numbers are single samples from one reference machine; small per-model deltas
  are within run-to-run noise (the 1.7B model varied by +/-4 tasks between runs
  of the same package).