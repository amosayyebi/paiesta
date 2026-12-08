"""MCP stdio gateway: transparent forwarding, durable oversized tool responses.
No third-party Python dependency. Runs the original Mizito connector via uv.
"""
import sys, os, json, subprocess, threading, sqlite3, time, uuid, hashlib, re, pathlib, traceback
ROOT = pathlib.Path(__file__).resolve().parents[2]
CONNECTOR = ROOT / 'mcp' / 'mizito-connector'
DB = ROOT / 'data' / 'mizito-buffer.sqlite'
LIMIT = int(os.getenv('PAYESTA_MCP_INLINE_CHARS','10000'))
WRITE_LOCK = threading.Lock()
PENDING = {}
PENDING_LOCK = threading.Lock()

EXTRA = {
 'paiesta_buffer_get': {'name':'paiesta_buffer_get','description':'Read a stored complete tool response by buffer_id, in bounded character windows. Supports arbitrary Mizito tools. Never assume the original API returned every paginated record.', 'inputSchema':{'type':'object','properties':{'buffer_id':{'type':'string'},'offset':{'type':'integer','minimum':0},'limit':{'type':'integer','minimum':1,'maximum':12000}},'required':['buffer_id']}},
 'paiesta_buffer_search': {'name':'paiesta_buffer_search','description':'Search locally stored tool responses by text; result snippets and ids, not a remote Mizito search.', 'inputSchema':{'type':'object','properties':{'query':{'type':'string'},'limit':{'type':'integer','minimum':1,'maximum':50}},'required':['query']}},
 'paiesta_buffer_status': {'name':'paiesta_buffer_status','description':'Show locally stored response count and recent metadata. Complete means stored tool response, not completeness of remote API pagination.', 'inputSchema':{'type':'object','properties':{'limit':{'type':'integer','minimum':1,'maximum':50}}}},
 'paiesta_buffer_export': {'name':'paiesta_buffer_export','description':'Export stored original MCP tool response as JSON under Payesta outputs; returns file path.', 'inputSchema':{'type':'object','properties':{'buffer_id':{'type':'string'}},'required':['buffer_id']}},
 'paiesta_data_info': {'name':'paiesta_data_info','description':'Inspect structured JSON already stored by Mizito Gateway. Finds arrays, counts, and upstream pagination flags; returns no full records. Omit buffer_id for latest response, optionally filter by tool_name (e.g. mizito_list_projects). Read only.', 'inputSchema':{'type':'object','properties':{'buffer_id':{'type':'string'},'tool_name':{'type':'string'}}}},
 'paiesta_data_page': {'name':'paiesta_data_page','description':'Return a small structured page of records from an ALREADY buffered Mizito tool response. Omit buffer_id to select latest, optionally tool_name=mizito_list_projects. Default extracts names/IDs, not bulky metadata. Local offset/limit do NOT fetch next API page.', 'inputSchema':{'type':'object','properties':{'buffer_id':{'type':'string'},'tool_name':{'type':'string'},'array_path':{'type':'string'},'offset':{'type':'integer','minimum':0},'limit':{'type':'integer','minimum':1,'maximum':25},'fields':{'type':'array','items':{'type':'string'},'maxItems':12}}}},
 'paiesta_data_find': {'name':'paiesta_data_find','description':'Find records inside an already buffered structured Mizito response. Searches selected text fields locally. No remote API call and no claim of searching all API pages.', 'inputSchema':{'type':'object','properties':{'buffer_id':{'type':'string'},'tool_name':{'type':'string'},'array_path':{'type':'string'},'query':{'type':'string'},'limit':{'type':'integer','minimum':1,'maximum':25},'fields':{'type':'array','items':{'type':'string'},'maxItems':12},'search_fields':{'type':'array','items':{'type':'string'},'maxItems':12},'offset':{'type':'integer','minimum':0}},'required':['query']}}
}

def log(msg):
    sys.stderr.write('[paiesta-gateway] '+str(msg)+'\n');sys.stderr.flush()

def connect():
    DB.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(str(DB),timeout=30)
    db.execute('PRAGMA journal_mode=WAL')
    db.execute('CREATE TABLE IF NOT EXISTS responses (id TEXT PRIMARY KEY, time TEXT NOT NULL, tool TEXT NOT NULL, length INTEGER NOT NULL, sha256 TEXT NOT NULL, payload TEXT NOT NULL)')
    db.commit();return db

