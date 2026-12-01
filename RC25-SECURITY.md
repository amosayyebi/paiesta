# Payesta RC2.5 security preview — private validation only

Base: integrated RC2.4 validated by owner on Windows. Do not overwrite that installation. This preview is not a public release or a claim of security clearance.

## Changes
- Scheduler enforces 1–100 runs per task, at most 10 active/paused tasks, min interval 10 seconds. Existing unlimited/out-of-policy jobs pause; errors name the field. GUI and skill reflect bounds. This is not a trusted approval system; an agent can register additional tasks within limits.
- General fetch accepts public HTTPS/443 only, no automatic redirects or proxy. Research fetch checks each redirect and connects to validated numeric public DNS answers, retaining TLS hostname verification. Not a complete network sandbox; broker and other third-party paths require review.
- Python dependencies constrained using observed Windows inventory. pip 26.2.0 for MCP1/2, Mizito pypdf 6.21.4, opentelemetry-api 1.45.2, certifi 2026.10.18. Mizito uv lock regenerated on install using constraints, not verified here. These are candidate remediation versions from supplied advisory reports, not a confirmed clean scan. Other resolver paths may introduce dependencies. Not a fully hash-locked install.
- Reused runtime checked against 55 inventoried hashes; not proof of authenticity or security. Bundled SearXNG required; mutable source fallback removed. Existing installer download tag b12708 not certified safe. No new runtime or model supplied.
- AUDIT-RC25.ps1 audits actual installed distributions in separate temporary venv, and captures native version stderr separately. Local source distributions excluded, must audit separately.

## Evidence
Offline Python 3.13 tests on Linux: 12 new tests, 6 existing runtime tests passed. Simulated DNS and temporary SQLite; no live Windows or TLS integration test. User data not copied. Previous RC2.4 reports and docs are historical baseline only.

## Remaining gates
- Windows isolated installation, smoke tests, interactive tools and scheduler, actual post-install OSV scan and validate skipped packages. No confirmed clean scan yet.
- Python 3.12.0 remains compatible baseline; migrate to supported patched Windows Python in separate compatibility track. No Python migration in preview.
- llama.cpp build 12189 / 80d2c0c2c not cleared against advisories; use known trusted models only, loopback only, no untrusted model downloads, no RPC. Verify provenance and replacement runtime with GTX1080Ti before release.
- File access protections, reparse-point/race tests, local trust model, independent write authorization, full dependency hashes, provenance of SearXNG, license decisions for PyMuPDF and SearXNG, complete security review. No blanket Apache license.
- No GitHub push or public release.
