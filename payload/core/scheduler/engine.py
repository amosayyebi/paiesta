"""Paiesta Core: local bounded scheduler. No arbitrary code execution."""
import argparse, contextlib, datetime as dt, json, os, pathlib, sqlite3, sys, time, uuid, threading, subprocess
from http.server import BaseHTTPRequestHandler, HTTPServer
ROOT=pathlib.Path(__file__).resolve().parents[1]
DB=ROOT/'data'/'qad.sqlite'
PORT=8891
MAX_RUNS=100
MAX_ACTIVE_TASKS=10

def bounded_runs(n):
    return type(n) is int and 1<=n<=MAX_RUNS

def utc(t=None): return dt.datetime.fromtimestamp(time.time() if t is None else t,dt.timezone.utc).isoformat()
def dump(x): return json.dumps(x,ensure_ascii=False,separators=(',',':'),sort_keys=True)
@contextlib.contextmanager
def db():
    if not DB.is_file(): raise RuntimeError('QAD database missing; run installer first')
    c=sqlite3.connect(DB,timeout=5); c.row_factory=sqlite3.Row
    try:
        c.execute('BEGIN IMMEDIATE')
        c.execute('CREATE TABLE IF NOT EXISTS scheduler_tasks (id TEXT PRIMARY KEY, name TEXT NOT NULL, action TEXT NOT NULL, args TEXT NOT NULL, interval INTEGER NOT NULL, next_due REAL NOT NULL, max_runs INTEGER NOT NULL, state TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, successes INTEGER NOT NULL DEFAULT 0, last_status TEXT, last_detail TEXT)')
        c.execute('CREATE TABLE IF NOT EXISTS scheduler_runs (id TEXT PRIMARY KEY, task_id TEXT NOT NULL, started TEXT NOT NULL, finished TEXT, status TEXT NOT NULL, detail TEXT)')
        c.execute('CREATE TABLE IF NOT EXISTS job_runs (id INTEGER PRIMARY KEY, job_name TEXT, status TEXT, details TEXT, started_utc TEXT, completed_utc TEXT)')
        yield c; c.commit()
    except BaseException: c.rollback(); raise
    finally: c.close()

def validate(action,args):
    if action=='consolidate':
        if not isinstance(args,dict) or set(args)!={'max_episodes'}: raise ValueError('consolidate takes only max_episodes')
        v=args['max_episodes']
        if type(v) is not int or not 1<=v<=100: raise ValueError('max_episodes must be an integer 1..100')
        return
    if action=='reflect':
        if not isinstance(args,dict) or set(args)!={'period'} or args['period'] not in ('week',): raise ValueError('reflect takes only period=week')
        return
    fields={'memory_add':{'subject','content'},'memory_search':{'query'},'web_search':{'query'}}
    if action not in fields or not isinstance(args,dict) or set(args)!=fields[action]: raise ValueError('Allowed actions: memory_add(subject, content), memory_search(query), web_search(query), consolidate(max_episodes), reflect(period)')
    for field,v in args.items():
        limit=500 if action=='web_search' else 4000
        if not isinstance(v,str) or not v.strip() or len(v)>limit: raise ValueError(f'{field}: nonempty text, max {limit} characters')

def create(name,action,args,interval_seconds,max_runs=1):
    validate(action,args)
    if not isinstance(name,str) or not name.strip() or len(name)>120: raise ValueError('Invalid name')
    if type(interval_seconds)!=int or not 10<=interval_seconds<=31536000: raise ValueError('Interval/delay must be 10..31536000 seconds')
    if not bounded_runs(max_runs): raise ValueError('max_runs must be 1..100; unlimited disabled by policy')
    with db() as c:
        old=c.execute("SELECT id FROM scheduler_tasks WHERE action=? AND args=? AND state IN ('active','paused')",(action,dump(args))).fetchone()
        if old: raise ValueError('Matching active/paused task exists: '+old['id'])
        if c.execute("SELECT COUNT(*) FROM scheduler_tasks WHERE state IN ('active','paused')").fetchone()[0]>=MAX_ACTIVE_TASKS: raise ValueError('Task quota reached (10 active or paused)')
        id=uuid.uuid4().hex; due=time.time()+interval_seconds
        c.execute('INSERT INTO scheduler_tasks(id,name,action,args,interval,next_due,max_runs,state) VALUES(?,?,?,?,?,?,?,?)',(id,name,action,dump(args),interval_seconds,due,max_runs,'active'))
    return {'id':id,'state':'active','next_due_utc':utc(due),'note':'Registered, not yet executed'}

