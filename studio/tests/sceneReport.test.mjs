import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {canonical,verifySceneReport} from '../src/sceneReport.mjs';
const h=x=>createHash('sha256').update(x).digest('hex');
const env=body=>({body,sha256:h(canonical(body))});
function fixture(){
  const project=env({schema:'phimotion.scene-project.v1',id:'a'.repeat(32),title:'Φ Voyage',intent:'Explore',style:'Warm',beats:['Approach','Arrive'],authority:'none'});
  const plan=env({schema:'phimotion.scene-event.v1',seq:1,previous:project.sha256,project_sha256:project.sha256,kind:'PLAN',utc:'fixture',payload:{authority:'none',state:'PROPOSAL_ONLY',ordinal:1,beat:'Approach',seconds:3,seed:5,prior_anchor_sha256:null,prior_scene_event_sha256:null,prompt:'First scene\nApproach'}});
  const anchor=h('anchor');
  const record=env({schema:'phimotion.scene-event.v1',seq:2,previous:plan.sha256,project_sha256:project.sha256,kind:'RECORD',utc:'fixture',payload:{plan_sha256:plan.sha256,ordinal:1,clip:{clip_sha256:h('clip'),receipt_sha256:h('receipt'),observed:{seconds:3}},anchors:{first:{sha256:anchor},last:{sha256:anchor}},semantic_match_verified:false}});
  const pending=env({schema:'phimotion.scene-event.v1',seq:3,previous:record.sha256,project_sha256:project.sha256,kind:'PLAN',utc:'fixture',payload:{authority:'none',state:'PROPOSAL_ONLY',ordinal:2,beat:'Arrive',seconds:6,seed:7,prior_anchor_sha256:anchor,prior_scene_event_sha256:record.sha256,prompt:'Continue from anchor'}});
  const preview=Buffer.alloc(64*36*3,9);
  const status={schema:'phimotion.scene-status.v1',project,head:pending.sha256,recorded_scenes:1,remaining_beats:1,abandoned:0,pending,scenes:[{sha256:record.sha256,payload:record.body.payload}],next_preview:null,authority:'none',model_inference:false};
  return {schema:'phimotion.scene-report.v1',status,events:[plan,record,pending],preview:{source_anchor_sha256:anchor,width:64,height:36,sha256:h(preview),rgb_base64:preview.toString('base64')},authority:'none'};
}
test('portable canonical unicode matches ASCII JSON convention',()=>{
  assert.equal(canonical({z:'Φ😀',a:1}),'{"a":1,"z":"\\u03a6\\ud83d\\ude00"}\n');
});
test('verified report retains actual linked proposal and optional preview',async()=>{
  const result=await verifySceneReport(canonical(env(fixture())));
  assert.equal(result.status.recorded_scenes,1);assert.equal(result.status.pending.body.payload.ordinal,2);
  assert.deepEqual(result.preview,new Uint8Array(6912).fill(9));
});
test('refuses checksummed altered summary, preview and chain',async()=>{
  for(const mutate of [b=>{b.status.recorded_scenes=0;},b=>{b.preview.sha256=h('other');},
                       b=>{b.events[2].body.previous='0'.repeat(64);},
                       b=>{b.status.authority='dispatch';}]){
    const b=fixture();mutate(b);
    await assert.rejects(verifySceneReport(canonical(env(b))));
  }
});
test('noncanonical, duplicate fields and invalid outer digest refuse',async()=>{
  const e=env(fixture());
  await assert.rejects(verifySceneReport(JSON.stringify(e)));
  await assert.rejects(verifySceneReport(canonical({...e,sha256:'0'.repeat(64)})));
  await assert.rejects(verifySceneReport(canonical(e).replace('{"body":','{"body":null,"body":')));
});
