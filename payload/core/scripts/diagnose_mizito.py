"""Diagnose Mizito original MCP server and Payesta Gateway in sequence.
No Mizito business tools are called; initialize and tools/list only.
"""
import asyncio
import os
import pathlib
import sys
import traceback
from datetime import datetime

ROOT = pathlib.Path(__file__).resolve().parents[1]
VENV = ROOT / '.venv' / 'Scripts'
UV = VENV / 'uv.exe'
GATEWAY = ROOT / 'mcp' / 'mizito-gateway' / 'gateway.py'
CONNECTOR = ROOT / 'mcp' / 'mizito-connector'
LOG = ROOT / 'logs' / ('mizito-mcp-diagnostic-' + datetime.now().strftime('%Y%m%d-%H%M%S') + '.log')
LOG.parent.mkdir(parents=True, exist_ok=True)

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def check(label, command, args, timeout):
    print(f'\n== {label} ==', flush=True)
    print('Starting MCP process and waiting for initialize / tools/list...', flush=True)
    env = os.environ.copy()
    env['PYTHONUNBUFFERED'] = '1'
    env['PAYESTA_UV'] = str(UV)
    params = StdioServerParameters(command=str(command), args=list(map(str, args)), env=env)
    try:
        with LOG.open('a', encoding='utf-8') as stderr:
            stderr.write('\n### ' + label + '\n')
            stderr.flush()
            async with stdio_client(params, errlog=stderr) as (read, write):
                async with ClientSession(read, write) as session:
                    await asyncio.wait_for(session.initialize(), timeout=timeout)
                    print('initialize: OK', flush=True)
                    response = await asyncio.wait_for(session.list_tools(), timeout=timeout)
                    names = [tool.name for tool in response.tools]
                    print('tools/list: OK; count =', len(names), flush=True)
                    print('First tools:', ', '.join(names[:6]), flush=True)
                    return True
    except Exception as e:
        print(f'{label}: FAILED ({type(e).__name__}): {str(e)[:450]}', flush=True)
        with LOG.open('a', encoding='utf-8') as f:
            traceback.print_exception(type(e), e, e.__traceback__, file=f)
        return False

async def main():
    print('Payesta Mizito MCP diagnostic (read-only protocol check)')
    print('Python:', sys.version.split()[0])
    print('Log:', LOG)
    for p in (UV, GATEWAY, CONNECTOR / 'server.py'):
        print(('OK: ' if p.exists() else 'MISSING: ') + str(p))
        if not p.exists():
            return 2
    direct = await check('Original Mizito Connector', UV, ['--directory', CONNECTOR, 'run', 'server.py'], 100)
    gateway = await check('Payesta Mizito Gateway', sys.executable, [GATEWAY], 100) if direct else False
    print('\nDIRECT:', 'PASS' if direct else 'FAIL')
    print('GATEWAY:', 'PASS' if gateway else ('NOT TESTED (connector failed)' if not direct else 'FAIL'))
    print('Diagnostic log saved:', LOG)
    return 0 if direct and gateway else 1

if __name__ == '__main__':
    try:
        raise SystemExit(asyncio.run(main()))
    except KeyboardInterrupt:
        raise SystemExit(130)
