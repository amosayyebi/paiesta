import React, { useState, useEffect, useRef } from 'react';
import { createRoot } from 'react-dom/client';
import { NativeChat } from './NativeChat';
import { Connectors, type Adapter } from './Connectors';
import { ModuleTools } from './ModuleTools';
import { MindReview } from './MindReview';
import { Benchmarks } from './Benchmarks';
import './style.css';

type Model = { id: string; filename: string; path: string; size_bytes: number | null; file_status: string; compatibility: string; catalog_status: string; vision_status: string; companion?:string|null; context: number | null; default: boolean; source: string | null; cpu_fit?:string; estimated_memory_bytes?:number; agent_benchmark?:{passed:number;total:number;suite:string} };
type Hardware = { os: string; architecture: string; cpu: string; logical_cores: number; ram_total_bytes: number | null; ram_available_bytes: number | null; cpu_model_budget_bytes: number | null; disk_free_bytes: number; assessment: string; gpus: {name: string; total_bytes: number; available_bytes: number}[] };
type Storage = {model_directory: string; inbox: string; registered_model_bytes: number; disk_free_bytes: number};
type Status = { ok: boolean; version: string };
type RepoFile = {file:string; bytes:number; sha256:string|null; kind:string};
type Repository = {repository:string; revision:string; files:RepoFile[]; cached:boolean; checked_utc:string};
type RepoSummary = {id:string; downloads:number|null; likes:number|null};
type Download = {id:string; repository:string; revision:string; file:string; state:string; received_bytes:number; size_bytes:number; detail:string; removable:boolean};
type Task = {task_id:string;title:string;status:string;verification_status:string};
type Mind = {learning:boolean;qad:{active:number;total:number};chronicle:{episodes:number};skillbook:{active:number;draft:number;trial:number};proposals:{pending:number}};
type Module = {id:string;tool_count:number};
const gib = (n: number | null | undefined) => n == null ? 'Unknown' : (n / 1024**3).toFixed(2) + ' GiB';
const pages = ['Chat', 'Agents', 'Mind', 'Tasks', 'Model Hub', 'Connectors', 'Modules', 'Resources', 'Diagnostics', 'Updates'] as const;
type Page = typeof pages[number];
const fa: Record<Page, string> = {Chat:'گفتگو', Agents:'عامل‌ها', Mind:'حافظه', Tasks:'وظایف', 'Model Hub':'مرکز مدل‌ها', Connectors:'اتصال‌ها', Modules:'ماژول‌ها', Resources:'منابع', Diagnostics:'عیب‌یابی', Updates:'به‌روزرسانی'};

