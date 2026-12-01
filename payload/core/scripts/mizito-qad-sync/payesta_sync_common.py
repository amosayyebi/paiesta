"""Payesta Mizito/QAD synchronization primitives. Stdlib HTTP + MCP client. No token logging."""
import asyncio, json, os, re, sys, urllib.request, urllib.error
from pathlib import Path
from datetime import datetime, timezone

ROOT=Path(os.environ.get('PAYESTA_ROOT',r'__PAYESTA_ROOT__'))
CONNECTOR=ROOT/'mcp'/'mizito-connector'
QAD_PY=ROOT/'.venv-mcp1'/'Scripts'/'python.exe'
QAD_SCRIPT=ROOT/'mcp'/'qad.py'
OUT=ROOT/'outputs'/'mizito-sync'
API='https://app.mizito.ir'

class SyncError(RuntimeError):pass

def _connector_credentials():
    """Read only known Mizito auth keys from the connector's local .env.

    Do not print, return in diagnostics, or persist credential values.
    Respect inherited environment values when present.
    """
    keys = ('MIZITO_TOKEN', 'MIZITO_USERNAME', 'MIZITO_PASSWORD',
            'MIZITO_LOGIN_CODE', 'MIZITO_API_URL')
    values = {key: os.getenv(key, '') for key in keys}
    dot_env = CONNECTOR / '.env'
    if dot_env.is_file():
        for line in dot_env.read_text(encoding='utf-8-sig').splitlines():
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            if line.startswith('export '):
                line = line[7:].lstrip()
            key, sep, value = line.partition('=')
            key = key.strip()
            if not sep or key not in values or values[key]:
                continue
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
                value = value[1:-1]
            else:
                value = value.split(' #', 1)[0].rstrip()
            values[key] = value
    return values


def _mizito_login(username, password, login_code='', api_url=API):
    """Mizito's connector-compatible password login; token stays in memory.

    Only one login attempt; never expose secrets or response bodies on failure.
    """
    import hashlib
    translate = str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩', '01234567890123456789')
    username = username.strip().translate(translate)
    if username.isdigit() and len(username) == 10:
        username = '0' + username
    elif username.isdigit() and len(username) == 12:
        username = '+' + username
    password = password.translate(translate)
    digest = hashlib.md5(password.encode('utf-8')).hexdigest() + '|' + hashlib.sha256(password.encode('utf-8')).hexdigest()
    payload = json.dumps({'username': username, 'password': digest,
                          'loginCode': login_code.translate(translate) if login_code else None,
                          'regId': None}).encode('utf-8')
    req = urllib.request.Request(api_url.rstrip('/') + '/capi/session/create',
                                 data=payload,
                                 headers={'Accept': 'application/json', 'Content-Type': 'application/json;charset=utf-8'},
                                 method='POST')
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read(1_000_000))
    except urllib.error.HTTPError as exc:
        raise SyncError('Mizito login rejected (HTTP ' + str(exc.code) + '). Check connector credentials locally.') from None
    except Exception:
        raise SyncError('Mizito login transport or response error; check network and connector credentials locally.') from None
    if not isinstance(result, dict):
        raise SyncError('Mizito login returned an unexpected response')
    if result.get('blocked'):
        raise SyncError('Mizito login blocked by workspace access controls')
    if result.get('status') in (1, 5) and isinstance(result.get('token'), str) and result['token']:
        return result['token']
    if result.get('status') == 7:
        raise SyncError('Mizito requires two-step SMS login; use a locally stored MIZITO_TOKEN instead')
    if result.get('status') in (6, 8):
        raise SyncError('Mizito login rate/session limit; do not retry automatically')
    raise SyncError('Mizito username/password login refused; verify credentials locally (no automatic retry)')


def env_token():
    credentials = _connector_credentials()
    if credentials['MIZITO_TOKEN']:
        return credentials['MIZITO_TOKEN']
    if credentials['MIZITO_USERNAME'] and credentials['MIZITO_PASSWORD']:
        return _mizito_login(credentials['MIZITO_USERNAME'],
                             credentials['MIZITO_PASSWORD'],
                             credentials['MIZITO_LOGIN_CODE'],
                             credentials['MIZITO_API_URL'] or API)
    raise SyncError('No Mizito credentials found in connector .env or environment: set MIZITO_TOKEN or MIZITO_USERNAME/MIZITO_PASSWORD locally; do not share credentials in chat')

