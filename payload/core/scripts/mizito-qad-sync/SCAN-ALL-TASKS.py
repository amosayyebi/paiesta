#!/usr/bin/env python3
"""Mizito tasks full workspace coverage audit. READ ONLY: never writes to QAD/Mizito.

Uses the successful direct tasks.upcoming API pattern. Reports observed counts,
validates IDs/project affiliation/completed/deleted, and probes next offsets.
Does not claim canonical backend completeness without server totals.
"""
import argparse
import json
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from payesta_sync_common import env_token, discover, switch_token, request, workspace_info, parse_projects, report_file, val, SyncError

MAX_PAGES = 40

def items(response):
    if not isinstance(response, list) or not all(isinstance(r,dict) for r in response):
        raise SyncError('tasks.upcoming: unexpected response shape')
    return response

def task_project(row):
    project=row.get('project',row.get('project_id'))
    return val(project,('_id','id','project_id')) if isinstance(project,dict) else str(project or '')

def params(project_id,done,offset):
    p={'project_id':project_id,'all':True,'from':offset,'sort_type':'default','filter':{} if done else None}
    if done:p['done_timeline']=True
    return p

def scan_category(token, project_id, done):
    ids=set(); observed=0; page_sizes=[]; deleted=Counter(); completed=Counter(); deadline=Counter()
    invalid=Counter(); offset=0; exhausted=False
    for _ in range(MAX_PAGES):
        rows=items(request(token,'tasks.upcoming',params(project_id,done,offset)))
        page_sizes.append(len(rows))
        if not rows:
            exhausted=True;break
        new_ids=[]
        for row in rows:
            tid=val(row,('_id','id','task_id'))
            if not tid:invalid['missing_task_id']+=1;continue
            if tid in ids:invalid['duplicate_or_offset_overlap']+=1;continue
            ids.add(tid);new_ids.append(tid)
            if task_project(row)!=project_id:invalid['wrong_project_or_missing']+=1
            flag=row.get('completed')
            completed['true' if flag is True else 'false' if flag is False else 'invalid']+=1
            if flag is not done:invalid['wrong_completed_flag']+=1
            d=row.get('deleted')
            deleted['false' if d is False else 'true' if d is True else 'other']+=1
            if d is not False:invalid['deleted_or_unknown']+=1
            deadline['present' if row.get('deadline') not in (None,'') else 'missing']+=1
        observed+=len(rows)
        if not new_ids:invalid['offset_not_advancing']+=1;break
        offset+=len(rows)
        if any(invalid.values()):break
    else:invalid['page_safety_cap']+=1
    valid=not invalid and exhausted
    return {'observed':observed,'unique_ids':len(ids),'completed_values':dict(completed),
            'deleted_values':dict(deleted),'deadline_presence':dict(deadline),
            'page_sizes':page_sizes,'empty_page_after_records':exhausted,
            'locally_validated':valid,'server_completeness_proven':False,
            'validation_flags':dict(invalid),'_ids':ids}

def main():
    parser=argparse.ArgumentParser(description='Mizito full task audit, read-only')
    parser.add_argument('--limit-projects',type=int,default=0,help='Optional max projects PER workspace (default all)')
    parser.add_argument('--delay',type=float,default=0.15,help='Delay between projects, seconds')
    args=parser.parse_args()
    if args.limit_projects<0 or args.delay<0:parser.error('nonnegative values required')
    print('TASK FULL AUDIT: READ ONLY; NO QAD WRITES',flush=True)
    token=env_token();active,workspaces=discover(token)
    result={'created_utc':datetime.now(timezone.utc).isoformat(), 'read_only':True,
            'counts_are_observed_not_server_verified':True,'workspaces':[]}
    for wid,ws in sorted(workspaces.items(),key=lambda item:item[1]['name']):
        w={'workspace_id':wid,'name':ws['name'],'status':'pending','projects':[]}
        result['workspaces'].append(w)
        try:
            scoped=token if wid==active else switch_token(token,wid)
            verified,_=workspace_info(request(scoped,'workspace.userId'))
            if verified!=wid:raise SyncError('Workspace token mismatch')
            projects=parse_projects(request(scoped,'projects.getList'))
            w['available_projects']=len(projects)
            chosen=projects[:args.limit_projects] if args.limit_projects else projects
            w['targeted_projects']=len(chosen)
            w['status']='scanning'
            print('WORKSPACE:',ws['name'],'PROJECTS:',len(chosen),'of',len(projects),flush=True)
            for index,p in enumerate(chosen,1):
                entry={'project_id':p['id'],'project_name':p['name'],'status':'pending'}
                w['projects'].append(entry)
                try:
                    opened=scan_category(scoped,p['id'],False)
                    done=scan_category(scoped,p['id'],True)
                    overlap=len(opened['_ids']&done['_ids'])
                    opened.pop('_ids');done.pop('_ids')
                    entry.update(open_observed=opened['observed'],done_observed=done['observed'],
                        total_observed=opened['observed']+done['observed'],open_details=opened,
                        done_details=done, overlap_ids=overlap,
                        status='locally_validated' if opened['locally_validated'] and done['locally_validated'] and not overlap else 'needs_review')
                except Exception as exc:
                    entry['status']='error'
                    entry['error_class']=type(exc).__name__
                    entry['error_safe']=str(exc) if isinstance(exc,SyncError) else 'detail hidden'
                print(f'  {index}/{len(chosen)} {p["name"]}: {entry["status"]}',flush=True)
                # Emit file at each iteration so partial progress survives a long scan.
                # Do not persist task contents or task IDs.
                if args.delay:time.sleep(args.delay)
            w['status']='scanned'
        except Exception as exc:
            w['status']='error'
            w['error_class']=type(exc).__name__
            w['error_safe']=str(exc) if isinstance(exc,SyncError) else 'detail hidden'
    result['summary']={
        'workspaces_discovered':len(result['workspaces']),
        'projects_targeted':sum(len(w['projects']) for w in result['workspaces']),
        'locally_validated':sum(p['status']=='locally_validated' for w in result['workspaces'] for p in w['projects']),
        'needs_review':sum(p['status']=='needs_review' for w in result['workspaces'] for p in w['projects']),
        'errors':sum(p['status']=='error' for w in result['workspaces'] for p in w['projects']),
        'workspace_errors':sum(w['status']=='error' for w in result['workspaces']),
        'projects_available':sum(w.get('available_projects',0) for w in result['workspaces'])}
    output=report_file('task-full-audit',result)
    print('SUMMARY:',json.dumps(result['summary'],ensure_ascii=False),flush=True)
    print('AUDIT FILE:',output,flush=True)
    print('DRY RUN ONLY. No Mizito changes, no QAD writes. Overdue/in_progress not inferred.',flush=True)
    if result['summary']['errors'] or result['summary']['workspace_errors'] or result['summary']['needs_review']:
        sys.exit(2)

if __name__=='__main__':
    try:main()
    except Exception as exc:
        print('FATAL:',str(exc) if isinstance(exc,SyncError) else type(exc).__name__,file=sys.stderr)
        sys.exit(1)
