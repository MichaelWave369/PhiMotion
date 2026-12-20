import test from 'node:test';
import assert from 'node:assert/strict';
import {transitionStart,transitionSample} from '../src/transitions.mjs';
test('crossfade is bounded and exact at endpoints',()=>{
  const t=transitionStart('crossfade',1000,100);
  const a=transitionSample(t,100,true);
  assert.equal(a.opacity,1);assert.equal(a.complete,false);
  const b=transitionSample(a.clock,600,true);
  assert.equal(b.opacity,.5);assert.equal(b.transform,'none');
  const end=transitionSample(b.clock,2000,true);
  assert.equal(end.opacity,0);assert.equal(end.complete,true);
});
test('paused transition holds elapsed, then resumes without time debt',()=>{
  const s=transitionSample(transitionStart('slide-reveal',500,0),200,true);
  const paused=transitionSample(s.clock,9000,false);
  assert.equal(paused.opacity,s.opacity);assert.equal(paused.transform,s.transform);
  assert.equal(transitionSample(paused.clock,9300,true).complete,true);
});
test('transition contract rejects unsupported policy and backward time',()=>{
  for(const a of [['cut',500,0],['crossfade',300,0],['slide-reveal',500,-1]])
    assert.throws(()=>transitionStart(...a));
  assert.throws(()=>transitionSample(transitionStart('crossfade',500,10),9,true));
});
