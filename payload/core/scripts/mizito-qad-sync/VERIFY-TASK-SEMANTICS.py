#!/usr/bin/env python3
"""Read-only task status and offset diagnostics for Payesta, without raw records."""
import json, sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from payesta_sync_common import env_token, discover, switch_token, request, workspace_info, SyncError, val, report_file

WORKSPACE='690708f52865a8d1a42c2efc'
PROJECT='690a2be9b80b605f508d25a0'

def rows(data):
    if not isinstance(data,list): raise SyncError('tasks.upcoming response is not list')
    if not all(isinstance(r,dict) for r in data): raise SyncError('task rows are not dicts')
    return data

def params(done, offset):
    out={'project_id':PROJECT,'all':True,'from':offset,'sort_type':'default','filter':{} if done else None}
    if done: out['done_timeline']=True
    return out

def bool_summary(items,field):
    return dict(Counter('null' if r.get(field) is None else ('true' if r[field] is True else 'false' if r[field] is False else 'other') for r in items))

def present_summary(items,field):
    return dict(Counter('nonempty' if r.get(field) not in (None,'',[],{}) else 'empty_or_missing' for r in items))

def inspect(scoped,label,done):
    first=rows(request(scoped,'tasks.upcoming',params(done,0)))
    pids=Counter()
    for r in first:
        v=r.get('project',r.get('project_id'))
        if isinstance(v,dict):v=val(v,('_id','id','project_id'))
        pids['requested' if v==PROJECT else 'other_or_missing']+=1
    identifiers=[val(r,('_id','id','task_id')) for r in first]
    if not all(identifiers) or len(set(identifiers))!=len(identifiers):
        raise SyncError(label+': missing or duplicate task IDs in initial response')
    result={
        'label':label,'first_response_count':len(first),'first_project_matches':dict(pids),
        'completed_values':bool_summary(first,'completed'),
        'deleted_values':bool_summary(first,'deleted'),
        'completed_at':present_summary(first,'completed_at'),
        'deadline':present_summary(first,'deadline'),
        'progress_field_types':dict(Counter(type(r.get('progress')).__name__ for r in first)),
        'offset_probe':None,'pagination_confirmed':False,
        'note':'No task contents or IDs saved; one follow-up offset probe only'
    }
    if not first:
        result['offset_probe']={'offset':0,'count':0,'overlap':0};return result
    # Probe the row after the observed first response; never fetch full-project history repeatedly.
    try:
        follow=rows(request(scoped,'tasks.upcoming',params(done,len(first))))
        follow_ids=[val(r,('_id','id','task_id')) for r in follow]
        overlap=len(set(identifiers)&set(follow_ids))
        follow_projects=0
        for r in follow:
            v=r.get('project',r.get('project_id'))
            if isinstance(v,dict):v=val(v,('_id','id','project_id'))
            follow_projects+= v==PROJECT
        result['offset_probe']={'offset':len(first),'count':len(follow), 'overlap':overlap,'project_matches':follow_projects}
        # A zero response after a nonempty full response is evidence consistent with exhaustion,
        # not independent proof if API ignores 'from' or applies hidden caps.
        if follow and overlap==0 and follow_projects==len(follow):
            result['note']='A second disjoint page exists; full pagination is necessary'
        elif follow and overlap:
            result['note']='Offset seems ignored or overlapping; pagination NOT verified'
        elif not follow:
            result['note']='No rows at next offset; consistent with end, not independently proven'
    except Exception as e:
        result['offset_probe']={'error':str(e) if isinstance(e,SyncError) else type(e).__name__}
    return result

def main():
    print('TASK SEMANTICS: READ ONLY',flush=True)
    token=env_token();active,workspaces=discover(token)
    if WORKSPACE not in workspaces:raise SyncError('Workspace not discovered')
    scoped=token if active==WORKSPACE else switch_token(token,WORKSPACE)
    actual,_=workspace_info(request(scoped,'workspace.userId'))
    if actual!=WORKSPACE:raise SyncError('Workspace token scope mismatch')
    output={'timestamp_utc':datetime.now(timezone.utc).isoformat(), 'workspace_id':WORKSPACE,
            'project_id':PROJECT,'scope':'single project; only observed records','read_only':True,'results':[]}
    for label,done in [('open',False),('done_timeline',True)]:
        result=inspect(scoped,label,done)
        output['results'].append(result)
        print(label+': count='+str(result['first_response_count'])+'; completed='+str(result['completed_values'])+'; after_offset='+str(result['offset_probe']),flush=True)
    file=report_file('task-semantics-audit',output)
    print('AUDIT FILE:',file,flush=True)
    print('DRY RUN: no Mizito changes or QAD writes.',flush=True)

if __name__=='__main__':
    try:main()
    except Exception as exc:
        print('ERROR: '+(str(exc) if isinstance(exc,SyncError) else type(exc).__name__),file=sys.stderr)
        sys.exit(1)