def store(tool, result):
    raw=json.dumps(result,ensure_ascii=False,separators=(',',':'))
    buf_id=uuid.uuid4().hex
    db=connect()
    try:
        db.execute('INSERT INTO responses VALUES (?,?,?,?,?,?)',(buf_id,time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),tool,len(raw),hashlib.sha256(raw.encode()).hexdigest(),raw));db.commit()
    finally:db.close()
    return buf_id,raw

def mcp_text(x): return {'content':[{'type':'text','text':json.dumps(x,ensure_ascii=False)}]}

# Local-only structured views. These do not paginate the remote Mizito API.
PREFERRED_ARRAYS = ('projects', 'tasks', 'messages', 'items', 'results', 'records', 'data', 'users', 'files')
DEFAULT_FIELDS = ('_id', 'id', 'title', 'name', 'subject', 'status', 'project_id', 'due_date', 'created_at')


def _decode_json_layers(value, depth=0):
    """Unwrap MCP content/text and JSON-encoded strings, with bounded recursion."""
    if depth > 9:
        return value
    if isinstance(value, str):
        try:
            return _decode_json_layers(json.loads(value), depth + 1)
        except (ValueError, TypeError):
            return value
    if isinstance(value, dict):
        if isinstance(value.get('projects'), list) or isinstance(value.get('tasks'), list):
            return value
        content = value.get('content')
        if isinstance(content, list) and content:
            texts = [p.get('text') for p in content if isinstance(p, dict) and isinstance(p.get('text'), str)]
            if texts:
                for txt in texts:
                    decoded = _decode_json_layers(txt, depth + 1)
                    if isinstance(decoded, (list, dict)):
                        return decoded
        # Common protocol envelopes
        for key in ('result', 'data', 'payload', 'response'):
            if key in value and isinstance(value[key], (dict, str)):
                decoded = _decode_json_layers(value[key], depth + 1)
                if isinstance(decoded, (dict, list)):
                    # Prefer wrapper if it exposes upstream counts/pagination.
                    if any(k in value for k in ('count', 'total', 'has_more', 'next_cursor')):
                        return value
                    return decoded
    return value


def _arrays(value, prefix='', depth=0):
    if depth > 7:
        return []
    out = []
    if isinstance(value, list):
        out.append((prefix or '$', value))
    elif isinstance(value, dict):
        for k, v in value.items():
            if isinstance(v, list):
                out.append(((prefix + '.' if prefix else '') + k, v))
            elif isinstance(v, dict):
                out.extend(_arrays(v, (prefix + '.' if prefix else '') + k, depth + 1))
    return out


def _select_array(document, array_path=''):
    candidates = _arrays(document)
    if array_path:
        for key, arr in candidates:
            if key == array_path:
                return key, arr
        raise ValueError('array_path not found; available: ' + ', '.join(x[0] for x in candidates[:25]))
    if not candidates:
        raise ValueError('No JSON array found in the stored response')
    # Prefer project/task arrays ahead of nested labels, even if a nested array is longer.
    def rank(item):
        path, arr = item
        terminal = path.rsplit('.', 1)[-1]
        try: pref = PREFERRED_ARRAYS.index(terminal)
        except ValueError: pref = len(PREFERRED_ARRAYS)
        return (pref, len(path.split('.')), -len(arr))
    return min(candidates, key=rank)


def _meta(document):
    out = {}
    wanted = ('count', 'total', 'total_count', 'totalCount', 'has_more', 'hasMore', 'next_cursor', 'nextCursor', 'page', 'page_size', 'limit', 'offset')
    def scan(v, depth=0):
        if depth > 4 or not isinstance(v, dict):
            return
        for key in wanted:
            if key in v and key not in out and isinstance(v[key], (str, bool, int, float, type(None))):
                out[key] = v[key]
        for key in ('result', 'data', 'pagination', 'meta', 'payload'):
            if key in v: scan(v[key], depth + 1)
    scan(document)
    return out


def _get_stored(db, args):
    ident = str(args.get('buffer_id') or '').strip()
    if ident:
        row = db.execute('SELECT id,tool,payload FROM responses WHERE id=?', (ident,)).fetchone()
    else:
        tool = str(args.get('tool_name') or '').strip()
        if tool:
            row = db.execute('SELECT id,tool,payload FROM responses WHERE tool=? ORDER BY time DESC,rowid DESC LIMIT 1', (tool,)).fetchone()
        else:
            row = db.execute('SELECT id,tool,payload FROM responses ORDER BY time DESC,rowid DESC LIMIT 1').fetchone()
    if row is None:
        raise ValueError('No stored response found. First call the original Mizito tool, then use its buffer_id or tool_name.')
    return row[0], row[1], _decode_json_layers(json.loads(row[2]))