def list_tasks():
    with db() as c: return [dict(r, next_due_utc=utc(r['next_due'])) for r in c.execute("SELECT * FROM scheduler_tasks WHERE state!='deleted' ORDER BY rowid DESC")]
def history(task_id='',limit=30):
    with db() as c: return [dict(r) for r in c.execute('SELECT * FROM scheduler_runs WHERE (?=\'\' OR task_id=?) ORDER BY rowid DESC LIMIT ?', (task_id,task_id,max(1,min(100,int(limit)))))]
def change(task_id,operation):
    with db() as c:
        t=c.execute('SELECT * FROM scheduler_tasks WHERE id=?',(task_id,)).fetchone()
        if not t or t['state']=='deleted': raise ValueError('Task not found')
        if c.execute("SELECT 1 FROM scheduler_runs WHERE task_id=? AND status='running'",(task_id,)).fetchone(): raise ValueError('Task running; wait for its bounded execution to finish')
        if operation=='pause': c.execute("UPDATE scheduler_tasks SET state='paused' WHERE id=? AND state='active'",(task_id,))
        elif operation=='delete': c.execute("UPDATE scheduler_tasks SET state='deleted' WHERE id=?",(task_id,))
        elif operation in ('resume','run_now'):
            if not bounded_runs(t['max_runs']) or t['attempts']>=t['max_runs']: raise ValueError('Run limit or policy violated; create a new bounded task if intended')
            if t['last_status']=='uncertain': raise ValueError('Prior execution uncertain; inspect history, then create a new task after deleting old definition')
            if operation=='run_now' and t['state']!='active': raise ValueError('Resume task first')
            c.execute("UPDATE scheduler_tasks SET state='active',next_due=? WHERE id=?",(time.time()+(0 if operation=='run_now' else t['interval']),task_id))
        else: raise ValueError('Unknown operation')
        return dict(c.execute('SELECT * FROM scheduler_tasks WHERE id=?',(task_id,)).fetchone())

def finish(c,t,rid,started,status,detail):
    ended=utc(); detail=str(detail)[:24000]
    c.execute('UPDATE scheduler_runs SET finished=?,status=?,detail=? WHERE id=?',(ended,status,detail,rid))
    c.execute('INSERT INTO job_runs(job_name,status,details,started_utc,completed_utc) VALUES(?,?,?,?,?)',(t['name'],status,dump({'run_id':rid,'detail':detail}),started,ended))
    state='paused' if status!='success' else ('completed' if t['max_runs'] and t['attempts']+1>=t['max_runs'] else 'active')
    c.execute('UPDATE scheduler_tasks SET state=?,last_status=?,last_detail=?,successes=successes+?,next_due=? WHERE id=?',(state,status,detail,int(status=='success'),time.time()+t['interval'],t['id']))

def recover():
    with db() as c:
        for r in c.execute("SELECT * FROM scheduler_runs WHERE status='running'").fetchall():
            t=c.execute('SELECT * FROM scheduler_tasks WHERE id=?',(r['task_id'],)).fetchone()
            finish(c,t,r['id'],r['started'],'uncertain','Service interrupted; no automatic retry. Inspect actual effects.')

