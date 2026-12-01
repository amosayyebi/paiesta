# RC2.4 integrated — release gate (2026-12-01)

**Private candidate only. No public release clearance.**

## Verified in this build
- RC2.4 baseline manifest: 3 hashes matched; patch payload: 10 hashes matched.
- Re-ran original RC2.4 patch/restore test: preservation, three runs, duplicate guard, pause/resume/run-now, rollback, interrupted-run recovery, live independent service and no replay passed on Linux.
- Six runtime downloader unit tests passed.
- Simulated fresh template copy, configuration generation with seven MCP server entries, disabled legacy Mizito, empty QAD and buffer, three atomic memory/history runs and completed-state limit passed. Windows path substitution was checked as template output, not Windows execution.
- All 73 files under the original MCP directory preserved byte-for-byte; added scheduler MCP only. No changes to original office/QAD/search/Mizito tools.
- Removed seven obsolete CLI-based job registration/runner/example files from the fresh installer (not from user's existing installation); updated contradictory AGENTS verification wording.
- Static screen: 1204 files before final docs/checksums; 97 custom Python files parsed; no matches for selected username/test marker, private-key header and token patterns; no prohibited runtime/data files found. See SCAN-RESULTS.json. This is not a comprehensive secret scanner or vulnerability audit.

## Licensing / provenance blockers
- Original Payesta code: owner has not chosen a final license. Apache-2.0 is a proposal only. Do not label the complete bundle Apache-2.0.
- SearXNG vendored source: AGPL-3.0; LICENSE and AUTHORS preserved. Determine exact upstream revision and document Windows modifications. Source compliance and notices required. https://github.com/searxng/searxng
- PyMuPDF: AGPLv3 or commercial. Direct imports in office.py, user_documents.py, searxng_mcp.py. Assess combined-work boundaries and commercial Pro obligations before public distribution; consider licensed commercial use or a compatible alternative later. https://pymupdf.io/licensing
- Mizito connector: MIT (Erfouni), license retained. Verify unofficial API terms and optional integration's permission model. Example credentials blank, disabled by default, legacy protocol.
- llama.cpp MIT, runtime binaries excluded; exact downloaded runtime/CUDA notices and model licenses/provenance need review.
- OpenCode Desktop, plugin, Python packages, frontend dependencies: exact installed versions, transitive licenses and vulnerabilities must be inventoried. Several requirements are version ranges; not reproducible across clean machines yet. No vulnerability database scan performed. Word and font external, not bundled.

## Security / runtime blockers
- Scheduler loopback health server on port 8891 accepts only GET /health in reviewed code. Task management is through local MCP/CLI and SQLite, not an exposed HTTP write API. No arbitrary code execution in scheduler actions. Local filesystem and process access remain trust boundaries; no multi-user security claim. Further review of authorization, interrupted runs, denial of service, SQLite corruption/locking and external search content needed.
- Existing OpenCode Automations and Windows tasks are separate; old jobs must be paused/disabled by user, not automatically migrated. Unlimited writes explicitly authorized only; cap acceptance tests.
- Fixed ports prevent concurrent independent installs. Stop previous services first. Verify port ownership, profile isolation, and desktop lifecycle after each OpenCode upgrade.
- SearXNG install generates a random local secret from template. Default example keys are blank. Verify local-only binding and credential handling on Windows. Do not expose services publicly.
- Windows installation, dependency inventory/vulnerability scan, independent secret scan, exact upstream provenance, license decision and clean-machine test remain. No GitHub transfer in this build.

## Known limitations
Scheduled web search not end-to-end validated; no arbitrary agent prompts, shell jobs, unattended Mizito writes or chat notifications. Search quality varies, model tool arguments may be incorrect, GPU monitoring is NVIDIA-specific. RC2.4 release candidate retains existing tested tool implementations. Do not use for unattended high-impact industrial control without separate safety validation.
