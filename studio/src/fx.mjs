// R09 bounded source-frame effects; no inference, audio capture, or network.
export const FX_WIDTH=320,FX_HEIGHT=180,FX_FPS=24;
export const defaults=Object.freeze({symmetry:1,color:35,trail:30,reactivity:50});
const bounded=(n,lo,hi)=>Number.isInteger(n)&&n>=lo&&n<=hi;
export function fxSettings(s){
  if(!s||![1,2,4].includes(s.symmetry)||!['color','trail','reactivity'].every(k=>bounded(s[k],0,100)))
    throw new RangeError('Invalid effect controls');
  return {symmetry:s.symmetry,color:s.color,trail:s.trail,reactivity:s.reactivity};
}
export function effectParameters(settings,level){
  const s=fxSettings(settings);
  if(!bounded(level,0,100))throw new RangeError('Invalid audio level');
  return {symmetry:s.symmetry,tint:Math.min(100,s.color+Math.floor(level*s.reactivity/100)),
    trail:s.trail,gain:100+Math.floor(level*s.reactivity/500)};
}
function dimensions(w,h){
  if(!bounded(w,1,FX_WIDTH)||!bounded(h,1,FX_HEIGHT))throw new RangeError('Effect frame outside bound');
}
export function cpuEffects(input,prior,w,h,settings,level=0){
  dimensions(w,h);const n=w*h*4;
  if(!(input instanceof Uint8Array||input instanceof Uint8ClampedArray)||input.length!==n||
     (prior!==null&&(!(prior instanceof Uint8Array||prior instanceof Uint8ClampedArray)||prior.length!==n)))throw new RangeError('Invalid RGBA frame');
  const p=effectParameters(settings,level),out=new Uint8ClampedArray(n);
  for(let y=0;y<h;y++)for(let x=0;x<w;x++){
    const sx=p.symmetry>=2?Math.min(x,w-1-x):x;
    const sy=p.symmetry===4?Math.min(y,h-1-y):y;
    const i=4*(y*w+x),j=4*(sy*w+sx);
    for(let k=0;k<3;k++){
      const mixed=Math.floor((input[j+k]*(100-p.tint)+input[j+(k+1)%3]*p.tint+50)/100);
      const boosted=Math.min(255,Math.floor((mixed*p.gain+50)/100));
      out[i+k]=prior===null?boosted:Math.floor((boosted*(100-p.trail)+prior[i+k]*p.trail+50)/100);
    }
    out[i+3]=255;
  }
  return out;
}
export function audioLevels(time,freq,sampleRate){
  if(!(time instanceof Uint8Array)||!(freq instanceof Uint8Array)||time.length!==2*freq.length||!bounded(time.length,32,2048)||!bounded(sampleRate,8000,192000))
    throw new RangeError('Invalid analyser sample');
  let square=0;for(const x of time)square+=((x-128)/128)**2;
  const rms=Math.min(100,Math.round(Math.sqrt(square/time.length)*100));
  const bands=[[20,250],[250,2000],[2000,8000]].map(([lo,hi])=>{
    let count=0,sum=0;
    for(let i=1;i<freq.length;i++){const hz=i*sampleRate/time.length;if(hz>=lo&&hz<hi){sum+=freq[i];count++;}}
    return count?Math.round(sum*100/(255*count)):0;
  });
  return {rms,bass:bands[0],mid:bands[1],treble:bands[2]};
}
export function smoothLevel(previous,target){
  if(!bounded(previous,0,100)||!bounded(target,0,100))throw new RangeError('Invalid level');
  const delta=target-previous;
  return previous+Math.sign(delta)*Math.min(Math.abs(delta),Math.max(1,Math.ceil(Math.abs(delta)/5)),8);
}
