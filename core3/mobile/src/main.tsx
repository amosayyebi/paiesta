import React, { useCallback, useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { Capacitor } from '@capacitor/core';
import { Clipboard } from '@capacitor/clipboard';
import { api, ApiError, request, serverOrigin, type Catalog, type Detail, type Message, type Session, type Space, type User } from './api.ts';
import { Icon, type IconName } from './icons';
import './styles.css';

const native = Capacitor.isNativePlatform();
const pwa = import.meta.env.MODE === 'pwa' && !native;
const configuredServer = import.meta.env.VITE_PAIESTA_SERVER || '';
const roleIcons: Record<string, IconName> = { assistant: 'spark', writer: 'feather', analyst: 'chart', tutor: 'book' };
const suggestions: { icon: IconName; title: string; text: string }[] = [
  { icon: 'bulb', title: 'Explore an idea', text: 'Help me explore an idea and turn it into a clear plan.' },
  { icon: 'feather', title: 'Write something', text: 'Help me write a clear, thoughtful message.' },
  { icon: 'book', title: 'Learn something', text: 'Teach me something new and explain it step by step.' },
];

function readServer() { if (pwa) return ''; try { return localStorage.getItem('paiesta.mobile.server') || configuredServer; } catch { return configuredServer; } }
function saveServer(origin: string) { try { localStorage.setItem('paiesta.mobile.server', origin); } catch { /* Optional preference. */ } }
function errorText(error: unknown) { return error instanceof Error ? error.message : 'Something went wrong. Please try again.'; }
function Brand({ large = false }: { large?: boolean }) { return <span className={`brand-mark ${large ? 'large' : ''}`}><img src="./icon.svg" alt="" /></span>; }
function IconButton({ name, label, onClick, disabled = false }: { name: IconName; label: string; onClick: () => void; disabled?: boolean }) { return <button className="icon-button" type="button" aria-label={label} title={label} onClick={onClick} disabled={disabled}><Icon name={name} /></button>; }
function Notice({ message, onClose }: { message: string; onClose?: () => void }) { return <div className="notice" role="alert"><span>{message}</span>{onClose && <IconButton name="close" label="Dismiss" onClick={onClose} />}</div>; }

function Login({ onLogin, reason }: { onLogin: (session: Session) => void; reason: string }) {
  const [server, setServer] = useState(readServer);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(reason);
  const pending = useRef(false);
  async function signIn(event: React.FormEvent) {
    event.preventDefault();
    if (pending.current) return;
    pending.current = true; setBusy(true); setError('');
    try {
      const origin = serverOrigin(server, native);
      const result = await request<{ token: string; user: User }>(origin, '/api/login', undefined, { username: username.trim(), password });
      if (!result.token || !result.user?.id || !result.user?.username) throw new Error('This server did not return a valid Paiesta account.');
      if (!pwa) saveServer(origin); setPassword(''); onLogin({ ...result, origin });
    } catch (failure) { setError(errorText(failure)); }
    finally { pending.current = false; setBusy(false); }
  }
  return <main className="login-screen"><div className="login-content">
    <div className="login-brand"><Brand /><strong>Paiesta<span>.</span></strong><span className="pill subtle">MOBILE</span></div>
    <div className="hero"><div className="hero-orbit"><Brand large /><i /><i /></div><p className="eyebrow">YOUR AI. WHEREVER YOU ARE.</p><h1>Make room<br />for <em>what’s next.</em></h1><p>Connect to your Paiesta workspace and continue your conversation from anywhere.</p></div>
    <form className="login-card" onSubmit={signIn}>
      <h2>Welcome back</h2><p className="muted">Sign in to your Paiesta account.</p>
      {pwa ? <label>Connected Paiesta server<div className="field"><Icon name="globe"/><span className="muted">{window.location.host}</span></div></label> : <label>Server address<div className="field"><Icon name="globe"/><input type="url" inputMode="url" autoCapitalize="none" autoCorrect="off" spellCheck={false} placeholder={native ? 'https://your-server.example' : 'Use connected preview server'} value={server} onChange={event => setServer(event.target.value)} required={native} disabled={busy} /></div></label>}
      <label>Username<div className="field"><Icon name="user"/><input autoComplete="username" autoCapitalize="none" autoCorrect="off" spellCheck={false} placeholder="Your username" value={username} onChange={event => setUsername(event.target.value)} required disabled={busy}/></div></label>
      <label>Password<div className="field"><Icon name="shield"/><input type={show ? 'text' : 'password'} autoComplete="current-password" placeholder="Your password" value={password} onChange={event => setPassword(event.target.value)} required disabled={busy}/><IconButton name="eye" label={show ? 'Hide password' : 'Show password'} onClick={() => setShow(!show)}/></div></label>
      {error && <Notice message={error}/>}
      <button className="primary" type="submit" disabled={busy}>{busy ? 'Connecting…' : 'Sign in'}<Icon name="arrow"/></button>
      <p className="login-note"><Icon name="shield"/> {pwa ? 'Connected to this Paiesta server.' : native ? 'Your connection uses HTTPS.' : 'Browser preview uses the connected local server.'} Accounts are managed by your server provider.</p>
    </form>
    {pwa && !window.matchMedia('(display-mode: standalone)').matches && !(navigator as Navigator & { standalone?: boolean }).standalone && <p className="login-note"><Icon name="globe"/>Install Paiesta on iPhone: in Safari, tap Share, then Add to Home Screen.</p>}
    <p className="login-footer">PAIESTA <span>·</span> MADE FOR YOUR IDEAS</p>
  </div></main>;
}

function MessageRow({ message, catalog, user }: { message: Message; catalog: Catalog; user: User }) {
  const own = message.kind === 'user' && message.author === user.username;
  const assistant = message.kind === 'assistant';
  const name = assistant ? catalog.roles.find(role => role.id === message.author)?.label || message.author : own ? 'You' : message.author;
  const working = ['queued', 'running'].includes(message.status);
  const [copied, setCopied] = useState(false);
  async function copy() {
    try { await Clipboard.write({ string: message.content }); setCopied(true); window.setTimeout(() => setCopied(false), 1600); } catch { setCopied(false); }
  }
  return <article className={`message ${own ? 'own' : ''} ${assistant ? 'assistant-message' : ''}`}>
    {!own && <span className={`message-avatar ${assistant ? 'agent' : ''}`}><Icon name={assistant ? roleIcons[message.author] || 'spark' : 'user'}/></span>}
    <div className="message-body"><div className="message-meta"><strong>{name}</strong><time>{new Date(message.created * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</time></div>
      <div className={`bubble ${own ? 'user-bubble' : ''}`} dir="auto">{working ? <span className="thinking"><span className="dots"><i/><i/><i/></span>{message.status === 'queued' ? 'Waiting to respond' : 'Thinking on your server'}</span> : message.content || (message.status === 'cancelled' ? 'Response stopped.' : 'Response interrupted.')}</div>
      {!working && assistant && message.content && <div className="message-actions"><button onClick={copy}><Icon name={copied ? 'check' : 'copy'}/>{copied ? 'Copied' : 'Copy'}</button>{message.status !== 'complete' && <span className="muted">{message.status}</span>}</div>}
    </div>
  </article>;
}

type View = 'chat' | 'spaces' | 'account';
type Sheet = 'settings' | 'new' | null;
const emptyCatalog: Catalog = { models: [], roles: [] };

function Workspace({ session, onSignOut }: { session: Session; onSignOut: (reason?: string) => void }) {
  const [view, setView] = useState<View>('chat');
  const [spaces, setSpaces] = useState<Space[]>([]);
  const [selected, setSelected] = useState('');
  const [detail, setDetail] = useState<Detail | null>(null);
  const [catalog, setCatalog] = useState<Catalog>(emptyCatalog);
  const [model, setModel] = useState('');
  const [roles, setRoles] = useState<string[]>([]);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [sheet, setSheet] = useState<Sheet>(null);
  const [spaceName, setSpaceName] = useState('');
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [offline, setOffline] = useState(false);
  const [notice, setNotice] = useState('');
  const [reload, setReload] = useState(0);
  const client = React.useMemo(() => api(session), [session]);
  const locked = useRef(false);
  const scroll = useRef<HTMLDivElement>(null);
  const composer = useRef<HTMLTextAreaElement>(null);
  const currentSelection = useRef(selected);
  currentSelection.current = selected;
  const draft = drafts[selected] || '';
  const shown = detail?.workspace.id === selected ? detail : null;
  const chosen = spaces.find(space => space.id === selected);
  const active = shown?.active;
  const canStop = !!active && (active.user_id === session.user.id || chosen?.owner_id === session.user.id);
  const stopping = active?.status === 'cancelling';
  const followBottom = useRef(true);
  const setDraft = (value: string) => setDrafts(previous => ({ ...previous, [selected]: value }));

  const handleError = useCallback((failure: unknown) => {
    if (failure instanceof ApiError && failure.status === 401) { onSignOut('Your session expired. Please sign in again.'); return; }
    if (failure instanceof ApiError && failure.status === 0) setOffline(true);
    setNotice(errorText(failure));
  }, [onSignOut]);

  const refresh = useCallback(async () => {
    const [result, available] = await Promise.all([client.spaces(), client.catalog()]);
    if (!Array.isArray(result.workspaces) || !Array.isArray(available.models) || !Array.isArray(available.roles)) throw new Error('Invalid workspace response.');
    setSpaces(result.workspaces); setCatalog(available);
    setSelected(previous => result.workspaces.some(space => space.id === previous) ? previous : result.workspaces[0]?.id || '');
    setModel(previous => available.models.includes(previous) ? previous : available.models[0] || '');
    setRoles(previous => { const valid = previous.filter(role => available.roles.some(item => item.id === role)); return valid.length ? valid : available.roles.slice(0, 1).map(item => item.id); });
    setOffline(false);
  }, [client]);

  useEffect(() => { let alive = true; refresh().catch(error => { if (alive) handleError(error); }).finally(() => { if (alive) setLoading(false); }); return () => { alive = false; }; }, [refresh, handleError]);

  useEffect(() => {
    if (!selected || busy) return;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    let inFlight = false;
    async function poll() {
      if (stopped || inFlight) return;
      if (document.hidden) { timer = setTimeout(poll, 4000); return; }
      inFlight = true;
      let delay = 6000;
      try {
        const result = await client.detail(selected);
        if (stopped || locked.current) return;
        setDetail(result); setOffline(false); if (result.active) delay = 1300;
      } catch (failure) {
        if (stopped || locked.current) return;
        if (failure instanceof ApiError && failure.status === 404) { setDetail(null); refresh().catch(handleError); }
        else if (failure instanceof ApiError && failure.status === 0) setOffline(true);
        else handleError(failure);
        delay = 8000;
      } finally { inFlight = false; if (!stopped) timer = setTimeout(poll, delay); }
    }
    function resume() { if (!document.hidden && !inFlight) { clearTimeout(timer); void poll(); } }
    void poll(); document.addEventListener('visibilitychange', resume);
    return () => { stopped = true; clearTimeout(timer); document.removeEventListener('visibilitychange', resume); };
  }, [client, selected, busy, reload, refresh, handleError]);

  useEffect(() => { if (scroll.current) { if (!shown?.messages.length) scroll.current.scrollTop = 0; else if (followBottom.current) scroll.current.scrollTop = scroll.current.scrollHeight; } }, [shown, view]);
  useEffect(() => { if (composer.current) { composer.current.style.height = 'auto'; composer.current.style.height = `${Math.min(132, Math.max(48, composer.current.scrollHeight))}px`; } }, [draft, view]);
  useEffect(() => { if (!sheet) return; const close = (event: KeyboardEvent) => { if (event.key === 'Escape' && !locked.current) setSheet(null); }; window.addEventListener('keydown', close); return () => window.removeEventListener('keydown', close); }, [sheet]);

  function openSpace(id: string) { if (busy) return; if (id !== selected) { setDetail(null); followBottom.current = true; setSelected(id); } setView('chat'); setNotice(''); }
  async function action(work: () => Promise<void>) {
    if (locked.current) return;
    locked.current = true; setBusy(true); setNotice('');
    try { await work(); setOffline(false); } catch (failure) { handleError(failure); }
    finally { locked.current = false; setBusy(false); }
  }
  function send(event: React.FormEvent) {
    event.preventDefault(); const prompt = draft.trim(); const target = selected;
    if (!shown || !prompt || !model || !roles.length || offline || active || busy) return;
    void action(async () => {
      const result = await client.send(target, prompt, model, roles);
      followBottom.current = true;
      if (currentSelection.current === target) setDetail(result);
      setDrafts(previous => previous[target]?.trim() === prompt ? { ...previous, [target]: '' } : previous);
    });
  }
  function stop() { if (active && canStop && !stopping && !offline) void action(async () => { const result = await client.cancel(selected, active.id); if (currentSelection.current === selected) setDetail(result); }); }
  function createSpace(event: React.FormEvent) {
    event.preventDefault(); if (!spaceName.trim()) return;
    void action(async () => {
      const result = await client.create(spaceName.trim());
      setSpaces(previous => [...previous, result.workspace].sort((first, second) => first.name.localeCompare(second.name)));
      followBottom.current = true; setSelected(result.workspace.id); setDetail(null); setSpaceName(''); setSheet(null); setView('chat');
    });
  }
  function signOut() { void action(async () => { try { await client.logout(); } catch { /* Clear the local session even when the network is unavailable. */ } onSignOut(); }); }
  function reconnect() { void action(async () => { await refresh(); setReload(value => value + 1); }); }
  const modelLabel = model || 'No model available';
  const selectedRole = catalog.roles.find(role => role.id === roles[0])?.label || 'Assistant';
  return <main className="app-shell">
    <header className="topbar"><div className="topbar-brand"><Brand/><div><strong>Paiesta<span>.</span></strong><div className="connection"><i className={offline ? 'offline' : ''}/>{offline ? 'Reconnecting' : loading ? 'Connecting' : 'Connected'}</div></div></div><button className="profile-avatar" aria-label="Open account" onClick={() => setView('account')}>{session.user.username.slice(0, 2).toUpperCase()}</button></header>
    {notice && <Notice message={notice} onClose={() => setNotice('')}/>}
    {view === 'chat' && <><section className="chat-heading"><button className="space-picker" onClick={() => setView('spaces')}><span className="section-kicker">WORKSPACE</span><span>{chosen?.name || (loading ? 'Loading…' : 'Your workspace')}<Icon name="down"/></span></button><IconButton name="tune" label="Choose model and assistants" onClick={() => setSheet('settings')}/></section>
      {offline && <div className="connection-banner"><span>Connection lost. Your draft is safe here.</span><button onClick={reconnect} disabled={busy}>Retry</button></div>}
      <div className="chat-scroll" ref={scroll} onScroll={event => { const element = event.currentTarget; followBottom.current = element.scrollHeight - element.scrollTop - element.clientHeight < 96; }}>
        {(!shown && selected) || loading ? <div className="empty-state compact"><span className="loader"/><p>Opening your workspace…</p></div> : shown?.messages.length ? <div className="message-list">{shown.messages.map(message => <MessageRow key={message.id} message={message} catalog={catalog} user={session.user}/>)}</div> : <div className="empty-state"><div className="welcome-mark"><Brand large/></div><p className="eyebrow">A LITTLE CURIOSITY GOES A LONG WAY.</p><h1>What’s on<br/>your mind?</h1><p>{selected ? 'Ask a question, discover an idea, or make something new with your AI.' : 'Create your first workspace to get started.'}</p>{selected ? <div className="suggestions">{suggestions.map(item => <button key={item.title} onClick={() => { setDraft(item.text); composer.current?.focus(); }}><span className="suggestion-icon"><Icon name={item.icon}/></span><span>{item.title}</span><Icon name="chevron"/></button>)}</div> : <button className="primary" onClick={() => setSheet('new')}>Create workspace<Icon name="plus"/></button>}</div>}
      </div>
      <div className="composer-shell"><div className="assistant-line"><button className="assistant-chip" onClick={() => setSheet('settings')}><Icon name="spark"/>{roles.length > 1 ? `${roles.length} assistants` : selectedRole}<Icon name="down"/></button><span className="model-label" title={modelLabel}>{modelLabel}</span></div>
        <form className="composer" onSubmit={send}><textarea ref={composer} value={draft} onChange={event => setDraft(event.target.value)} placeholder="Message Paiesta…" aria-label="Message Paiesta" maxLength={6000} disabled={!selected} rows={1} dir="auto"/>{canStop ? <button type="button" className="send-button stop" aria-label={stopping?'Stopping response':'Stop response'} onClick={stop} disabled={busy||offline||stopping}><Icon name="stop"/></button> : <button type="submit" className="send-button" aria-label="Send message" disabled={!draft.trim() || !shown || !model || !roles.length || !!active || offline || busy}><Icon name="up"/></button>}</form><div className="composer-caption">{stopping?'Stopping response…':active ? 'Your server is working. You can leave and return.' : !model ? 'No server model is available. Choose refresh in Account.' : 'Powered by your Paiesta server.'}</div>
      </div>
    </>}
    {view === 'spaces' && <section className="page-scroll"><p className="eyebrow">YOUR WORK</p><div className="page-title"><h1>Workspaces</h1><button className="circle-add" aria-label="New workspace" disabled={busy} onClick={() => setSheet('new')}><Icon name="plus"/></button></div><p className="muted">Pick up where you left off, or start something new.</p><div className="space-list">{spaces.map(space => <button key={space.id} className={`space-card ${space.id === selected ? 'selected' : ''}`} onClick={() => openSpace(space.id)} disabled={busy}><span className="space-icon"><Icon name="chat"/></span><span><strong>{space.name}</strong><small>{space.owner_id === session.user.id ? 'Your workspace' : 'Shared workspace'}</small></span>{space.id === selected ? <Icon name="check"/> : <Icon name="chevron"/>}</button>)}</div><button className="outline new-space" onClick={() => setSheet('new')} disabled={busy}><Icon name="plus"/>New workspace</button></section>}
    {view === 'account' && <section className="page-scroll"><p className="eyebrow">YOUR ACCOUNT</p><h1>Account</h1><div className="account-card"><div className="profile-avatar big">{session.user.username.slice(0, 2).toUpperCase()}</div><div><h2>{session.user.username}</h2><p className="muted">Paiesta server account</p></div></div><h3>Connection</h3><div className="info-card"><Icon name="globe"/><div><strong>Server</strong><p>{session.origin || 'Connected local preview'}</p></div><span className={`pill ${offline ? 'warning' : ''}`}>{offline ? 'Offline' : 'Online'}</span></div><div className="info-card"><Icon name="shield"/><div><strong>Session</strong><p>{native ? 'HTTPS · sign in when reopened' : 'Local preview · in-memory session'}</p></div></div><button className="outline" disabled={busy} onClick={reconnect}><Icon name="refresh"/>Refresh connection & models</button><h3>Subscription</h3><div className="info-card"><Icon name="user"/><div><strong>Provider-managed account</strong><p>Access is managed by your Paiesta server provider.</p></div></div><button className="outline danger" onClick={signOut} disabled={busy}><Icon name="logout"/>Sign out</button><p className="version">Paiesta Mobile · 3.0.0</p></section>}
    <nav className="bottom-nav" aria-label="Main navigation">{([{ id: 'chat', label: 'Chat', icon: 'chat' }, { id: 'spaces', label: 'Spaces', icon: 'spaces' }, { id: 'account', label: 'Account', icon: 'user' }] as const).map(item => <button key={item.id} aria-current={view === item.id ? 'page' : undefined} className={view === item.id ? 'active' : ''} onClick={() => { if (item.id === 'chat') followBottom.current = true; setView(item.id); }}><span><Icon name={item.icon}/></span>{item.label}</button>)}</nav>
    {sheet && <div className="sheet-backdrop" onClick={() => !busy && setSheet(null)}><section className="sheet" role="dialog" aria-modal="true" aria-labelledby="sheet-title" onClick={event => event.stopPropagation()}><div className="sheet-handle"/><div className="sheet-title"><h2 id="sheet-title">{sheet === 'new' ? 'New workspace' : 'Your AI team'}</h2><IconButton name="close" label="Close" onClick={() => setSheet(null)} disabled={busy}/></div>
      {sheet === 'new' ? <form onSubmit={createSpace}><p className="muted">Give the conversation a name. You can create separate spaces for different projects.</p><label>Workspace name<div className="field"><input autoFocus maxLength={80} value={spaceName} onChange={event => setSpaceName(event.target.value)} placeholder="e.g. My next big idea" required/></div></label><button type="submit" className="primary" disabled={!spaceName.trim() || busy}>Create workspace<Icon name="arrow"/></button></form> : <><p className="muted">Choose a model and the assistants that will respond on your server.</p><label>Model<select className="select" value={model} onChange={event => setModel(event.target.value)} disabled={busy}>{!catalog.models.length && <option value="">No model available</option>}{catalog.models.map(item => <option key={item} value={item}>{item}</option>)}</select></label><h3>Assistants <span className="muted">· tap to select</span></h3><div className="role-list">{catalog.roles.map(role => <button key={role.id} className={`role-option ${roles.includes(role.id) ? 'selected' : ''}`} aria-pressed={roles.includes(role.id)} disabled={busy} onClick={() => setRoles(previous => previous.includes(role.id) ? previous.length > 1 ? previous.filter(item => item !== role.id) : previous : [...previous, role.id])}><span className="suggestion-icon"><Icon name={roleIcons[role.id] || 'spark'}/></span>{role.label}<span className="role-check">{roles.includes(role.id) && <Icon name="check"/>}</span></button>)}</div><button className="primary" onClick={() => setSheet(null)}>Done<Icon name="check"/></button></>}
    </section></div>}
  </main>;
}

function App() {
  const [session, setSession] = useState<Session | null>(null);
  const [reason, setReason] = useState('');
  const signOut = useCallback((message = '') => { setSession(null); setReason(message); }, []);
  return session ? <Workspace key={session.token} session={session} onSignOut={signOut}/> : <Login onLogin={setSession} reason={reason}/>;
}

createRoot(document.getElementById('root')!).render(<App/>);
if (pwa && window.isSecureContext && 'serviceWorker' in navigator) {
  window.addEventListener('load', () => { void navigator.serviceWorker.register('./sw.js').catch(() => {}); });
}
