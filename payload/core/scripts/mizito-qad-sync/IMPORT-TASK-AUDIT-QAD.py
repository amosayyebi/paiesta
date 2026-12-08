#!/usr/bin/env python3
"""Import validated, observed-only task audit counts into QAD, preserving partial semantics.
Default dry run. --apply takes an SQLite backup, then inserts in one transaction.
NO credentials and NO Mizito API calls. Does not overwrite older snapshots.
"""
import argparse, datetime as dt, json, os, sqlite3, sys
from pathlib import Path

DEFAULT_DB=Path(os.environ.get('PAYESTA_QAD_DB',r'__PAYESTA_ROOT__\data\qad.sqlite'))
DEFAULT_OUT=Path(os.environ.get('PAYESTA_ROOT',r'__PAYESTA_ROOT__'))/'outputs'/'mizito-sync'
SOURCE='mizito-observed-audit-v3'
class AuditError(Exception): pass

def validated_rows(audit):
    if audit.get('read_only') is not True or audit.get('counts_are_observed_not_server_verified') is not True:
        raise AuditError('Expected the read-only observed-count task-full-audit v3 input')
    summary=audit.get('summary') or {}
    ws=audit.get('workspaces') or []
    rows=[]; identities=set(); bad=[]
    for w in ws:
        if w.get('status')!='scanned': raise AuditError('Workspace scan is not successful')
        wid=w.get('workspace_id')
        if not isinstance(wid,str) or not wid:raise AuditError('Missing workspace ID')
        for p in w.get('projects',[]):
            pid=p.get('project_id')
            if not pid or pid in identities:raise AuditError('Duplicate/missing project ID')
            identities.add(pid)
            if p.get('status')!='locally_validated' or p.get('overlap_ids')!=0:
                bad.append(pid);continue
            o=p.get('open_observed');d=p.get('done_observed');t=p.get('total_observed')
            if any(type(n)!=int or n<0 for n in (o,d,t)) or o+d!=t:
                raise AuditError('Invalid observed counts')
            for details,expect in ((p.get('open_details') or {},o),(p.get('done_details') or {},d)):
                if details.get('locally_validated') is not True or details.get('empty_page_after_records') is not True or details.get('observed')!=expect or details.get('unique_ids')!=expect or details.get('validation_flags'):
                    raise AuditError('Task scan validation mismatch')
            rows.append((wid,pid,p.get('project_name') or '',t,o,d))
    if bad:raise AuditError('Some projects need review; refusing bulk import')
    if len(rows)!=summary.get('projects_targeted') or len(rows)!=summary.get('locally_validated'):
        raise AuditError('Audit summary counts mismatch')
    if summary.get('errors')!=0 or summary.get('needs_review')!=0 or summary.get('workspace_errors')!=0:
        raise AuditError('Audit reports errors; refusing bulk import')
    if summary.get('projects_available')!=len(rows):
        raise AuditError('Audit does not cover every discovered project')
    if summary.get('workspaces_discovered')!=len(ws):raise AuditError('Workspace count mismatch')
    stamp=audit.get('created_utc')
    if not isinstance(stamp,str):raise AuditError('Missing audit creation timestamp')
    try:
        parsed=dt.datetime.fromisoformat(stamp.replace('Z','+00:00'))
        if parsed.tzinfo is None:raise ValueError()
    except ValueError:raise AuditError('Audit timestamp lacks timezone')
    return stamp,rows

def main():
    p=argparse.ArgumentParser()
    p.add_argument('audit_file',help='Full path to task-full-audit-*.json')
    p.add_argument('--apply',action='store_true',help='Save observed partial snapshots in QAD')
    a=p.parse_args()
    path=Path(a.audit_file)
    if not path.is_file():raise AuditError('Audit file does not exist')
    data=json.loads(path.read_text(encoding='utf-8-sig'))
    stamp,rows=validated_rows(data)
    print('AUDIT CHECK PASS | projects:',len(rows),'| observed open:',sum(r[4] for r in rows),'| observed done:',sum(r[5] for r in rows),flush=True)
    print('SNAPSHOT FLAGS: complete=false; in_progress=NULL; overdue=NULL; total_tasks=OBSERVED, not server-verified',flush=True)
    if not a.apply:
        print('DRY RUN PASS: QAD unchanged. To import use --apply.',flush=True);return
    dbpath=DEFAULT_DB.resolve()
    if not dbpath.is_file():raise AuditError('QAD database not found at configured path')
    DEFAULT_OUT.mkdir(parents=True,exist_ok=True)
    backup=DEFAULT_OUT / ('qad-before-task-audit-'+dt.datetime.now(dt.timezone.utc).strftime('%Y%m%d-%H%M%S-%f')+'.sqlite')
    connection=sqlite3.connect(str(dbpath),timeout=30)
    try:
        connection.execute('PRAGMA busy_timeout=30000')
        columns={x[1] for x in connection.execute('PRAGMA table_info(paiesta_task_snapshots)')}
        expected={'project_id','fetched_utc','total_tasks','in_progress','completed','overdue','complete','source','evidence'}
        if not expected.issubset(columns):raise AuditError('QAD snapshot table schema mismatch')
        project_ids={x[0]:x[1] for x in connection.execute('SELECT project_id,workspace_id FROM paiesta_projects')}
        for wid,pid,*_ in rows:
            if project_ids.get(pid)!=wid:raise AuditError('QAD project/workspace relationship mismatch; no writes')
        with sqlite3.connect(str(backup)) as target:
            connection.backup(target)
        print('QAD BACKUP:',backup,flush=True)
        connection.execute('BEGIN IMMEDIATE')
        saved=0
        for wid,pid,name,total,opened,done in rows:
            evidence=json.dumps({'label':'observed_only','audit':'task-full-audit-v3','open_observed':opened,
                'done_observed':done,'server_completeness_proven':False,
                'note':'total_tasks is an observed count. in_progress/overdue are unknown.'},ensure_ascii=False)
            cur=connection.execute('''INSERT OR IGNORE INTO paiesta_task_snapshots
             (project_id,fetched_utc,total_tasks,in_progress,completed,overdue,complete,source,evidence)
             VALUES (?,?,?,?,?,?,?,?,?)''', (pid,stamp,total,None,done,None,0,SOURCE,evidence))
            saved+=cur.rowcount
        registered=connection.execute('SELECT count(*) FROM paiesta_task_snapshots WHERE fetched_utc=? AND source=?',(stamp,SOURCE)).fetchone()[0]
        if registered!=len(rows):raise AuditError('Snapshot count mismatch. Rolling back import')
        connection.commit()
        print('IMPORT PASS | newly inserted:',saved,'| existing same-run snapshots:',len(rows)-saved,'| verified:',registered,flush=True)
        print('INCOMPLETE SNAPSHOTS ONLY. Nothing in Mizito changed. Roles untouched.',flush=True)
    except BaseException:
        connection.rollback();raise
    finally:connection.close()

if __name__=='__main__':
    try:main()
    except Exception as exc:
        # Never print DB exceptions or file content: secrets could appear in arbitrary diagnostics.
        print('IMPORT ERROR:',str(exc) if isinstance(exc,AuditError) else type(exc).__name__,file=sys.stderr)
        sys.exit(1)