def _value_at(obj, field):
    if not isinstance(obj, dict):
        return None
    v = obj
    for part in field.split('.'):
        if not isinstance(v, dict) or part not in v:
            return None
        v = v[part]
    if isinstance(v, (str, int, float, bool)) or v is None:
        return (v[:200] + '…') if isinstance(v, str) and len(v) > 200 else v
    return '<nested-data-omitted>'


def _project_record(rec, fields):
    if not isinstance(rec, dict):
        return {'value': str(rec)[:200]}
    return {f: _value_at(rec, f) for f in fields if _value_at(rec, f) is not None}


def _fields(args):
    fields = args.get('fields')
    if fields is None: return DEFAULT_FIELDS
    if not isinstance(fields, list) or not fields or len(fields)>12:
        raise ValueError('fields must be a nonempty list of at most 12 field names')
    return tuple(str(x) for x in fields)


def _local_data_view(name, args, db):
    ident, tool, document = _get_stored(db, args)
    meta = _meta(document)
    arrays = _arrays(document)
    if name == 'paiesta_data_info':
        return {'buffer_id':ident, 'tool':tool, 'arrays':[{'path':k, 'stored_length':len(a)} for k,a in arrays[:30]], 'upstream_metadata':meta, 'note':'Counts and arrays describe only this stored MCP response; API may have additional pages.'}
    array_path, records = _select_array(document, str(args.get('array_path') or ''))
    fields = _fields(args)
    offset = max(0, int(args.get('offset',0)))
    limit = min(25, max(1,int(args.get('limit',10))))
    if name == 'paiesta_data_find':
        q = str(args.get('query') or '').strip().casefold()
        if not q: raise ValueError('query cannot be empty')
        search_fields = args.get('search_fields') or ['title', 'name', 'subject', '_id', 'id']
        if not isinstance(search_fields,list) or len(search_fields)>12:
            raise ValueError('search_fields must be a list of at most 12 fields')
        selected = [r for r in records if any(q in str(_value_at(r,str(f)) or '').casefold() for f in search_fields)]
    else:
        selected = records
    page = []
    used_chars = 0
    for rec in selected[offset:offset+limit]:
        compact = _project_record(rec, fields)
        cost = len(json.dumps(compact, ensure_ascii=False))
        if page and used_chars + cost > 9000:
            break
        page.append(compact)
        used_chars += cost
    return {'buffer_id':ident,'tool':tool,'array_path':array_path,'stored_records':len(records),
            'matched_records_in_stored_response':len(selected),'offset':offset,'limit':limit,
            'next_offset':offset+len(page),'has_more_locally':offset+len(page)<len(selected),
            'upstream_metadata':meta,'records':page,
            'note':'Local paging/search only. If API has_more=true, query Mizito for further API pages separately.'}


def handle_extra(name,args):
    db=connect()
    try:
        if name in ('paiesta_data_info','paiesta_data_page','paiesta_data_find'):
            return mcp_text(_local_data_view(name,args,db))
        if name=='paiesta_buffer_get':
            row=db.execute('SELECT payload,tool,length,sha256 FROM responses WHERE id=?',(args.get('buffer_id',''),)).fetchone()
            if not row:return mcp_text({'error':'not_found'})
            offset=max(0,int(args.get('offset',0)));limit=min(12000,max(1,int(args.get('limit',6000))))
            fragment=row[0][offset:offset+limit]
            return mcp_text({'buffer_id':args['buffer_id'],'tool':row[1],'offset':offset,'next_offset':offset+len(fragment),'total_chars':row[2],'has_more':offset+len(fragment)<row[2],'sha256':row[3],'data':fragment})
        if name=='paiesta_buffer_search':
            query=str(args.get('query','')).strip();lim=min(50,max(1,int(args.get('limit',10))))
            if not query:return mcp_text({'error':'empty_query'})
            rows=db.execute('SELECT id,tool,payload FROM responses ORDER BY time DESC LIMIT 1000').fetchall()
            out=[]
            for ident,tool,payload in rows:
                ix=payload.casefold().find(query.casefold())
                if ix>=0:
                    out.append({'buffer_id':ident,'tool':tool,'snippet':payload[max(0,ix-120):ix+240]})
                    if len(out)>=lim:break
            return mcp_text({'matches':out,'searched_last':len(rows)})
        if name=='paiesta_buffer_status':
            lim=min(50,max(1,int(args.get('limit',10))))
            cnt=db.execute('SELECT count(*) FROM responses').fetchone()[0]
            rows=db.execute('SELECT id,time,tool,length FROM responses ORDER BY time DESC LIMIT ?',(lim,)).fetchall()
            return mcp_text({'stored_responses':cnt,'recent':[dict(zip(['buffer_id','time','tool','characters'],r)) for r in rows],'note':'Only received tool responses are stored; upstream API completeness is not verified.'})
        if name=='paiesta_buffer_export':
            row=db.execute('SELECT payload FROM responses WHERE id=?',(args.get('buffer_id',''),)).fetchone()
            if not row:return mcp_text({'error':'not_found'})
            target=ROOT/'outputs'/'mizito-buffer';target.mkdir(parents=True,exist_ok=True)
            dest=target/(args['buffer_id']+'.json');dest.write_text(json.dumps(json.loads(row[0]),ensure_ascii=False,indent=2),encoding='utf8')
            return mcp_text({'file':str(dest),'bytes':dest.stat().st_size})
        return mcp_text({'error':'unknown_tool'})
    finally:db.close()

