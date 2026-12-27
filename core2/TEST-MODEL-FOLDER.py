import json
import sys
import tempfile
import unittest
from pathlib import Path

import hardware

TREE = Path(__file__).resolve().parent
sys.path.insert(0, str(TREE / "payload" / "core" / "scripts"))
import model_folder  # noqa: E402


class ModelFolderTests(unittest.TestCase):
    def _root(self, directory):
        root = Path(directory)
        (root / "models" / "inbox").mkdir(parents=True)
        (root / "models" / "models.ini").write_text(
            "[*]\ncache-type-k = q8_0\n\n"
            "[bonsai-2]\nmodel = C:/missing/bonsai.gguf\nctx-size = 32768\nngl = 999\nthreads = 5\nload-on-startup = 1\n",
            encoding="utf-8")
        (root / "opencode.json").write_text(json.dumps({
            "model": "paiesta-local/bonsai-2",
            "providers": {"paiesta-local": {"models": {
                "bonsai-2": {"name": "bonsai-2", "capabilities": {"tools": True, "input": ["text"], "output": ["text"]},
                             "limit": {"context": 32768, "output": 4096}}}}},
        }, indent=2), encoding="utf-8")
        (root / "models" / "hardware.json").write_text(
            json.dumps({"llama": {"ctx_size": 16384, "ngl": 0, "threads": 5}}), encoding="utf-8")
        (root / "models" / "model-compatibility.json").write_text(json.dumps({"models": {}}), encoding="utf-8")
        return root

    def test_scan_registers_model_with_mmproj_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory)
            inbox = root / "models" / "inbox"
            (inbox / "Ternary-Bonsai-2-4B-Q2_0.gguf").write_bytes(b"GGUF" + b"\0" * 64)
            (inbox / "Ternary-Bonsai-2-4B-mmproj-Q8_0.gguf").write_bytes(b"GGUF" + b"\0" * 16)

            first = model_folder.scan(root)
            self.assertEqual(first["added"], ["Ternary-Bonsai-2-4B-Q2_0"])
            self.assertEqual(first["skipped"], ["Ternary-Bonsai-2-4B-mmproj-Q8_0.gguf"])
            self.assertEqual(first["startup"], "Ternary-Bonsai-2-4B-Q2_0")

            ini = (root / "models" / "models.ini").read_text(encoding="utf-8")
            self.assertIn("[Ternary-Bonsai-2-4B-Q2_0]", ini)
            self.assertIn("mmproj = ", ini)
            self.assertNotIn("[Ternary-Bonsai-2-4B-mmproj-Q8_0]", ini)
            cfg = json.loads((root / "opencode.json").read_text(encoding="utf-8"))
            self.assertEqual(cfg["model"], "paiesta-local/Ternary-Bonsai-2-4B-Q2_0")
            entry = cfg["providers"]["paiesta-local"]["models"]["Ternary-Bonsai-2-4B-Q2_0"]
            self.assertTrue(entry["capabilities"]["tools"])
            self.assertEqual(entry["capabilities"]["input"], ["text", "image"])

            second = model_folder.scan(root)
            self.assertEqual(second["added"], [])
            self.assertEqual(second["existing"], ["Ternary-Bonsai-2-4B-Q2_0"])

    def test_scan_ignores_non_gguf_and_invalid_header(self):
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory)
            inbox = root / "models" / "inbox"
            (inbox / "notes.txt").write_text("hello", encoding="utf-8")
            (inbox / "broken.gguf").write_bytes(b"NOPE" + b"\0" * 16)
            report = model_folder.scan(root)
            self.assertEqual(report["added"], [])
            self.assertEqual(report["skipped"], ["broken.gguf"])

    def test_scan_without_inbox_is_a_noop(self):
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory)
            report = model_folder.scan(root, folder=root / "models" / "missing")
            self.assertEqual(report["added"], [])
            self.assertEqual(report["scanned"], 0)


class RecommendationTests(unittest.TestCase):
    def test_default_recommendation_is_bonsai(self):
        hw = {"ram_gib": 7.7, "ram_free_gib": 4.0, "vram_gib": 0.0, "disk_free_gib": 100.0,
              "gpus": [{"vendor": "none", "vram_gib": 0.0, "discrete": False}], "vulkan_available": False}
        tier, spec, reason = hardware.select_model(hw, "cpu")
        self.assertEqual(tier, "light")
        self.assertEqual(spec["id"], "bonsai-2")
        self.assertIn("Bonsai", spec["file"])

    def test_ultralight_recommendation_is_bonsai_2b(self):
        hw = {"ram_gib": 3.0, "ram_free_gib": 1.0, "vram_gib": 0.0, "disk_free_gib": 100.0,
              "gpus": [{"vendor": "none", "vram_gib": 0.0, "discrete": False}], "vulkan_available": False}
        tier, spec, reason = hardware.select_model(hw, "cpu")
        self.assertEqual(tier, "ultralight")
        self.assertEqual(spec["id"], "bonsai-2-2b")


if __name__ == "__main__":
    unittest.main(verbosity=2)
