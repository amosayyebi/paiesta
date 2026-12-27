"""Local Persian word-count MCP example (no third-party dependencies).

Segmentation rules:
- Words are separated by Unicode whitespace.
- Leading/trailing punctuation is removed before counting.
- The zero-width non-joiner (U+200C, ZWNJ) is kept inside a word, so
  "می\u200cرود" counts as one word, not two.
- Tokens that contain only punctuation are not counted.
"""
import json
import sys
import unicodedata

ZWNJ = "\u200c"


def count_words(text: str) -> int:
    count = 0
    for token in text.split():
        token = token.strip()
        while token and unicodedata.category(token[0]).startswith(("P", "S")):
            token = token[1:]
        while token and unicodedata.category(token[-1]).startswith(("P", "S")):
            token = token[:-1]
        if token and token != ZWNJ:
            count += 1
    return count


TOOL = {
    "name": "word_count",
    "description": "Count Persian/English words in text. ZWNJ joins a word; punctuation is ignored.",
    "inputSchema": {
        "type": "object",
        "properties": {"text": {"type": "string"}},
        "required": ["text"],
    },
}


def reply(message_id, result=None, error=None):
    out = {"jsonrpc": "2.0", "id": message_id}
    if error is not None:
        out["error"] = error
    else:
        out["result"] = result
    sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def handle(message):
    method = message.get("method")
    message_id = message.get("id")
    if method == "initialize":
        reply(message_id, {
            "protocolVersion": "2025-03-26",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "paiesta-word-count", "version": "1.0.0"},
        })
    elif method in ("notifications/initialized", "notifications/cancelled"):
        return
    elif method == "ping":
        reply(message_id, {})
    elif method == "tools/list":
        reply(message_id, {"tools": [TOOL]})
    elif method == "tools/call":
        params = message.get("params") or {}
        if params.get("name") != "word_count":
            reply(message_id, error={"code": -32601, "message": "Unknown tool"})
            return
        arguments = params.get("arguments") or {}
        text = arguments.get("text")
        if not isinstance(text, str):
            reply(message_id, error={"code": -32602, "message": "text must be a string"})
            return
        reply(message_id, {"content": [{"type": "text", "text": str(count_words(text))}],
                           "isError": False})
    elif message_id is not None:
        reply(message_id, error={"code": -32601, "message": "Method not found"})


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue
        handle(message)


if __name__ == "__main__":
    main()