def send(obj):
    data=json.dumps(obj,ensure_ascii=False,separators=(',',':'))
    with WRITE_LOCK:
        sys.stdout.write(data+'\n');sys.stdout.flush()

def receive_backend(proc):
    for line in proc.stdout:
        try:
            msg=json.loads(line)
            reqid=msg.get('id')
            with PENDING_LOCK:
                pending=PENDING.pop(str(reqid),None) if reqid is not None else None
            if pending=='tools/list' and isinstance(msg.get('result'),dict):
                tools=msg['result'].setdefault('tools',[])
                names={t.get('name') for t in tools if isinstance(t,dict)}
                tools.extend(v for n,v in EXTRA.items() if n not in names)
            elif isinstance(pending,str) and pending.startswith('call:') and 'result' in msg:
                tool=pending[5:]
                result=msg['result']
                bufid,raw=store(tool,result)
                if len(raw)>LIMIT:
                    # Preserve error flag, send compact envelope with durable retrieval ID.
                    is_error=result.get('isError',False) if isinstance(result,dict) else False
                    msg['result']={'content':[{'type':'text','text':json.dumps({'stored':True,'buffer_id':bufid,'tool':tool,'original_characters':len(raw),'sha256':hashlib.sha256(raw.encode()).hexdigest(),'preview':raw[:min(2500,LIMIT//2)],'truncated_for_model':True,'retrieval':'paiesta_buffer_get with buffer_id and offset','warning':'Only the received tool response was stored. This does not prove API pagination completeness.'},ensure_ascii=False)}],'isError':is_error}
            send(msg)
        except Exception as ex:
            log('backend parse/forward error: '+repr(ex))
    log('connector stdout closed')

def pipe_stderr(proc):
    for line in proc.stderr:sys.stderr.write('[mizito] '+line)

def main():
    if not CONNECTOR.exists():
        log('Mizito connector missing: '+str(CONNECTOR));return 2
    uv=os.getenv('PAYESTA_UV','uv')
    proc=subprocess.Popen([uv,'--directory',str(CONNECTOR),'run','server.py'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8',errors='replace',bufsize=1,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    threading.Thread(target=receive_backend,args=(proc,),daemon=True).start()
    threading.Thread(target=pipe_stderr,args=(proc,),daemon=True).start()
    for line in sys.stdin:
        try:
            msg=json.loads(line)
            method=msg.get('method','')
            if method=='tools/call' and msg.get('params',{}).get('name') in EXTRA:
                try:result=handle_extra(msg['params']['name'],msg['params'].get('arguments') or {})
                except Exception as ex:result={'content':[{'type':'text','text':'Gateway error: '+repr(ex)}],'isError':True}
                send({'jsonrpc':'2.0','id':msg.get('id'),'result':result});continue
            if 'id' in msg and method in ('tools/list','tools/call'):
                with PENDING_LOCK:
                    PENDING[str(msg['id'])]=('call:'+msg.get('params',{}).get('name','unknown')) if method=='tools/call' else 'tools/list'
            proc.stdin.write(json.dumps(msg,ensure_ascii=False,separators=(',',':'))+'\n');proc.stdin.flush()
        except Exception as ex:log('frontend error: '+repr(ex))
    try:proc.terminate()
    except Exception:pass
    return 0
if __name__=='__main__':sys.exit(main())
