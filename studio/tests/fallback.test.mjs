import test from 'node:test';
import assert from 'node:assert/strict';
import {Playback,request,rgbFrame,fallbackFrame,FALLBACK_FRAMES,FRAME_MS} from '../src/engine.mjs';
import {LocalClipQueue,MEDIA_CAPACITY,MAX_CLIP_BYTES,validMp4Prefix} from '../src/cinema.mjs';

test('fallback begins at exact last frame and returns to it every three seconds',()=>{
  const r=request({width:64,height:36}), anchor=rgbFrame(r,r.count-1);
  assert.deepEqual(fallbackFrame(anchor,64,36,0),anchor);
  assert.deepEqual(fallbackFrame(anchor,64,36,FALLBACK_FRAMES),anchor);
  assert.notDeepEqual(fallbackFrame(anchor,64,36,12),anchor);
  assert.deepEqual(fallbackFrame(anchor,64,36,12),fallbackFrame(anchor,64,36,48));
  const copy=fallbackFrame(anchor,64,36,0);copy[0]^=255;
  assert.notDeepEqual(copy,anchor);
  for(const i of [-1,.5,Infinity])assert.throws(()=>fallbackFrame(anchor,64,36,i));
  assert.throws(()=>fallbackFrame(anchor,8,8,0));
});

test('starvation enters fallback once without creating a queued clip',()=>{
  const b=new Playback();b.enqueue({seconds:3});b.setFallback(true);b.play(0);
  b.tick(2999);const last=b.pixels();
  let s=b.tick(3000);
  assert.equal(s.state,'playing');assert.equal(s.source,'procedural-fallback');
  assert.deepEqual(b.pixels(),last);assert.equal(s.fallbackPhase,0);
  assert.equal(s.fallbackSamples,1);assert.equal(s.fallbackEntries,1);
  s=b.tick(4000);assert.equal(s.fallbackPhase,12);assert.notDeepEqual(b.pixels(),last);
  s=b.tick(6000);assert.deepEqual(b.pixels(),last);assert.equal(s.fallbackSamples,37);
  assert.equal(s.completed,1);assert.equal(s.underruns,1);assert.equal(s.queued.length,0);
});

test('late arrival cannot backdate playback and resumes on next sample',()=>{
  const b=new Playback();b.enqueue({seed:369});b.setFallback(true);b.play(0);
  b.tick(3000);
  assert.throws(()=>b.enqueue({seed:900}));
  b.enqueue({seconds:6,seed:900},5100);
  let s=b.snapshot();assert.equal(s.source,'procedural-fallback');assert.equal(s.current.id,1);
  assert.equal(s.queued[0].id,2);assert.equal(s.fallbackSamples,26);
  s=b.tick(5166);assert.equal(s.current.id,1);
  s=b.tick(5167);assert.equal(s.current.id,2);assert.equal(s.frame,0);
  assert.equal(s.recoveries,1);assert.equal(s.fallbackSamples,26);
  assert.deepEqual(b.pixels(),rgbFrame(request({seconds:6,seed:900}),0));
  s=b.tick(11167);assert.equal(s.fallbackEntries,2);assert.equal(s.completed,2);
});

test('queued original has priority at exact boundary',()=>{
  const b=new Playback();b.setFallback(true);
  b.enqueue({seconds:3});b.enqueue({seconds:6});b.play(0);
  const s=b.tick(3000);assert.equal(s.current.id,2);assert.equal(s.frame,0);
  assert.equal(s.fallbackEntries,0);assert.equal(s.underruns,0);
});

test('paused fallback preserves phase, pixels and excludes inactive time',()=>{
  const b=new Playback();b.setFallback(true);b.enqueue({});b.play(0);
  b.tick(3500);const pixels=b.pixels();b.pause(3500);
  assert.equal(b.tick(12345).fallbackPhase,6);assert.deepEqual(b.pixels(),pixels);
  b.play(20000);assert.equal(b.tick(20000+FRAME_MS).fallbackPhase,7);
});

