import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from team.core import Team
from team.server import Server
from team.runtime import Runtime
from unittest.mock import patch


class FixtureRuntime:
    def __init__(self):
        self.requests = []
        self.blocked = False
        self.gate = threading.Event()

    def models(self):
        return ["fixture"]

    def generate(self, model, messages):
        self.requests.append(messages)
        if self.blocked:
            self.gate.wait(5)
        return "Fixture response " + str(len(self.requests))

    def close(self):
        self.gate.set()


class TeamTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.data = Path(cls.temp.name)
        cls.runtime = FixtureRuntime()
        cls.team = Team(cls.data, cls.runtime)
        cls.alice_room = cls.team.create_account("alice", "fixture-pass-alice")
        cls.bob_room = cls.team.create_account("bob", "fixture-pass-bob")
        cls.server = Server(("127.0.0.1",0), cls.team)
        cls.thread = threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()
        cls.alice = cls.call("login",body={"username":"alice","password":"fixture-pass-alice"})
        cls.bob = cls.call("login",body={"username":"bob","password":"fixture-pass-bob"})

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.team.close()
        cls.temp.cleanup()

    @classmethod
    def call(cls,path,token=None,body=None):
        headers = {"Authorization":"Bearer "+token} if token else {}
        payload = json.dumps(body).encode() if body is not None else None
        if payload is not None:
            headers["Content-Type"]="application/json"
        with urllib.request.urlopen(urllib.request.Request(
            f"http://127.0.0.1:{cls.server.server_port}/api/{path}",data=payload,headers=headers),timeout=10) as response:
            return json.load(response)

    def denied(self, code, path, token=None, body=None):
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.call(path,token,body)
        self.assertEqual(error.exception.code,code)
        error.exception.close()

    def test_authentication_and_private_workspaces(self):
        self.denied(401,"workspaces")
        self.denied(401,"login",body={"username":"alice","password":"incorrect"})
        self.assertEqual(self.call("workspaces",self.alice["token"])["workspaces"],[self.alice_room])
        self.assertEqual(self.call("workspaces",self.bob["token"])["workspaces"],[self.bob_room])
        path="workspaces/"+self.alice_room["id"]
        self.denied(404,path,self.bob["token"])
        self.denied(404,path+"/send",self.bob["token"],{"prompt":"Hello","roles":["writer"],"model":"fixture"})
        self.denied(404,path+"/invite",self.bob["token"],{"username":"bob"})
        self.denied(404,"tools",self.alice["token"])

    def test_private_memory_isolation_and_recall(self):
        room = self.call("workspaces", self.alice["token"], {"name": "Memory fixture"})["workspace"]
        path = "workspaces/" + room["id"]
        result = self.call(path + "/memory-save", self.alice["token"], {"subject": "Favorite fruit", "content": "Mango fixture"})
        memory_id = result["memories"][0]["id"]
        self.denied(404, path, self.bob["token"])
        self.denied(404, path + "/memory-save", self.bob["token"], {"subject": "Other", "content": "Other"})
        self.call(path + "/send", self.alice["token"], {"prompt": "What is my favorite fruit?", "roles":["assistant"], "model":"fixture"})
        self.team.worker.join(timeout=5)
        self.assertIn("Mango fixture", self.runtime.requests[-1][-1]["content"])
        self.call(path + "/invite", self.alice["token"], {"username":"bob"})
        self.assertEqual(self.call(path, self.bob["token"])["memories"], [])
        self.call(path + "/memory-remove", self.bob["token"], {"memory_id": memory_id})
        self.assertEqual(len(self.call(path, self.alice["token"])["memories"]), 1)
        self.call(path + "/send", self.bob["token"], {"prompt":"Favorite fruit?", "roles":["assistant"], "model":"fixture"})
        self.team.worker.join(timeout=5)
        self.assertNotIn("Mango fixture", self.runtime.requests[-1][-1]["content"])
        self.assertEqual(self.call(path + "/memory-remove", self.alice["token"], {"memory_id":memory_id})["memories"], [])

    def test_multiagent_room_and_revocation(self):
        workspace=self.call("workspaces",self.alice["token"],{"name":"Shared study"})["workspace"]
        path="workspaces/"+workspace["id"]
        shared=self.call(path+"/invite",self.alice["token"],{"username":"bob"})
        self.assertEqual({member["username"] for member in shared["members"]},{"alice","bob"})
        self.denied(403,path+"/invite",self.bob["token"],{"username":"alice"})
        self.denied(400,path+"/send",self.bob["token"],{"prompt":"Study","roles":["writer","writer"],"model":"fixture"})
        self.denied(409,path+"/send",self.bob["token"],{"prompt":"Study","roles":["writer"],"model":"unavailable"})
        seen=len(self.runtime.requests)
        self.call(path+"/send",self.bob["token"],{"prompt":"Explain plants","roles":["writer","tutor"],"model":"fixture"})
        self.team.worker.join(timeout=5)
        messages=self.call(path,self.alice["token"])["messages"]
        self.assertEqual([message["author"] for message in messages],["bob","writer","tutor"])
        self.assertTrue(all(message["status"]=="complete" for message in messages))
        self.assertEqual(len(self.runtime.requests)-seen,2)
        self.assertIn("Explain plants",self.runtime.requests[-1][-1]["content"])
        self.assertIn("Fixture response",self.runtime.requests[-1][-1]["content"])
        self.assertFalse(self.call("workspaces/"+self.bob_room["id"],self.bob["token"])["messages"])
        self.call(path+"/remove",self.alice["token"],{"username":"bob"})
        self.denied(404,path,self.bob["token"])

    def test_shared_inference_limit_and_cancel(self):
        first="workspaces/"+self.alice_room["id"]
        second="workspaces/"+self.bob_room["id"]
        self.runtime.blocked=True
        self.runtime.gate.clear()
        try:
            result=self.call(first+"/send",self.alice["token"],{"prompt":"A","roles":["assistant","writer"],"model":"fixture"})
            run=result["active"]["id"]
            self.denied(409,second+"/send",self.bob["token"],{"prompt":"B","roles":["assistant"],"model":"fixture"})
            self.denied(404,first+"/cancel",self.bob["token"],{"run_id":run})
            stopping=self.call(first+"/cancel",self.alice["token"],{"run_id":run})
            self.assertEqual(stopping["active"]["status"],"cancelling")
            self.assertEqual(self.call(first,self.alice["token"])["active"]["status"],"cancelling")
            self.runtime.gate.set()
            self.team.worker.join(timeout=5)
            result=self.call(first,self.alice["token"])
            self.assertIsNone(result["active"])
            self.assertEqual(result["messages"][-1]["status"],"cancelled")
        finally:
            self.runtime.blocked=False
            self.runtime.gate.set()

    def test_session_revocation_and_password_storage(self):
        extra=self.call("login",body={"username":"alice","password":"fixture-pass-alice"})
        self.call("logout",extra["token"],{})
        self.denied(401,"me",extra["token"])
        with self.team.db() as connection:
            account=connection.execute("SELECT * FROM users WHERE username='alice'").fetchone()
            self.assertEqual(len(account["salt"]),16)
            self.assertEqual(len(account["password"]),32)
            self.assertNotIn("fixture-pass-alice",str(dict(account)))

    def test_static_workspace(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.server.server_port}/") as response:
            self.assertIn(b"Paiesta",response.read())
            self.assertIn("frame-ancestors 'none'",response.headers["Content-Security-Policy"])

    def test_invalid_inputs_preserve_workspace(self):
        path="workspaces/"+self.alice_room["id"]
        before=self.call(path,self.alice["token"])["messages"]
        for body in ({"run_id":{}},{"run_id":None},{"run_id":"wrong"}):
            self.denied(400,path+"/cancel",self.alice["token"],body)
        for body in ({"prompt":None,"roles":["writer"],"model":"fixture"},
                     {"prompt":"Hi","roles":[{}],"model":"fixture"},
                     {"prompt":"Hi","roles":[],"model":"fixture"},
                     {"prompt":"x"*6001,"roles":["writer"],"model":"fixture"}):
            self.denied(400,path+"/send",self.alice["token"],body)
        self.assertEqual(before,self.call(path,self.alice["token"])["messages"])

    def test_model_discovery_handles_invalid_response(self):
        runtime=Runtime()
        for payload in (None,[],{"data":None},{"data":[None,3,{"id":42}]}):
            with patch.object(runtime,"request",return_value=payload):
                self.assertEqual(runtime.models(),[])

    def test_session_expiry(self):
        from team.core import digest
        session=self.call("login",body={"username":"bob","password":"fixture-pass-bob"})
        with self.team.db() as connection:
            connection.execute("UPDATE sessions SET expires=? WHERE digest=?",(time.time()-1,digest(session["token"])))
        self.denied(401,"me",session["token"])

    def test_data_backup_and_restore(self):
        from contextlib import closing
        import sqlite3
        with tempfile.TemporaryDirectory() as directory:
            restored=Path(directory)/"team.sqlite"
            with self.team.db() as source:
                with closing(sqlite3.connect(restored)) as target:
                    source.backup(target)
            with closing(sqlite3.connect(restored)) as connection:
                self.assertEqual(connection.execute("PRAGMA integrity_check").fetchone()[0],"ok")
            instance=Team(restored.parent,FixtureRuntime(),recover=False)
            self.assertEqual(instance.account_count(),2)
            self.assertEqual(instance.details(self.alice["user"]["id"],self.alice_room["id"])["workspace"],self.alice_room)

    def test_restart_preserves_history_and_recovers_interrupted_runs(self):
        with tempfile.TemporaryDirectory() as directory:
            data=Path(directory)
            original=Team(data,FixtureRuntime())
            room=original.create_account("restart-user","fixture-restart-password")
            user=original.login("restart-user","fixture-restart-password")["user"]
            original.send(user,room["id"],"Remember this QA message",["assistant"],"fixture")
            original.worker.join(timeout=5)
            completed=original.details(user["id"],room["id"])["messages"]
            self.assertEqual(len(completed),2)
            with original.db() as connection:
                connection.execute("UPDATE runs SET status='running'")
                connection.execute("UPDATE messages SET status='running' WHERE kind='assistant'")
            restored=Team(data,FixtureRuntime())
            result=restored.details(user["id"],room["id"])
            self.assertEqual(result["messages"][0]["content"],"Remember this QA message")
            self.assertEqual(result["messages"][-1]["status"],"interrupted")
            self.assertIsNone(result["active"])
            restored.send(user,room["id"],"New request",["assistant"],"fixture")
            restored.worker.join(timeout=5)
            self.assertEqual(restored.details(user["id"],room["id"])["messages"][-1]["status"],"complete")



if __name__=="__main__":
    unittest.main()
