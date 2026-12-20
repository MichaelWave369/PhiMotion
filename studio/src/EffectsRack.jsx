import React,{useEffect,useRef,useState} from 'react';
import {defaults,FX_WIDTH,FX_HEIGHT,FX_FPS,smoothLevel} from './fx.mjs';
import {makeCpu,makeGl} from './fxRenderer.mjs';
import {LocalAudio,SILENCE} from './fxAudio.mjs';

export function EffectsRack({cinemaSource,cinemaPlaying,syntheticSource,syntheticPlaying}){
  const [enabled,setEnabled]=useState(false),[mode,setMode]=useState('auto'),[source,setSource]=useState('cinema');
  const [settings,setSettings]=useState({...defaults}),[backend,setBackend]=useState('Inactive');
  const [stats,setStats]=useState({frames:0,levels:SILENCE,level:0}),[audioName,setAudioName]=useState('');
  const [audioState,setAudioState]=useState('No audio selected'),[audioPlaying,setAudioPlaying]=useState(false),[audioPending,setAudioPending]=useState(false);
  const audio=useRef(null),glCanvas=useRef(null),cpuCanvas=useRef(null),live=useRef(null);
  live.current={source,settings,cinemaSource,cinemaPlaying,syntheticSource,syntheticPlaying};
  function releaseAudio(){
    const a=audio.current;audio.current=null;a?.dispose();setAudioName('');setAudioPlaying(false);setAudioPending(false);setAudioState('No audio selected');
  }
  useEffect(()=>()=>{audio.current?.dispose();audio.current=null;},[]);
  async function selectAudio(e){
    const file=e.target.files?.[0];e.target.value='';if(!file)return;
    releaseAudio();
    try{
      const a=new LocalAudio(file);audio.current=a;setAudioName(file.name);setAudioState('Ready: press Play local audio');
      a.media.addEventListener('ended',()=>{if(audio.current===a){setAudioPlaying(false);setAudioState('Audio ended');}});
      a.media.addEventListener('error',()=>{if(audio.current===a){a.pause();setAudioPlaying(false);setAudioState('Browser could not decode this audio');}});
    }catch(err){setAudioState(err.message);}
  }
  async function playAudio(){
    const a=audio.current;if(!a||audioPending)return;
    setAudioPending(true);
    try{
      if(await a.play()&&audio.current===a){setAudioPlaying(true);setAudioState('Playing local audio and analysing spectrum');}
    }catch(err){if(audio.current===a){a.pause();setAudioPlaying(false);setAudioState('Audio refused: '+err.message);}}
    finally{if(audio.current===a)setAudioPending(false);}
  }
  function pauseAudio(){audio.current?.pause();setAudioPlaying(false);setAudioState('Audio paused');}
  useEffect(()=>{
    if(!enabled)return;
    let renderer=null,token=null,disposed=false,last=0,lastUI=0,level=0,frames=0,previousSource=null,lastElement=null;
    const input=document.createElement('canvas');input.width=FX_WIDTH;input.height=FX_HEIGHT;
    const ctx=input.getContext('2d',{alpha:false,willReadFrequently:true});
    const chooseCpu=(reason)=>{
      renderer?.dispose();renderer=null;
      try{renderer=makeCpu(cpuCanvas.current);setBackend('CPU Canvas 2D'+(reason?' · '+reason:''));}
      catch{setBackend('Renderer unavailable');}
    };
    if(mode==='cpu')chooseCpu('selected');
    else{
      try{renderer=makeGl(glCanvas.current);setBackend(renderer.kind);}
      catch{chooseCpu('WebGL2 unavailable');}
    }
    const onLost=e=>{e.preventDefault();if(!disposed&&renderer?.kind==='WebGL2 shader')chooseCpu('WebGL2 context lost');};
    const glNode=glCanvas.current;glNode.addEventListener('webglcontextlost',onLost);
    function tick(now){
      if(disposed)return;
      token=requestAnimationFrame(tick);
      if(now-last<1000/FX_FPS)return;
      last=now;const l=live.current;
      const el=l.source==='synthetic'?l.syntheticSource.current:l.cinemaSource();
      const playing=l.source==='synthetic'?l.syntheticPlaying:l.cinemaPlaying;
      const levels=audio.current?.sample()??SILENCE;
      level=smoothLevel(level,levels.rms);
      if(l.source!==previousSource||(!el&&lastElement)){
        renderer?.reset();previousSource=l.source;
      }
      lastElement=el;
      if(renderer&&ctx&&playing&&el&&(!(el instanceof HTMLVideoElement)||el.readyState>=2)){
        try{
          ctx.drawImage(el,0,0,FX_WIDTH,FX_HEIGHT);
          const pixels=ctx.getImageData(0,0,FX_WIDTH,FX_HEIGHT).data;
          try{renderer.render(pixels,l.settings,level);}
          catch(err){
            if(renderer.kind!=='WebGL2 shader')throw err;
            chooseCpu('WebGL2 render failed');renderer?.render(pixels,l.settings,level);
          }
          frames++;
        }catch{renderer?.dispose();renderer=null;setBackend('Source frame or renderer refused');}
      }
      if(now-lastUI>=125){lastUI=now;setStats({frames,levels,level});}
    }
    if(ctx)token=requestAnimationFrame(tick);else setBackend('Source sampling unavailable');
    return ()=>{disposed=true;cancelAnimationFrame(token);glNode.removeEventListener('webglcontextlost',onLost);renderer?.dispose();};
  },[enabled,mode]);
  function toggle(){
    if(enabled){setEnabled(false);releaseAudio();setBackend('Inactive');setStats({frames:0,levels:SILENCE,level:0});}
    else{setEnabled(true);setStats({frames:0,levels:SILENCE,level:0});}
  }
  const slider=(label,key)=> <label className="field">{label} · {settings[key]}%<input aria-label={label} type="range" min="0" max="100" step="5" value={settings[key]} onChange={e=>setSettings(s=>({...s,[key]:Number(e.target.value)}))}/></label>;
  return <section className="effect-rack" aria-label="Visual effects rack">
    <div className="sectionHead"><div><h3>ΦMotion visual effects</h3><p>Preview-only mirrored geometry, spectral color and liquid feedback. Original clips, timings and evidence remain untouched.</p></div><span className="badge">R09 · LOCAL FX</span></div>
    <button className="accent" onClick={toggle}>{enabled?'Stop effects and audio':'Enable visual effects'}</button>
    {enabled&&<>
      <div className="fx-monitor">
        <canvas ref={glCanvas} width={FX_WIDTH} height={FX_HEIGHT} hidden={!backend.startsWith('WebGL2')} aria-label="WebGL effects output"/>
        <canvas ref={cpuCanvas} width={FX_WIDTH} height={FX_HEIGHT} hidden={!backend.startsWith('CPU')} aria-label="CPU effects output"/>
      </div>
      <p role="status" aria-label="Effects renderer">{backend}</p>
      <p className="fx-note">WebGPU interface: {globalThis.navigator?.gpu?'exposed, not initialized':'not exposed'}. WebGL2 shader success does not prove physical GPU execution.</p>
      <div className="transition-options">
        <label className="field">Effects source<select aria-label="Effects source" value={source} onChange={e=>setSource(e.target.value)}><option value="cinema">Continuous cinema</option><option value="synthetic">Synthetic preview</option></select></label>
        <label className="field">Effects backend<select aria-label="Effects backend" value={mode} onChange={e=>setMode(e.target.value)}><option value="auto">Automatic WebGL2 / CPU fallback</option><option value="cpu">CPU Canvas 2D</option></select></label>
        <label className="field">Symmetry<select aria-label="Effect symmetry" value={settings.symmetry} onChange={e=>setSettings(s=>({...s,symmetry:Number(e.target.value)}))}><option value="1">None</option><option value="2">Double mirror</option><option value="4">Quad mirror</option></select></label>
      </div>
      <div className="transition-options">{slider('Color shift','color')}{slider('Trail persistence','trail')}{slider('Audio reactivity','reactivity')}</div>
      <div className="fallback-metrics" aria-label="Effects metrics"><span>RENDERED <b data-testid="fx-frames">{stats.frames}</b></span><span>AUDIO REACTION <b data-testid="fx-drive">{stats.level}%</b></span></div>
      <label className="field">Choose local audio<input type="file" accept=".wav,.mp3,.ogg,.m4a,.flac,.aac,.webm,audio/*" onChange={selectAudio}/></label>
      <div className="controls"><button onClick={playAudio} disabled={!audioName||audioPlaying||audioPending}>Play local audio</button><button onClick={pauseAudio} disabled={!audioPlaying}>Pause local audio</button><button onClick={releaseAudio} disabled={!audioName}>Release local audio</button></div>
      <p role="status" aria-label="Local audio status">{audioName&&audioName+' · '}{audioState}</p>
      <div className="fx-bands" aria-label="Audio spectrum">{['rms','bass','mid','treble'].map(k=><label key={k}>{k.toUpperCase()} <meter min="0" max="100" value={stats.levels[k]} aria-label={'Audio '+k}/><b>{stats.levels[k]}%</b></label>)}</div>
      <p>Explicit local-file audio only. No microphone, screen/system audio, upload or storage. Audio plays separately from muted cinema; the effects image freezes when its selected source pauses. Cinema fallback is sampled until the incoming clip takes over.</p>
    </>}
  </section>;
}
