// Browser overlay transitions are presentation effects, not encoded frames.
export function transitionStart(style,duration,now){
  if(!['crossfade','slide-reveal'].includes(style)||![500,1000].includes(duration)||
      !Number.isFinite(now)||now<0)throw new RangeError('Invalid cinema transition');
  return {style,duration,last:now,elapsed:0};
}
export function transitionSample(t,now,running){
  if(!Number.isFinite(now)||now<t.last||typeof running!=='boolean')throw new RangeError('Invalid transition clock');
  const elapsed=Math.min(t.duration,t.elapsed+(running?now-t.last:0));
  const p=elapsed/t.duration;
  const eased=p*p*(3-2*p);
  return {clock:{...t,last:now,elapsed},opacity:1-eased,complete:elapsed===t.duration,
    transform:t.style==='slide-reveal'?`translateX(${3*eased}%) scale(${1+0.035*eased})`:'none'};
}
