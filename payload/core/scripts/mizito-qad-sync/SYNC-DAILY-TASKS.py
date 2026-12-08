#!/usr/bin/env python3
"""Conservative per-project daily task polling. No scheduled job is installed.

Task results are marked incomplete unless both open/done sets and their project scope
can be verified. Never infer overdue or Kanban in-progress status from unrelated fields.
"""
import argparse,asyncio,sys
from datetime import datetime,timezone
from paiesta_sync_common import (env_token,discover,switch_token,workspace_info,request,
parse_projects,report_file,open_qad,qad_call,sanitize_exc,utcnow,SyncError,val)

def unwrap_tasks(data):
    if isinstance(data,list):return data,{}
    if isinstance(data,dict):
        for k in ('tasks','items','records','data'):
            if isinstance(data.get(k),list):return data[k],data
            if isinstance(data.get(k),dict):
                for key in ('tasks','items','records'):
                    if isinstance(data[k].get(key),list):return data[k][key],data[k]
    raise SyncError('Unrecognized task-list response; cannot calculate complete counts')

def item_project(t):
    if not isinstance(t,dict):return ''
    p=t.get('project') or t.get('project_id')
    if isinstance(p,dict):return val(p,('_id','id','project_id'))
    if isinstance(p,str):return p
    return ''

def page_tasks(token,project_id,done,max_pages):
    """Fetch until explicit end; incomplete on any uncertainty. Return counts only, never tokens."""
    ids=set();all_items=[];reason=None
    for page in range(max_pages):
        # The connector's API map documents tasks.upcoming with a project_id, from
        # for project tasks, and done_timeline for completed; check scope on each item.
        args={'project_id':project_id,'all':True,'from':len(all_items),'sort_type':'default',
              'filter':{},'done_timeline':True} if done else {
              'project_id':project_id,'all':True,'from':len(all_items),'sort_type':'default','filter':None}
        records,meta=unwrap_tasks(request(token,'tasks.upcoming',args))
        if not records:
            return all_items,None
        for row in records:
            if not isinstance(row,dict):raise SyncError('Task list contains non-object item')
            tid=val(row,('_id','id','task_id'))
            if not tid:raise SyncError('Task missing id')
            linked=item_project(row)
            if not linked:raise SyncError('Task response lacks project identity; cannot confirm scope')
            if linked!=project_id:raise SyncError('Task response includes other projects; cannot confirm scope')
            if tid in ids:raise SyncError('Task pagination repeats a task; abort to avoid silent truncation')
            ids.add(tid);all_items.append(row)
        more=meta.get('has_more',meta.get('hasMore')) if isinstance(meta,dict) else None
        if more is False:return all_items,None
        # continue until empty response, even when a partial page occurs.
    return all_items,'maximum task pages reached'

def count_tasks(token,project_id,max_pages):
    try:
        active,err=page_tasks(token,project_id,False,max_pages)
        if err:raise SyncError(err)
        completed,err=page_tasks(token,project_id,True,max_pages)
        if err:raise SyncError(err)
        ids={val(x,('_id','id','task_id')) for x in active}
        if any(val(x,('_id','id','task_id')) in ids for x in completed):
            raise SyncError('Open and completed groups overlap')
        # In-progress is not equivalent to progress percentage; overdue may depend
        # on deadline semantics. Preserve null until API semantics are verified.
        return {'status':'counts_unverified','observed_open':len(active),'observed_done':len(completed),
                'total_tasks':None,'in_progress':None,'completed':None,'overdue':None,
                'complete':False,'reason':'Open/done response paging was read but canonical task status, scope and completeness cannot be independently verified. Review API samples before marking complete.'}
    except Exception as exc:
        return {'status':'error','complete':False,'total_tasks':None,'in_progress':None,
                'completed':None,'overdue':None,'reason':sanitize_exc(exc)}

async def main(args):
    token=env_token();active,ws=discover(token)
    outputs=[]
    for wid,w in ws.items():
        try:
            scoped=token if wid==active else switch_token(token,wid)
            found,_=workspace_info(request(scoped,'workspace.userId'))
            if found!=wid:raise SyncError('Wrong workspace scope')
            projects=parse_projects(request(scoped,'projects.getList'))
        except Exception as exc:
            outputs.append({'workspace_id':wid,'name':w['name'],'status':'error','reason':sanitize_exc(exc)})
            continue
        if args.workspace_id and wid!=args.workspace_id:continue
        rows=[]
        for p in projects[:args.project_limit] if args.project_limit else projects:
            result=count_tasks(scoped,p['id'],args.max_pages)
            rows.append({'project_id':p['id'],'project_name':p['name'],**result})
            if len(rows)%10==0:print(f'TASK SCAN: {w["name"]}: {len(rows)}/{len(projects)}',flush=True)
        outputs.append({'workspace_id':wid,'name':w['name'],'status':'scanned',
                        'registry_projects':len(projects),'scanned_projects':len(rows),'projects':rows})
    report={'fetched_utc':utcnow(),'mode':'apply' if args.apply else 'dry-run',
            'data_quality':'Snapshot fields left null/complete=false until task semantics are validated',
            'workspaces':outputs}
    preview=report_file('daily-task-audit',report)
    print('TASK AUDIT:',preview)
    if not args.apply:
        print('DRY RUN: QAD unchanged. Confirm task-list semantics before daily scheduling.')
        return 0
    # Unverified counts must not be saved as confirmed numerical task totals.
    # Record only incomplete, timestamped snapshots so missing coverage is explicit.
    async with open_qad() as qad:
        names={t.name for t in (await qad.list_tools()).tools}
        if 'qad_task_snapshot_save' not in names:raise SyncError('QAD snapshot tool missing')
        saved=0
        for workspace in outputs:
            for row in workspace.get('projects',[]):
                response=await qad_call(qad,'qad_task_snapshot_save',{
                    'project_id':row['project_id'],'fetched_utc':utcnow(),
                    'total_tasks':None,'in_progress':None,'completed':None,'overdue':None,
                    'complete':False,'source':'mizito_daily_probe',
                    'evidence':(row.get('status','')+'; '+row.get('reason',''))[:1800]})
                if isinstance(response,dict) and response.get('saved'):saved+=1
    print('QAD INCOMPLETE AUDIT SNAPSHOTS:',saved)
    print('No verified task counts were written. Do not enable Task Scheduler until verified.')
    return 0

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--project-limit',type=int,default=1,help='Default: sample only one project per workspace; 0 for all')
    ap.add_argument('--workspace-id',default='')
    ap.add_argument('--max-pages',type=int,default=100)
    ap.add_argument('--apply',action='store_true')
    opts=ap.parse_args()
    try:sys.exit(asyncio.run(main(opts)))
    except Exception as exc:
        print('TASK AUDIT ERROR:',sanitize_exc(exc),file=sys.stderr);sys.exit(1)
