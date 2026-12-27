import React, {useEffect, useRef, useState} from 'react';
import {ModuleTools} from './ModuleTools';

type Conversation = {id:string;title:string;model:string;updated_utc:string;assistant_role:string};
type Message = {id:number;role:'user'|'assistant';content:string;status:string;error:string;image_attached?:number};
type ChatRecord = {conversation:Conversation;messages:Message[]};
type Runtime = {state:string;ownership:string;provider:string;port:number;runtime_present:boolean;models:string[];installed_models:{id:string;context:number|null;vision_pair_present:boolean}[];devices:string[];vision:boolean;accelerator:string;context:number|null;busy?:boolean};
const active = (record?:ChatRecord) => record?.messages.some(message=>['generating','cancelling'].includes(message.status)) ?? false;

export function NativeChat({token,lang,openModels}:{token:string;lang:string;openModels:()=>void}) {
  const t = (en:string,fa:string) => lang==='fa'?fa:en;
  const [runtime,setRuntime] = useState<Runtime>();
  const [conversations,setConversations] = useState<Conversation[]>([]);
  const [record,setRecord] = useState<ChatRecord>();
  const [selected,setSelected] = useState('');
  const [model,setModel] = useState('');
  const [role,setRole] = useState('assistant');
  const [launchModel,setLaunchModel] = useState('');
  const [draft,setDraft] = useState('');
  const [error,setError] = useState('');
  const [busy,setBusy] = useState(false);
  const [loading,setLoading] = useState(false);
  const [toolsOpen,setToolsOpen] = useState(false);
  const [accelerator,setAccelerator] = useState('cpu');
  const [contextSize,setContextSize] = useState('');
  const [vision,setVision] = useState(false);
  const [runtimePending,setRuntimePending] = useState<'start'|'stop'|null>(null);
  const runtimeLock = useRef(false);
  const runtimeReading = useRef(false);
  const runtimeEpoch = useRef(0);
  const [image,setImage] = useState<{name:string;data:string}>();
  const bottom = useRef<HTMLDivElement>(null);
  const selectedRef = useRef('');
  const tokenRef = useRef(token);
  tokenRef.current=token;

  async function request<T>(path:string, body?:unknown):Promise<T> {
    const headers:Record<string,string>={Authorization:'Bearer '+token};
    if(body!==undefined)headers['Content-Type']='application/json';
    const response=await fetch('/v1/chat/'+path,{headers,method:body===undefined?'GET':'POST',body:body===undefined?undefined:JSON.stringify(body)});
    const result=await response.json();
    if(!response.ok)throw Error(result.error?.message||'Core API '+response.status);
    return result;
  }
  async function refreshList() {
    const result=await request<{conversations:Conversation[]}>('conversations');
    if(tokenRef.current===token)setConversations(result.conversations);
    return result.conversations;
  }
  async function refreshRuntime() {
    if(runtimeLock.current||runtimeReading.current)return;
    runtimeReading.current=true;
    const epoch=runtimeEpoch.current;
    try {
    const state=await request<Runtime>('runtime');
    if(tokenRef.current!==token||runtimeLock.current||runtimeEpoch.current!==epoch)return;
    setRuntime(state);
    setModel(current=>state.models.includes(current)?current:state.models[0]||'');
    setLaunchModel(current=>state.installed_models.some(item=>item.id===current)?current:state.installed_models[0]?.id||'');
    } finally {runtimeReading.current=false;}
  }
  async function selectConversation(id:string) {
    selectedRef.current=id;setSelected(id);setRecord(undefined);setError('');setLoading(true);setImage(undefined);
    try {
      const result=await request<ChatRecord>('conversations/'+id);
      if(selectedRef.current===id && tokenRef.current===token) {
        setRecord(result);
        setModel(current=>result.conversation.model||current);
        setRole(result.conversation.assistant_role||'assistant');
      }
    } catch(e){if(selectedRef.current===id)setError(String(e));}
    finally{if(selectedRef.current===id)setLoading(false);}
  }
  useEffect(()=>{
    selectedRef.current='';setSelected('');setRecord(undefined);setConversations([]);setRuntime(undefined);setError('');
    if(!token)return;
    let alive=true;
    Promise.all([refreshRuntime(),refreshList()]).then(([,items])=>{
      if(alive&&items.length&&selectedRef.current==='')void selectConversation(items[0].id);
    }).catch(e=>{if(alive)setError(String(e));});
    const timer=window.setInterval(()=>void refreshRuntime().catch(()=>{}),5000);
    return()=>{alive=false;window.clearInterval(timer);};
  },[token]);
  const generating=active(record);
  useEffect(()=>{
    if(!token||!selected||!generating)return;
    let alive=true, fetching=false;
    const timer=window.setInterval(async()=>{
      if(fetching)return;
      fetching=true;
      try{
        const result=await request<ChatRecord>('conversations/'+selected);
        if(alive&&selectedRef.current===selected){
          setRecord(result);
          if(!active(result))void refreshList().catch(()=>{});
        }
      }catch(e){if(alive)setError(String(e));}
      finally{fetching=false;}
    },400);
    return()=>{alive=false;window.clearInterval(timer);};
  },[token,selected,generating]);
  useEffect(()=>{bottom.current?.scrollIntoView({block:'nearest'});},[record?.messages.at(-1)?.content,selected,generating]);

  function newConversation() {
    selectedRef.current='';setSelected('');setRecord(undefined);setDraft('');setError('');setImage(undefined);
  }
  async function send(event:React.FormEvent) {
    event.preventDefault();
    if(!token||!draft.trim()||!available||busy||generating||runtimeLock.current||loading||(image&&!imageAvailable))return;
    setBusy(true);setError('');
    const content=draft;
    try{
      let id=selected;
      if(!id){
        const result=await request<ChatRecord>('conversations',{model,assistant_role:role});
        id=result.conversation.id;selectedRef.current=id;setSelected(id);setRecord(result);
      }
      const result=await request<ChatRecord>('conversations/'+id+'/send',{model,content,image:image?.data});
      if(selectedRef.current===id){setRecord(result);setDraft('');setImage(undefined);}
      await refreshList();
    }catch(e){setError(String(e));}
    finally{setBusy(false);}
  }
  async function cancel() {
    try{const result=await request<ChatRecord>('conversations/'+selected+'/cancel',{});
      if(selectedRef.current===selected)setRecord(result);
    }catch(e){setError(String(e));}
  }
  async function changeRuntime(action:'start'|'stop'){
    if(runtimeLock.current||busy||generating||runtime?.busy||!token)return;
    if(action==='start'&&!canStart||action==='stop'&&!owned)return;
    runtimeLock.current=true;runtimeEpoch.current++;setRuntimePending(action);setError('');
    try{const result=await request<Runtime>('runtime/'+action,action==='start'?{model:launchModel,accelerator,context:contextSize?Number(contextSize):null,vision:vision&&visionReady}:{});
      setRuntime(result);
    }catch(e){setError(String(e));}
    finally{runtimeLock.current=false;setRuntimePending(null);void refreshRuntime().catch(()=>{});}
  }
  const available=runtime?.models.includes(model)??false;
  const selectedModel=runtime?.installed_models.find(item=>item.id===launchModel);
  const owned=runtime?.ownership==='core';
  const external=runtime?.ownership==='external';
  const visionReady=!!selectedModel?.vision_pair_present;
  const canStart=!!runtime&&!!token&&!owned&&!external&&runtime.state!=='starting'&&runtime.runtime_present&&!!selectedModel;
  const runtimeDisabled=!!runtimePending||busy||generating||!!runtime?.busy||(!owned&&!canStart);
  useEffect(()=>{if(!visionReady)setVision(false);},[visionReady,launchModel]);
  const maxContext=Math.min(32768,Math.max(1024,selectedModel?.context||4096));
  const imageAvailable=runtime?.vision===true;
  async function attach(file?:File){
    if(!file)return;
    if(!['image/png','image/jpeg'].includes(file.type)||file.size>1_000_000){setError('Choose a PNG or JPEG under 1 MB.');return;}
    const reader=new FileReader();
    reader.onload=()=>setImage({name:file.name,data:String(reader.result)});
    reader.onerror=()=>setError('Could not read the selected file.');
    reader.readAsDataURL(file);
  }
  return <div className="native-chat">
    <section className="chat-history" aria-label={t('Conversations','گفتگوها')}>
      <div className="card-top"><h3>{t('Conversations','گفتگوها')}</h3><button className="primary" disabled={!token||busy} onClick={newConversation} title={t('New conversation','گفتگوی جدید')}>＋</button></div>
      <small>{t('Saved on this device','ذخیره‌شده روی این دستگاه')}</small>
      <div className="conversation-list">{conversations.map(item=><button key={item.id} disabled={busy} onClick={()=>selectConversation(item.id)} className={selected===item.id?'selected':''} title={item.title}><span dir="auto">{item.title}</span><small>{item.model||t('No model','بدون مدل')}</small></button>)}</div>
      {conversations.length===0&&<p>{t('Your conversations will appear here.','گفتگوهای شما در اینجا نمایش داده می‌شوند.')}</p>}
    </section>
    <section className="chat-panel">
      <div className="chat-toolbar">
        <div><div className="chat-agent"><span className="agent-avatar">✦</span><div><strong>{t('Paiesta Assistant','دستیار پایستا')}</strong><small>{t('Native local chat','گفتگوی محلی پایستا')}</small></div></div></div>
        <div className="chat-runtime"><span className={'badge '+(runtime?.state==='ready'?'good':'')}>{runtime?.state==='ready'?t('Runtime ready','آماده'):runtime?.state==='starting'?t('Starting…','در حال راه‌اندازی…'):runtime?.state==='failed'?t('Runtime failed','خطای موتور'):t('Runtime offline','موتور آفلاین')}</span><button onClick={()=>refreshRuntime().catch(e=>setError(String(e)))} disabled={!token||busy} title={t('Refresh runtime','به‌روزرسانی موتور')}>↻</button></div>
      </div>
      {runtime?.state==='ready'&&runtime.ownership==='core'&&<div className="model-picker"><small>{runtime.accelerator==='gpu'?'GPU offload requested':'CPU runtime'} · {runtime.context??'Unknown'} token context · {runtime.vision?'Vision enabled':'Text only'}</small></div>}
      {runtime?.models.length ? <div className="model-picker"><label htmlFor="chat-model">{t('Active model','مدل فعال')}</label><select id="chat-model" value={available?model:''} onChange={event=>setModel(event.target.value)} disabled={generating||busy||!!runtimePending}><option value="" disabled>{t('Select a model','انتخاب مدل')}</option>{runtime.models.map(id=><option key={id}>{id}</option>)}</select></div>
      : token&&<div className="chat-setup">
          <div><strong>{t('Set up local inference','آماده‌سازی موتور محلی')}</strong><p>{runtime?.state==='starting'?t('Loading the model into memory…','در حال بارگذاری مدل در حافظه…'):t('Install or start a llama.cpp model to begin. You do not need an external AI shell.','برای شروع یک مدل llama.cpp نصب یا اجرا کنید. نیازی به پوستهٔ خارجی نیست.')}</p></div>
          {runtime?.runtime_present&&runtime.installed_models.length>0&&!owned&&!external&&<><div className="model-picker"><select aria-label={t('Installed model','مدل نصب‌شده')} value={launchModel} disabled={!!runtimePending||busy} onChange={event=>{setLaunchModel(event.target.value);setVision(false);setContextSize('');}}>{runtime.installed_models.map(item=><option key={item.id}>{item.id}</option>)}</select><select aria-label="Acceleration" value={accelerator} disabled={!!runtimePending||busy} onChange={event=>setAccelerator(event.target.value)}><option value="cpu">CPU</option><option value="gpu" disabled={!runtime.devices?.length}>GPU offload</option></select><select aria-label="Context size" value={contextSize} disabled={!!runtimePending||busy} onChange={event=>setContextSize(event.target.value)}><option value="">Default context</option>{[1024,2048,4096,8192,16384,32768].filter(size=>size<=maxContext).map(size=><option key={size} value={size}>{size} tokens</option>)}</select></div><label><input type="checkbox" checked={vision&&visionReady} disabled={!visionReady||!!runtimePending||busy} onChange={event=>setVision(event.target.checked)}/> Enable vision {visionReady?'(projector available)':'(download and import a compatible projector first)'}</label><p><small>{runtime.devices?.length?runtime.devices.join(' · '):'No GPU device exposed by the installed runtime.'}</small></p></>}
          <button onClick={openModels}>{t('Open Model Hub','مرکز مدل‌ها')}</button>
        </div>}
      {token&&runtime&&!external&&<div className="model-picker"><button className="primary" disabled={runtimeDisabled} onClick={()=>changeRuntime(owned?'stop':'start')}>{runtimePending==='start'?t('Starting…','در حال راه‌اندازی…'):runtimePending==='stop'?t('Stopping…','در حال توقف…'):owned?t('Stop runtime','توقف موتور'):t('Start model','اجرای مدل')}</button></div>}
      {external&&<div className="model-picker"><small>Managed by an external runtime.</small></div>}
      <div className="model-picker"><label htmlFor="chat-role">{t('Assistant role','نقش دستیار')}</label><select id="chat-role" value={role} disabled={!!selected||busy||generating} onChange={event=>setRole(event.target.value)}><option value="assistant">General assistant</option><option value="writer">Writer</option><option value="analyst">Analyst</option><option value="tutor">Tutor</option></select><button onClick={()=>setToolsOpen(value=>!value)} aria-expanded={toolsOpen} disabled={!token}>{toolsOpen?'Hide tools':'MCP tools'}</button>{selected&&<small>Start a new conversation to switch roles.</small>}</div>
      <div className="chat-tools" hidden={!toolsOpen}><ModuleTools token={token} modules={[]} onUseResult={text=>{setDraft(current=>(current+'\n\nLocal tool result (reference data):\n'+text).trim().slice(0,6000));setToolsOpen(false);}}/></div>
      {error&&<div role="alert" className="chat-error">{error}</div>}
      <div className="chat-messages" aria-live="polite">
        {!record?.messages.length&&<div className="chat-welcome"><span className="welcome-icon">✦</span><h2>{loading?t('Loading conversation…','در حال بارگذاری…'):t('How can I help you today?','امروز چطور می‌توانم کمکتان کنم؟')}</h2><p>{t('Start a conversation with your local model. Messages stay on your device.','با مدل محلی خود گفتگو کنید. پیام‌ها روی دستگاه شما می‌مانند.')}</p><small>{t('Text chat · Agent tools will integrate through Core governance.','گفتگوی متنی · ابزارهای عامل از طریق هسته متصل خواهند شد.')}</small></div>}
        {record?.messages.map(message=><div key={message.id} className={'chat-message '+message.role}><div className="message-author">{message.role==='user'?t('You','شما'):t('Paiesta','پایستا')}{message.status!=='complete'&&<span className="badge">{message.status==='generating'?t('Generating…','در حال پاسخ…'):message.status}</span>}</div><div className="message-text" dir="auto">{message.content|| (message.status==='generating'?t('Thinking…','در حال پردازش…'):'')}</div>{message.image_attached===1&&<small>Image was attached to this message.</small>}{message.error&&<small className="error-text">{message.error}</small>}</div>)}
        <div ref={bottom}/>
      </div>
      <form className="chat-composer" onSubmit={send}>
        {imageAvailable&&<div className="model-picker"><label>Attach image <input type="file" accept="image/png,image/jpeg" disabled={busy||generating} onChange={event=>{void attach(event.target.files?.[0]);event.target.value='';}}/></label><small>Image is used for this reply only.</small></div>}
        {image&&<div className="model-picker"><small>{image.name}</small><button type="button" onClick={()=>setImage(undefined)}>Remove</button></div>}
        <textarea aria-label={t('Message Paiesta','پیام به پایستا')} maxLength={6000} dir="auto" placeholder={t('Message Paiesta…','پیام به پایستا…')} value={draft} onChange={event=>setDraft(event.target.value)}
          disabled={!token} onKeyDown={event=>{if(event.key==='Enter'&&!event.shiftKey&&!event.nativeEvent.isComposing){event.preventDefault();event.currentTarget.form?.requestSubmit();}}}/>
        <div className="composer-bottom"><small>{t('Local · Enter to send · Shift+Enter for new line','محلی · ارسال با اینتر · خط جدید با شیفت و اینتر')}</small>{generating?<button type="button" disabled={record?.messages.some(message=>message.status==='cancelling')} onClick={cancel}>{record?.messages.some(message=>message.status==='cancelling')?'Stopping…':t('■ Stop','■ توقف')}</button>:<button className="primary send-message" disabled={!token||!available||!draft.trim()||busy||!!runtimePending||loading||(!!image&&!imageAvailable)} type="submit" aria-label={t('Send message','ارسال پیام')}>↑</button>}</div>
      </form>
    </section>
  </div>;
}
