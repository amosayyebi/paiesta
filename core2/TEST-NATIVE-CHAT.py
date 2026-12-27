import contextlib
import json
import os
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

CORE = Path(__file__).resolve().parent / "payload" / "core"
sys.path[:0] = [str(CORE), str(CORE / "scripts")]
import core_api
from integration import native_chat, store
from integration.contracts import ContractError


class FakeInferenceHandler(BaseHTTPRequestHandler):
    received = []
    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        if self.path != "/v1/models":
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"data":[{"id":"test-model"}]}')

    def do_POST(self):
        if self.path != "/v1/chat/completions":
            self.send_error(404)
            return
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.received.append(body)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        parts = ["سلام", " — hello."]
        for text in parts:
            event = {"choices": [{"delta": {"content": text}}]}
            self.wfile.write(("data: " + json.dumps(event, ensure_ascii=False) + "\n\n").encode())
        self.wfile.write(b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n')
        self.wfile.flush()


@contextlib.contextmanager
def server_for(handler):
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_port
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


class NativeChatTests(unittest.TestCase):
    def test_role_and_image_input(self):
        import base64
        image = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\nfixture").decode()
        with tempfile.TemporaryDirectory() as directory, server_for(FakeInferenceHandler) as port:
            runtime = native_chat.LocalInference(CORE, Path(directory), port)
            chat = native_chat.ChatService(CORE, Path(directory), runtime)
            ident = chat.create({"model": "test-model", "assistant_role": "analyst"})["conversation"]["id"]
            with self.assertRaises(ContractError):
                chat.send(ident, {"content": "Describe this", "image": image})
            with self.assertRaises(ContractError):
                chat.create({"assistant_role": "unknown"})
            with patch.object(native_chat.LocalInference, "owns_process", new_callable=__import__("unittest").mock.PropertyMock, return_value=True):
                runtime.vision = True
                with self.assertRaises(ContractError):
                    chat.send(ident, {"content": "Describe this", "image": "data:image/png;base64,invalid"})
                chat.send(ident, {"content": "Describe this", "image": image})
                chat.worker.join(timeout=5)
                messages = FakeInferenceHandler.received[-1]["messages"]
                self.assertEqual(messages[0]["role"], "system")
                self.assertEqual(messages[-1]["content"][1]["image_url"]["url"], image)
                stored = chat.get(ident)
                self.assertEqual(stored["conversation"]["assistant_role"], "analyst")
                self.assertEqual(stored["messages"][0]["image_attached"], 1)
                self.assertNotIn(image, json.dumps(stored))
                chat.send(ident, {"content": "Follow up"})
                chat.worker.join(timeout=5)
                self.assertIsInstance(FakeInferenceHandler.received[-1]["messages"][1]["content"], str)

    def test_benchmark_persists_measured_scores(self):
        from integration.benchmarks import Benchmark, CASES
        with tempfile.TemporaryDirectory() as directory, server_for(FakeInferenceHandler) as port:
            runtime = native_chat.LocalInference(CORE, Path(directory), port)
            runtime.context = 4096
            benchmark = Benchmark(Path(directory), runtime)
            with self.assertRaises(ContractError):
                benchmark.start("test-model")
            with patch.object(native_chat.LocalInference, "owns_process", new_callable=__import__("unittest").mock.PropertyMock, return_value=True), patch.object(runtime, "stream", side_effect=[iter([expected]) for _, _, expected in CASES]):
                benchmark.start("test-model")
                benchmark.worker.join(timeout=5)
                self.assertEqual(benchmark.status()["runs"][0]["passed"], len(CASES))
                self.assertEqual(Benchmark(Path(directory), runtime).status()["runs"][0]["completed"], len(CASES))

    def test_skill_benchmark_compares_actual_responses(self):
        from integration.benchmarks import Benchmark, CASES
        with tempfile.TemporaryDirectory() as directory, server_for(FakeInferenceHandler) as port:
            runtime = native_chat.LocalInference(CORE, Path(directory), port)
            runtime.context = 4096
            benchmark = Benchmark(Path(directory), runtime)
            candidate = {"id": 1, "version": 1, "name": "Text fixture", "body_md": "Answer succinctly."}
            with patch.object(native_chat.LocalInference, "owns_process", new_callable=__import__("unittest").mock.PropertyMock, return_value=True), patch.object(runtime, "stream", side_effect=[iter([expected]) for _ in range(2) for _, _, expected in CASES]) as stream:
                benchmark.start("test-model", candidate)
                benchmark.worker.join(timeout=5)
                run = benchmark.status()["runs"][0]
                self.assertEqual(run["comparison"]["baseline"]["passed"], len(CASES))
                self.assertEqual(run["comparison"]["candidate"]["passed"], len(CASES))
                self.assertEqual(stream.call_count, len(CASES) * 2)
                self.assertEqual(len(stream.call_args_list[0].args[1]), 1)
                self.assertIn("Answer succinctly.", stream.call_args_list[len(CASES)].args[1][0]["content"])

    def test_native_only_chat_preserves_legacy_history(self):
        with tempfile.TemporaryDirectory() as directory, server_for(FakeInferenceHandler) as port:
            data = Path(directory)
            runtime = native_chat.LocalInference(CORE, data, port)
            chat = native_chat.ChatService(CORE, data, runtime)
            for backend in ("unknown", "opencode", "openclaw"):
                with self.assertRaises(ContractError):
                    chat.create({"model": "test-model", "backend": backend})
            self.assertEqual(chat.backend_status(), [{"id": "native", "available": True}])
            ident = chat.create({"model": "test-model", "backend": "native"})["conversation"]["id"]
            chat.send(ident, {"content": "Original message"})
            chat.worker.join(timeout=5)
            original = chat.get(ident)["messages"]
            with contextlib.closing(chat.connect()) as db, db:
                db.execute("UPDATE conversations SET backend='opencode' WHERE id=?", (ident,))
            restarted = native_chat.ChatService(CORE, data, runtime)
            self.assertEqual(restarted.get(ident)["conversation"]["backend"], "opencode")
            self.assertEqual(restarted.create({"model":"test-model"})["conversation"]["backend"], "native")
            restarted.send(ident, {"content": "Continue natively"})
            restarted.worker.join(timeout=5)
            messages = restarted.get(ident)["messages"]
            self.assertEqual(messages[:2], original)
            self.assertEqual(messages[-1]["status"], "complete")
            self.assertEqual(messages[-1]["content"], "سلام — hello.")
            self.assertEqual(FakeInferenceHandler.received[-1]["messages"][0]["content"], "Original message")
    def test_streaming_and_persistent_context(self):
        with tempfile.TemporaryDirectory() as directory, server_for(FakeInferenceHandler) as port:
            data = Path(directory)
            runtime = native_chat.LocalInference(CORE, data, port)
            chat = native_chat.ChatService(CORE, data, runtime)
            record = chat.create({"model": "test-model"})
            ident = record["conversation"]["id"]
            chat.send(ident, {"content": "سلام", "model": "test-model"})
            chat.worker.join(timeout=5)
            messages = chat.get(ident)["messages"]
            self.assertEqual(messages[-1]["content"], "سلام — hello.")
            self.assertEqual(messages[-1]["status"], "complete")
            self.assertEqual(chat.list()["conversations"][0]["title"], "سلام")
            chat.send(ident, {"content": "Follow-up", "model": "test-model"})
            chat.worker.join(timeout=5)
            history = FakeInferenceHandler.received[-1]["messages"]
            self.assertEqual([item["role"] for item in history], ["user", "assistant", "user"])
            self.assertEqual(history[0]["content"], "سلام")
            restarted = native_chat.ChatService(CORE, data, runtime)
            self.assertEqual(len(restarted.get(ident)["messages"]), 4)

    def test_cancel_and_failure_recovery(self):
        class ControlledRuntime:
            def __init__(self):
                self.started = threading.Event()
                self.gate = threading.Event()
            def models(self):
                return ["test"]
            def stream(self, model, messages, cancelled):
                self.started.set()
                yield "partial"
                self.gate.wait(5)
                if not cancelled.is_set():
                    raise RuntimeError("stream interrupted")
            def interrupt(self):
                self.gate.set()

        with tempfile.TemporaryDirectory() as directory:
            runtime = ControlledRuntime()
            chat = native_chat.ChatService(CORE, Path(directory), runtime)
            chat_id = chat.create({"model": "test"})["conversation"]["id"]
            chat.send(chat_id, {"content": "hello"})
            self.assertTrue(runtime.started.wait(3))
            with self.assertRaises(ContractError):
                chat.send(chat_id, {"content": "duplicate"})
            chat.cancel(chat_id)
            chat.worker.join(timeout=5)
            self.assertEqual(chat.get(chat_id)["messages"][-1]["status"], "cancelled")
            chat.send(chat_id, {"content": "another"})
            chat.worker.join(timeout=5)
            self.assertEqual(chat.get(chat_id)["messages"][-1]["status"], "failed")
            with contextlib.closing(sqlite3.connect(chat.path)) as db, db:
                db.execute("UPDATE messages SET status='generating' WHERE id=(SELECT max(id) FROM messages)")
            restarted = native_chat.ChatService(CORE, Path(directory), runtime)
            self.assertEqual(restarted.get(chat_id)["messages"][-1]["status"], "interrupted")

    def test_loopback_http_api_and_auth(self):
        with tempfile.TemporaryDirectory() as directory, server_for(FakeInferenceHandler) as runtime_port:
            data = Path(directory)
            with patch.dict(os.environ, {"PAYESTA_ROOT": str(CORE), "PAYESTA_DATA_DIR": str(data),
                                         "PAIESTA_INFERENCE_PORT": str(runtime_port)}):
                core_api.CoreHandler.service = core_api.CoreService()
                token = store.ensure_token()
                with server_for(core_api.CoreHandler) as api_port:
                    def request(path, body=None, authorized=True):
                        headers = {"Authorization": "Bearer "+token} if authorized else {}
                        contents = None
                        if body is not None:
                            contents = json.dumps(body).encode()
                            headers["Content-Type"] = "application/json"
                        url = f"http://127.0.0.1:{api_port}/v1/chat/{path}"
                        with urllib.request.urlopen(urllib.request.Request(url, data=contents, headers=headers), timeout=5) as response:
                            return json.load(response)
                    try:
                        with self.assertRaises(urllib.error.HTTPError) as error:
                            request("conversations", authorized=False)
                        self.assertEqual(error.exception.code, 401)
                        error.exception.close()
                        state = request("runtime")
                        self.assertEqual(state["models"], ["test-model"])
                        self.assertEqual(state["ownership"], "external")
                        chat_id = request("conversations", {"model":"test-model"})["conversation"]["id"]
                        request(f"conversations/{chat_id}/send", {"content":"Test", "model":"test-model"})
                        for _ in range(60):
                            result = request(f"conversations/{chat_id}")
                            if result["messages"][-1]["status"] != "generating":
                                break
                            time.sleep(0.05)
                        self.assertEqual(result["messages"][-1]["status"], "complete")
                        self.assertEqual(result["messages"][-1]["content"], "سلام — hello.")
                        # Stopping a runtime that Core did not launch leaves it alone.
                        self.assertEqual(request("runtime/stop", {})["state"], "ready")
                    finally:
                        service = native_chat.service_for(CORE)
                        service.worker.join(timeout=5)
                        service.close()
                        native_chat._services.pop((CORE, data), None)


if __name__ == "__main__":
    unittest.main(verbosity=2)
