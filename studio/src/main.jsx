import React, {useEffect,useRef,useState} from 'react';
import {createRoot} from 'react-dom/client';
import {Playback,FPS} from './engine.mjs';
import './style.css';
import {MediaPreview} from './MediaPreview.jsx';
import {MediaCinema} from './MediaCinema.jsx';
import {SceneNotebook} from './SceneNotebook.jsx';
import {RouteNotebook} from './RouteNotebook.jsx';
import {EcosystemDesk} from './EcosystemDesk.jsx';

function Studio(){
  const playback=useRef(null);
  if(playback.current===null) playback.current=new Playback();
  const canvas=useRef(null);
  const [view,setView]=useState(()=>playback.current.snapshot());
  const [seconds,setSeconds]=useState('3');
  const [seed,setSeed]=useState('369');
  const [notice,setNotice]=useState('Queue a synthetic segment to begin.');
  const [inputError,setInputError]=useState('');
  const lastDraw=useRef(null);
  const draw=(s)=>{
    const c=canvas.current; if(!c)return;
    const key=s.current ? `${s.current.id}:${s.frame}:${s.source}:${s.fallbackPhase}` : 'empty';
    if(lastDraw.current===key)return;
    lastDraw.current=key;
    const ctx=c.getContext('2d',{alpha:false});
    if(!s.current){c.width=64;c.height=36;ctx.fillStyle='#020717';ctx.fillRect(0,0,c.width,c.height);return;}
    c.width=s.current.width;c.height=s.current.height;
    const rgb=playback.current.pixels();
    const image=ctx.createImageData(c.width,c.height);
    for(let i=0,j=0;i<rgb.length;i+=3,j+=4){image.data[j]=rgb[i];image.data[j+1]=rgb[i+1];image.data[j+2]=rgb[i+2];image.data[j+3]=255;}
    ctx.putImageData(image,0,0);
  };
  useEffect(()=>{
    let token;
    const loop=()=>{
      const s=playback.current.tick(performance.now());
      // React state only changes when observable sample or lifecycle changes.
      draw(s);
      setView(old=>old.state===s.state && old.frame===s.frame && old.current?.id===s.current?.id && old.completed===s.completed && old.source===s.source && old.fallbackPhase===s.fallbackPhase && old.fallbackSamples===s.fallbackSamples && old.skippedSamples===s.skippedSamples ? old:s);
      token=requestAnimationFrame(loop);
    };
    token=requestAnimationFrame(loop);
    return ()=>cancelAnimationFrame(token);
  },[]);
  function sync(){const s=playback.current.snapshot();draw(s);setView(s);}
  function add(){
    try{
      if(!/^\d+$/.test(seed))throw new RangeError('Enter an integer seed from 0 to 4294967295.');
      playback.current.enqueue({seconds:Number(seconds),seed:Number(seed)},performance.now());
      setInputError('');setNotice('Segment queued. Frames are procedural RGB, not AI video.');sync();
    }catch(e){setInputError(e.message);}
  }
  function play(){if(playback.current.play(performance.now()))setNotice('Playing local synthetic frame buffer.');sync();}
  function pause(){playback.current.pause(performance.now());setNotice('Paused. Your queued segments are retained.');sync();}
  const occupied=Number(!!view.current)+view.queued.length;
  return <main>
    <header><div><span className="eyebrow">PHI369 LABS · OPERATION INFINITE CINEMA</span><h1>ΦMotion <small>Studio</small></h1><p>Generate a rhythm of frames. Keep the next scene ready.</p></div><span className="badge">R10 · ECOSYSTEM · LOCAL ONLY</span></header>
    <section className="grid">
      <article className="panel screen"><div className="sectionHead"><h2>Preview monitor</h2><span className={'state '+(view.fallbackActive&&view.state==='playing'?'fallback':view.state)}>{view.fallbackActive && view.state==='playing'?'FALLBACK':view.state.toUpperCase()}</span></div>
        <div className="monitor"><canvas ref={canvas} width="64" height="36" aria-label="Synthetic RGB frame preview"/>{!view.current&&<div className="overlay">NO SEGMENT · ADD A LOCAL SYNTHETIC CLIP</div>}</div>
        <div className="timeline"><span style={{width:`${view.current?100*(view.frame+1)/view.current.count:0}%`}}/></div>
        <div className="metrics"><span>FRAME <b>{view.current?view.frame+1:0}/{view.current?.count??0}</b></span><span>PTS <b>{view.playbackSeconds.toFixed(3)} s</b></span><span>FPS <b>{FPS} target</b></span><span>STARVATIONS <b>{view.underruns}</b></span></div>
        <div className="controls"><button className="accent" aria-label="Play" disabled={!view.current||view.state==='playing'||view.state==='held'} onClick={play}>▶ Play</button><button aria-label="Pause" disabled={view.state!=='playing'} onClick={pause}>Ⅱ Pause</button><label className="check"><input type="checkbox" checked={view.loop} onChange={e=>{playback.current.setLoop(e.target.checked,performance.now());sync();}}/> Loop last segment</label><label className="check"><input type="checkbox" checked={view.fallbackEnabled} onChange={e=>{playback.current.setFallback(e.target.checked,performance.now());sync();}}/> Continuous procedural fallback</label></div>
        <div className="fallback-metrics" aria-label="Continuous playback metrics"><span>FALLBACK <b>{view.fallbackSeconds.toFixed(2)} s</b></span><span>RECOVERIES <b>{view.recoveries}</b></span><span>CLOCK SKIPS <b>{view.skippedSamples}</b></span></div>
        <p role="status">{view.state==='held'?'Buffer exhausted. Last frame held; add a segment, then press Play.':view.fallbackActive?'Procedural fallback from the last synthetic frame. The next queued clip resumes automatically.':notice}</p>
      </article>
      <aside className="panel"><h2>Segment Foundry</h2><p>R00 compatible periodic color field. No image upload, video model or encoder.</p>
        <div className="field"><label htmlFor="duration">Segment duration</label><select id="duration" value={seconds} onChange={e=>setSeconds(e.target.value)}><option value="3">3 seconds · 36 frames</option><option value="6">6 seconds · 72 frames</option></select></div>
        <div className="field"><label htmlFor="seed">Deterministic seed</label><input id="seed" inputMode="numeric" value={seed} onChange={e=>setSeed(e.target.value)}/></div>
        <button className="accent full" disabled={occupied===view.capacity&&view.state!=='held'} onClick={add}>＋ Enqueue synthetic segment</button>
        {inputError&&<p role="alert">{inputError}</p>}
        <h2>Rolling buffer <small>{occupied}/{view.capacity}</small></h2>
        <div className="slots">{Array.from({length:view.capacity},(_,i)=>{const s=[view.current,...view.queued].filter(Boolean)[i];return <div key={i} className={'slot '+(i===0&&s?'active':'')}><span>{s?i===0?'CURRENT':'QUEUED':'EMPTY'}</span><strong>{s?`Segment ${s.id} · ${s.seconds}s`:'—'}</strong><small>{s?`seed ${s.seed}`:'buffer slot'}</small></div>;})}</div>
        <p>Upcoming: {view.queuedSeconds}s · completed boundaries: {view.completed}</p>
        <button disabled={!view.current} onClick={()=>{playback.current.clear();setInputError('');setNotice('Buffer cleared. No files were changed.');sync();}}>Clear in-memory buffer</button>
      </aside>
    </section>
    <MediaCinema syntheticSource={canvas} syntheticPlaying={view.state==="playing"}/>
    <SceneNotebook/>
    <RouteNotebook/>
    <EcosystemDesk/>
    <MediaPreview/>
    <footer><b>R05 evidence boundary:</b> Actual browser playback of explicitly chosen local MP4s and synthetic canvas frames. Fallback is a procedural lighting wave, not AI generation. Native decoder readiness can delay transitions; clock skips are not physical display measurements. No model dispatch, persistence, uploads or hardware qualification.</footer>
  </main>;
}
createRoot(document.getElementById('root')).render(<Studio/>);
