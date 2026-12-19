# Persian word-count example package

This package is a local MCP stdio tool with no third-party dependencies.
It demonstrates the tool-package contract without patching Paiesta Core.

## Behavior

- Words are separated by Unicode whitespace.
- Leading and trailing punctuation is ignored.
- The zero-width non-joiner (ZWNJ, U+200C) stays inside a word:
  `می‌رود` counts as one word.
- Punctuation-only tokens are not counted.

## Register, invoke, and remove

1. Copy this folder under `<Paiesta root>\tool-packages\word-count\`.
2. The package is discovered from `manifest.json`; reading metadata does not
   execute `server.py`.
3. Enable it with the Control Center tool-package state or:
   `paiesta-control.exe --packages-op out.json --root <root> --op enable --input in.json`
   with `{"id":"paiesta.word-count","enabled":true}`.
4. Invoke directly with any MCP stdio client, or call `word_count` from an
   agent that supports MCP tools.
5. Remove the package by disabling it and deleting the folder; no Core patch
   is required.
