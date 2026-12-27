import {useEffect, useState} from 'react';

type Proposal = {id:number;kind:string;title:string;body:string;status:string;created_utc:string};

export function MindReview({token,learning,onChange}:{token:string;learning:boolean;onChange:()=>void}) {
  const [proposals,setProposals]=useState<Proposal[]>([]);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  async function request<T>(path:string,body?:unknown):Promise<T>{
    const response=await fetch('/v1/mind/'+path,{method:body===undefined?'GET':'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)});
    const result=await response.json();
    if(!response.ok)throw Error(result.error?.message||'Mind API '+response.status);
    return result;
  }
  async function refresh(){
    setProposals((await request<{proposals:Proposal[]}>('proposals')).proposals);
  }
  useEffect(()=>{if(token)refresh().catch(e=>setError(String(e)));},[token]);
  async function change(path:string,body:unknown){
    setBusy(true);setError('');
    try{await request(path,body);await refresh();onChange();}
    catch(e){setError(String(e));}finally{setBusy(false);}
  }
  return <>
    <article><div className="card-top"><div><h3>Continuous learning</h3><p>Native chat recalls relevant saved memories and records reply outcomes when learning is enabled. Review proposed improvements before applying them. Approved proposals are stored as versioned overrides.</p></div><span className={'badge '+(learning?'good':'')}>{learning?'Enabled':'Paused'}</span></div>
      <button disabled={!token||busy} onClick={()=>change('learning',{enabled:!learning})}>{learning?'Pause learning':'Enable learning'}</button>
    </article>
    {error&&<article role="alert">{error}</article>}
    <article><div className="card-top"><h3>Reflection and proposals</h3><button disabled={busy} onClick={()=>refresh().catch(e=>setError(String(e)))}>Refresh</button></div>
      {!proposals.length&&<p>No proposals to review yet.</p>}
      {proposals.map(item=><article key={item.id}><div className="card-top"><strong>{item.title}</strong><span className="badge">{item.status}</span></div><small>{item.kind} · {item.created_utc}</small><pre>{item.body}</pre>
        {item.status==='pending'&&<div className="top-actions"><button className="primary" disabled={busy} onClick={()=>change('proposals/'+item.id+'/decision',{decision:'approved'})}>Approve override</button><button disabled={busy} onClick={()=>change('proposals/'+item.id+'/decision',{decision:'rejected'})}>Reject</button></div>}
      </article>)}
    </article>
  </>;
}
