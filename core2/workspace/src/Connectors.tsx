import {useEffect, useState} from 'react';

export type Adapter = {adapter_id:string;label:string;detected:boolean;healthy:boolean;connected:boolean;enabled:boolean;detail:string;capabilities:string[]};
type Installation = {adapter_id:string;package:string;target_version:string;installed_version:string|null;installed:boolean;source:string;state:string;npm_available:boolean;detail:string;path:string|null;log:string|null};

export function Connectors({token,adapters}:{token:string;adapters:Adapter[]}) {
  const [filter,setFilter]=useState('All');
  const [installations,setInstallations]=useState<Installation[]>([]);
  const [error,setError]=useState('');
  const [pending,setPending]=useState('');
  const [confirm,setConfirm]=useState('');
  const [verified,setVerified]=useState<Record<string,string>>({});
  const [verifying,setVerifying]=useState('');
  useEffect(()=>{
    if(!token){setInstallations([]);return;}
    let active=true,fetching=false;
    async function refresh(){
      if(fetching)return;
      fetching=true;
      try{
        const response=await fetch('/v1/connectors/installations',{headers:{Authorization:'Bearer '+token}});
        if(!response.ok)throw Error('Connector status: '+response.status);
        const result=await response.json();
        if(active)setInstallations(result.installations);
      }catch(e){if(active)setError(String(e));}
      finally{fetching=false;}
    }
    void refresh();
    const timer=window.setInterval(refresh,1800);
    return()=>{active=false;window.clearInterval(timer);};
  },[token]);
  async function install(id:string){
    setPending(id);setConfirm('');setError('');
    try{
      const response=await fetch('/v1/connectors/'+id+'/install',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:'{}'});
      const result=await response.json();
      if(!response.ok)throw Error(result.error?.message||'Installation could not start');
      setInstallations(items=>items.map(item=>item.adapter_id===id?result.installation:item));
    }catch(e){setError(String(e));}
    finally{setPending('');}
  }
  async function verify(id:string){
    setVerifying(id);setError('');
    try{
      const response=await fetch('/v1/connectors/'+id+'/verify',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:'{}'});
      const result=await response.json();
      if(!response.ok)throw Error(result.error?.message||'CLI verification failed');
      setVerified(items=>({...items,[id]:result.version}));
    }catch(e){setError(String(e));}finally{setVerifying('');}
  }
  const anyInstalling=!!pending||installations.some(item=>item.state==='installing');
  return <>
    <article><h3>Optional standalone clients</h3><p>Install external clients locally when you need their agent features. These clients run separately from Paiesta Chat.</p></article>
    <nav>{['All','Installed','Discover'].map(item=><button key={item} className={filter===item?'selected':''} onClick={()=>setFilter(item)}>{item}</button>)}</nav>
    {error&&<article role="alert">{error}</article>}
    {adapters.filter(adapter=>{
      const installation=installations.find(item=>item.adapter_id===adapter.adapter_id);
      const installed=installation?installation.installed:adapter.detected;
      return filter==='All'||(filter==='Installed'?installed:!installed);
    }).map(adapter=>{
      const item=installations.find(entry=>entry.adapter_id===adapter.adapter_id);
      const installing=item?.state==='installing'||pending===adapter.adapter_id;
      return <article key={adapter.adapter_id} className="connector">
        <div className="card-top"><div><h3>{adapter.label}</h3><p>{adapter.adapter_id==='opencode'?'AI coding agent':adapter.adapter_id==='openclaw'?'AI assistant':adapter.detail}</p></div><span className={'badge '+((item?.installed&&!installing)||(!item&&adapter.detected)?'good':'')}>{installing?'Installing':item?.state==='failed'?'Failed':item?.installed?'Installed':item?'Available':adapter.detected?'Detected':'Not detected'}</span></div>
        <p>{adapter.detail}</p>
        <div className="card-top"><span>Connection: {adapter.connected?'Connected':'Disconnected'}</span><span className={'badge '+(adapter.healthy?'good':'')}>{adapter.healthy?'Configured':'Not configured'}</span></div>
        <hr/><p>{adapter.capabilities.join(' · ')||'No declared capabilities'}</p>
        {item&&<><p>{item.package}@{item.target_version}{item.installed_version?' · Installed '+item.installed_version:''} · {item.source==='system'?'System installation':'Paiesta-local package'}</p><p role="status">{item.detail}</p>
          {installing&&<progress aria-label={'Installing '+adapter.label}/>}
          {!item.npm_available&&!item.installed&&<p>Node.js with npm is required.</p>}
          {item.state==='failed'&&item.log&&<small className="path">Log: {item.log}</small>}
          {item.installed&&<p className="path">{item.path}</p>}
          {(!item.installed||item.state==='failed')&&(!installing)&&(confirm===adapter.adapter_id?<div className="top-actions"><span>Download and install this package?</span><button className="primary" disabled={anyInstalling} onClick={()=>install(adapter.adapter_id)}>Confirm install</button><button onClick={()=>setConfirm('')}>Cancel</button></div>:<button className="primary" disabled={!token||!item.npm_available||anyInstalling} onClick={()=>setConfirm(adapter.adapter_id)}>{item.state==='failed'?'Retry installation':'Install '+adapter.label}</button>)}
          {item.source==='paiesta'&&item.state==='installed'&&<div className="top-actions"><button disabled={!!verifying} onClick={()=>verify(adapter.adapter_id)}>{verifying===adapter.adapter_id?'Verifying…':'Verify CLI'}</button>{verified[adapter.adapter_id]&&<span className="badge good">CLI {verified[adapter.adapter_id]} verified</span>}</div>}
          {item.installed&&<small>Configure and connect the client separately. Installation does not start an agent or enable MCP access.</small>}
        </>}
      </article>;
    })}
  </>;
}