def tick():
    with db() as c:
        c.execute("UPDATE scheduler_tasks SET state='paused',last_status='policy_blocked',last_detail='bounded run policy' WHERE state='active' AND (max_runs NOT BETWEEN 1 AND 100 OR attempts>=max_runs)")
        t=c.execute("SELECT * FROM scheduler_tasks WHERE state='active' AND next_due<=? AND NOT EXISTS (SELECT 1 FROM scheduler_runs WHERE status='running') ORDER BY next_due LIMIT 1",(time.time(),)).fetchone()
        if not t:return False
        rid=uuid.uuid4().hex; started=utc(); args=json.loads(t['args']); validate(t['action'],args)
        c.execute('INSERT INTO scheduler_runs(id,task_id,started,status) VALUES(?,?,?,?)',(rid,t['id'],started,'running'))
        c.execute('UPDATE scheduler_tasks SET attempts=attempts+1 WHERE id=?',(t['id'],))
    try:
        if t['action'] in ('consolidate','reflect'):
            worker='consolidate_worker.py' if t['action']=='consolidate' else 'reflect_worker.py'
            p=subprocess.run([sys.executable,str(ROOT/'scheduler'/worker)],input=dump(args),encoding='utf-8',capture_output=True,timeout=300,cwd=ROOT,env=dict(os.environ,PYTHONUTF8='1',PAYESTA_ROOT=str(ROOT)),creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if p.returncode: raise RuntimeError('Mind worker failed: '+p.stderr[-1000:])
            result=json.loads(p.stdout)
            if result.get('postponed'):
                with db() as c:
                    ended=utc()
                    c.execute("UPDATE scheduler_runs SET finished=?,status=?,detail=? WHERE id=?",(ended,'success',dump(result),rid))
                    c.execute("UPDATE scheduler_tasks SET attempts=MAX(attempts-1,0),next_due=?,last_status=?,last_detail=? WHERE id=?",(time.time()+t['interval'],'postponed','chat model active',t['id']))
                    c.execute('INSERT INTO job_runs(job_name,status,details,started_utc,completed_utc) VALUES(?,?,?,?,?)',(t['name'],'postponed',dump({'run_id':rid,'detail':result}),started,ended))
            else:
                with db() as c: finish(c,t,rid,started,'success',dump(result))
        elif t['action']=='web_search':
            p=subprocess.run([sys.executable,str(ROOT/'scheduler'/'search_worker.py')],input=dump(args),encoding='utf-8',capture_output=True,timeout=60,cwd=ROOT,env=dict(os.environ,PYTHONUTF8='1',PAYESTA_ROOT=str(ROOT),PAYESTA_RESEARCH_AUDIT_DB=str(ROOT/'outputs'/'searxng-research-audit.sqlite'),PAYESTA_SEARXNG_URL='http://127.0.0.1:8888'),creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if p.returncode: raise RuntimeError('Search worker failed: '+p.stderr[-1000:])
            result=json.loads(p.stdout)
            if result.get('ok') is not True or not result.get('results'):raise RuntimeError('Search returned no verified results')
            with db() as c: finish(c,t,rid,started,'success',dump(result))
        else:
            # QAD operation and success history are committed in the SAME transaction.
            with db() as c:
                if t['action']=='memory_add':
                    now=utc(); cur=c.execute('INSERT INTO memories(subject,content,source,created_utc,updated_utc) VALUES(?,?,?,?,?)',(args['subject'],args['content'],'scheduler:'+rid,now,now)); result={'memory_id':cur.lastrowid}
                else:
                    q='%'+args['query'].replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
                    result=[dict(r) for r in c.execute("SELECT id,subject,content FROM memories WHERE subject LIKE ? ESCAPE '\\' OR content LIKE ? ESCAPE '\\' ORDER BY id DESC LIMIT 10",(q,q))]
                finish(c,t,rid,started,'success',dump(result))
    except Exception as e:
        with db() as c:
            if c.execute('SELECT status FROM scheduler_runs WHERE id=?',(rid,)).fetchone()['status']=='running':
                finish(c,t,rid,started,'failed',str(e))
    return True

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path!='/health': self.send_error(404);return
        data=dump({'service':'paiesta-scheduler','root':str(ROOT),'ok':True}).encode('utf-8');self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
    def log_message(self,*a): pass

def serve():
    # Exclusive bind on Windows; no reuse of a live listener.
    class ExclusiveServer(HTTPServer):
        allow_reuse_address=False
        def server_bind(self):
            import socket
            if hasattr(socket,'SO_EXCLUSIVEADDRUSE'):
                self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
            super().server_bind()
    server=ExclusiveServer(('127.0.0.1',PORT),Handler)
    try:
        recover(); thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        print('Scheduler ready',flush=True)
        while True: tick();time.sleep(.5)
    finally: server.server_close()

def main():
    p=argparse.ArgumentParser();p.add_argument('command',choices=['serve','list','history','pause','resume','delete','run_now','create']);p.add_argument('id',nargs='?',default='');p.add_argument('--input-file',type=pathlib.Path);a=p.parse_args()
    if a.command=='serve':serve();return
    if a.command=='list': r=list_tasks()
    elif a.command=='history':r=history(a.id)
    elif a.command=='create':r=create(**json.loads(a.input_file.read_text(encoding='utf-8-sig')))
    else:r=change(a.id,a.command)
    print(dump(r))
if __name__=='__main__':main()
