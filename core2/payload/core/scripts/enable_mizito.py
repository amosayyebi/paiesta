from pathlib import Path
import json, shutil, datetime, re
R=Path(__file__).resolve().parents[1]; f=R/'mcp'/'mizito-connector'/'.env'
if not (R/'mcp'/'mizito-connector'/'.venv'/'Scripts'/'python.exe').is_file(): raise RuntimeError('Connector environment missing; install locked dependencies first')
values={}
for line in f.read_text(encoding='utf-8-sig').splitlines():
 if '=' in line and not line.lstrip().startswith('#'):
  k,v=line.split('=',1); values[k.strip()]=v.strip().strip('"\'')
if not (values.get('MIZITO_TOKEN') or (values.get('MIZITO_USERNAME') and values.get('MIZITO_PASSWORD'))): raise RuntimeError('Configure your local Mizito credentials first')
path=R/'opencode.json'; cfg=json.loads(path.read_text(encoding='utf-8-sig')); shutil.copy2(path,path.with_name('opencode.json.before-mizito-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'))); cfg['mcp']['servers']['mizito']['disabled']=False;path.write_text(json.dumps(cfg,ensure_ascii=False,indent=2)+'\n',encoding='utf8');print('Mizito enabled in project config; restart OpenCode and test.')
