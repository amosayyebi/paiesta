"""Exercise two real accounts and two assistants against an installed GGUF."""
import argparse
import tempfile
import time
from pathlib import Path

from team.core import Team
from team.runtime import Runtime


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime",type=Path)
    parser.add_argument("model",type=Path)
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="paiesta-v3-smoke-") as directory:
        data=Path(directory)
        runtime=Runtime(19934)
        team=Team(data,runtime)
        try:
            room=team.create_account("first-user","fixture-only-password-1")
            team.create_account("second-user","fixture-only-password-2")
            first=team.login("first-user","fixture-only-password-1")["user"]
            second=team.login("second-user","fixture-only-password-2")["user"]
            team.change_member(first["id"],room["id"],second["username"])
            runtime.start(args.runtime,args.model,"smoke-model",4096,data)
            deadline=time.monotonic()+90
            while "smoke-model" not in runtime.models():
                if not runtime.process or runtime.process.poll() is not None or time.monotonic()>deadline:
                    raise RuntimeError("Model did not start")
                time.sleep(1)
            started=time.monotonic()
            team.send(second,room["id"],"In one short sentence, explain why plants need water.",["writer","tutor"],"smoke-model")
            team.worker.join(timeout=240)
            result=team.details(first["id"],room["id"])
            messages=result["messages"]
            if len(messages)!=3 or any(item["status"]!="complete" or not item["content"] for item in messages):
                raise RuntimeError("Collaboration did not complete")
            print(f"Two accounts, two agent responses, {time.monotonic()-started:.1f}s.")
            for item in messages[1:]:
                print(f"{item['author']}: {item['content'][:180]}")
        finally:
            team.close()


if __name__=="__main__":
    main()