def request(token,endpoint,body=None):
    if not endpoint or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_.]*',endpoint):
        raise SyncError('Invalid endpoint')
    url=API+'/api/'+endpoint.replace('.','/')
    data=json.dumps(body if body is not None else {},ensure_ascii=False).encode('utf-8')
    req=urllib.request.Request(url,data=data,headers={'x-token':token,'Accept':'application/json','Content-Type':'application/json;charset=utf-8'},method='POST')
    try:
        with urllib.request.urlopen(req,timeout=60) as resp:
            payload=resp.read(25_000_000)
    except urllib.error.HTTPError as e:
        raise SyncError(f'{endpoint}: HTTP {e.code} (authentication or API access failed)') from None
    except Exception as exc:
        raise SyncError(f'{endpoint}: transport failure {type(exc).__name__}') from None
    try:return json.loads(payload)
    except ValueError:raise SyncError(f'{endpoint}: non-JSON response') from None

def val(row,keys):
    if not isinstance(row,dict):return ''
    for key in keys:
        v=row.get(key)
        if isinstance(v,(str,int)) and str(v).strip():return str(v).strip()
    return ''

def workspace_info(data):
    if isinstance(data,dict) and isinstance(data.get('data'),dict):data=data['data']
    if not isinstance(data,dict):raise SyncError('whoami: unexpected response')
    active=val(data,('wid','workspace_id'))
    workspaces={}
    for item in data.get('workspaces',[]):
        wid=val(item,('_id','id','wid','workspace_id'))
        title=val(item,('title','name','workspace_name'))
        if wid and title:workspaces[wid]={'id':wid,'name':title}
    if not active:
        candidates=[val(w,('_id','id')) for w in data.get('workspaces',[]) if isinstance(w,dict) and w.get('active')]
        if len(candidates)==1:active=candidates[0]
    if not active:raise SyncError('whoami missing active workspace ID')
    if active not in workspaces:
        title=val(data,('workspace_name','workspace_title'))
        if not title:raise SyncError('whoami missing active workspace name')
        workspaces[active]={'id':active,'name':title}
    return active,workspaces

def discover(token):
    who=request(token,'workspace.userId')
    active,ws=workspace_info(who)
    try:
        summary=request(token,'dashboard.getAllSummary')
        if isinstance(summary,dict):summary=summary.get('summaries',summary.get('data',[]))
        if isinstance(summary,list):
            for entry in summary:
                wid=val(entry,('workspace_id','wid','_id'))
                title=val(entry,('workspace_title','title','name'))
                if wid and title:ws.setdefault(wid,{'id':wid,'name':title})
    except SyncError:pass
    return active,ws

def switch_token(token,wid):
    # Workspace switch returns a new token, but does not change the original token stored in .env.
    data=request(token,'workspace.switch',{'workspace_id':wid})
    if isinstance(data,dict):
        for obj in (data,data.get('data'),data.get('result')):
            if isinstance(obj,dict) and isinstance(obj.get('token'),str) and obj['token']:
                return obj['token']
    raise SyncError('workspace.switch did not return a workspace token')

def _meta_incomplete(meta,count):
    if not isinstance(meta,dict):return False
    if any(meta.get(k) is True for k in ('has_more','hasMore','has_next')):return True
    if any(meta.get(k) not in (None,0,False,'') for k in ('next_cursor','nextCursor','next_page','nextPage')):return True
    for k in ('total','total_count','totalCount'):
        v=meta.get(k)
        if type(v) is int and v>count:return True
    return False

def parse_projects(data):
    if isinstance(data,dict) and isinstance(data.get('data'),dict):data=data['data']
    if not isinstance(data,dict) or not isinstance(data.get('projects'),list):raise SyncError('projects.getList did not return projects array')
    records=data['projects']
    if _meta_incomplete(data,len(records)):raise SyncError('projects.getList declares more records; refusing incomplete import')
    output=[];ids=set()
    for i,item in enumerate(records):
        ident=val(item,('_id','id','project_id'))
        title=val(item,('title','name','project_name'))
        if not ident or not title:raise SyncError(f'Project item {i+1} missing ID or title')
        if ident in ids:raise SyncError(f'Duplicate project ID at item {i+1}')
        ids.add(ident);output.append({'id':ident,'name':title})
    return output

def utcnow():return datetime.now(timezone.utc).isoformat(timespec='seconds')

