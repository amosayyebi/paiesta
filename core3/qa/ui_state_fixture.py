"""Disposable UI state fixture; does not start inference or download files."""
import json
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


class Handler(SimpleHTTPRequestHandler):
    runtime = {"state": "offline", "ownership": "none", "provider": "llama.cpp", "port": 19933,
               "runtime_present": True, "models": [], "installed_models": [
                   {"id": "text-model", "context": 4096, "vision_pair_present": False},
                   {"id": "vision-model", "context": 4096, "vision_pair_present": True}],
               "backends": [{"id": "native", "available": True}], "devices": [], "vision": False,
               "accelerator": "cpu", "context": 4096, "busy": False}
    revision = "a" * 40
    downloads = [{"id": "fixture-download", "repository": "qa/models", "revision": revision,
                  "file": "mmproj.gguf", "state": "verified", "received_bytes": 1024,
                  "size_bytes": 1024, "detail": "Fixture only", "removable": True}]

    def reply(self, value):
        content = json.dumps(value).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        route = urlsplit(self.path).path
        result = {"/health": {"ok": True, "version": "fixture"},
                  "/v1/chat/runtime": self.runtime,
                  "/v1/chat/conversations": {"conversations": []},
                  "/v1/modules/runtime": {"mcp_available": False},
                  "/v1/models/recommendations": {"models": []},
                  "/v1/models": {"models": []},
                  "/v1/models/downloads": {"downloads": self.downloads},
                  "/v1/models/repository": {"repository": "qa/models", "revision": self.revision, "cached": True,
                                            "checked_utc": "Fixture", "files": [
                                                {"file": "mmproj.gguf", "kind": "companion", "bytes": 1024, "sha256": "a" * 64},
                                                {"file": "model.gguf", "kind": "model", "bytes": 1024, "sha256": "b" * 64}]}}
        if route in result:
            return self.reply(result[route])
        return super().do_GET()

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        if self.path == "/v1/chat/runtime/start":
            self.runtime.update(state="ready", ownership="core", models=[body["model"]], vision=body.get("vision", False))
            return self.reply(self.runtime)
        if self.path == "/v1/chat/runtime/stop":
            self.runtime.update(state="offline", ownership="none", models=[], vision=False)
            return self.reply(self.runtime)
        self.send_error(404)


if __name__ == "__main__":
    web = Path(__file__).resolve().parents[1] / "local-core" / "workspace-ui"
    with ThreadingHTTPServer(("127.0.0.1", 18911), partial(Handler, directory=str(web))) as server:
        print("Local UI fixture ready on 18911", flush=True)
        server.serve_forever()
