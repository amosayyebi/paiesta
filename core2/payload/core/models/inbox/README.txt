Paiesta local model inbox
=========================

Put any .gguf model file (and, optionally, its mmproj-*.gguf vision file) in
this folder. Paiesta scans this folder every time it starts and registers new
models in models\models.ini and opencode.json automatically, so they appear in
the Models tab and can be selected for the agent.

- Subfolders are scanned too.
- Existing models are never overwritten.
- Multi-part models: keep every shard together; only the first shard is registered.
- You can also use the Models tab "Scan model folder" button to scan on demand.
