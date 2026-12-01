#!/usr/bin/env python3
"""Payesta daily Mizito task scan -> validated, partial QAD snapshots.

Requires preinstalled, tested SCAN-ALL-TASKS.py and IMPORT-TASK-AUDIT-QAD.py
in the same directory. Does NOT mark counts server-complete or infer overdue.
"""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
SCAN = HERE / 'SCAN-ALL-TASKS.py'
IMPORT = HERE / 'IMPORT-TASK-AUDIT-QAD.py'
AUDIT_PREFIX = 'task-full-audit-'


def run(cmd, stage):
    print(f'=== {stage} ===', flush=True)
    # On Windows, a redirected Python child can default to a legacy ANSI codec.
    # Passing UTF-8 to subprocess.run's decoder alone does NOT set child stdout encoding.
    env = os.environ.copy()
    env['PYTHONIOENCODING'] = 'utf-8'
    env['PYTHONUTF8'] = '1'
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', cwd=str(HERE), env=env)
    # Only print trusted summaries, not raw potential API/credential-containing errors.
    lines = proc.stdout.splitlines()
    for line in lines:
        if line.startswith(('TASK FULL AUDIT:', 'WORKSPACE:', 'SUMMARY:', 'AUDIT FILE:', 'DRY RUN ONLY.',
                             'AUDIT CHECK PASS', 'SNAPSHOT FLAGS:', 'DRY RUN PASS:', 'QAD BACKUP:',
                             'IMPORT PASS', 'INCOMPLETE SNAPSHOTS ONLY.')):
            print(line, flush=True)
    if proc.returncode != 0:
        print(f'FAILED stage={stage}; exit_code={proc.returncode}. No further steps will run.', file=sys.stderr, flush=True)
        # Do not expose raw stderr (some libraries include access credentials).
        raise RuntimeError(stage)
    return lines


def find_audit(lines):
    paths=[s[len('AUDIT FILE:'):].strip() for s in lines if s.startswith('AUDIT FILE:')]
    if len(paths)!=1: raise RuntimeError('Expected exactly one AUDIT FILE output')
    p=Path(paths[0]); p=p.resolve()
    if not p.is_file() or not p.name.startswith(AUDIT_PREFIX) or p.suffix.lower()!='.json':
        raise RuntimeError('Invalid audit path or file not found')
    if p.stat().st_size > 20*1024*1024: raise RuntimeError('Audit exceeds expected safe size')
    data=json.loads(p.read_text(encoding='utf-8-sig'))
    if data.get('read_only') is not True or data.get('counts_are_observed_not_server_verified') is not True:
        raise RuntimeError('Invalid audit metadata')
    created=dt.datetime.fromisoformat(data['created_utc'].replace('Z','+00:00'))
    if created.tzinfo is None or abs((dt.datetime.now(dt.timezone.utc)-created).total_seconds())>3600:
        raise RuntimeError('Audit timestamp is unexpectedly old/new')
    return p, data


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true', help='Commit observed-only partial snapshots to QAD')
    args=ap.parse_args()
    for p in (SCAN, IMPORT):
        if not p.is_file(): raise RuntimeError('Required script missing: '+p.name)
    # Script is deliberately fixed to full coverage; no limit-projects option.
    lines=run([sys.executable,str(SCAN)], 'SCAN ALL PROJECTS (Mizito read-only)')
    path,data=find_audit(lines)
    summary=data.get('summary') or {}
    if not (summary.get('projects_targeted')==summary.get('locally_validated')==summary.get('projects_available')):
        raise RuntimeError('Incomplete project coverage: no import')
    if any(summary.get(k)!=0 for k in ('needs_review','errors','workspace_errors')):
        raise RuntimeError('Scan has review/errors: no import')
    if summary.get('projects_targeted',0)<1 or summary.get('workspaces_discovered',0)<1:
        raise RuntimeError('Empty scan: no import')
    print('COVERAGE PASS:',summary['locally_validated'],'of',summary['projects_available'],'projects',flush=True)
    run([sys.executable,str(IMPORT),str(path)], 'VALIDATE AUDIT (no QAD writes)')
    if not args.apply:
        print('RUNNER DRY RUN PASS. Nothing written to QAD. To commit add --apply.',flush=True)
        return
    run([sys.executable,str(IMPORT),str(path),'--apply'], 'IMPORT QAD PARTIAL SNAPSHOTS')
    print('DAILY SYNC PASS | Snapshot status: incomplete/observed-only | Audit:',path,flush=True)

if __name__=='__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    try: main()
    except Exception as e:
        print('DAILY SYNC ERROR:',str(e) if isinstance(e,RuntimeError) else type(e).__name__,file=sys.stderr)
        sys.exit(1)
