#!/usr/bin/env python3
"""Read-only QAD registry count verification; never prints credentials or raw tool payloads."""
import asyncio, sys
from paiesta_sync_common import open_qad, qad_call, diagnostic_error, safe_trace_location

async def main():
    stage = 'opening QAD MCP'
    try:
        async with open_qad() as qad:
            stage = 'checking QAD tools'
            names = {tool.name for tool in (await qad.list_tools()).tools}
            needed = {'qad_workspaces_page', 'qad_workspace_projects_page'}
            missing = needed - names
            if missing:
                print('MISSING QAD TOOLS:', ', '.join(sorted(missing)))
                return 2
            stage = 'listing QAD workspaces'
            result = await qad_call(qad, 'qad_workspaces_page', {'offset':0, 'limit':50})
            records = result.get('records')
            total = result.get('total')
            if not isinstance(records,list) or not isinstance(total,int):
                print('INVALID WORKSPACES RESPONSE: missing records or total')
                return 2
            print('QAD WORKSPACES:',total)
            for ws in records:
                if not isinstance(ws,dict):
                    print('INVALID WORKSPACE ITEM; skipped')
                    continue
                wid = ws.get('workspace_id')
                name = ws.get('workspace_name','(unnamed)')
                if not isinstance(wid,str) or not wid:
                    print('INVALID WORKSPACE ID; skipped')
                    continue
                stage = 'reading projects for workspace ' + name
                page = await qad_call(qad, 'qad_workspace_projects_page',
                                      {'workspace_id':wid,'offset':0,'limit':1})
                count = page.get('registered_count')
                if not isinstance(count,int):
                    print('INVALID PROJECT COUNT for workspace',name)
                    return 2
                print('WORKSPACE',name,'| registered projects:',count)
            if result.get('has_more'):
                print('NOTE: more workspace pages remain; this check shows first 50 only')
            print('QAD READ PASS')
            return 0
    except BaseException as exc:
        print('QAD CHECK FAILED AT:',stage,file=sys.stderr)
        print('ROOT CAUSE:',diagnostic_error(exc),file=sys.stderr)
        print('CODE LOCATION:',safe_trace_location(exc),file=sys.stderr)
        return 1

if __name__=='__main__':
    sys.exit(asyncio.run(main()))
