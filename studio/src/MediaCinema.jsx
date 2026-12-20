import React,{useEffect,useRef,useState} from 'react';
import {LocalClipQueue,MAX_CLIP_BYTES,validMp4Prefix} from './cinema.mjs';
import {fallbackFrame,request,rgbFrame,FALLBACK_FRAMES,FRAME_MS} from './engine.mjs';

// Real local MP4 sequence. User intent remains explicit and no provider is invoked.
export function MediaCinema(){
  const queue=useRef(null);
  if(!queue.current)queue.current=new LocalClipQueue();
  const [view,setView]=useState(()=>queue.current.snapshot());
  const [notice,setNotice]=useState('Choose local 3 or 6 second exports, then press Play cinema.');
  const [playing,setPlaying]=useState(false);
  const [decodedPlaying,setDecodedPlaying]=useState(false);
  const [fallback,setFallback]=useState(false);
  const [blocked,setBlocked]=useState(false);
  const [pending,setPending]=useState(false);
  const [stats,setStats]=useState({completed:0,gaps:0,recovered:0});
  const video=useRef(null),canvas=useRef(null);
  const intent=useRef(false),ticket=useRef(0),pendingRef=useRef(false),activeFallback=useRef(false);
  const anchor=useRef(null),hasPlayed=useRef(false),elapsed=useRef(0),currentId=useRef(null);
  const sync=()=>setView(queue.current.snapshot());
  const isCurrent=id=>queue.current.current()?.id===id;
  function reset(){
    ticket.current++;pendingRef.current=false;intent.current=false;
    video.current?.pause();
    for(const item of queue.current.clear())URL.revokeObjectURL(item.url);
    activeFallback.current=false;anchor.current=null;hasPlayed.current=false;
    elapsed.current=0;currentId.current=null;
  }
  useEffect(()=>()=>reset(),[]);
  function clear(){
    reset();sync();setPending(false);setPlaying(false);setDecodedPlaying(false);setFallback(false);setBlocked(false);
    setStats({completed:0,gaps:0,recovered:0});
    setNotice('Cinema queue released. Original files unchanged.');
  }
  async function select(event){
    const file=event.target.files?.[0];event.target.value='';
    if(!file||pendingRef.current)return;
    const id=++ticket.current;pendingRef.current=true;setPending(true);
    try{
      if(file.size<12||file.size>MAX_CLIP_BYTES||!file.name.toLowerCase().endsWith('.mp4'))
        throw new RangeError('Choose a local MP4 of at most 64 MiB.');
      if(!validMp4Prefix(new Uint8Array(await file.slice(0,12).arrayBuffer())))
        throw new RangeError('File does not have the expected MP4 signature.');
      if(id!==ticket.current)return;
      const url=URL.createObjectURL(file);
      try{queue.current.add(file.name,url,file.size);}
      catch(error){URL.revokeObjectURL(url);throw error;}
      sync();
      if(!intent.current)setNotice('Local clip queued. Press Play cinema when ready.');
      else setNotice('Local clip queued for continuous playback.');
    }catch(error){if(id===ticket.current)setNotice(error.message);}
    finally{if(id===ticket.current){pendingRef.current=false;setPending(false);}}
  }
  function capture(){
    const v=video.current;
    if(!v||v.readyState<2||!v.videoWidth)return false;
    try{
      const c=document.createElement('canvas');c.width=64;c.height=36;
      const ctx=c.getContext('2d',{willReadFrequently:true});
      ctx.drawImage(v,0,0,c.width,c.height);
      const rgba=ctx.getImageData(0,0,c.width,c.height).data;
      const rgb=new Uint8Array(64*36*3);
      for(let i=0,j=0;i<rgba.length;i+=4,j+=3){rgb[j]=rgba[i];rgb[j+1]=rgba[i+1];rgb[j+2]=rgba[i+2];}
      anchor.current=rgb;return true;
    }catch{return false;}
  }
  function startFallback(){
    if(!hasPlayed.current||activeFallback.current||!intent.current)return;
    if(!anchor.current)anchor.current=rgbFrame(request(),0);
    elapsed.current=0;activeFallback.current=true;setFallback(true);
    setStats(s=>({...s,gaps:s.gaps+1}));
  }
  function finishFallback(){
    if(!activeFallback.current)return;
    activeFallback.current=false;setFallback(false);
    setStats(s=>({...s,recovered:s.recovered+1}));
  }
  function fail(id,message){
    if(!isCurrent(id))return;
    startFallback();
    intent.current=false;setPlaying(false);setDecodedPlaying(false);setBlocked(true);setNotice(message);
  }
  function attempt(id){
    if(!isCurrent(id)||!video.current||currentId.current!==id||!intent.current)return;
    const v=video.current;
    const promise=v.play();
    promise?.catch(()=>{if(intent.current&&isCurrent(id))
      fail(id,'Browser refused playback. Press Play cinema to retry or discard the blocked clip.');});
  }
  useEffect(()=>{
    const id=view.current?.id??null;
    currentId.current=id;
    if(id!==null&&intent.current)attempt(id);
  },[view.current?.id]);
  function play(){
    if(!queue.current.current()&&!hasPlayed.current)return;
    intent.current=true;setPlaying(true);setBlocked(false);
    setNotice('Continuous cinema playing; audio muted.');
    if(queue.current.current())attempt(queue.current.current().id);
    else startFallback();
  }
  function pause(){
    intent.current=false;video.current?.pause();setPlaying(false);setDecodedPlaying(false);
    setNotice('Cinema paused. Local queue and fallback phase retained.');
  }
  function ended(id){
    if(!isCurrent(id))return;
    setDecodedPlaying(false);
    if(!activeFallback.current)capture();
    startFallback();
    const item=queue.current.retire(id);
    if(!item)return;
    URL.revokeObjectURL(item.url);
    setStats(s=>({...s,completed:s.completed+1}));sync();
    setNotice(queue.current.current()?'Opening the next queued clip.':'Waiting for another local clip; procedural fallback continues while playing.');
  }
  function discard(){
    if(!blocked||!queue.current.current())return;
    const item=queue.current.retire(queue.current.current().id);
    if(item)URL.revokeObjectURL(item.url);
    setBlocked(false);sync();setNotice('Blocked clip discarded. Press Play cinema to continue.');
  }
  useEffect(()=>{
    if(!fallback)return;
    let handle,last=null,phase=-1;
    const draw=now=>{
      if(last!==null&&intent.current)elapsed.current+=Math.max(0,now-last);
      last=now;
      const next=Math.floor(elapsed.current/FRAME_MS)%FALLBACK_FRAMES;
      const c=canvas.current;
      if(c&&next!==phase){
        phase=next;
        const rgb=fallbackFrame(anchor.current??rgbFrame(request(),0),64,36,next);
        const ctx=c.getContext('2d',{alpha:false});const image=ctx.createImageData(64,36);
        for(let i=0,j=0;i<rgb.length;i+=3,j+=4){image.data[j]=rgb[i];image.data[j+1]=rgb[i+1];image.data[j+2]=rgb[i+2];image.data[j+3]=255;}
        ctx.putImageData(image,0,0);
      }
      handle=requestAnimationFrame(draw);
    };
    handle=requestAnimationFrame(draw);
    return ()=>cancelAnimationFrame(handle);
  },[fallback]);
  const clip=view.current;
  const state=blocked?'BLOCKED':fallback?(playing?'FALLBACK':'PAUSED FALLBACK'):playing?(decodedPlaying?'PLAYING':'STARTING'):clip?'READY':'EMPTY';
  return <section className="panel media-cinema" aria-label="Continuous cinema">
    <div className="sectionHead"><div><h2>Continuous cinema</h2><p>Queue local MP4s. One Play starts serial, muted playback; procedural light motion fills decode or queue gaps. No model or upload.</p></div><span className={'state '+(fallback?'fallback':'')} aria-label="Cinema state">{state}</span></div>
    <div className="cinema-monitor">
      {clip&&<video key={clip.id} ref={video} src={clip.url} muted playsInline preload="auto" aria-label="Cinema local video"
        className={fallback?'cinema-hidden':''}
        onPlaying={()=>{if(isCurrent(clip.id)&&intent.current){hasPlayed.current=true;setDecodedPlaying(true);finishFallback();setBlocked(false);setNotice('Playing local clip: '+clip.name);}}}
        onWaiting={()=>{if(isCurrent(clip.id)&&intent.current){setDecodedPlaying(false);if(hasPlayed.current&&!activeFallback.current){capture();startFallback();setNotice('Waiting for media; procedural fallback.');}}}}
        onPause={e=>{if(isCurrent(clip.id)&&intent.current&&!e.currentTarget.ended){capture();fail(clip.id,'Browser paused playback. Press Play cinema to resume.');}}}
        onEnded={()=>ended(clip.id)} onError={()=>fail(clip.id,'Browser could not decode this clip. No automatic skip; retry or discard it.')}/>}
      {fallback&&<canvas ref={canvas} width="64" height="36" aria-label="Cinema procedural fallback"/>}
      {!clip&&!fallback&&<div className="overlay">QUEUE LOCAL MP4 FILES</div>}
    </div>
    <div className="controls">
      <button className="accent" disabled={playing||(!clip&&!hasPlayed.current)} onClick={play}>Play cinema</button>
      <button disabled={!playing} onClick={pause}>Pause cinema</button>
      <button disabled={!blocked} onClick={discard}>Discard blocked clip</button>
      <button disabled={!clip&&!fallback&&!pending&&!hasPlayed.current} onClick={clear}>Release cinema queue</button>
    </div>
    <label className="field">Queue local MP4<input type="file" accept=".mp4,video/mp4" disabled={pending||view.items.length===view.capacity} onChange={select}/></label>
    <p role="status" aria-label="Cinema playback status">{notice}</p>
    <div className="fallback-metrics" aria-label="Cinema queue metrics"><span>QUEUE <b>{view.items.length}/{view.capacity}</b></span><span>COMPLETED <b>{stats.completed}</b></span><span>GAPS <b>{stats.gaps}</b></span><span>RESUMED <b>{stats.recovered}</b></span></div>
    <ol className="cinema-list">{view.items.map((item,i)=><li key={item.id}>{i===0?'Current: ':'Queued: '}{item.name}</li>)}</ol>
  </section>;
}
