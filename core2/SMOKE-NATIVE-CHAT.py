"""Exercise native chat with an installed model, in an isolated temporary session."""
import argparse
import os
import sys
import tempfile
import time
from pathlib import Path

CORE = Path(__file__).resolve().parent / "payload" / "core"
sys.path[:0] = [str(CORE), str(CORE / "scripts")]
from integration.native_chat import ChatService, LocalInference


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", help="Installed model ID from models.ini")
    parser.add_argument("--port", type=int, default=19932)
    parser.add_argument("--root", type=Path, default=CORE)
    args = parser.parse_args()
    root = args.root.resolve()
    location = root / "runtime-location.txt"
    if location.is_file():
        os.environ["PAIESTA_LLAMA_SERVER"] = str(root / location.read_text(encoding="utf-8").strip())
    with tempfile.TemporaryDirectory(prefix="paiesta-native-smoke-") as directory:
        data = Path(directory)
        runtime = LocalInference(root, data, args.port)
        chat = ChatService(root, data, runtime)
        try:
            started_at = time.monotonic()
            runtime.start(args.model, context_size=4096)
            while args.model not in runtime.models():
                if not runtime.owns_process or time.monotonic() - started_at > 90:
                    raise RuntimeError("Local runtime did not become ready")
                time.sleep(1)
            print(f"Model ready in {time.monotonic() - started_at:.1f}s", flush=True)
            print(f"Runtime PID: {runtime.process.pid}", flush=True)
            conversation_id = chat.create({"model": args.model})["conversation"]["id"]
            for word in ("READY", "BLUE", "GREEN"):
                started_at = time.monotonic()
                chat.send(conversation_id, {"content": f"Reply with one word: {word}."})
                chat.worker.join(timeout=120)
                reply = chat.get(conversation_id)["messages"][-1]
                if reply["status"] != "complete" or not reply["content"].strip():
                    raise RuntimeError(f"Generation failed: {reply['status']} {reply['error']}")
                print(f"Reply completed in {time.monotonic() - started_at:.1f}s: {reply['content']}", flush=True)
        except Exception:
            log = data / "native-runtime.log"
            if log.is_file():
                print(log.read_text(encoding="utf-8", errors="replace")[-6000:], file=sys.stderr)
            raise
        finally:
            chat.close()


if __name__ == "__main__":
    main()
