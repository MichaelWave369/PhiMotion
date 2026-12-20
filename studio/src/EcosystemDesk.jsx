import React,{useRef,useState,useEffect} from 'react';
import {verifyHandoffReport} from './handoffReport.mjs';
const projects=[
  ['PhiStream','Offline synthetic peer rehearsal only'],
  ['PhiTrip','Local MP4 intake'],
  ['MoreBounceLabs','Local audio intake — no Suno catalog access'],
  ['PhiMadaPrime','Proposed portable review handoff'],
  ['SuperPhiVessel','Proposed portable review handoff']
];
export function EcosystemDesk(){
  const [record,setRecord]=useState(null),[notice,setNotice]=useState('Select an exported local offer, result or review receipt.');
  const seq=useRef(0);
  useEffect(()=>()=>{seq.current++},[]);
  async function choose(e){
    const f=e.target.files?.[0];e.target.value='';if(!f)return;
    const ticket=++seq.current;setRecord(null);
    try{
      if(f.size>65536)throw Error('Packet exceeds 64 KiB');
      const r=await verifyHandoffReport(await f.text());
      if(ticket===seq.current){setRecord(r);setNotice('Packet checksum and scope verified. Historical and unauthenticated; no execution authority.');}
    }catch(err){if(ticket===seq.current)setNotice('Packet refused: '+err.message);}
  }
  const b=record?.body;
  return <section className="panel scene-notebook" aria-label="Ecosystem desk">
    <div className="sectionHead"><div><h2>Φ Ecosystem desk</h2><p>Manual portable handoffs and local media interoperability. No connected remote participant.</p></div><span className="badge">R10 · REVIEW ONLY</span></div>
    <ul>{projects.map(([project,status])=><li key={project}><b>{project}</b> · {status}</li>)}</ul>
    <label className="field">Open handoff packet<input type="file" accept=".json,application/json" onChange={choose}/></label>
    <p role="status" aria-label="Handoff packet status">{notice}</p>
    <button onClick={()=>{seq.current++;setRecord(null);setNotice('Packet released.')}}>Release handoff packet</button>
    {b&&<div className="scene-report"><h3>{b.state??b.reported_state??'OFFER · PROPOSAL ONLY'}</h3>
      {b.request&&<p>{b.coordinator} → {b.target_peer} · {b.request.seconds}s synthetic RGB · {b.deadline_ms}ms deadline</p>}
      <p className="digest">Packet checksum <code>{record.sha256}</code></p>
      {b.output_bytes_independently_verified===true&&<p>Reported coordinator byte verification. The original output bytes and peer identity are not independently verified by this browser.</p>}
      <p>Authority: NONE · Remote dispatch: OFF</p></div>}
  </section>;
}