function App() {
  const [page, setPage] = useState<Page>('Chat');
  const [lang, setLang] = useState('en');
  const [token, setToken] = useState('');
  const [draft, setDraft] = useState('');
  const [status, setStatus] = useState<Status>();
  const [models, setModels] = useState<Model[]>([]);
  const [hardware, setHardware] = useState<Hardware>();
  const [storage, setStorage] = useState<Storage>();
  const [data, setData] = useState<unknown>();
  const [tab, setTab] = useState('My Models');
  const [search, setSearch] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [directory, setDirectory] = useState('');
  const [importResult, setImportResult] = useState('');
  const [refresh, setRefresh] = useState(0);
  const [repoTerm,setRepoTerm] = useState('');
  const [repository,setRepository] = useState<Repository>();
  const [repoResults,setRepoResults] = useState<RepoSummary[]>([]);
  const [repoBusy,setRepoBusy] = useState(false);
  const [downloads,setDownloads] = useState<Download[]>([]);
  const [downloadsReady,setDownloadsReady] = useState(false);
  const [downloadBusy,setDownloadBusy] = useState(false);
  const downloadLock=useRef(false);
  const downloadEpoch=useRef(0);
  const [adapters,setAdapters] = useState<Adapter[]>([]);
  const [tasks,setTasks] = useState<Task[]>([]);
  const [mind,setMind] = useState<Mind>();
  const [modules,setModules] = useState<Module[]>([]);
  const label = (en: string, persian: string) => lang === 'fa' ? persian : en;
  async function request<T>(path: string): Promise<T> {
    const response = await fetch(path, {headers: {Authorization: 'Bearer ' + token}});
    if (!response.ok) throw Error('Core API: ' + response.status);
    return response.json();
  }
  useEffect(() => {
    fetch('/health').then(r => r.json()).then(setStatus).catch(() => setStatus(undefined));
  }, []);
  useEffect(() => {
    if (!token) return;
    let active = true;
    setError(''); setData(undefined); setLoading(true);
    (async () => {
      try {
        if (page === 'Model Hub') {
          if (tab === 'Downloads') { /* Download polling owns this view. */ }
          else if (tab === 'Hardware Profile') {const result = await request<Hardware>('/v1/models/hardware'); if(active) setHardware(result);}
          else if (tab === 'Storage & Sources') {const result = await request<Storage>('/v1/models/storage'); if(active) setStorage(result);}
          else {const result = await request<{models: Model[]}>(tab==='Discover'?'/v1/models/recommendations':'/v1/models'); if(active) setModels(result.models);}
        } else if(page==='Connectors'||page==='Agents') {
          const result=await request<{diagnostics:{adapters:Record<string,Adapter>}}>('/v1/adapters');if(active)setAdapters(Object.values(result.diagnostics.adapters));
        } else if(page==='Tasks') {
          const result=await request<{tasks:Task[]}>('/v1/tasks');if(active)setTasks(result.tasks);
        } else if(page==='Mind') {
          const result=await request<Mind>('/v1/mind/status');if(active)setMind(result);
        } else if(page==='Modules') {
          const result=await request<{modules:Module[]}>('/v1/modules');if(active)setModules(result.modules);
        } else if (page === 'Diagnostics') {
          const result = await request<unknown>('/v1/metrics');
          if(active) setData(result);
        } else if (page === 'Resources') {
          const result = await request<Hardware>('/v1/models/hardware'); if(active) setHardware(result);
        }
      } catch(e) { if(active) setError(String(e)); }
      finally {if(active) setLoading(false);}
    })();
    return () => {active = false;};
  }, [token, page, tab, refresh]);
  useEffect(()=>{
    setDownloadsReady(false);
    if(!token||page!=='Model Hub'||!['Downloads','Discover'].includes(tab))return;
    let active=true,reading=false;
    async function update(){
      if(reading||downloadLock.current)return;
      reading=true;const epoch=downloadEpoch.current;
      try{const result=await request<{downloads:Download[]}>('/v1/models/downloads');if(active&&epoch===downloadEpoch.current){setDownloads(result.downloads);setDownloadsReady(true);}}
      catch{if(active)setDownloadsReady(false);}
      finally{reading=false;}
    }
    void update();const timer=window.setInterval(update,1500);
    return()=>{active=false;window.clearInterval(timer);};
  },[token,page,tab]);
  async function downloadAction(path:string, body:unknown={}, showDownloads=false) {
    if(!token||downloadLock.current||!downloadsReady)return;
    downloadLock.current=true;downloadEpoch.current++;setDownloadBusy(true);setError('');
    try {
      const response=await fetch(path,{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify(body)});
      const result=await response.json();
      if(!response.ok)throw Error(result.error?.message||result.message||'Download action failed');
      const current=await request<{downloads:Download[]}>('/v1/models/downloads');setDownloads(current.downloads);setDownloadsReady(true);
      if(showDownloads)setTab('Downloads');setRefresh(value=>value+1);
    }catch(error){setError(String(error));}
    finally{downloadLock.current=false;setDownloadBusy(false);}
  }
  function transferButton(entry:Download|undefined, file?:RepoFile){
    const state=entry?.state;
    const action=state==='verified'?'remove':['queued','downloading','verifying'].includes(state||'')?'pause':entry?'resume':'download';
    const label=action==='remove'?'Remove':action==='pause'?'Pause':action==='resume'?(state==='missing'?'Download':'Resume'):'Download';
    const disabled=!token||!downloadsReady||downloadBusy||(action==='remove'&&!entry?.removable)||(!entry&&(!file?.sha256||!file.bytes||file.kind==='shard'));
    return <button disabled={disabled} title={action==='remove'&&!entry?.removable?'Registered model or vision projector cannot be removed here':undefined} onClick={()=>{
      if(action==='remove'&&!window.confirm('Remove this downloaded file from the model inbox? It will be moved to recovery storage.'))return;
      if(entry)void downloadAction('/v1/models/downloads/'+entry.id+'/'+action);
      else if(file&&repository)void downloadAction('/v1/models/downloads',{repository:repository.repository,revision:repository.revision,file:file.file});
    }}>{downloadBusy?'Working…':label}</button>;
  }
  async function importModels(event: React.FormEvent) {
    event.preventDefault();
    setImportResult(''); setError(''); setLoading(true);
    try {
      const response = await fetch('/v1/models/import', {method:'POST', headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify(directory.trim()? {directory:directory.trim()} : {})});
      const result = await response.json();
      if (!response.ok) throw Error(result.error?.message || result.message || 'Import failed: '+response.status);
      setImportResult('Registered '+result.report.added.length+' new models; '+result.report.existing.length+' already registered; '+(result.report.vision_updated?.length||0)+' vision projectors linked.');
      setRefresh(value=>value+1);
    } catch(error) {setError(String(error));}
    finally {setLoading(false);}
  }
  async function showRepository(id:string, refresh=false) {
    setRepoBusy(true);setError('');setRepository(undefined);
    try {setRepository(await request<Repository>('/v1/models/repository?repo='+encodeURIComponent(id)+(refresh?'&refresh=1':'')));}
    catch(error){setError(String(error));}finally{setRepoBusy(false);}
  }
  async function discover(event:React.FormEvent) {
    event.preventDefault();setRepoBusy(true);setError('');setRepoResults([]);setRepository(undefined);
    const normalized=repoTerm.trim().replace(/^https:\/\/huggingface\.co\//,'').replace(/\/$/,'');
    if(/^[\w.-]+\/[\w.-]+$/.test(normalized)){await showRepository(normalized);return;}
    try{const result=await request<{repositories:RepoSummary[]}>('/v1/models/search?q='+encodeURIComponent(normalized));setRepoResults(result.repositories);}
    catch(error){setError(String(error));}finally{setRepoBusy(false);}
  }
  function hardwareView() {
    return hardware && <div className="grid">
      <article><small>{label('System', 'سیستم')}</small><h3>{hardware.os} · {hardware.architecture}</h3><p>{hardware.cpu}</p><p>{hardware.logical_cores} logical cores</p></article>
      <article><small>RAM</small><h3>{gib(hardware.ram_available_bytes)} available</h3><p>{gib(hardware.ram_total_bytes)} total</p><p>CPU budget: {gib(hardware.cpu_model_budget_bytes)}</p></article>
      <article><small>Storage</small><h3>{gib(hardware.disk_free_bytes)} free</h3><p>{hardware.assessment}</p></article>
      {hardware.gpus.map(gpu => <article key={gpu.name}><small>GPU</small><h3>{gpu.name}</h3><p>{gib(gpu.available_bytes)} free / {gib(gpu.total_bytes)}</p></article>)}
    </div>;
  }
  return <div dir={lang === 'fa' ? 'rtl' : 'ltr'} className="shell">
    <header><div className="brand"><span className="logo">P</span> Paiesta <small>WORKSPACE</small></div><div className="top-actions"><button onClick={() => setLang(lang === 'fa' ? 'en' : 'fa')}>{lang === 'en' ? 'فارسی' : 'English'}</button><span className={status?.ok ? 'badge good' : 'badge'}>{status?.ok ? 'Core online' : 'Core offline'}</span></div></header>
    <aside><small>{label('WORKSPACE', 'فضای کار')}</small>{pages.slice(0,4).map(p => <button key={p} className={page===p?'selected':''} onClick={()=>setPage(p)}>{lang==='fa'?fa[p]:p}</button>)}<hr/><small>{label('SYSTEM', 'سیستم')}</small>{pages.slice(4).map(p => <button key={p} className={page===p?'selected':''} onClick={()=>setPage(p)}>{lang==='fa'?fa[p]:p}</button>)}</aside>
    <main><div className="title"><div><h1>{lang==='fa'?fa[page]:page}</h1><p>{label('Local intelligence, connected workflows.', 'هوش محلی، گردش کار یکپارچه.')}</p></div><span className="badge">2.2.0 · ALPHA</span></div>
      {!token && <form className="auth" onSubmit={e=>{e.preventDefault();setToken(draft.trim());setDraft('');}}><label>Connect to local Core using its API token</label><div><input type="password" autoComplete="off" value={draft} onChange={e=>setDraft(e.target.value)} placeholder="Core API token" required/><button className="primary">Connect</button></div><small>Run Core API with --print-token to retrieve the token. It is kept only in this tab's memory.</small></form>}
      {error && <article role="alert">{error} <button onClick={()=>setToken('')}>Reconnect</button></article>}
      {loading && <p role="status">Loading Core data…</p>}
      {page==='Model Hub' && <><nav>{['My Models','Discover','Hardware Profile','Downloads','Storage & Sources'].map(t=><button key={t} onClick={()=>setTab(t)} className={tab===t?'selected':''}>{t}</button>)}</nav>
        {tab==='My Models' && <><input className="search" placeholder="Filter registered models" value={search} onChange={e=>setSearch(e.target.value)}/><div className="grid">{models.filter(m=>m.id.toLowerCase().includes(search.toLowerCase())).map(m=><article key={m.id}><div className="card-top"><small>GGUF</small><span className={'badge '+(m.file_status==='header_valid'?'good':'')}>{m.file_status.replaceAll('_',' ')}</span></div><h3>{m.id}</h3><p>{m.filename}</p><p>{gib(m.size_bytes)} · Context {m.context ?? 'Unknown'}</p><p>Runtime: {m.compatibility} · Vision: {m.vision_status}</p>{m.default && <span className="badge">Startup default</span>}</article>)}</div>{token&&!loading&&!models.length&&<p>No models registered.</p>}</>}
        {tab==='Hardware Profile' && hardwareView()}
        {tab==='Storage & Sources' && storage && <><article><h3>Model storage</h3><p className="path">{storage.model_directory}</p><small>Local inbox</small><p className="path">{storage.inbox}</p><p>{gib(storage.registered_model_bytes)} registered · {gib(storage.disk_free_bytes)} disk free</p></article><form className="auth" onSubmit={importModels}><h3>Import existing GGUF models</h3><p>Registers models in place without copying their files. Leave the directory blank to scan the inbox. Installation must be initialized first.</p><div><input value={directory} onChange={event=>setDirectory(event.target.value)} aria-label="Model directory" placeholder="Absolute model directory (optional)"/><button className="primary" disabled={loading}>Scan & import</button></div>{importResult&&<p role="status">{importResult}</p>}</form></>}
        {tab==='Discover' && <><form className="auth" onSubmit={discover}><h3>Discover GGUF models</h3><p>Search public Hugging Face repositories or enter a repository ID or URL. Metadata is cached locally.</p><div><input aria-label="Search repositories" placeholder="Model family or owner/repository" value={repoTerm} onChange={e=>setRepoTerm(e.target.value)} required/><button className="primary" disabled={!token||repoBusy}>Search</button></div></form>{repoBusy&&<p role="status">Retrieving repository metadata…</p>}
          <div className="grid">{repoResults.map(repo=><article key={repo.id}><h3>{repo.id}</h3><p>{repo.downloads??'Unknown'} downloads</p><button disabled={repoBusy} onClick={()=>showRepository(repo.id)}>View files</button></article>)}</div>
          {repository&&<article><div className="card-top"><h3>{repository.repository}</h3><button disabled={repoBusy} onClick={()=>showRepository(repository.repository,true)}>Refresh metadata</button></div><p>Revision {repository.revision.slice(0,12)} · {repository.cached?'Cached':'Live'} · {repository.checked_utc}</p><div className="file-list">{repository.files.map(file=>{const entry=downloads.find(item=>item.repository===repository.repository&&item.revision===repository.revision&&item.file===file.file);const filename=file.file.split('/').at(-1);const registered=models.some(item=>item.source===repository.repository&&((item.filename===filename&&item.file_status==='header_valid')||(item.companion?.split(/[\\/]/).at(-1)===filename&&item.vision_status==='unverified')));return <div key={file.file} className="file-row"><div><strong>{file.file}</strong><p>{file.kind} · {entry?.state||(registered?'Registered locally':'Not downloaded')} · {file.sha256?'SHA-256 supplied':'No checksum'}</p></div><span>{gib(file.bytes)}</span>{!entry&&registered?<button disabled title="Registered model or vision projector cannot be removed here">Remove</button>:transferButton(entry,file)}</div>})}</div></article>}
          <h2>Bundled recommendations</h2><p>Ranked by estimated CPU memory fit and available Paiesta benchmark evidence. Estimates do not guarantee runtime compatibility.</p><div className="grid">{models.filter(m=>m.source).map(m=><article key={m.id}><div className="card-top"><small>CPU memory fit</small><span className={'badge '+(m.cpu_fit==='likely_fits'?'good':'')}>{m.cpu_fit?.replaceAll('_',' ')||'unknown'}</span></div><h3>{m.id}</h3><p>{m.source}</p><p>Estimated RAM: {gib(m.estimated_memory_bytes)}</p>{m.agent_benchmark&&<p>Agent benchmark: {m.agent_benchmark.passed}/{m.agent_benchmark.total} · {m.agent_benchmark.suite}</p>}<small>{m.catalog_status}</small><p><button disabled={!token||repoBusy} onClick={()=>showRepository(m.source!)}>Compare files</button></p></article>)}</div></>}
        {tab==='Downloads' && <><article><h3>Background downloads</h3><p>One active transfer at a time. Verified files are saved to the model inbox; import them after all required components are present. Remove moves unregistered downloads to recovery storage.</p></article>{downloads.length===0&&<p>No downloads yet.</p>}{downloads.map(download=><article key={download.id}><div className="card-top"><h3>{download.file}</h3><span className={'badge '+(download.state==='verified'?'good':'')}>{download.state}</span></div><small>{download.repository}</small><progress value={download.state==='missing'?0:download.received_bytes} max={download.size_bytes}/><p>{gib(download.state==='missing'?0:download.received_bytes)} / {gib(download.size_bytes)} · {download.state==='missing'?0:Math.round(download.received_bytes/download.size_bytes*100)}%</p><p>{download.state==='missing'?'File no longer exists. Download again.':download.detail}</p><div className="top-actions">{transferButton(download)}{!['verified','cancelled','missing'].includes(download.state)&&<button disabled={!downloadsReady||downloadBusy} onClick={()=>downloadAction('/v1/models/downloads/'+download.id+'/cancel')}>Cancel transfer</button>}{download.state==='verified'&&<button disabled={downloadBusy||!download.removable} onClick={()=>setTab('Storage & Sources')}>Import</button>}</div>{download.state==='verified'&&!download.removable&&<small>Registered model or projector. Kept in place.</small>}</article>)}</>}
      </>}
      {page==='Resources' && hardwareView()}
      {page==='Connectors' && <Connectors token={token} adapters={adapters}/>}
      {page==='Agents' && <><article><h3>Paiesta native assistant</h3><p>Local text chat is available through Workspace. External agent clients remain optional integrations for specialist workflows.</p><button onClick={()=>setPage('Chat')}>Open chat</button></article><Benchmarks token={token}/><div className="grid">{adapters.map(adapter=><article key={adapter.adapter_id}><h3>{adapter.label}</h3><p>{adapter.detail}</p><span className="badge">{adapter.connected?'Connected':'Disconnected'}</span></article>)}</div></>}
      {page==='Tasks' && <>{token&&!tasks.length&&<article><h3>No durable tasks</h3><p>Tasks created through Core will appear here.</p></article>}{tasks.map(task=><article key={task.task_id}><div className="card-top"><h3>{task.title}</h3><span className="badge">{task.status}</span></div><p>Verification: {task.verification_status}</p></article>)}</>}
      {page==='Mind'&&mind&&<><div className="grid"><article><small>CHRONICLE</small><h3>{mind.chronicle.episodes} episodes</h3><p>Persistent episodic memory.</p></article><article><small>QAD</small><h3>{mind.qad.active} active memories</h3><p>{mind.qad.total} total records.</p></article><article><small>SKILLBOOK</small><h3>{mind.skillbook.active} active skills</h3><p>{mind.skillbook.draft} drafts · {mind.skillbook.trial} trials</p></article><article><small>REFLECTION</small><h3>{mind.proposals.pending} pending proposals</h3></article></div><MindReview token={token} learning={mind.learning} onChange={()=>setRefresh(value=>value+1)}/></>}
      {page==='Modules'&&<ModuleTools token={token} modules={modules}/>}
      {page==='Updates'&&<><article><div className="card-top"><h3>{label('Installed Core','هسته نصب‌شده')}</h3><span className="badge">{status?.version||label('Unknown','نامشخص')}</span></div><p>{label('Updates are managed by the Paiesta installer. Keep your existing installation folder, models, and data.','به‌روزرسانی از طریق نصب‌کننده پایستا انجام می‌شود. پوشه نصب، مدل‌ها و داده‌های خود را نگه دارید.')}</p></article><article><h3>{label('Install an update','نصب به‌روزرسانی')}</h3><p>{label('Download and verify the complete release, then open UPDATE-GUIDE.md. Stop Paiesta and run INSTALL-PAIESTA.ps1 on Windows or INSTALL-PAIESTA.sh on Linux. Select the existing installation folder.','نسخه کامل را دریافت و صحت آن را بررسی کنید، سپس راهنمای UPDATE-GUIDE.md را باز کنید. پایستا را متوقف و نصب‌کننده سیستم‌عامل خود را اجرا کنید. پوشه نصب فعلی را انتخاب کنید.')}</p><p>{label('The installer previews changes and creates recovery backups.','نصب‌کننده تغییرات را پیش‌نمایش داده و نسخه پشتیبان ایجاد می‌کند.')}</p></article></>}
      {data !== undefined && <article><h3>Core records</h3><pre>{JSON.stringify(data,null,2)}</pre></article>}
      {page==='Chat' && <NativeChat token={token} lang={lang} openModels={()=>{setPage('Model Hub');setTab('My Models');}}/>}
    </main>
    <footer><span>{status?.ok ? '● Core connected' : '○ Core unavailable'}</span><span>Local runtime · {status?.version || 'unknown version'}</span></footer>
  </div>;
}

createRoot(document.getElementById('root')!).render(<App/>);
