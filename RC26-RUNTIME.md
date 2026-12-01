# RC2.6 Runtime Hardening — private compatibility preview

Baseline: owner-validated RC2.5 install; OSV audit dated 2026-12-01: all four scan exit codes 0, excluding local SearXNG and Mizito distributions. Do not overwrite that install. RC2.6 is not cleared for release.

## Phase 0: Python wheel compatibility preflight (no Payesta installation)

Install official CPython 3.14.10 Windows x64 side-by-side, not replacing Python 3.12. Official release page: https://www.python.org/downloads/release/python-31410/ . The published Windows x64 installer SHA256 is `92480239264744fe0386a1bd8275786fefa126e3129e56a68e22b52c73329965`. Verify the Python Software Foundation signature and SHA256. Use the normal x64 build (not free-threaded or embeddable). Ensure `py -3.14 --version` selects exactly 3.14.10. Other patch releases are not covered by this preview's version gate.

In the extracted package run:

```powershell
py -3.14 .\PRECHECK-RC26.py
```

This invokes pip's dry-run resolver with binary-only wheels for each of the four observed installed package lists, with two explicit adjustments: pip 26.3 instead of 26.2 in MCP1/2, and certifi 2026.11.20 instead of 2026.10.18 in Mizito. These versions were observed in other RC2.5 environments. Avoids downgrading the newer Python's bundled pip to 26.2; CPython 3.14.9 notes a CA-related update in pip 26.2.2 / certifi 2026.10.19. Search retains certifi 2026.10.23. Sources: https://www.python.org/downloads/release/python-3149/ and supplied owner audit. No global installation of packages, no access to QAD or credentials, no services started. Internet access required; public index requests/downloads may occur. All four PASS required before attempting installation. Send status.json and any failure log. The wheel hash reports describe the resolver plan, not an enforced hash lock or a vulnerability scan. Additional dependencies, if any, must be reviewed.

## Phase A: Python upgrade only

After preflight succeeds and results are reviewed, stop RC2.5/OpenCode and exit its Control Center (shared loopback ports). From this extracted directory:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\INSTALL-CORE.ps1
```

Default target: `Payesta-Core-RC26-PythonTest` in the user's profile. Default runtime source: `Payesta-Core-RC25-Test`, build 12189, checked against previously inventoried hashes and native version output. Default existing models source: `Payesta\models` in profile. No automatic fallback download, no global OpenCode changes, no user DBs copied. Use only trusted existing GGUFs. Do not open services to the network. The old runtime is not security-cleared. Existing directories are never overwritten. Python 3.14.10 x64 is enforced for every installed environment; package constraints retained apart from the two changes above. No source changes to the MCP operation implementations or scheduler engine.

Run OPEN-CONTROL.vbs, Start All, open OpenCode, then TEST-CORE.ps1, TEST-SCHEDULER.ps1, CHECK-OPENCODE.ps1 in the new installation. Run actual model-tool and Persian Word/PDF checks, a bounded scheduler job, and optional Mizito read test. From extracted directory run AUDIT-RC26.ps1 after successful install. Review zero findings and absence of skipped/unresolved packages; local source packages excluded. No release authorization yet.

## Phase B: llama.cpp upgrade only (after Phase A passes)

Stop all Phase A services and exit its Control Center. Install to a separate fresh directory:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\INSTALL-CORE.ps1 `
  -Root "$env:USERPROFILE\Payesta-Core-RC26-LlamaTest" `
  -DownloadRuntime
```

This downloads only selected build b12708 CUDA 12.4 archives. Installer checks release-provided SHA256 on both, plus independently recorded SHA256 for the main archive from upstream attestation search result: https://github.com/ggml-org/llama.cpp/attestations/71959162 . The main archive digest is `83fd7dffdd782cb88fc5e456bede9e65a45ecee97ff2eb19cb4d056c0d57ee7d`. Version check requires build 12708. No claim that all advisories are fixed or Pascal GPU compatibility is proven. Attestation cryptographic verification and independent CUDA DLL provenance are still required. NVIDIA lists GTX 1080 Ti as compute capability 6.1; stay on CUDA 12.x for this GPU. https://developer.nvidia.com/cuda/gpus/legacy . Validate model loading, GPU offload, API, model tool use and memory/resource behavior before acceptance. Audit with explicit `-Root "$env:USERPROFILE\Payesta-Core-RC26-LlamaTest"`. Do not run phases simultaneously.

## Evidence and remaining gates

Six existing runtime tests, twelve RC2.5 scheduler/network tests and six new RC2.6 version/digest/resolver-report tests passed in Linux Python 3.13.5 using mocked network and temporary SQLite. No Windows, Python 3.14, actual wheel resolver, GPU, Word COM, live download or new runtime execution in this environment. No claim of complete hash-locked install, CVE clearance, independent authorization, file reparse-point/race protection, SearXNG source provenance, or final licensing clearance. Old audit and scan documents are historical. No GitHub push; no public distribution.

**Historical RC2.6 instructions:** RC2.7.1 integrates the later file-policy patches. See README.md and PUBLICATION-STATUS.md for current status.
