#!/usr/bin/env python3
"""Read-only Mizito workspace/project discovery + opt-in QAD persistence.
Usage: python SYNC-MIZITO-QAD.py [--apply]
No Mizito writes; no model; no Gateway buffer database dependency.
"""
import argparse
import asyncio
import json
import os
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(os.environ.get('PAYESTA_ROOT', r'__PAYESTA_ROOT__'))
MIZITO_EXE = ROOT / '.venv' / 'Scripts' / 'python.exe'
QAD_EXE = ROOT / '.venv-mcp1' / 'Scripts' / 'python.exe'
GATEWAY = ROOT / 'mcp' / 'mizito-gateway' / 'gateway.py'
QAD = ROOT / 'mcp' / 'qad.py'
OUT = ROOT / 'outputs' / 'mizito-sync'


def unwrap(value, depth=0):
    """Unwrap nested MCP text/JSON envelopes up to 10 levels."""
    if depth > 10:
        raise ValueError('Too many nested JSON envelopes')
    if isinstance(value, str):
        try:
            return unwrap(json.loads(value), depth + 1)
        except json.JSONDecodeError:
            return value
    if isinstance(value, dict):
        if 'content' in value and isinstance(value['content'], list):
            texts = [x['text'] for x in value['content'] if isinstance(x, dict) and x.get('type') == 'text' and 'text' in x]
            if len(texts) == 1:
                return unwrap(texts[0], depth + 1)
        if set(value.keys()) == {'result'}:
            return unwrap(value['result'], depth + 1)
    return value


def mcp_value(result):
    if getattr(result, 'isError', False):
        raise RuntimeError('MCP tool returned an error (details omitted to avoid exposing private data)')
    structured = getattr(result, 'structuredContent', None)
    if structured is not None:
        return unwrap(structured)
    content = [{'type':x.type, 'text':x.text} for x in result.content if x.type == 'text']
    return unwrap({'content': content})


def string_value(obj, keys):
    if not isinstance(obj, dict):
        return ''
    for k in keys:
        value = obj.get(k)
        if isinstance(value, (str, int)) and str(value).strip():
            return str(value).strip()
    return ''


def get_workspace_info(data):
    if not isinstance(data, dict):
        raise ValueError('Whoami response is not an object')
    # API-map: wid + workspaces:[{_id,title,active}]
    if isinstance(data.get('data'), dict):
        data = data['data']
    raw_workspaces = data.get('workspaces') or []
    if not isinstance(raw_workspaces, list):
        raise ValueError('Whoami workspaces not a list')
    workspaces = []
    for item in raw_workspaces:
        if isinstance(item, dict):
            ident = string_value(item, ('_id','workspace_id','id','wid'))
            title = string_value(item, ('title','workspace_name','name'))
            if ident and title:
                workspaces.append({'id':ident,'name':title,'active': bool(item.get('active', False))})
    wid = string_value(data, ('wid','workspace_id'))
    if not wid:
        selected = [w['id'] for w in workspaces if w['active']]
        if len(selected) == 1:
            wid = selected[0]
    if not wid:
        raise ValueError('Cannot verify active workspace ID from whoami')
    known = next((w for w in workspaces if w['id']==wid), None)
    if known is None:
        name = string_value(data, ('workspace_name','workspace_title'))
        if not name:
            workspace = data.get('workspace')
            name = string_value(workspace, ('title','name'))
        if not name:
            raise ValueError('Cannot verify active workspace name')
        known={'id':wid, 'name':name,'active':True}
        workspaces.append(known)
    for w in workspaces:
        w['active'] = w['id']==wid
    return wid,workspaces


def _pagination_incomplete(meta, count):
    """Conservatively reject known upstream pagination and incomplete counts."""
    if not isinstance(meta, dict):
        return False
    if any(meta.get(k) is True for k in ('has_more', 'hasMore', 'has_next')):
        return True
    for k in ('next_cursor', 'nextCursor', 'next_page', 'nextPage'):
        if meta.get(k) not in (None, False, 0, ''):
            return True
    # An offset is not by itself proof of missing records; nonzero offset is.
    if isinstance(meta.get('offset'), int) and meta['offset'] > 0:
        return True
    for k in ('total', 'total_count', 'totalCount', 'count'):
        v = meta.get(k)
        if isinstance(v, int) and not isinstance(v, bool) and v > count:
            return True
    return False


