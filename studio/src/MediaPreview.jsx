import React,{useEffect,useRef,useState} from 'react';

// Preview only. A browser load is not a verified PhiMotion receipt.
const MAX_BYTES=64*1024*1024;
export function MediaPreview(){
  const [clip,setClip]=useState(null);
  const [message,setMessage]=useState('Select a local R02 MP4 export to preview.');
  const generation=useRef(0);
  useEffect(()=>()=>{generation.current++;},[]);
  useEffect(()=>()=>{if(clip)URL.revokeObjectURL(clip.url);},[clip]);
  async function select(event){
    const file=event.target.files?.[0];event.target.value='';
    if(!file)return;
    const ticket=++generation.current;
    try {
      if(file.size<12||file.size>MAX_BYTES||!file.name.toLowerCase().endsWith('.mp4'))throw new Error('Choose an MP4 of at most 64 MiB.');
      const prefix=new Uint8Array(await file.slice(0,12).arrayBuffer());
      if(String.fromCharCode(...prefix.slice(4,8))!=='ftyp')throw new Error('File does not have the expected MP4 signature.');
      if(ticket!==generation.current)return;
      setClip({url:URL.createObjectURL(file),name:file.name});
      setMessage('Local file selected. Waiting for browser media metadata.');
    }catch(e){if(ticket===generation.current)setMessage(e.message);}
  }
  return <section className="panel media-preview" aria-label="Local MP4 preview">
    <div className="sectionHead"><div><h2>Photo export preview</h2><p>R02 procedural photo-to-video export runs in the local Python/FFmpeg CLI. Bring the resulting MP4 here. No file upload or model inference.</p></div><span className="badge">MP4 · LOCAL FILE</span></div>
    <label className="field">Choose local MP4<input type="file" accept=".mp4,video/mp4" onChange={select}/></label>
    {clip&&<div><video key={clip.url} src={clip.url} controls muted playsInline preload="metadata" aria-label="Local MP4 player"
      onLoadedMetadata={e=>{const v=e.currentTarget;setMessage(Number.isFinite(v.duration)?`Browser reports ${v.videoWidth}×${v.videoHeight} · ${v.duration.toFixed(3)} s. Verify receipt separately.`:'Media duration unavailable.');}}
      onError={()=>setMessage('Browser could not decode this video. No fallback or upload was attempted.')}/><p>{clip.name}</p></div>}
    <p role="status" aria-label="Media preview status">{message}</p>
    <button disabled={!clip} onClick={()=>{generation.current++;setClip(null);setMessage('Local preview released. Original file unchanged.');}}>Release video preview</button>
  </section>;
}
