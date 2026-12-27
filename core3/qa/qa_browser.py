"""Run the packaged collaboration UI with disposable fixture accounts."""
import argparse
import sys
from pathlib import Path


class Runtime:
    def models(self):
        return ["qa-model"]

    def generate(self, model, messages):
        return "QA verified response from " + messages[0]["content"].split(".")[0]

    def close(self):
        pass


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("app",type=Path)
    parser.add_argument("data",type=Path)
    args=parser.parse_args()
    sys.path.insert(0,str(args.app.resolve()))
    from team.core import Team
    from team.server import Server
    team=Team(args.data,Runtime())
    if not team.account_count():
        team.create_account("qa-alice","fixture-ui-password-alice")
        team.create_account("qa-bob","fixture-ui-password-bob")
    with Server(("127.0.0.1",18894),team,args.app/"web") as server:
        print("Disposable QA Workspace ready",flush=True)
        try:
            server.serve_forever()
        finally:
            team.close()


if __name__=="__main__":
    main()
