"""Subprocess entry for the scheduler 'reflect' action (no arbitrary code)."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import reflect  # noqa: E402


def main():
    raw = sys.stdin.read() or "{}"
    args = json.loads(raw)
    result = reflect.reflect(args.get("period", "week"))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
