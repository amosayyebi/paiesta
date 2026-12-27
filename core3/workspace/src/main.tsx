import React, {useEffect, useRef, useState} from 'react';
import {createRoot} from 'react-dom/client';
import './style.css';
import './team.css';

type User={id:string;username:string};
type Room={id:string;name:string;owner_id:string};
type Role={id:string;label:string};
type Message={id:number;run_id:string;author:string;kind:'user'|'assistant';content:string;status:string;created:number};
type Memory={id:string;subject:string;content:string;created:number};
type Details={workspace:Room;members:User[];messages:Message[];memories?:Memory[];active:{id:string;user_id:string;status:string;model:string}|null};
type Login={token:string;user:User};

function App(){
  const [auth,setAuth]=useState<Login>();
  const [username,setUsername]=useState('');
  const [password,setPassword]=useState('');
  const [rooms,setRooms]=useState<Room[]>([]);
  const [roomId,setRoomId]=useState('');
  const [details,setDetails]=useState<Details>();
  const [models,setModels]=useState<string[]>([]);
  const [roles,setRoles]=useState<Role[]>([]);
  const [selectedRoles,setSelectedRoles]=useState<string[]>(['assistant']);
  const [model,setModel]=useState('');
  const [draft,setDraft]=useState('');
  const [roomName,setRoomName]=useState('');
  const [invite,setInvite]=useState('');
  const [memorySubject,setMemorySubject]=useState('');
  const [memoryContent,setMemoryContent]=useState('');
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const [lang,setLang]=useState('en');
  const [page,setPage]=useState<'Chat'|'Members'|'Agents'|'Mind'|'Updates'>('Chat');
  const [serverVersion,setServerVersion]=useState('');
  const active=useRef('');
  const tokenRef=useRef('');
  const actionLock=useRef(false);
  const detailEpoch=useRef(0);
  const bottom=useRef<HTMLDivElement>(null);
  tokenRef.current=auth?.token||'';
  active.current=roomId;
  const label=(en:string,fa:string)=>lang==='fa'?fa:en;
  useEffect(()=>{fetch('/health').then(response=>response.json()).then(value=>setServerVersion(value.version||'')).catch(()=>setServerVersion(''));},[]);
  async function request<T>(path:string,body?:unknown,token=auth?.token):Promise<T>{
    const headers:Record<string,string>={};
    if(token)headers.Authorization='Bearer '+token;
    if(body!==undefined)headers['Content-Type']='application/json';
    const response=await fetch('/api/'+path,{method:body===undefined?'GET':'POST',headers,body:body===undefined?undefined:JSON.stringify(body),credentials:'omit'});
    const result=await response.json();
    if(!response.ok){
      if(response.status===401&&token&&token===tokenRef.current)setAuth(undefined);
      throw Error(result.error||'Core API '+response.status);
    }
    return result;
  }
  useEffect(()=>{
    setDetails(undefined);setRooms([]);setRoomId('');setModels([]);setDraft('');
    if(!auth)return;
    let alive=true;
    async function refresh(){
      try{
        const [list,available]=await Promise.all([request<{workspaces:Room[]}>('workspaces'),request<{models:string[];roles:Role[]}>('models')]);
        if(!alive)return;
        setRooms(list.workspaces);setModels(available.models);setRoles(available.roles);
        setModel(value=>available.models.includes(value)?value:available.models[0]||'');
        setRoomId(value=>list.workspaces.some(room=>room.id===value)?value:list.workspaces[0]?.id||'');
      }catch(e){if(alive)setError(String(e));}
    }
    void refresh();const timer=window.setInterval(refresh,7000);
    return()=>{alive=false;window.clearInterval(timer);};
  },[auth]);
  useEffect(()=>{
    setDetails(undefined);setDraft('');setInvite('');setMemorySubject('');setMemoryContent('');
    if(!auth||!roomId)return;
    let alive=true,fetching=false;
    async function refresh(){
      if(fetching||actionLock.current)return;
      fetching=true;
      const epoch=detailEpoch.current;
      try{const result=await request<Details>('workspaces/'+roomId);if(alive&&active.current===roomId&&epoch===detailEpoch.current)setDetails(result);}
      catch(e){if(alive){setError(String(e));setDetails(undefined);}}
      finally{fetching=false;}
    }
    void refresh();const timer=window.setInterval(refresh,1800);
    return()=>{alive=false;window.clearInterval(timer);};
  },[auth,roomId]);
  useEffect(()=>{bottom.current?.scrollIntoView({block:'nearest'});},[details?.messages.at(-1)?.id,details?.messages.at(-1)?.content]);
  async function signIn(event:React.FormEvent){
    event.preventDefault();setError('');setBusy(true);
    try{setAuth(await request<Login>('login',{username,password}));setPassword('');}
    catch(e){setError(String(e));}finally{setBusy(false);}
  }
  async function logout(){
    try{await request('logout',{});}catch(e){setError(String(e));}
    finally{setAuth(undefined);setPassword('');setDetails(undefined);setRooms([]);}
  }
  async function createRoom(event:React.FormEvent){
    event.preventDefault();if(actionLock.current||!roomName.trim())return;actionLock.current=true;detailEpoch.current++;setBusy(true);setError('');
    try{const value=await request<{workspace:Room}>('workspaces',{name:roomName});setRooms(previous=>[...previous,value.workspace]);setRoomId(value.workspace.id);setRoomName('');setPage('Chat');}
    catch(e){setError(String(e));}finally{actionLock.current=false;setBusy(false);}
  }
  async function action(path:string,body:unknown){
    if(actionLock.current||!details||details.workspace.id!==roomId)return false;
    actionLock.current=true;detailEpoch.current++;setBusy(true);setError('');
    const current=roomId;
    try{const value=await request<Details>('workspaces/'+current+'/'+path,body);if(active.current===current)setDetails(value);return true;}
    catch(e){setError(String(e));return false;}finally{actionLock.current=false;setBusy(false);}
  }
  async function send(event:React.FormEvent){
    event.preventDefault();if(actionLock.current||!details||!draft.trim()||!models.includes(model)||!selectedRoles.length||details.active)return;
    const prompt=draft;
    if(await action('send',{prompt,roles:selectedRoles,model}))setDraft(current=>current===prompt?'':current);
  }
  const roleName=(id:string)=>roles.find(role=>role.id===id)?.label||id;
  return <div className="shell team-shell" dir={lang==='fa'?'rtl':'ltr'}>
    <header><div className="brand"><span className="logo">P</span> Paiesta <small>3.0.0 · COLLABORATION</small></div><div className="top-actions"><button onClick={()=>setLang(lang==='en'?'fa':'en')}>{lang==='en'?'فارسی':'English'}</button>{auth&&<><span className="badge good">{auth.user.username}</span><button onClick={logout}>{label('Sign out','خروج')}</button></>}</div></header>
    {!auth?<main className="team-login"><article className="login-card"><span className="welcome-icon">✦</span><h1>{label('Welcome to Paiesta','به پایستا خوش آمدید')}</h1><p>{label('Your private and shared AI workspaces.','فضای کاری شخصی و مشترک هوش مصنوعی')}</p><form onSubmit={signIn}><label>{label('Username','نام کاربری')}<input required value={username} autoComplete="username" onChange={event=>setUsername(event.target.value)}/></label><label>{label('Password','رمز عبور')}<input required type="password" autoComplete="current-password" value={password} onChange={event=>setPassword(event.target.value)}/></label><button className="primary" disabled={busy}>{label('Sign in','ورود')}</button></form>{error&&<p role="alert">{error}</p>}<small>Accounts are created by the server operator. No default password.</small></article></main>:
    <><aside><small>{label('WORKSPACES','فضاهای کاری')}</small>{rooms.map(room=><button key={room.id} className={room.id===roomId?'selected':''} onClick={()=>setRoomId(room.id)}>{room.name}</button>)}<form className="new-room" onSubmit={createRoom}><input aria-label="New workspace name" placeholder={label('New workspace','فضای کار جدید')} value={roomName} maxLength={80} required onChange={event=>setRoomName(event.target.value)}/><button disabled={busy}>＋</button></form><hr/><small>{label('TEAM','تیم')}</small>{(['Chat','Agents','Mind','Members'] as const).map(value=><button key={value} className={page===value?'selected':''} onClick={()=>setPage(value)}>{value==='Chat'?label('Chat','گفتگو'):value==='Agents'?label('Agents','عامل‌ها'):value==='Mind'?label('Mind','ذهن'):label('Members','اعضا')}</button>)}<hr/><small>{label('SYSTEM','سیستم')}</small><button className={page==='Updates'?'selected':''} onClick={()=>setPage('Updates')}>{label('Updates','به‌روزرسانی')}</button></aside>
    <main><div className="title"><div><h1>{details?.workspace.name||label('Workspace','فضای کاری')}</h1><p>{label('Local models · Shared intelligence','مدل‌های محلی · هوش مشترک')}</p></div><span className={'badge '+(models.length?'good':'')}>{models.length?label('Model online','مدل آماده'):label('Model offline','مدل آفلاین')}</span></div>
      {error&&<div className="chat-error" role="alert">{error}<button onClick={()=>setError('')}>×</button></div>}
      {page==='Updates'&&<article><div className="card-top"><h3>{label('Server version','نسخه سرور')}</h3><span className="badge">{serverVersion||label('Unknown','نامشخص')}</span></div><p>{label('The server operator installs verified Paiesta releases using the installer and UPDATE-GUIDE.md. Your account and workspace data are preserved during application updates.','مدیر سرور نسخه‌های تأییدشده پایستا را با نصب‌کننده و راهنمای UPDATE-GUIDE.md نصب می‌کند. حساب کاربری و داده‌های فضای کاری شما در به‌روزرسانی برنامه حفظ می‌شوند.')}</p></article>}
      {page==='Chat'&&<section className="chat-panel team-panel">
        <div className="chat-toolbar"><div className="chat-agent"><span className="agent-avatar">✦</span><div><strong>{label('Paiesta team','تیم پایستا')}</strong><small>{details?.members.length||0} {label('members','عضو')}</small></div></div><span className="badge">{details?.active?label('Generating','در حال پاسخ'):label('Ready','آماده')}</span></div>
        <div className="model-picker"><label>{label('Model','مدل')}</label><select aria-label="Active local model" value={model} disabled={!!details?.active} onChange={event=>setModel(event.target.value)}><option value="">{label('No model','بدون مدل')}</option>{models.map(value=><option key={value}>{value}</option>)}</select><small>{label('Selected assistants reply in order.','عامل‌های منتخب به ترتیب پاسخ می‌دهند.')}</small></div>
        <div className="role-picker">{roles.map(role=><label key={role.id} className={selectedRoles.includes(role.id)?'role active-role':'role'}><input type="checkbox" checked={selectedRoles.includes(role.id)} disabled={busy||!!details?.active||(selectedRoles.includes(role.id)&&selectedRoles.length===1)} onChange={event=>setSelectedRoles(current=>event.target.checked?[...current,role.id]:current.length>1?current.filter(id=>id!==role.id):current)}/>{role.label}</label>)}</div>
        <div className="chat-messages" aria-live="polite">{!details?.messages.length&&<div className="chat-welcome"><span className="welcome-icon">✦</span><h2>{label('What shall we work on together?','امروز روی چه موضوعی کار کنیم؟')}</h2><p>{label('Choose one or more assistants and start your conversation.','یک یا چند عامل را انتخاب کنید و گفتگو را شروع کنید.')}</p></div>}{details?.messages.map(message=><div className={'chat-message '+(message.kind==='user'?'user':'assistant')} key={message.id}><div className="message-author">{message.kind==='user'?message.author:roleName(message.author)}<small>{new Date(message.created*1000).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'})}</small>{message.status!=='complete'&&<span className="badge">{message.status}</span>}</div><div className="message-text" dir="auto">{message.content|| (message.status==='running'?'Thinking…':message.status==='queued'?'Waiting for previous assistant…':'')}</div></div>)}<div ref={bottom}/></div>
        <form className="chat-composer" onSubmit={send}><textarea aria-label="Message Paiesta" value={draft} maxLength={6000} dir="auto" placeholder={label('Message Paiesta…','پیام به پایستا…')} onChange={event=>setDraft(event.target.value)} onKeyDown={event=>{if(event.key==='Enter'&&!event.shiftKey&&!event.nativeEvent.isComposing){event.preventDefault();event.currentTarget.form?.requestSubmit();}}}/><div className="composer-bottom"><small>{label('Shared with this workspace · Text only','مشترک با این فضای کاری · فقط متن')}</small>{details?.active&&(details.active.user_id===auth.user.id||details.workspace.owner_id===auth.user.id)?<button type="button" disabled={busy||details.active.status==='cancelling'} onClick={()=>action('cancel',{run_id:details.active?.id})}>{details.active.status==='cancelling'?label('Stopping…','در حال توقف…'):label('Stop','توقف')}</button>:<button className="primary" disabled={busy||!details||!!details.active||!model||!draft.trim()||!selectedRoles.length}>{details?.active?label('Generating…','در حال پاسخ…'):label('Send','ارسال')} ↑</button>}</div></form>
      </section>}
      {page==='Agents'&&<><article><h3>{label('Assistant team','تیم عامل‌ها')}</h3><p>Each selected assistant contributes one text response in the shared conversation. They use a single running local model.</p></article><div className="grid">{roles.map(role=><article key={role.id}><span className="agent-avatar">✦</span><h3>{role.label}</h3><p>{selectedRoles.includes(role.id)?'Selected in Chat':'Available in Chat'}</p><button onClick={()=>setPage('Chat')}>Choose in Chat</button></article>)}</div></>}
      {page==='Mind'&&details&&<><article><h3>Private workspace memory</h3><p>Save facts you want Paiesta to recall. Notes belong to your account in this workspace; recall is enabled while you are its only member. Replies may include recalled facts, and inviting members shares conversation history.</p><form className="auth" onSubmit={async event=>{event.preventDefault();if(await action('memory-save',{subject:memorySubject,content:memoryContent})){setMemorySubject('');setMemoryContent('');}}}><label>Subject<input required maxLength={100} value={memorySubject} onChange={event=>setMemorySubject(event.target.value)}/></label><label>Memory<textarea required maxLength={500} value={memoryContent} onChange={event=>setMemoryContent(event.target.value)}/></label><button className="primary" disabled={busy||!memorySubject.trim()||!memoryContent.trim()}>Save memory</button></form></article>{!(details.memories||[]).length&&<article>No saved memories yet.</article>}{(details.memories||[]).map(memory=><article key={memory.id}><div className="card-top"><h3>{memory.subject}</h3><button disabled={busy} onClick={()=>action('memory-remove',{memory_id:memory.id})}>Remove</button></div><p dir="auto">{memory.content}</p></article>)}</>}
      {page==='Members'&&details&&<article><h3>{label('Workspace members','اعضای فضای کاری')}</h3><p>{label('Members can read and contribute to this workspace.','اعضا می‌توانند در فضای کاری گفتگو کنند.')}</p>{details.members.map(member=><div className="file-row" key={member.id}><strong>{member.username}</strong><span>{member.id===details.workspace.owner_id?'Owner':'Member'}</span>{details.workspace.owner_id===auth.user.id&&member.id!==auth.user.id&&<button disabled={busy} onClick={()=>action('remove',{username:member.username})}>Remove</button>}</div>)}{details.workspace.owner_id===auth.user.id&&<form className="auth" onSubmit={async event=>{event.preventDefault();if(await action('invite',{username:invite}))setInvite('');}}><label>Invite an existing Paiesta account</label><div><input required value={invite} onChange={event=>setInvite(event.target.value)} placeholder="Username"/><button className="primary" disabled={busy}>Add member</button></div></form>}</article>}
    </main></>}
    <footer><span>{label('Paiesta · Collaboration preview','پایستا · نسخه پیش‌نمایش')}</span><span>3.0.0</span></footer>
  </div>;
}

createRoot(document.getElementById('root')!).render(<App/>);
