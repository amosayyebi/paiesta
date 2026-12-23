"""Disposable test service for ownership-transfer evidence (roadmap 5.1 step 3).

Usage: python disposable_service.py <port>
Serves GET /health -> 200 {"ok": true, "pid": <pid>} on 127.0.0.1 only.
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/health":
            body = json.dumps({"ok": True, "pid": os.getpid()}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 18991
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()
