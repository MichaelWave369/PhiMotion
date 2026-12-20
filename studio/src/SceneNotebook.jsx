import React,{useEffect,useRef,useState} from 'react';
import {MAX_REPORT_BYTES,verifySceneReport} from './sceneReport.mjs';

export function SceneNotebook(){
  const [report,setReport]=useState(null);
  const [notice,setNotice]=useState('Choose a local scene-report JSON exported by the CLI.');
  const [busy,setBusy]=useState(false);
  const ticket=useRef(0),canvas=useRef(null);
  useEffect(()=>()=>{ticket.current++;},[]);
  useEffect(()=>{
    if(!report?.preview||!canvas.current)return;
    const ctx=canvas.current.getContext('2d',{alpha:false});
    const image=ctx.createImageData(64,36);
    for(let i=0,j=0;i<report.preview.length;i+=3,j+=4){
      image.data[j]=report.preview[i];image.data[j+1]=report.preview[i+1];image.data[j+2]=report.preview[i+2];image.data[j+3]=255;
    }
    ctx.putImageData(image,0,0);
  },[report]);
  async function select(e){
    const f=e.target.files?.[0];e.target.value='';
    if(!f)return;
    const id=++ticket.current;setBusy(true);setReport(null);
    try{
      if(f.size>MAX_REPORT_BYTES||!f.name.toLowerCase().endsWith('.json'))throw new Error('Choose a bounded scene-report JSON file.');
      const checked=await verifySceneReport(await f.text());
      if(id!==ticket.current)return;
      setReport(checked);setNotice('Report checksums and linked event summary verified. Not a signed identity or proof of prompt compliance.');
    }catch(error){if(id===ticket.current)setNotice('Report refused: '+error.message);}
    finally{if(id===ticket.current)setBusy(false);}
  }
  const s=report?.status,p=s?.project?.body;
  const next=s?.pending?.body?.payload??s?.next_preview;
  return <section className="panel scene-notebook" aria-label="Scene notebook">
    <div className="sectionHead"><div><h2>Scene notebook</h2><p>Read the durable local scene journal and next prompt proposal. Nothing is uploaded, saved in browser storage, executed or dispatched.</p></div><span className="badge">R07 · REPORT ONLY</span></div>
    <label className="field">Open scene report<input type="file" accept=".json,application/json" onChange={select}/></label>
    <p role="status" aria-label="Scene report status">{notice}</p>
    <button disabled={!report&&!busy} onClick={()=>{ticket.current++;setReport(null);setBusy(false);setNotice('Scene report released. Original files unchanged.');}}>Release scene report</button>
    {s&&<div className="scene-report">
      <h3>{p.title}</h3><p>{p.intent}<br/>Style: {p.style}</p>
      <div className="fallback-metrics"><span>RECORDED <b>{s.recorded_scenes}</b></span><span>REMAINING <b>{s.remaining_beats}</b></span><span>ABANDONED <b>{s.abandoned}</b></span></div>
      <p className="digest">Journal head <code>{s.head}</code></p>
      <ol>{p.beats.map((beat,i)=><li key={i}><strong>{i<s.recorded_scenes?'RECORDED':i===s.recorded_scenes&&s.pending?'PROPOSED':'PLANNED'}:</strong> {beat}{s.scenes[i]&&<div className="digest">End anchor <code>{s.scenes[i].payload.anchors.last.sha256}</code></div>}</li>)}</ol>
      {report.preview&&<div><h3>Latest visual anchor preview</h3><canvas ref={canvas} width="64" height="36" aria-label="Scene end anchor preview"/><p>Local downsampled RGB preview; its checksum is verified, original anchor remains in the local ledger.</p></div>}
      {next&&<div><h3>{s.pending?'Pending scene proposal':'Next prompt preview (not recorded)'}</h3><pre aria-label="Scene prompt proposal">{next.prompt}</pre><p>Seed {next.seed} · Target {next.seconds}s · No dispatch authority. Source clip correspondence not automatically verified.</p></div>}
      {!next&&<p>No further authored beat is ready. No automatic generation.</p>}
    </div>}
  </section>;
}
