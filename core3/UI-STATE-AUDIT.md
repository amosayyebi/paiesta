# Cross-platform control-state audit

The local Workspace (Windows/Linux) owns device model and runtime controls. The shared web and mobile clients use the server's model catalog and cannot install models or control its inference process. The web client also serves macOS browser and Dock users.

| Control | Expected behavior |
| --- | --- |
| Local runtime | One Start/Stop button; disabled while a request or generation is active. External processes are marked external. |
| Vision | Unchecked and disabled until the selected model has a registered GGUF vision projector. Changing model clears the selection. Importing a subsequently downloaded compatible projector updates the existing registration. |
| Model Hub transfer | Download when absent, Pause when queued/downloading/verifying, Resume when interrupted, Remove when verified. Registered assets are protected; unregistered removals move to `data/model-hub/removed` for recovery. |
| Remote send/stop | One composer action; Stop only for the sender or workspace owner, disabled while cancellation is being processed. A new prompt cannot be sent until the active run ends. |
| Assistant roles | At least one assistant selected; selection is locked in the web app while submitting or generating. |
| Repeated clicks | Runtime, download and web workspace mutations use request locks; stale polling responses cannot replace newer operation results. |

Validation: local Workspace tests (9), local native chat tests (6), model-folder tests (6), shared-server tests (10), mobile API tests (4), all three TypeScript production builds, and Android/iOS asset synchronization passed. The local UI fixture is available at `qa/ui_state_fixture.py`; browser automation timed out in this environment, so interactive device and browser verification remains outstanding. The test fixture does not start real models or download files.
