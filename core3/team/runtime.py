"""Server-controlled, loopback-only local inference."""
import http.client
import json
import os
import socket
import subprocess
from pathlib import Path


class Runtime:
    def __init__(self, port=19933):
        self.port = port
        self.process = None

    def request(self, method, path, body=None, timeout=5):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        try:
            connection.request(method, path, json.dumps(body).encode() if body is not None else None,
                               {"Content-Type": "application/json"})
            response = connection.getresponse()
            if response.status != 200:
                raise RuntimeError(f"Local inference returned HTTP {response.status}")
            return json.loads(response.read(256_000))
        finally:
            connection.close()

    def models(self):
        try:
            response = self.request("GET", "/v1/models")
            entries = response.get("data", []) if isinstance(response, dict) else []
            if not isinstance(entries, list):
                return []
            return [item["id"] for item in entries if isinstance(item, dict) and isinstance(item.get("id"), str)]
        except (OSError, ValueError, RuntimeError, http.client.HTTPException):
            return []

    def generate(self, model, messages):
        result = self.request("POST", "/v1/chat/completions", {
            "model": model, "messages": messages, "stream": False,
            "max_tokens": 512, "temperature": 0.3,
            "chat_template_kwargs": {"enable_thinking": False},
        }, timeout=120)
        answer = result["choices"][0]["message"]["content"]
        if not isinstance(answer, str) or not answer.strip():
            raise RuntimeError("The model returned no visible reply")
        return answer[:16000]

    def start(self, executable, model, alias, context, data):
        executable, model = Path(executable).resolve(), Path(model).resolve()
        if not executable.is_file() or not model.is_file() or model.suffix.lower() != ".gguf":
            raise ValueError("Provide an installed llama-server executable and GGUF model")
        with model.open("rb") as stream:
            if stream.read(4) != b"GGUF":
                raise ValueError("Model does not have a GGUF header")
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", self.port)) == 0:
                raise RuntimeError("The inference port is already in use; omit the launch options to share it")
        data.mkdir(parents=True, exist_ok=True)
        with (data / "runtime.log").open("ab") as log:
            self.process = subprocess.Popen([str(executable), "--model", str(model), "--alias", alias,
                "--host", "127.0.0.1", "--port", str(self.port), "--ctx-size", str(context),
                "--threads", str(min(8, max(1, (os.cpu_count() or 2) - 1))), "--n-gpu-layers", "0",
                "--parallel", "1", "--jinja", "--reasoning", "off", "--reasoning-budget", "0"],
                cwd=executable.parent, stdout=log, stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)

    def close(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
