"""Run with the installed MCP 1 interpreter."""
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
import time

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent / "payload" / "core" / "mcp"
sys.path.insert(0, str(ROOT))
import module_controller as controller


async def probe(module, mode, folder, trace_path=None):
    env={"PAIESTA_MODULE_" + module.upper(): mode, "PAYESTA_ROOT": folder,
         "PAYESTA_QAD_DB": str(Path(folder) / "test.sqlite"), "PYTHONUTF8": "1"}
    if trace_path:
        env["PAIESTA_CONTROLLER_TRACE"] = str(trace_path)
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / (module + ".py"))],
        env=env)
    started = time.monotonic()
    async with stdio_client(params) as streams:
        async with ClientSession(*streams) as client:
            await client.initialize()
            tools = (await client.list_tools()).tools
            print(module, mode, len(tools), round(time.monotonic() - started, 3), flush=True)
            if mode == "auto" and module == "qad":
                added = await client.call_tool("memory_add", {"subject":"پایستا", "content":"نمونه"})
                assert not added.isError, added
                found = await client.call_tool("memory_search", {"query":"پایستا"})
                assert not found.isError and "نمونه" in found.content[0].text, found
            if mode == "auto" and module == "general":
                result = await client.call_tool("python_version", {})
                assert not result.isError and sys.version.split()[0] in result.content[0].text
            smoke_calls = {
                "mind": ("skill_search", {"query": "smoke"}),
                "office": ("read_docx", {"file": "outputs/missing.docx"}),
                "user_documents": ("home_location", {}),
                "scheduler_mcp": ("task_list", {}),
            }
            if mode == "auto" and module in smoke_calls:
                name, arguments = smoke_calls[module]
                await client.call_tool(name, arguments)
            return tools


async def main():
    assert controller.retention(True, 500) == 0
    assert controller.retention(True, 1000) == 3
    assert controller.retention(True, 3000) > controller.retention(False, 3000)
    with tempfile.TemporaryDirectory() as folder:
        for module in controller.MODULES:
            trace_path = Path(folder) / (module + "-trace.jsonl")
            auto = await probe(module, "auto", folder, trace_path)
            events = [json.loads(line) for line in trace_path.read_text(encoding="utf-8").splitlines()
                      if line.strip()] if trace_path.is_file() else []
            assert any(e.get("event") == "controller_run" and e.get("module") == module for e in events), \
                f"{module}: controller_run trace missing"
            assert any(e.get("event") == "worker_started" for e in events), \
                f"{module}: worker_started trace missing"
            resident = await probe(module, "resident", folder)
            assert auto == resident, module


if __name__ == "__main__":
    controller.build_catalog()
    asyncio.run(asyncio.wait_for(main(), timeout=90))
