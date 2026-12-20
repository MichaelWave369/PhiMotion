import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {Playback,request,rgbFrame,ppmFrame,FRAME_MS,CAPACITY} from '../src/engine.mjs';

test('bounds and unsigned seed',()=>{
  for (const s of [{seconds:4},{seed:-1},{seed:1.5},{seed:2**32},{width:0},{height:129}]) assert.throws(()=>request(s));
  assert.equal(request({seconds:6,seed:0xffffffff}).count,72);
});
test('periodic exact RGB and different seeds',()=>{
  const r=request({seconds:3,seed:369,width:8,height:8});
  assert.equal(rgbFrame(r,0).length,192);
  assert.deepEqual(rgbFrame(r,0),rgbFrame(r,36));
  assert.notDeepEqual(rgbFrame(r,0),rgbFrame(r,1));
  assert.notDeepEqual(rgbFrame(r,0),rgbFrame({...r,seed:370},0));
});
test('cross-runtime PPM pin from Python R00 generated fixture',()=>{
  const expected=JSON.parse(readFileSync(new URL('./python-frame-pins.json',import.meta.url),'utf8'));
  for(const x of expected) assert.equal(createHash('sha256').update(ppmFrame(request(x.request),x.index)).digest('hex'),x.sha256);
});
test('empty and exact 3/6 s transition',()=>{
  const b=new Playback();
  assert.equal(b.play(0),false);
  b.enqueue({seconds:3});b.enqueue({seconds:6});b.play(0);
  assert.equal(b.tick(1000).frame,12);
  assert.equal(b.tick(2999).frame,35);
  const s=b.tick(3000);assert.equal(s.current.seconds,6);assert.equal(s.frame,0);assert.equal(s.completed,1);
  const end=b.tick(9000);assert.equal(end.state,'held');assert.equal(end.frame,71);assert.equal(end.underruns,1);
});
test('pause preserves subframe remainder and excludes sleeping time',()=>{
  const b=new Playback();b.enqueue({seconds:3});b.play(0);b.pause(40);
  assert.equal(b.tick(9000).frame,0);
  b.play(10000);assert.equal(b.tick(10043).frame,0);assert.equal(b.tick(10044).frame,1);
});
test('bounded buffer and admission before advancing id',()=>{
  const b=new Playback();for(let i=0;i<CAPACITY;i++)assert.equal(b.enqueue({seed:i}),i+1);
  assert.throws(()=>b.enqueue({seed:10}));
  assert.equal(b.snapshot().queued.length,2);
  b.play(0);b.tick(3000);assert.equal(b.enqueue({seconds:6}),4);
});
test('underrun holds pixels and rebuffer does not accumulate time debt',()=>{
  const b=new Playback();b.enqueue({seconds:3});b.play(0);b.tick(9000);
  const held=b.pixels();assert.deepEqual(b.tick(12345).state,'held');assert.deepEqual(b.pixels(),held);
  assert.equal(b.play(15000),false);b.enqueue({seconds:6,seed:100});
  assert.equal(b.snapshot().state,'paused');assert.equal(b.play(20000),true);assert.equal(b.tick(21000).frame,12);
});
test('loop exact boundaries and queued segment priority',()=>{
  const b=new Playback();b.enqueue({seconds:3});b.setLoop(true);b.play(0);
  assert.equal(b.tick(3000).frame,0);assert.equal(b.tick(123000).frame,0);
  b.enqueue({seconds:6});assert.equal(b.tick(126000).current.seconds,6);assert.equal(b.snapshot().frame,0);
});
test('pixels and metadata cannot mutate retained buffer',()=>{
  const b=new Playback();b.enqueue({});const before=b.pixels();const copy=b.pixels();copy[0]^=255;
  b.snapshot().current.width=8;assert.deepEqual(b.pixels(),before);assert.equal(b.snapshot().current.width,64);
});
test('clock refusal and explicit clear',()=>{
  const b=new Playback();b.enqueue({});b.play(20);assert.throws(()=>b.tick(10));
  b.clear();assert.equal(b.snapshot().state,'empty');assert.equal(b.pixels(),null);
});
