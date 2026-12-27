"""Subprocess entry for the scheduler 'consolidate' action (no arbitrary code)."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import consolidate  # noqa: E402


def main():
    raw = sys.stdin.read() or "{}"
    args = json.loads(raw)
    result = consolidate.consolidate(args.get("max_episodes", 20))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
