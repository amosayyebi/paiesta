import {useEffect,useState} from 'react';
type Case = {case:string;answer:string;expected:string;passed:boolean;seconds:number;error:string};
type Run = {id:string;state:string;model:string;context:number;accelerator:string;passed:number;completed:number;total:number;started_utc:string;skill_name?:string;comparison?:Record<string,{completed:number;passed:number;seconds:number;estimated_tokens:number}>;cases?:Case[]};
type BenchState = {current:Run|null;runs:Run[];total:number;suite:string};
export function Benchmarks({token}:{token:string}){
  const [state,setState]=useState<BenchState>();
  const [models,setModels]=useState<string[]>([]);
  const [model,setModel]=useState('');
  const [skills,setSkills]=useState<{id:number;name:string;version:number;status:string}[]>([]);
  const [skill,setSkill]=useState('');
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  async function request<T>(path:string,body?:unknown):Promise<T>{
    const response=await fetch('/v1/chat/'+path,{method:body===undefined?'GET':'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)});
    const result=await response.json();
    if(!response.ok)throw Error(result.error?.message||'Core API '+response.status);
    return result;
  }
  useEffect(()=>{
    if(!token)return;
    fetch('/v1/mind/skills',{headers:{Authorization:'Bearer '+token}}).then(response=>response.ok?response.json():{skills:[]}).then(result=>setSkills(result.skills||[])).catch(()=>setSkills([]));
    let alive=true;
    async function refresh(){
      try{
        const [bench,runtime]=await Promise.all([request<BenchState>('benchmark'),request<{models:string[];ownership:string}>('runtime')]);
        if(alive){setState(bench);const list=runtime.ownership==='core'?runtime.models:[];setModels(list);setModel(current=>list.includes(current)?current:list[0]||'');}
      }catch(e){if(alive)setError(String(e));}
    }
    void refresh();const timer=window.setInterval(refresh,1500);
    return()=>{alive=false;window.clearInterval(timer);};
  },[token]);
  async function action(cancel=false){
    setBusy(true);setError('');
    try{setState(await request<BenchState>(cancel?'benchmark/cancel':'benchmark',cancel?{}:{model,...(skill?{skill_id:Number(skill)}:{})}));}
    catch(e){setError(String(e));}finally{setBusy(false);}
  }
  const running=state?.current?.state==='running';
  return <article><div className="card-top"><div><h3>Local model benchmark</h3><p>Fixed {state?.total||12}-case text suite: arithmetic, extraction, formatting, Persian and context. Results are scored against expected answers.</p></div><span className="badge">{state?.suite||'Local tests'}</span></div>
    <div className="top-actions"><select aria-label="Benchmark model" value={model} disabled={running||busy} onChange={event=>setModel(event.target.value)}><option value="">Start a model in Chat</option>{models.map(item=><option key={item}>{item}</option>)}</select><select aria-label="Skill evaluation" disabled={running||busy} value={skill} onChange={event=>setSkill(event.target.value)}><option value="">Baseline only</option>{skills.filter(item=>item.status!=='retired').map(item=><option key={item.id} value={item.id}>{item.name} v{item.version}</option>)}</select>{running?<button disabled={busy} onClick={()=>action(true)}>Cancel benchmark</button>:<button className="primary" disabled={!model||busy||!token} onClick={()=>action()}>Run {skill?'comparison':'benchmark'}</button>}</div>
    {skill&&<p>Compare the same text test cases with and without this skill. Results are evidence for review; no skill is activated automatically.</p>}
    {error&&<p role="alert">{error}</p>}
    {running&&state?.current&&<p role="status"><progress value={state.current.completed} max={state.current.total}/>{state.current.completed}/{state.current.total} completed · {state.current.passed} passed</p>}
    {state?.runs.map(run=><article key={run.id}><div className="card-top"><strong>{run.model}</strong><span className={'badge '+(run.state==='complete'?'good':'')}>{run.passed}/{run.total} · {run.state}</span></div><small>{run.accelerator} · Context {run.context} · {run.started_utc}</small>{run.comparison&&<><h4>{run.skill_name}</h4>{Object.entries(run.comparison).map(([phase,value])=><p key={phase}>{phase}: {value.passed}/{value.completed} passed · {value.seconds}s · ~{value.estimated_tokens} tokens</p>)}</>}<details><summary>Case results</summary>{run.cases?.map((item,index)=><p key={index}><strong>{item.passed?'✓':'✗'} {item.case}</strong> · {item.seconds}s · Expected: {item.expected} · Answer: {item.error||item.answer||'(empty)'}</p>)}</details></article>)}
  </article>;
}