def get_projects(data):
    """Interpret direct, nonbuffered tool responses where possible."""
    if isinstance(data, list):
        payload = {'projects': data}
    elif isinstance(data, dict):
        payload = data
        for _ in range(5):
            if isinstance(payload, list):
                payload = {'projects': payload}
                break
            if not isinstance(payload, dict):
                break
            if isinstance(payload.get('projects'), list):
                break
            nested = next((payload[k] for k in ('data','result','payload','response')
                           if isinstance(payload.get(k), (list,dict))), None)
            if nested is None:
                break
            payload = nested
    else:
        raise ValueError('Project response has unexpected shape')
    if not isinstance(payload, dict):
        raise ValueError('Project response missing projects array')
    records = next((payload[k] for k in ('projects','items','records','data')
                    if isinstance(payload.get(k), list)), None)
    if not isinstance(records, list):
        raise ValueError('Project response missing projects array')
    if _pagination_incomplete(payload, len(records)):
        raise ValueError('Upstream project list is paginated/incomplete; refusing partial import')
    return _validated_projects(records)


def _validated_projects(records):
    result = []
    seen = set()
    for idx, item in enumerate(records):
        if not isinstance(item, dict):
            raise ValueError(f'Project #{idx+1} is not an object')
        ident = string_value(item, ('_id','project_id','projectId','id'))
        name = string_value(item, ('title','project_name','projectName','name'))
        if not ident or not name:
            raise ValueError(f'Project #{idx+1} missing verified ID/title')
        if ident in seen:
            raise ValueError('Duplicate project ID returned: ' + ident)
        seen.add(ident)
        result.append({'id': ident, 'name': name})
    return result


async def get_projects_via_gateway(session, raw_response):
    """Use Gateway's stored structured pages, never push large JSON into the LLM."""
    if isinstance(raw_response, dict) and raw_response.get('error'):
        raise RuntimeError('Mizito returned a tool error: ' + str(raw_response['error'])[:240])
    # tools/call results are stored before being returned by the Gateway.
    buffer_id = raw_response.get('buffer_id') if isinstance(raw_response, dict) else None
    info_args = {'buffer_id': buffer_id} if buffer_id else {'tool_name': 'mizito_list_projects'}
    info = await call(session, 'paiesta_data_info', info_args)
    if not isinstance(info, dict) or info.get('tool') != 'mizito_list_projects':
        raise ValueError('Gateway returned metadata from the wrong tool')
    buffer_id = info.get('buffer_id')
    arrays = info.get('arrays')
    if not buffer_id or not isinstance(arrays, list):
        raise ValueError('No structured project response found in Gateway')
    candidates = [a for a in arrays if isinstance(a, dict) and
                  isinstance(a.get('stored_length'), int) and
                  a.get('path','').split('.')[-1] in ('projects','items','records','data')]
    if not candidates:
        raise ValueError('Gateway stored response has no identifiable projects array; array paths: '
                         + ', '.join(str(a.get('path','?')) for a in arrays[:10]))
    preference = {'projects':0, 'items':1, 'records':2, 'data':3}
    selected = min(candidates, key=lambda a: (preference[a['path'].split('.')[-1]],
                                               a['path'].count('.'), -a['stored_length']))
    expected = selected['stored_length']
    upstream = info.get('upstream_metadata') or {}
    if _pagination_incomplete(upstream, expected):
        raise ValueError('Upstream pagination or incomplete record count detected; no QAD changes made. '
                         + f'Local records={expected}; metadata={upstream}')
    records = []
    offset = 0
    while offset < expected:
        page = await call(session, 'paiesta_data_page', {
            'buffer_id':buffer_id, 'array_path':selected['path'],
            'offset':offset,'limit':25,
            'fields':['_id','id','project_id','projectId','title','name','project_name','projectName']
        })
        if not isinstance(page,dict) or page.get('buffer_id') != buffer_id:
            raise ValueError('Wrong/inconsistent Gateway page')
        chunk = page.get('records')
        if not isinstance(chunk,list) or not chunk:
            raise ValueError(f'Gateway stopped before all projects were read ({offset}/{expected})')
        if page.get('stored_records') != expected or page.get('offset') != offset:
            raise ValueError('Gateway record count or page offset changed during reading')
        records.extend(chunk)
        offset += len(chunk)
        if offset > expected:
            raise ValueError('Gateway returned too many projects')
    if len(records) != expected:
        raise ValueError('Gateway pagination did not return all stored records')
    projects = _validated_projects(records)
    return projects, {'buffer_id':buffer_id, 'local_count':expected,
                      'upstream_metadata':upstream, 'array_path':selected['path']}


async def call(session, name, args=None):
    result = await asyncio.wait_for(session.call_tool(name, arguments=args or {}), timeout=150)
    return mcp_value(result)