def report_file(prefix,report):
    OUT.mkdir(parents=True,exist_ok=True)
    filename=prefix+'-'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')+'.json'
    target=OUT/filename
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return target

def unwrap(value, depth=0):
    """Decode common FastMCP tool wrappers and JSON-string envelopes."""
    if depth > 16:
        raise SyncError('MCP response nesting exceeded safe limit')
    if isinstance(value, str):
        try:
            decoded = json.loads(value)
        except (ValueError, TypeError):
            return value
        return unwrap(decoded, depth+1)
    if hasattr(value, 'model_dump'):
        return unwrap(value.model_dump(), depth+1)
    if isinstance(value, dict):
        if isinstance(value.get('content'), list):
            texts = [item.get('text') for item in value['content']
                     if isinstance(item, dict) and item.get('type') == 'text'
                     and isinstance(item.get('text'), str)]
            if len(texts) == 1:
                return unwrap(texts[0], depth+1)
        # FastMCP may wrap returned str in structuredContent.result.
        if 'result' in value and len(value) == 1:
            return unwrap(value['result'], depth+1)
    return value


def decode_qad_response(response, name):
    """Prefer textual QAD tool payload; accept MCP 1.x/2.x structured wrappers."""
    if getattr(response, 'isError', False):
        raise SyncError('QAD tool reported error: ' + name)
    text_items = [item.text for item in response.content
                  if getattr(item, 'type', None) == 'text'
                  and isinstance(getattr(item, 'text', None), str)]
    candidates = []
    if text_items:
        candidates.extend(text_items)
    structured = getattr(response, 'structuredContent', None)
    if structured is not None:
        candidates.append(structured)
    for candidate in candidates:
        decoded = unwrap(candidate)
        if isinstance(decoded, dict):
            if decoded.get('error') or decoded.get('saved') is False:
                raise SyncError('QAD tool returned failure: ' + name)
            return decoded
    raise SyncError('QAD returned non-object payload for ' + name +
                    '; inspect MCP response shape (no record data printed)')

async def qad_session():
    """Context-manager factory via asynccontextmanager below."""
    raise RuntimeError('Use open_qad')

from contextlib import asynccontextmanager
@asynccontextmanager
async def open_qad():
    from mcp import ClientSession
    from mcp.client.stdio import stdio_client,StdioServerParameters
    if not QAD_PY.is_file() or not QAD_SCRIPT.is_file():raise SyncError('QAD executable or qad.py missing')
    env=os.environ.copy();env.update(PYTHONIOENCODING='utf-8',PYTHONUTF8='1')
    params=StdioServerParameters(command=str(QAD_PY),args=[str(QAD_SCRIPT)],env=env)
    async with stdio_client(params) as (read,write):
        async with ClientSession(read,write) as session:
            await session.initialize()
            yield session

async def qad_call(session, name, args=None):
    response = await asyncio.wait_for(session.call_tool(name, arguments=args or {}), timeout=90)
    return decode_qad_response(response, name)


def sanitize_exc(exc):
    # Prevent accidentally echoing tokens/passwords in terminal or logs.
    return type(exc).__name__ + ': ' + (str(exc) if isinstance(exc,SyncError) else 'unexpected error (details suppressed)')


def diagnostic_error(exc):
    """Unwrap nested ExceptionGroup without printing secret-bearing arbitrary exceptions."""
    if isinstance(exc, BaseExceptionGroup):
        return ' | '.join(diagnostic_error(x) for x in exc.exceptions[:5])
    if isinstance(exc, SyncError):
        return 'SyncError: ' + str(exc)
    # Do not expose full exception messages: they can contain server/tool payloads.
    return type(exc).__name__ + ' (message suppressed for credential safety)'


def safe_trace_location(exc):
    """Report only code locations of deepest exception; never dump tool payloads."""
    while isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        exc = exc.exceptions[0]
    frames = []
    tb = exc.__traceback__
    while tb is not None:
        frame = tb.tb_frame
        name = Path(frame.f_code.co_filename).name
        if name in ('CHECK-QAD-COUNTS.py', 'payesta_sync_common.py', 'qad.py'):
            frames.append(f'{name}:{tb.tb_lineno} in {frame.f_code.co_name}')
        tb = tb.tb_next
    return type(exc).__name__ + (' at ' + ' -> '.join(frames[-4:]) if frames else '')
