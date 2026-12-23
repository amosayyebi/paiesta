"""Offline MCP1 catalog validation. No model calls or live Mizito requests."""
from pathlib import Path
import asyncio, os, sys, json, sqlite3, importlib.metadata
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
ROOT=Path(__file__).resolve().parents[1]
REQUIRED={
 'general.py':set(), 'qad.py':{'memory_add','memory_search','memory_recall'},
 'mind.py':{'agent_event','chronicle_log','skill_search','skill_save','skill_feedback'},
 'office.py':{'create_docx'},'searxng_mcp.py':set(),
 'user_documents.py':{'home_location','home_mkdir','documents_create_word_pdf'},
}
async def check(name, required):
 env=dict(os.environ,PAYESTA_ROOT=str(ROOT),PAYESTA_QAD_DB=str(ROOT/'data'/'qad.sqlite'),PYTHONUTF8='1',PYTHONIOENCODING='utf-8')
 params=StdioServerParameters(command=sys.executable,args=[str(ROOT/'mcp'/name)],env=env)
 async with stdio_client(params) as (reader,writer):
  async with ClientSession(reader,writer) as session:
   await session.initialize(); tools=await session.list_tools(); actual={t.name for t in tools.tools}
   if not actual or required-actual: raise RuntimeError(f'{name}: missing tools {required-actual}')
   print(f'{name}: {len(actual)} tools OK')
   if name=='user_documents.py':
    tool=next(t for t in tools.tools if t.name=='documents_create_word_pdf')
    fields=tool.inputSchema.get('properties',{})
    assert {'font_name','font_size','paragraph_styles','destination'}<=set(fields), 'V7 schema missing'
    result=await session.call_tool('home_location',{})
    if getattr(result,'isError',False): raise RuntimeError('home_location failed')
    print('Windows known-folder tool responded')
async def main():
 for name,required in REQUIRED.items(): await asyncio.wait_for(check(name,required),45)
 for name in ('qad.sqlite','chronicle.sqlite','skillbook.sqlite','mizito-buffer.sqlite'):
  with sqlite3.connect(ROOT/'data'/name) as db:
   assert db.execute('pragma integrity_check').fetchone()==('ok',),name
 print('Offline MCP1 catalog and database checks passed.')
if __name__=='__main__': asyncio.run(main())