async def run(apply=False):
    if not all(p.is_file() for p in (MIZITO_EXE,QAD_EXE,GATEWAY,QAD)):
        raise FileNotFoundError('Payesta python, gateway, or QAD file is missing; verify local paths')
    from mcp import ClientSession
    from mcp.client.stdio import StdioServerParameters,stdio_client
    env = os.environ.copy()
    env.update(PYTHONIOENCODING='utf-8', PYTHONUTF8='1',PAYESTA_UV=str(ROOT/'.venv'/'Scripts'/'uv.exe'), PAYESTA_MCP_INLINE_CHARS='10000')
    params = StdioServerParameters(command=str(MIZITO_EXE),args=[str(GATEWAY)],env=env)
    async with stdio_client(params) as (read,write):
        async with ClientSession(read,write) as session:
            await session.initialize()
            names = {x.name for x in (await session.list_tools()).tools}
            required = {'mizito_whoami','mizito_list_projects'}
            if not required.issubset(names):
                raise RuntimeError('Gateway missing required read-only tools: '+', '.join(sorted(required-names)))
            who = await call(session,'mizito_whoami')
            wid,workspaces = get_workspace_info(who)
            data = await call(session,'mizito_list_projects')
            projects, project_meta = await get_projects_via_gateway(session, data)
    # Deliberately do not store raw results (may contain authentication material).
    timestamp=datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
    preview = {'timestamp_utc':timestamp,'active_workspace_id':wid,
               'workspaces':workspaces,'active_workspace_projects':projects,
               'active_workspace_count':len(projects),
               'project_source':project_meta,
               'other_workspace_project_state':'NOT_SYNCED (requires workspace-specific authorization)',
               'completeness':'All records returned by mizito_list_projects; independent server-side completeness is not proven'}
    OUT.mkdir(parents=True,exist_ok=True)
    preview_path=OUT/f'preview-{timestamp}.json'
    preview_path.write_text(json.dumps(preview,ensure_ascii=False,indent=2),encoding='utf-8')
    print('READ PASS | workspaces visible:',len(workspaces),'| active workspace projects:',len(projects))
    print('Active workspace:',next(w['name'] for w in workspaces if w['active']))
    print('Preview:',preview_path)
    print('Other workspace projects: NOT SYNCED')
    if not apply:
        print('DRY RUN ONLY. QAD UNCHANGED. Rerun with --apply to register verified identities.')
        return
    qenv=os.environ.copy();qenv.update(PYTHONIOENCODING='utf-8',PYTHONUTF8='1')
    qp=StdioServerParameters(command=str(QAD_EXE),args=[str(QAD)],env=qenv)
    saved_workspaces=0;saved_projects=0
    async with stdio_client(qp) as (read,write):
        async with ClientSession(read,write) as qad:
            await qad.initialize()
            qnames={x.name for x in (await qad.list_tools()).tools}
            needed={'qad_workspace_register','qad_project_register'}
            if not needed.issubset(qnames):
                raise RuntimeError('QAD Registry v2 tools unavailable; no changes made')
            for w in workspaces:
                resp=await call(qad,'qad_workspace_register',{'workspace_id':w['id'],'workspace_name':w['name'],'source':'mizito'})
                if not isinstance(resp,dict) or not resp.get('saved'):
                    raise RuntimeError('Failed registering workspace; no further changes')
                saved_workspaces+=1
            for p in projects:
                resp=await call(qad,'qad_project_register',{'project_id':p['id'],'project_name':p['name'],'workspace_id':wid,'source':'mizito'})
                if not isinstance(resp,dict) or not resp.get('saved'):
                    raise RuntimeError('Failed registering project; remaining records not imported')
                saved_projects+=1
            # Verify by QAD pages, no assumptions based solely on write acknowledgement.
            counted=0;offset=0
            while True:
                page=await call(qad,'qad_workspace_projects_page',{'workspace_id':wid,'offset':offset,'limit':50})
                if not isinstance(page,dict) or not isinstance(page.get('records'),list):
                    raise RuntimeError('Cannot independently verify QAD project registry')
                counted+=len(page['records'])
                if not page.get('has_more'):break
                offset+=len(page['records'])
                if not page['records']:raise RuntimeError('QAD pagination did not progress')
    print(f'QAD APPLY PASS | workspaces upserted: {saved_workspaces} | active projects upserted: {saved_projects} | QAD active count: {counted}')
    if counted < len(projects):
        raise RuntimeError('QAD verification count is less than API record count')
    print('Role assignments and task history: UNCHANGED')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description='Safe Mizito → QAD workspace/project sync')
    parser.add_argument('--apply',action='store_true',help='Actually write verified identities into QAD')
    a=parser.parse_args()
    try:
        asyncio.run(run(a.apply))
    except Exception as exc:
        import traceback
        traceback.print_exception(type(exc), exc, exc.__traceback__)
        raise SystemExit(1)
