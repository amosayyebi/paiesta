"""Read-only health and MCP catalog test (schema initialization creates empty scheduler tables)."""
import asyncio, json, os, sys, pathlib, urllib.request
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
root=pathlib.Path(__file__).resolve().parents[1]
async def main():
    with urllib.request.urlopen('http://127.0.0.1:8891/health',timeout=3) as response:
        h=json.load(response)
    assert h.get('ok') and h.get('service')=='payesta-scheduler' and pathlib.Path(h['root']).resolve()==root,'Wrong scheduler instance'
    print('Scheduler service health OK:',root)
    params=StdioServerParameters(command=sys.executable,args=[str(root/'mcp'/'scheduler_mcp.py')],env=dict(os.environ,PYTHONUTF8='1',PYTHONIOENCODING='utf-8'))
    async with stdio_client(params) as (r,w):
        async with ClientSession(r,w) as s:
            await s.initialize(); tools=await s.list_tools()
            assert {'task_create','task_list','task_history','task_control'}=={t.name for t in tools.tools}
            print('Scheduler MCP: 4 tools OK')
            for name in ('task_list','task_history'):
                result=await s.call_tool(name,{})
                assert not getattr(result,'isError',False),name
                print(name,'OK')
    print('PASS: service and MCP catalog. No jobs created. Actual scheduled runs still need testing.')
if __name__=='__main__':asyncio.run(asyncio.wait_for(main(),30))
