#!/usr/bin/env python3
"""Multi-workspace identity sync. Default DRY RUN. --apply persists project identities in QAD.

Tokens are never printed or written to reports. No data is modified in Mizito.
"""
import argparse,asyncio,sys,sqlite3,os
from pathlib import Path
from paiesta_sync_common import (env_token,discover,switch_token,request,workspace_info,
 parse_projects,report_file,sanitize_exc,utcnow,SyncError)

async def main(args):
    token=env_token()
    current,workspaces=discover(token)
    rows=[]
    for wid,meta in workspaces.items():
        item={'workspace_id':wid,'name':meta['name'],'status':'pending','count':None,'projects':[]}
        try:
            scoped=token if wid==current else switch_token(token,wid)
            checked,_=workspace_info(request(scoped,'workspace.userId'))
            if checked!=wid:raise SyncError('workspace token did not select requested workspace')
            projects=parse_projects(request(scoped,'projects.getList'))
            item['status']='read_ok';item['count']=len(projects);item['projects']=projects
        except Exception as exc:
            item['status']='read_failed';item['reason']=sanitize_exc(exc)
        rows.append(item)
        print('WORKSPACE',meta['name'],'|',item['status'],'| projects:',item['count'],flush=True)

    report={'fetched_utc':utcnow(),'mode':'apply' if args.apply else 'dry-run',
        'discovered_workspaces':len(rows),'read_ok':sum(x['status']=='read_ok' for x in rows),
        'workspaces':rows,
        'scope_note':'Each count is the size of the projects.getList response. API does not guarantee independent server-wide completeness.'}
    file=report_file('all-workspaces-preview',report)
    print('PREVIEW:',file)
    if not args.apply:
        print('DRY RUN: QAD unchanged. Review preview before --apply.')
        return 0 if all(x['status']=='read_ok' for x in rows) else 2
    good=[row for row in rows if row['status']=='read_ok']
    if not good:raise SyncError('No verified workspaces available; QAD unchanged')
    if any(x['status']!='read_ok' for x in rows) and not args.allow_partial:
        raise SyncError('Some workspaces failed. No QAD changes. Rerun with --allow-partial to import only verified workspaces.')
    # One atomic transaction against the SAME persistent QAD SQLite database.
    # Unlike multiple MCP calls, a failure cannot leave a half-imported workspace.
    dbfile=Path(os.environ.get('PAYESTA_QAD_DB',
        r'__PAYESTA_ROOT__\data\qad.sqlite')).resolve()
    if not dbfile.is_file():
        raise SyncError('QAD database does not exist at configured path; no changes made')
    if len({p['id'] for row in good for p in row['projects']}) != sum(len(row['projects']) for row in good):
        raise SyncError('Duplicate project IDs across workspaces; refusing ambiguous import')
    import datetime
    from paiesta_sync_common import OUT
    OUT.mkdir(parents=True,exist_ok=True)
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S-%f')
    backup=OUT / ('qad-before-apply-'+stamp+'.sqlite')
    stage='opening QAD SQLite'
    db=None
    try:
        db=sqlite3.connect(str(dbfile),timeout=30)
        db.execute('PRAGMA busy_timeout=30000')
        stage='checking existing QAD registry schema'
        expected={
          'memories':{'id','subject','content'},
          'job_runs':{'id','job_name','status'},
          'paiesta_workspaces':{'workspace_id','workspace_name','source','updated_utc'},
          'paiesta_projects':{'project_id','project_name','workspace_id','source','updated_utc'}
        }
        for table,cols in expected.items():
            actual={r[1] for r in db.execute('PRAGMA table_info('+table+')')}
            if not cols.issubset(actual):
                raise SyncError('QAD registry schema missing expected columns in '+table+'; no changes made')
        stage='backing up QAD SQLite'
        with sqlite3.connect(str(backup)) as target:
            db.backup(target)
        print('QAD BACKUP:', backup,flush=True)
        stage='beginning atomic QAD transaction'
        db.execute('BEGIN IMMEDIATE')
        timestamp=utcnow()
        for row in good:
            wid=row['workspace_id']
            stage='upserting workspace '+row['name']
            db.execute('''INSERT INTO paiesta_workspaces
              (workspace_id,workspace_name,source,updated_utc)
              VALUES (?,?,?,?) ON CONFLICT(workspace_id) DO UPDATE SET
              workspace_name=excluded.workspace_name,source=excluded.source,
              updated_utc=excluded.updated_utc''',
              (wid,row['name'],'mizito',timestamp))
            for index,p in enumerate(row['projects'],1):
                stage='upserting project '+str(index)+'/'+str(len(row['projects']))+' in '+row['name']
                db.execute('''INSERT INTO paiesta_projects
                  (project_id,project_name,workspace_id,source,updated_utc)
                  VALUES (?,?,?,?,?) ON CONFLICT(project_id) DO UPDATE SET
                  project_name=excluded.project_name,
                  workspace_id=excluded.workspace_id,
                  source=excluded.source,updated_utc=excluded.updated_utc''',
                  (p['id'],p['name'],wid,'mizito',timestamp))
        stage='verifying QAD counts inside transaction'
        results=[]
        for row in good:
            count=db.execute('SELECT count(*) FROM paiesta_projects WHERE workspace_id=?',
                  (row['workspace_id'],)).fetchone()[0]
            if count != len(row['projects']):
                raise SyncError('QAD count mismatch in '+row['name']+
                  '; transaction will be rolled back; existing additional records require review')
            results.append({'workspace_id':row['workspace_id'],
                'name':row['name'],'upserted':len(row['projects']),
                'qad_registered':count})
        stage='committing QAD transaction'
        db.commit()
        for row in results:
            print('QAD APPLY PASS:',row['name'],'| upserted:',row['upserted'],
                '| registered:',row['qad_registered'],flush=True)
    except BaseException as exc:
        if db is not None:
            try: db.rollback()
            except Exception: pass
        from paiesta_sync_common import diagnostic_error
        print('APPLY FAILED AT:',stage,file=sys.stderr)
        print('ROOT CAUSE:',diagnostic_error(exc),file=sys.stderr)
        print('QAD transaction rolled back if uncommitted.',file=sys.stderr)
        raise SyncError('Atomic apply failed; inspect preceding diagnostic') from None
    finally:
        if db is not None:db.close()
    out=report_file('all-workspaces-applied',{'applied_utc':utcnow(),'results':results,
      'note':'Only workspaces/projects upserted; roles/task snapshots unchanged. Existing identities not deleted.'})
    print('APPLY REPORT:',out)
    print('Role approvals/task history unchanged. Other workspaces with failed auth not marked as synced.')
    return 0

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--apply',action='store_true',help='Actually upsert verified workspace/project identities')
    parser.add_argument('--allow-partial',action='store_true',help='Only with --apply: sync successful workspaces even if others failed')
    args=parser.parse_args()
    try:sys.exit(asyncio.run(main(args)))
    except Exception as exc:
        print('SYNC ERROR:',sanitize_exc(exc),file=sys.stderr)
        sys.exit(1)
