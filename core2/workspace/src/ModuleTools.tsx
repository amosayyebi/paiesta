import {useEffect, useState} from 'react';

type Tool = {name:string;module:string;description:string;inputSchema?:{properties?:Record<string,{type?:string;default?:unknown}>;required?:string[]}};
type Module = {id:string;tool_count:number};
type Result = {ok:boolean;status?:string;result?:{text?:string};verification?:{verified:boolean;method?:string};error?:{code:string;message:string;details?:{approval_id?:string}}};
type Pending = {tool:string;arguments:Record<string,unknown>;correlation_id:string;idempotency_key:string;approval_id:string};
const exposed = new Set(['python_version','list_files','read_text','read_docx','read_xlsx','read_pdf','verify_docx','memory_search','create_docx','create_xlsx','create_pdf','write_text']);

export function ModuleTools({token,modules,onUseResult}:{token:string;modules:Module[];onUseResult?:(text:string)=>void}) {
  const [session,setSession]=useState('');
  const [tools,setTools]=useState<Tool[]>([]);
  const [selected,setSelected]=useState('');
  const [toolQuery,setToolQuery]=useState('');
  const [argumentsText,setArgumentsText]=useState('{}');
  const [pending,setPending]=useState<Pending>();
  const [result,setResult]=useState<Result>();
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const [available,setAvailable]=useState<boolean>();

  async function request<T>(path:string,body?:unknown,method?:string):Promise<T>{
    const response=await fetch(path,{method:method||(body===undefined?'GET':'POST'),headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)});
    const data=await response.json();
    if(!response.ok)throw Error(data.error?.message||'Core API '+response.status);
    return data;
  }
  useEffect(()=>{
    setSession('');setTools([]);setSelected('');setToolQuery('');setPending(undefined);setResult(undefined);setError('');setAvailable(undefined);
    if(token)request<{mcp_available:boolean}>('/v1/modules/runtime').then(info=>setAvailable(info.mcp_available)).catch(e=>setError(String(e)));
  },[token]);

  function pick(tool:Tool){
    setSelected(tool.name);setResult(undefined);setError('');
    const values:Record<string,unknown>={};
    for(const name of tool.inputSchema?.required||[]){
      const prop=tool.inputSchema?.properties?.[name];
      values[name]=prop?.default??(prop?.type==='number'||prop?.type==='integer'?0:prop?.type==='array'?[]:prop?.type==='object'?{}:prop?.type==='boolean'?false:'');
    }
    setArgumentsText(JSON.stringify(values,null,2));
  }
  async function connect(){
    setBusy(true);setError('');
    try{
      await request('/v1/clients/register',{client_id:'paiesta-workspace-tools',adapter_id:'custom',name:'Paiesta Workspace',contract_version:'1.0',capabilities:{tool_calls:true}});
      const response=await request<{session:{session_id:string}}>('/v1/sessions',{client_id:'paiesta-workspace-tools',tool_profile:'memory-documents',policy:{least_privilege:true,require_approval:true}});
      const id=response.session.session_id;
      setSession(id);
      const discovery=await request<{tools:Tool[]}>('/v1/tools?session_id='+encodeURIComponent(id));
      const choices=discovery.tools.filter(tool=>exposed.has(tool.name));
      setTools(choices);const first=choices.find(tool=>tool.name==='python_version')||choices[0];if(first)pick(first);
    }catch(e){setError(String(e));}
    finally{setBusy(false);}
  }
  async function close(){
    setBusy(true);
    try{await request('/v1/sessions/'+session,undefined,'DELETE');setSession('');setTools([]);setPending(undefined);setResult(undefined);}
    catch(e){setError(String(e));}finally{setBusy(false);}
  }
  async function run(){
    setBusy(true);setResult(undefined);setError('');
    try{
      const args=JSON.parse(argumentsText);
      if(!args||typeof args!=='object'||Array.isArray(args))throw Error('Arguments must be a JSON object');
      const payload={tool:selected,arguments:args,correlation_id:'corr-'+crypto.randomUUID(),idempotency_key:crypto.randomUUID()};
      const response=await request<Result>('/v1/tools/call',{session_id:session,...payload,timeout_seconds:60});
      const approval=response.error?.details?.approval_id;
      if(response.error?.code==='approval_required'&&approval)setPending({...payload,approval_id:approval});
      else setResult(response);
    }catch(e){setError(String(e));}finally{setBusy(false);}
  }
  async function decide(approved:boolean){
    if(!pending)return;
    setBusy(true);setError('');
    try{
      await request('/v1/approvals/'+pending.approval_id+'/decision',{decision:approved?'approved':'rejected',decided_by:'workspace-user'});
      setPending(undefined);
      if(approved)setResult(await request<Result>('/v1/tools/call',{session_id:session,...pending,timeout_seconds:60}));
    }catch(e){setError(String(e));}finally{setBusy(false);}
  }
  const tool=tools.find(item=>item.name===selected);
  const matching=tools.filter(item=>item.name===selected||`${item.name} ${item.module} ${item.description}`.toLowerCase().includes(toolQuery.trim().toLowerCase()));
  return <>
    <article><div className="card-top"><div><h3>MCP tools</h3><p>Run a selected local tool through Core's tool gateway. File creation uses Core's approval records.</p></div><span className={'badge '+(available?'good':'')}>{available===undefined?'Checking runtime':available?'MCP ready':'MCP runtime missing'}</span></div>
      {!session?<button className="primary" disabled={!token||!available||busy} onClick={connect}>Open tool session</button>:<button disabled={busy||!!pending} onClick={close}>Close tool session</button>}
      {available===false&&<p>Install the MCP Python environment and restart Core to use these tools.</p>}
    </article>
    {error&&<article role="alert">{error}</article>}
    {session&&<article><h3>Tool runner</h3><p>Modules load on demand and release idle resources automatically.</p><label>Find tools<input value={toolQuery} placeholder="Search by name or purpose" onChange={event=>setToolQuery(event.target.value)}/></label><label>Select a tool <select value={selected} disabled={busy||!!pending} onChange={event=>{const next=tools.find(item=>item.name===event.target.value);if(next)pick(next);}}>{matching.map(item=><option key={item.name} value={item.name}>{item.name} · {item.module}</option>)}</select></label>
      <p>{tool?.description}</p><label>Arguments (JSON)<textarea className="tool-arguments" disabled={busy||!!pending} value={argumentsText} rows={6} onChange={event=>setArgumentsText(event.target.value)}/></label>
      <button className="primary" disabled={!selected||busy||!!pending} onClick={run}>{busy?'Working…':'Run selected tool'}</button>
      {pending&&<article><h3>Approval required</h3><p>Review this exact operation before continuing.</p><pre>{JSON.stringify({tool:pending.tool,arguments:pending.arguments},null,2)}</pre><div className="top-actions"><button className="primary" disabled={busy} onClick={()=>decide(true)}>Approve and run</button><button disabled={busy} onClick={()=>decide(false)}>Reject</button></div></article>}
      {result&&<article role="status"><h3>{result.ok?'Tool result':'Tool error'}</h3><p>{result.verification?.verified?'Verified by Core':result.status||''}</p><pre>{result.result?.text||result.error?.message||JSON.stringify(result,null,2)}</pre>{result.ok&&onUseResult&&<button onClick={()=>onUseResult((result.result?.text||JSON.stringify(result.result??result)).slice(0,4000))}>Add result to chat draft</button>}</article>}
    </article>}
    <div className="grid">{modules.map(module=><article key={module.id}><h3>{module.id}</h3><p>{module.tool_count} registered tools</p></article>)}</div>
  </>;
}
