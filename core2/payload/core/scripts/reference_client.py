"""Run a minimal end-to-end reference client against a running Core API."""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

CORE = pathlib.Path(__file__).resolve().parents[1]
if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))

from integration.reference_client import ReferenceClient  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Paiesta Core reference client")
    parser.add_argument("--url", default="http://127.0.0.1:8892")
    parser.add_argument("--token-file", default=str(CORE / "data" / "core-token"))
    parser.add_argument("--tool", default="python_version")
    args = parser.parse_args()
    client = ReferenceClient.from_token_file(args.url, args.token_file)
    health = client.health()
    client.connect()
    client.open_session(tool_profile="full")
    tools = client.discover_tools()
    result = client.call_tool(args.tool, {})
    print(json.dumps({"health": health, "tool_count": tools["count"], "tool_result": result},
                     ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
