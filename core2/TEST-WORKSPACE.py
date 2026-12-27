import json
import hashlib
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

CORE = Path(__file__).resolve().parent / "payload" / "core"
sys.path.insert(0, str(CORE / "scripts"))
sys.path.insert(0, str(CORE))
import core_api
from integration import model_hub, store, connector_install
from integration.contracts import ContractError
from integration.model_downloads import Queue


class WorkspaceTests(unittest.TestCase):
    def test_connector_install_allowlist_and_verified_result(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(store, "data_dir", return_value=Path(directory)), patch.object(connector_install, "npm_command", return_value=["npm"]), patch.object(connector_install.shutil, "which", return_value=None):
            def install_package(command, **kwargs):
                target = Path(kwargs["cwd"])
                self.assertEqual(command[-1], "opencode-ai@1.19.6")
                manifest = target / "node_modules" / "opencode-ai" / "package.json"
                manifest.parent.mkdir(parents=True)
                manifest.write_text(json.dumps({"name":"opencode-ai","version":"1.19.6"}), encoding="utf-8")
                binary = target / "node_modules" / ".bin" / ("opencode.cmd" if os.name == "nt" else "opencode")
                binary.parent.mkdir()
                binary.write_text("fixture", encoding="utf-8")
                return type("Result", (), {"returncode":0})()
            with self.assertRaises(ContractError):
                connector_install.start("arbitrary-package")
            with patch.object(connector_install.subprocess, "run", side_effect=install_package) as run:
                connector_install.start("opencode")
                deadline = time.monotonic() + 5
                while connector_install.status("opencode")["state"] == "installing" and time.monotonic() < deadline:
                    time.sleep(0.05)
                status = connector_install.status("opencode")
                self.assertEqual(status["state"], "installed")
                self.assertEqual(status["installed_version"], "1.19.6")
                self.assertEqual(status["source"], "paiesta")
                connector_install.start("opencode")
                run.assert_called_once()
    def test_native_import_does_not_need_opencode(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            inbox = root / "models" / "inbox"
            inbox.mkdir(parents=True)
            model = inbox / "native-model.gguf"
            model.write_bytes(b"GGUF" + b"\0" * 64)
            (root / "models" / "models.ini").write_text("[*]\ncache-type-k = q8_0\n", encoding="utf-8")
            result = model_hub.import_models(root, {})
            self.assertEqual(result["report"]["added"], ["native-model"])
            self.assertFalse((root / "opencode.json").exists())
            self.assertEqual(model_hub.list_models(root)["models"][0]["path"], str(model))

    def test_download_verifies_completed_partial_and_restores_state(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            download = Queue(root)
            content = b"GGUF" + b"\0" * 32
            revision = "a" * 40
            file = {"file":"sample.gguf","kind":"model","bytes":len(content),
                    "sha256":hashlib.sha256(content).hexdigest()}
            with patch.object(model_hub, "repository", return_value={"revision":revision,"files":[file]}), patch.object(download,"start"):
                result = download.enqueue({"repository":"owner/model","revision":revision,"file":"sample.gguf"})
            entry = download.entries[0]
            target = Path(entry["destination"])
            target.parent.mkdir(parents=True)
            target.with_suffix(".gguf.partial").write_bytes(content)
            entry["state"] = "downloading"
            download.save()
            self.assertEqual(Queue(root).entries[0]["state"], "paused")
            download.transfer(entry)
            self.assertEqual(target.read_bytes(),content)
            self.assertEqual(entry["state"],"verified")
            self.assertEqual(result["download"]["state"],"queued")

    def test_repository_cache_uses_existing_hf_metadata(self):
        with tempfile.TemporaryDirectory() as directory, patch("runtime_download.list_model_files") as listing:
            listing.return_value = ("abc123", [{"file":"model.gguf","bytes":123,"kind":"model","sha256":None}])
            root = Path(directory)
            first = model_hub.repository(root, "owner/model")
            second = model_hub.repository(root, "owner/model")
            self.assertFalse(first["cached"])
            self.assertTrue(second["cached"])
            self.assertEqual(first["files"], second["files"])
            listing.assert_called_once_with("owner/model")

    def test_download_removal_recovers_file_and_protects_registered_projector(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            queue = Queue(root)
            content = b"GGUF" + b"fixture"
            revision = "b" * 40
            file = {"file": "mmproj.gguf", "kind": "vision", "bytes": len(content),
                    "sha256": hashlib.sha256(content).hexdigest()}
            body = {"repository": "owner/model", "revision": revision, "file": file["file"]}
            with patch.object(model_hub, "repository", return_value={"revision": revision, "files": [file]}), patch.object(queue, "start"):
                queue.enqueue(body)
                entry = queue.entries[0]
                target = Path(entry["destination"])
                target.parent.mkdir(parents=True)
                target.with_suffix(".gguf.partial").write_bytes(content)
                entry["state"] = "downloading"
                queue.transfer(entry)
                self.assertTrue(queue.list()["downloads"][0]["removable"])
                registry = root / "models" / "models.ini"
                registry.write_text(f"[sample]\nmodel = missing.gguf\nmmproj = {target}\n", encoding="utf-8")
                self.assertFalse(queue.list()["downloads"][0]["removable"])
                with self.assertRaises(ContractError):
                    queue.action(entry["id"], "remove")
                self.assertEqual(target.read_bytes(), content)
                registry.write_text("[*]\n", encoding="utf-8")
                result = queue.action(entry["id"], "remove")
                self.assertEqual(result["download"]["state"], "removed")
                self.assertFalse(target.exists())
                recovery = root / "data" / "model-hub" / "removed" / entry["id"] / target.name
                self.assertEqual(recovery.read_bytes(), content)
                self.assertEqual(queue.list()["downloads"], [])
                self.assertEqual(queue.enqueue(body)["download"]["state"], "queued")

    def test_import_reuses_registry_without_copy(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            models = root / "models"
            models.mkdir()
            external = root / "external"
            external.mkdir()
            model = external / "sample.gguf"
            model.write_bytes(b"GGUF" + b"\0" * 64)
            (models / "models.ini").write_text("[*]\ncache-type-k = q8_0\n", encoding="utf-8")
            (root / "opencode.json").write_text(json.dumps({"providers":{"paiesta-local":{"models":{}}}}), encoding="utf-8")
            first = model_hub.import_models(root, {"directory":str(external)})
            self.assertEqual(first["report"]["added"], ["sample"])
            self.assertEqual(model_hub.list_models(root)["models"][0]["path"], str(model))
            self.assertTrue((Path(first["backup"]) / "models.ini").is_file())
            second = model_hub.import_models(root, {"directory":str(external)})
            self.assertEqual(second["report"]["added"], [])

    def test_registry_preserves_missing_and_unverified_states(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            models = root / "models"
            models.mkdir()
            (models / "complete.gguf").write_bytes(b"GGUF" + b"\0" * 64)
            (models / "broken.gguf").write_bytes(b"bad")
            (models / "models.ini").write_text(
                "[complete]\nmodel=models/complete.gguf\nmmproj=models/missing.gguf\n"
                "[missing]\nmodel=models/missing.gguf\n"
                "[broken]\nmodel=models/broken.gguf\n", encoding="utf-8")
            items = {entry["id"]: entry for entry in model_hub.list_models(root)["models"]}
            self.assertEqual(items["complete"]["file_status"], "header_valid")
            self.assertEqual(items["complete"]["vision_status"], "missing")
            self.assertEqual(items["complete"]["compatibility"], "unverified")
            self.assertEqual(items["missing"]["file_status"], "missing")
            self.assertEqual(items["broken"]["file_status"], "invalid")

    def test_cpu_budget_uses_available_memory(self):
        with patch.object(model_hub, "memory", return_value=(16 * 1024**3, 3 * 1024**3)):
            hw = model_hub.hardware(CORE)
            self.assertEqual(hw["cpu_model_budget_bytes"], 2 * 1024**3)

    def test_http_workspace_and_model_routes(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {
            "PAYESTA_ROOT": str(CORE), "PAYESTA_DATA_DIR": directory,
            "PAIESTA_CORE_TOKEN_FILE": str(Path(directory) / "token"),
        }):
            token = store.ensure_token()
            core_api.CoreHandler.service = core_api.CoreService()
            server = core_api.ThreadingHTTPServer(("127.0.0.1", 0), core_api.CoreHandler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}"

            def request(path, authorized=False, body=None):
                headers = {"Authorization": "Bearer " + token} if authorized else {}
                if body is not None:
                    headers["Content-Type"] = "application/json"
                return urllib.request.urlopen(urllib.request.Request(base + path, headers=headers, data=json.dumps(body).encode() if body is not None else None), timeout=10)

            try:
                with request("/") as response:
                    self.assertIn(b"Paiesta Workspace", response.read())
                    self.assertIn("default-src 'self'", response.headers["Content-Security-Policy"])
                with self.assertRaises(urllib.error.HTTPError) as error:
                    request("/v1/models")
                self.assertEqual(error.exception.code, 401)
                error.exception.close()
                with request("/v1/models", True) as response:
                    self.assertGreater(len(json.load(response)["models"]), 0)
                with request("/health") as response:
                    self.assertEqual(json.load(response)["version"], "2.2.0")
                with self.assertRaises(urllib.error.HTTPError) as error:
                    request("/assets/../../VERSION")
                self.assertEqual(error.exception.code, 404)
                error.exception.close()
                with request("/v1/mind/status", True) as response:
                    self.assertIn("skillbook", json.load(response))
                with request("/v1/mind/learning", True, {"enabled": False}) as response:
                    self.assertFalse(json.load(response)["learning"])
                with request("/v1/mind/status", True) as response:
                    self.assertFalse(json.load(response)["learning"])
                with request("/v1/mind/learning", True, {"enabled": True}) as response:
                    self.assertTrue(json.load(response)["learning"])
                from scripts import mind_cli
                import reflect
                proposal = reflect.proposal_add("test", "Fixture proposal", "Review this test override")
                with request("/v1/mind/proposals", True) as response:
                    self.assertEqual(json.load(response)["proposals"][0]["id"], proposal["id"])
                decision = f"/v1/mind/proposals/{proposal['id']}/decision"
                with self.assertRaises(urllib.error.HTTPError) as error:
                    request(decision, False, {"decision": "approved"})
                self.assertEqual(error.exception.code, 401)
                error.exception.close()
                with request(decision, True, {"decision": "approved"}) as response:
                    result = json.load(response)["proposal"]
                    self.assertEqual(result["status"], "approved")
                    self.assertTrue(Path(result["rollback_ref"]).is_relative_to(Path(directory)))
                    self.assertTrue(Path(result["rollback_ref"]).is_file())
                with self.assertRaises(urllib.error.HTTPError) as error:
                    request(decision, True, {"decision": "rejected"})
                self.assertEqual(error.exception.code, 400)
                error.exception.close()
                with request("/v1/modules", True) as response:
                    self.assertGreater(len(json.load(response)["modules"]), 0)
                asset = next((CORE / "workspace-ui" / "assets").glob("*.js"))
                with request("/assets/" + asset.name) as response:
                    self.assertIn("javascript", response.headers["Content-Type"])
            finally:
                server.shutdown()
                server.server_close()
                thread.join()


if __name__ == "__main__":
    unittest.main(verbosity=2)