test('disable fallback freezes its actual frame; loop is mutually exclusive',()=>{
  const b=new Playback();b.setFallback(true);b.enqueue({});b.play(0);
  b.tick(3800);const pixels=b.pixels();
  b.setFallback(false,3800);const held=b.tick(3900);
  assert.equal(held.state,'held');assert.equal(held.source,'held-fallback');
  assert.deepEqual(b.pixels(),pixels);
  b.enqueue({seed:999},4000);assert.equal(b.snapshot().state,'paused');
  b.setLoop(true);assert.equal(b.snapshot().fallbackEnabled,false);
  b.setFallback(true);assert.equal(b.snapshot().loop,false);
});

test('clear resets metrics, phase, pixels but not chosen policy',()=>{
  const b=new Playback();b.setFallback(true);b.enqueue({});b.play(0);b.tick(5000);
  b.clear();const s=b.snapshot();
  assert.equal(s.state,'empty');assert.equal(s.source,'empty');
  assert.equal(s.fallbackSamples,0);assert.equal(s.recoveries,0);assert.equal(s.skippedSamples,0);
  assert.equal(s.fallbackEnabled,true);assert.equal(b.pixels(),null);
});

test('large clock jumps preserve bounded fallback and skip accounting',()=>{
  const b=new Playback();b.setFallback(true);b.enqueue({});b.play(0);
  const s=b.tick(3600000);
  assert.equal(s.fallbackSamples,43200-36+1);assert.equal(s.completed,1);
  assert.equal(s.fallbackEntries,1);assert.equal(s.skippedSamples,43199);
  assert.equal(s.queued.length,0);assert.equal(b.pixels().length,64*36*3);
  assert.throws(()=>b.tick(3599999));
});

test('continuous mode respects capacity and distinct ordered arrivals',()=>{
  const b=new Playback();b.setFallback(true);b.enqueue({});b.play(0);b.tick(3000);
  b.enqueue({seed:1},3100);b.enqueue({seed:2},3100);
  assert.throws(()=>b.enqueue({seed:3},3100));
  let s=b.tick(3200);assert.equal(s.current.seed,1);
  assert.equal(s.recoveries,1);assert.equal(b.enqueue({seed:3},3200),4);
});

test('native cinema queue is bounded, retires exact ID and preserves order',()=>{
  const q=new LocalClipQueue();
  const a=q.add('a.mp4','blob:a',MAX_CLIP_BYTES);
  const b=q.add('b.mp4','blob:b',12);
  const c=q.add('c.mp4','blob:c',12);
  assert.equal(q.snapshot().capacity,MEDIA_CAPACITY);
  assert.equal(q.snapshot().bytes,MAX_CLIP_BYTES+24);
  assert.throws(()=>q.add('d.mp4','blob:d',12));
  assert.equal(q.retire(b.id),null);assert.equal(q.retire(a.id),a);
  assert.equal(q.retire(a.id),null);assert.equal(q.current(),b);
  assert.deepEqual(q.clear(),[b,c]);assert.equal(q.current(),null);
});

test('native cinema refuses oversized, remote, duplicate and bad signatures',()=>{
  const q=new LocalClipQueue();
  for(const args of [['a.mp4','https://x.invalid/file.mp4',12],
                     ['a.mp4','blob:x',MAX_CLIP_BYTES+1],['a.png','blob:x',12],
                     ['a.mp4','blob:x',11]])assert.throws(()=>q.add(...args));
  q.add('a.mp4','blob:x',12);assert.throws(()=>q.add('b.mp4','blob:x',12));
  assert.equal(validMp4Prefix(Uint8Array.from([0,0,0,12,102,116,121,112,0,0,0,0])),true);
  assert.equal(validMp4Prefix(new Uint8Array(12)),false);
});
