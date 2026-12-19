"""Run with the installed MCP 1 interpreter."""
import asyncio
from pathlib import Path
import sys
import tempfile
import time

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent / "payload" / "core" / "mcp"
sys.path.insert(0, str(ROOT))
import module_controller as controller


async def probe(module, mode, folder):
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / (module + ".py"))],
        env={"PAIESTA_MODULE_" + module.upper(): mode, "PAYESTA_ROOT": folder,
             "PAYESTA_QAD_DB": str(Path(folder) / "test.sqlite"), "PYTHONUTF8": "1"})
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
            return tools


async def main():
    assert controller.retention(True, 500) == 0
    assert controller.retention(True, 1000) == 3
    assert controller.retention(True, 3000) > controller.retention(False, 3000)
    with tempfile.TemporaryDirectory() as folder:
        for module in controller.MODULES:
            auto = await probe(module, "auto", folder)
            resident = await probe(module, "resident", folder)
            assert auto == resident, module


if __name__ == "__main__":
    controller.build_catalog()
    asyncio.run(asyncio.wait_for(main(), timeout=90))
