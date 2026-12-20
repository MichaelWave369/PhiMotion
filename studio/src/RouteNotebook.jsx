import React,{useRef,useState,useEffect} from 'react';
import {verifyRouteReport} from './routeReport.mjs';
export function RouteNotebook(){
  const [body,setBody]=useState(null),[notice,setNotice]=useState('Choose a route-preview JSON from the local Python CLI.');
  const seq=useRef(0);
  useEffect(()=>()=>{seq.current++},[]);
  async function pick(e){
    const f=e.target.files?.[0];e.target.value='';if(!f)return;
    const id=++seq.current;setBody(null);
    try{
      if(f.size>65536)throw Error('File exceeds 64 KiB');
      const b=await verifyRouteReport(await f.text());
      if(id===seq.current){setBody(b);setNotice('Checksum and route decision verified. Imported evidence is historical, not authorization or proof of live resources.');}
    }catch(err){if(id===seq.current)setNotice('Route report refused: '+err.message);}
  }
  return <section className="panel scene-notebook" aria-label="Routing notebook">
    <div className="sectionHead"><div><h2>Adaptive route notebook</h2><p>Compare compatible measured CPU recommendations. Unqualified video models stay blocked; no dispatch.</p></div><span className="badge">R08 · PLAN ONLY</span></div>
    <label className="field">Open route report<input type="file" accept=".json,application/json" onChange={pick}/></label>
    <p role="status" aria-label="Route report status">{notice}</p>
    <button onClick={()=>{seq.current++;setBody(null);setNotice('Route report released.')}}>Release route report</button>
    {body&&<div className="scene-report"><h3>{body.request.intent} · {body.request.seconds}s</h3>
      <p>Deadline {body.request.deadline_ms} ms · payload budget {body.request.payload_budget_bytes} bytes</p>
      <p>Adaptive: <b>{body.adaptive.selected?body.adaptive.selected.adapter+' · '+body.adaptive.selected.seconds+'s':'No qualified route'}</b></p>
      <p>Fixed: <b>{body.fixed.selected?body.fixed.selected.adapter+' · '+body.fixed.selected.seconds+'s':'No qualified route'}</b></p>
      <ul>{body.adaptive.candidates.map(c=><li key={c.benchmark_sha256}>{c.adapter} · {c.seconds}s · {c.reasons.length?c.reasons.join(', '):'compatible estimate'}<div className="digest"><code>{c.benchmark_sha256}</code></div></li>)}</ul>
      <p>Time is reported, payload measured; neither is enforced. No perceptual quality, model residency or live GPU qualification.</p></div>}
  </section>
}
