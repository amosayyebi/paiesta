"""Resolve Windows x64 wheels for the audited RC2.5 inventories on Python 3.14.10.
No installation, no source builds, no existing Payesta data access. This is a
compatibility and wheel-hash evidence check, not an enforced installation lock.
"""
import datetime, json, os, re, subprocess, sys
from pathlib import Path
from urllib.parse import urlsplit
BASE=Path(__file__).resolve().parent
NAMES=('mcp1','mcp2','search','mizito')

def canonical(name):
    return re.sub(r'[-_.]+','-',name).lower()

def summarize(report, requirements):
    expected={canonical(line.split('==',1)[0]) for line in requirements.splitlines() if line.strip() and not line.startswith('#')}
    resolved={}
    for item in report['install']:
        m=item['metadata']; d=item['download_info']; url=urlsplit(d['url']); sha=d.get('archive_info',{}).get('hashes',{}).get('sha256','')
        if url.scheme!='https' or url.hostname not in ('files.pythonhosted.org','pypi.org') or not url.path.lower().endswith('.whl') or not re.fullmatch('[a-fA-F0-9]{64}',sha):
            raise ValueError('Missing official wheel URL/SHA256: '+m['name'])
        key=canonical(m['name'])
        if key in resolved: raise ValueError('Duplicate resolved distribution: '+key)
        resolved[key]={'name':m['name'],'version':m['version'],'sha256':sha.lower(),'url':d['url']}
    missing=expected-resolved.keys()
    if missing: raise ValueError('Missing expected distributions: '+', '.join(sorted(missing)))
    return {'expected':len(expected),'resolved':len(resolved),'extra':sorted(resolved.keys()-expected),'wheels':list(resolved.values())}

def main():
    if os.name!='nt' or sys.version_info[:3]!=(3,14,10) or sys.maxsize<=2**32:
        raise SystemExit('Install and select Windows x64 Python 3.14.10 first.')
    out=BASE/('preflight-results-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'));out.mkdir()
    status={}
    for name in NAMES:
        req=BASE/'preflight'/f'{name}-requirements.txt'; report=out/f'{name}-pip-report.json'
        cmd=[sys.executable,'-m','pip','--isolated','--disable-pip-version-check','--no-cache-dir','install','--dry-run','--ignore-installed','--only-binary=:all:','--index-url','https://pypi.org/simple','--report',str(report),'-r',str(req)]
        print('Checking',name,flush=True)
        try:
            with (out/f'{name}.log').open('w',encoding='utf-8') as log:
                proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=900)
            if proc.returncode: raise RuntimeError(f'pip resolver exit={proc.returncode}; see {name}.log')
            summary=summarize(json.loads(report.read_text(encoding='utf-8')),req.read_text(encoding='utf-8-sig'))
            (out/f'{name}-wheel-hashes.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
            status[name]={'ok':True,'expected':summary['expected'],'resolved':summary['resolved'],'extra':summary['extra']}
        except Exception as exc:
            status[name]={'ok':False,'error':str(exc)}
        (out/'status.json').write_text(json.dumps(status,indent=2),encoding='utf-8')
        print(name, 'PASS' if status[name]['ok'] else 'FAIL', flush=True)
    print('Reports:',out,flush=True)
    print(json.dumps(status,indent=2))
    return 0 if all(x['ok'] for x in status.values()) else 1
if __name__=='__main__': sys.exit(main())
