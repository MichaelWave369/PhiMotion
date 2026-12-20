import test from 'node:test';
import assert from 'node:assert/strict';
import {cpuEffects,effectParameters,defaults,audioLevels,smoothLevel} from '../src/fx.mjs';
import {validAudio,MAX_AUDIO_BYTES} from '../src/fxAudio.mjs';
const rgba=(...rgb)=>new Uint8Array(rgb.flatMap(x=>[...x,255]));
const flat={symmetry:1,color:0,trail:0,reactivity:0};
test('neutral effects preserve pixels without mutation; double and quad mirror exact',()=>{
  const source=rgba([10,20,30],[77,88,99],[40,50,60],[100,110,120]);
  const copy=source.slice();
  assert.deepEqual([...cpuEffects(source,null,2,2,flat)],[...source]);
  assert.deepEqual([...cpuEffects(source,null,2,2,{...flat,symmetry:2})],[...rgba([10,20,30],[10,20,30],[40,50,60],[40,50,60])]);
  assert.deepEqual([...cpuEffects(source,null,2,2,{...flat,symmetry:4})],[...rgba([10,20,30],[10,20,30],[10,20,30],[10,20,30])]);
  assert.deepEqual(source,copy);
});
test('integer palette blend and feedback use prior output, audio gain bounded',()=>{
  const src=rgba([100,20,0]),prior=rgba([0,100,200]);
  assert.deepEqual([...cpuEffects(src,null,1,1,{...flat,color:50})],[60,10,50,255]);
  assert.deepEqual([...cpuEffects(src,prior,1,1,{...flat,trail:50})],[50,60,100,255]);
  assert.deepEqual(effectParameters({...flat,color:90,reactivity:100},100),{symmetry:1,tint:100,trail:0,gain:120});
  assert.deepEqual([...cpuEffects(src,null,1,1,{...flat,reactivity:100},100)],[24,0,120,255]);
});
test('audio bands distinguish silence and known bins; smoothed level bounded',()=>{
  const time=new Uint8Array(1024).fill(128),freq=new Uint8Array(512);
  assert.deepEqual(audioLevels(time,freq,48000),{rms:0,bass:0,mid:0,treble:0});
  time.fill(192);freq[2]=255;
  const a=audioLevels(time,freq,48000);
  assert.equal(a.rms,50);assert(a.bass>0);assert.equal(a.mid,0);assert.equal(a.treble,0);
  let v=0;for(let i=0;i<80;i++){const n=smoothLevel(v,100);assert(n>=v&&n-v<=8);v=n;}assert.equal(v,100);
});
test('invalid dimensions, sample shape, controls and local file bounds refuse',()=>{
  for(const s of [{...defaults,symmetry:3},{...defaults,trail:101},{...defaults,color:NaN}])assert.throws(()=>cpuEffects(rgba([1,2,3]),null,1,1,s));
  assert.throws(()=>cpuEffects(rgba([1,2,3]),null,321,1,defaults));
  assert.throws(()=>cpuEffects(rgba([1,2,3]),new Uint8Array(2),1,1,defaults));
  assert.throws(()=>audioLevels(new Uint8Array(4),new Uint8Array(2),48000));
  assert(validAudio({name:'track.WAV',size:10}));assert(!validAudio({name:'track.wav',size:MAX_AUDIO_BYTES+1}));assert(!validAudio({name:'track.exe',size:10}));
});
