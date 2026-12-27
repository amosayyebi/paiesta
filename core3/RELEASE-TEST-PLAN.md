# Paiesta 3.0.0 release qualification

Run against the actual archives in `dist/`, using disposable data and an
isolated inference fixture or a trusted installed GGUF. Do not reuse the
user's local Core, conversations, tokens or model registry.

| ID | Test group | Acceptance criteria | Result |
|---|---|---|---|
| ENV-01 | Windows Sandbox | Fresh guest can start packaged service | Blocked: feature unavailable, OS elevation canceled |
| ENV-02 | Linux WSL | Fresh Linux distribution can start packaged service | Blocked: no distro; Ubuntu download stalled |
| PKG-01 | Archive integrity | Both archives match their manifest; no live state | Pass on Windows host |
| PKG-02 | Packaged first start | Python dependency declared; first account created; UI loads | Pass on Windows host for both archives; browser interaction pending |
| AUTH-01 | Account lifecycle | Separate accounts, hashed passwords, login/logout, expiry | Pass |
| AUTH-02 | Workspace access | Only members see shared history; removal revokes access | Pass |
| CHAT-01 | Model inference | Both selected assistant roles answer within the same room | Pass: Bonsai 2B on Windows CPU |
| CHAT-02 | Busy/cancel/recovery | One inference slot, cancel, restart recovery | Pass |
| DATA-01 | Persistence | Rooms, membership and history survive restart | Pass |
| DATA-02 | Backup and restore | Coherent SQLite backup opens and retains data | Pass |
| UPDATE-01 | In-place upgrades | Verified ZIP/TAR and extracted package, preservation of legacy state | Pass on Windows host using historical 2.1.1 source layout |
| UPDATE-02 | Recovery and trust | Rollback, simulated write failure, active lock, detached signature | Pass; signature check with optional cryptography |
| API-01 | Input validation | Invalid inputs rejected cleanly; failed calls preserve state | Pass after fixes |
| UI-01 | Browser UI | Sign in, create rooms, choose agents, membership and logout | Partial: HTTP and build passed; browser control timed out |
| CORE-01 | Local profile | Preserved local-mode application launches separately | Partial: CLI imports pass; full MCP runtime not tested here |
| CLOUD-01 | Deployment | Loopback service can be configured behind private HTTPS proxy | Pending: real HTTPS deployment not tested |

Record defects, fix reproducible release blockers, then rerun the relevant
tests and rebuild both archives. A platform or feature without actual
execution evidence remains unverified.

## QA record — December 26, 2026

- Windows 11 Enterprise, build 26300, Python 3.14.10. WSL 2.7.11 is present,
  but no Linux distribution is registered. Windows Sandbox executable was
  unavailable. The request to enable the optional feature with no automatic
  restart was canceled at the Windows elevation prompt.
- WSL Ubuntu 24.04 web installation failed to make progress; an independent
  connection to the official Ubuntu image server timed out.
- Fixed invalid cancel identifiers producing internal errors, malformed
  model-service discovery responses, request-body validation, concurrent
  workspace limit checks, and consistency of membership-scoped snapshots.
- Ten automated tests pass on the development host; the production React
  build passes. Real two-account, two-assistant inference against Bonsai 2B
  completed in 3.9 seconds. No user conversations or passwords were used.
- The archives are portable, require Python and an installed model runtime,
  and remain previews. Do not promote to stable until ENV-01, ENV-02,
  UI-01, CORE-01 and CLOUD-01 have representative execution evidence.

## QA record — December 27, 2026

- 11 collaboration and six update tests pass across Python environments.
- Both React builds pass. Both package formats upgrade and roll back a
  disposable historical 2.1.1 layout; model registry and SQLite state preserved.
- Windows installer plan, install and rollback entry points pass.
- Preview qualification remains unchanged; no guest OS or cloud test is implied.

## Guest rerun

After Windows Sandbox is enabled and Windows has restarted if required, run
`qa/prepare-sandbox.ps1` and open the generated
`qa/paiesta-release-test.wsb`. The test guest has networking disabled,
read-only package and Python inputs, and a dedicated writable results folder.
It does not mount the development tree or user data.

Once an Ubuntu 24.04 WSL distribution is installed and Python 3 is available,
run `qa/run-wsl-qa.ps1`. It extracts the package in Linux temporary storage
and writes the output to `qa/wsl-results.txt`. These guest runners are ready,
but have not run successfully in their respective guest environments yet.
