"""Local smoke test: no account modifications or large transfers."""
import json,pathlib,subprocess,sys,os
ROOT=pathlib.Path(__file__).resolve().parents[1]
UV=ROOT/'.venv'/'Scripts'/'uv.exe'
GATE=ROOT/'mcp'/'mizito-gateway'/'gateway.py'
CON=ROOT/'mcp'/'mizito-connector'
if not (CON/'server.py').exists():sys.exit('Connector not installed')
if not UV.exists():sys.exit('uv not installed')
print('Python and gateway:',sys.version.split()[0],GATE)
print('Checking connector dependencies...')
res=subprocess.run([str(UV),'--directory',str(CON),'run','python','-c','import mcp;print("connector mcp import OK")'],capture_output=True,text=True,timeout=90)
print(res.stdout.strip() or res.stderr[-1000:]);
if res.returncode:sys.exit('Connector dependencies check failed')
print('Checking .env without printing secrets...')
env=CON/'.env'
if not env.exists():sys.exit('.env missing')
vals={}
for line in env.read_text(encoding='utf-8-sig').splitlines():
    if '=' in line and not line.strip().startswith('#'):
        k,v=line.split('=',1);vals[k.strip()]=v.strip()
print('Credentials present:',bool(vals.get('MIZITO_TOKEN') or vals.get('MIZITO_USERNAME')))
print('Write enabled:',vals.get('MIZITO_ENABLE_WRITE','0'))
if vals.get('MIZITO_ENABLE_WRITE','0')!='0':print('WARNING: Write is not disabled!')
print('Checking gateway MCP initialize + tools/list...')
flags=getattr(subprocess,'CREATE_NO_WINDOW',0)
p=subprocess.Popen([sys.executable,str(GATE)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf8',bufsize=1,env={**os.environ,'PAYESTA_UV':str(UV)},creationflags=flags)
try:
    for m in [
      {'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2025-03-26','capabilities':{},'clientInfo':{'name':'payesta-smoketest','version':'1'}}},
      {'jsonrpc':'2.0','method':'notifications/initialized'},
      {'jsonrpc':'2.0','id':2,'method':'tools/list','params':{}}
    ]:
        p.stdin.write(json.dumps(m)+'\n');p.stdin.flush()
    import threading,queue
    q=queue.Queue()
    threading.Thread(target=lambda:[q.put(line) for line in p.stdout],daemon=True).start()
    import time
    responses={};deadline=time.time()+60
    while time.time()<deadline and len(responses)<2:
        try:line=q.get(timeout=1)
        except queue.Empty:continue
        try:x=json.loads(line)
        except:continue
        if x.get('id') in (1,2):responses[x['id']]=x
    if 1 not in responses or 2 not in responses:sys.exit('MCP handshake timed out; check connector/env and OpenCode logs')
    if 'error' in responses[2]:sys.exit('Tools/list error: '+str(responses[2]['error']))
    names=[t['name'] for t in responses[2].get('result',{}).get('tools',[])]
    print('Exposed tools count:',len(names))
    print('Gateway retrieval tools:',[n for n in names if n.startswith('payesta_buffer_')])
    print('TEST PASS. This tests the catalog, not authorization or real Mizito API data.')
finally:p.terminate()
