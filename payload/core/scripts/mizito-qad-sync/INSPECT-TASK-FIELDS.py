#!/usr/bin/env python3
"""Inspect Mizito task API *shape* using the already working direct API path.
No raw tasks, token, titles, descriptions or personal information are saved/printed.
No QAD writes or Mizito changes. Requires sibling payesta_sync_common.py.
"""
import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from payesta_sync_common import env_token, discover, switch_token, request, workspace_info, SyncError, val

DEFAULT_WORKSPACE='690708f52865a8d1a42c2efc'
DEFAULT_PROJECT='690a2be9b80b605f508d25a0'

def records_and_meta(obj):
    if isinstance(obj, list):
        return obj, {'response_type':'list', 'record_container':'root', 'metadata_keys': []}
    if not isinstance(obj, dict):
        raise SyncError('Unexpected task response type')
    queue=[('root',obj)]
    while queue:
        path,d=queue.pop(0)
        for k,v in d.items():
            if isinstance(v,list) and k in ('tasks','items','records','data'):
                return v, {'response_type':'dict','record_container':path+'.'+k,'metadata_keys':sorted(d.keys())}
            if isinstance(v,dict) and k in ('data','result'):
                queue.append((path+'.'+k,v))
    raise SyncError('No task list found in response')

def field_shapes(records):
    nested={}
    keys=Counter()
    for item in records:
        if not isinstance(item,dict):
            continue
        keys.update(item.keys())
        for name,v in item.items():
            if isinstance(v,dict):
                nested.setdefault(name,set()).update(v.keys())
    # keys only: never expose private values
    return {'field_occurrences':dict(sorted(keys.items())),
            'nested_field_names':{k:sorted(v) for k,v in sorted(nested.items())}}

def inspect(token,project_id,done):
    args={'project_id':project_id,'all':True,'from':0,'sort_type':'default',
          'filter':{} if done else None}
    if done:args['done_timeline']=True
    raw=request(token,'tasks.upcoming',args)
    rows,meta=records_and_meta(raw)
    pids=Counter()
    ids=[]
    for r in rows:
        if not isinstance(r,dict):continue
        proj=r.get('project') or r.get('project_id')
        if isinstance(proj,dict):proj=val(proj,('_id','id','project_id'))
        if isinstance(proj,str):
            pids['requested' if proj==project_id else 'other']+=1
        else:pids['missing']+=1
        item_id=val(r,('_id','id','task_id'))
        if item_id:ids.append(item_id)
    return {'label':'done_timeline' if done else 'open',
            'requested_endpoint':'tasks.upcoming',
            'requested_parameter_keys': sorted(args),
            'record_count_first_page':len(rows),
            'project_id_presence':dict(pids),
            'id_field_present_count':len(ids),
            'unique_id_count':len(set(ids)),
            'list_shape':meta,'record_fields':field_shapes(rows)},set(ids)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--workspace-id',default=DEFAULT_WORKSPACE)
    p.add_argument('--project-id',default=DEFAULT_PROJECT)
    a=p.parse_args()
    print('DIAGNOSTIC: direct tasks.upcoming; READ ONLY',flush=True)
    token=env_token()
    active,ws=discover(token)
    if a.workspace_id not in ws:
        raise SyncError('Specified workspace not discovered')
    scoped=token if active==a.workspace_id else switch_token(token,a.workspace_id)
    actual,_=workspace_info(request(scoped,'workspace.userId'))
    if actual!=a.workspace_id:raise SyncError('Workspace token scope mismatch')
    print('WORKSPACE TOKEN SCOPE: verified',flush=True)
    output={'time_utc':datetime.now(timezone.utc).isoformat(),
            'workspace_id':a.workspace_id,'project_id':a.project_id,
            'purpose':'Response schema and scope audit; not verified totals'}
    results=[];ids=[]
    for done in (False,True):
        try:
            result,found_ids=inspect(scoped,a.project_id,done)
            print('REQUEST '+result['label']+': PASS; first-page records='+str(result['record_count_first_page']),flush=True)
            results.append(result);ids.append(found_ids)
        except Exception as e:
            # request() sanitizes transport and HTTP errors; never print arbitrary raw messages
            reason=str(e) if isinstance(e,SyncError) else type(e).__name__
            print('REQUEST '+('done_timeline' if done else 'open')+': ERROR: '+reason,flush=True)
            results.append({'label':'done_timeline' if done else 'open','error':reason})
            ids.append(set())
    output['responses']=results
    output['overlap_ids_first_pages']=len(ids[0]&ids[1])
    base=Path(__file__).resolve().parents[2]/'outputs'/'mizito-sync'
    base.mkdir(parents=True,exist_ok=True)
    out=base/('task-schema-diagnostic-'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')+'.json')
    out.write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8')
    print('SCHEMA FILE:',out,flush=True)
    print('No QAD updates. No raw task records saved.',flush=True)
    return 0 if all('error' not in x for x in results) else 2

if __name__=='__main__':
    try:sys.exit(main())
    except Exception as e:
        err=str(e) if isinstance(e,SyncError) else type(e).__name__
        print('DIAGNOSTIC ERROR: '+err,file=sys.stderr)
        sys.exit(1)
