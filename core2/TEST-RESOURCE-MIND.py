"""Integration checks using temporary data and the installed MCP runtime."""
import json
import os
import pathlib
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

CORE = pathlib.Path(__file__).resolve().parent / "payload" / "core"
sys.path[:0] = [str(CORE), str(CORE / "mcp"), str(CORE / "scheduler")]

from integration import mcp_bridge, native_chat
from integration.resource_pool import pool
from integration.contracts import ContractError
import mind_core
import qad
import consolidate
import skill_engine


class ResourceMindTests(unittest.TestCase):
    def test_warm_connection_reused_and_closed(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"PAYESTA_ROOT": directory, "PAYESTA_DATA_DIR": directory}), patch("integration.resource_pool.available_mb", return_value=8192):
            try:
                before = pool.metrics()
                start = time.monotonic()
                self.assertIn(sys.version.split()[0], mcp_bridge.call_tool("python_version")["text"])
                cold = time.monotonic() - start
                start = time.monotonic()
                self.assertIn(sys.version.split()[0], mcp_bridge.call_tool("python_version")["text"])
                warm = time.monotonic() - start
                after = pool.metrics()
                self.assertEqual(after["starts"] - before["starts"], 1)
                self.assertEqual(after["reuses"] - before["reuses"], 1)
                with self.assertRaises(ContractError):
                    mcp_bridge.call_tool("task_create", profile="memory-documents")
                print(f"MCP cold {cold:.3f}s, warm {warm:.3f}s")
            finally:
                pool.close()
            self.assertEqual(pool.metrics()["connections"], 0)

    def test_recall_and_learning_pause(self):
        with tempfile.TemporaryDirectory() as directory:
            data = pathlib.Path(directory)
            with patch.dict(os.environ, {"PAYESTA_DATA_DIR": directory, "PAYESTA_QAD_DB": str(data / "qad.sqlite"), "PAYESTA_CHRONICLE_DB": str(data / "chronicle.sqlite")}):
                with patch.object(qad, "DB", data / "qad.sqlite"):
                    qad.memory_add("favorite fruit", "Mango", "user")
                    chat = native_chat.ChatService(CORE, data)
                    self.assertIn("Mango", chat.recall_reference("favorite fruit", 1500))
                    chat.record_chat_outcome("test-room", "complete")
                    self.assertEqual(mind_core.chronicle_stats()["episodes"], 1)
                    mind_core.set_learning(False)
                    self.assertEqual(chat.recall_reference("favorite fruit", 1500), "")
                    chat.record_chat_outcome("test-room", "complete")
                    self.assertEqual(mind_core.chronicle_stats()["episodes"], 1)

    def test_modern_learning_events_and_regression(self):
        example = {"id": 1, "kind": "tool_result", "tool": "verify_docx", "content": "Document verified", "outcome": "success"}
        self.assertEqual(consolidate.extract([example]), [])
        example["portable_json"] = json.dumps({"verified": True})
        self.assertEqual(consolidate.extract([example])[0]["subject"], "outcome/verify_docx")
        self.assertFalse(skill_engine.evaluate_gate([{"passed": True, "steps": 1, "tokens": 300}], {"steps": 2, "tokens": 200})["pass"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
