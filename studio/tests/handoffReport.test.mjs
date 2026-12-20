import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {canonical} from '../src/sceneReport.mjs';
import {verifyHandoffReport} from '../src/handoffReport.mjs';
const envelope=body=>({body,sha256:createHash('sha256').update(canonical(body)).digest('hex')});
const offer=()=>({schema:'phimotion.peer-offer.v1',offer_id:'a'.repeat(32),coordinator:'office',target_peer:'wave',
  request:{schema:'phimotion.segment-request.v1',adapter:'mock-rgb-v1',authority:'none',seconds:3,seed:369,width:64,height:36,fps:12},
  deadline_ms:15000,issued_unix_ns:'1790000000000000000',expires_unix_ns:'1790000120000000000',authority:'none',transport:'manual-offline'});
const result=()=>({schema:'phimotion.peer-result.v1',offer_id:'a'.repeat(32),offer_sha256:envelope(offer()).sha256,
  peer:'wave',guardian_job:'b'.repeat(32),guardian_mission_sha256:'c'.repeat(64),terminal_event_sha256:'d'.repeat(64),
  reported_state:'REVIEW_READY',reported_finished_unix_ns:'1790000010000000000',timely_reported:true,output_receipt_sha256:'e'.repeat(64),authority:'none',authenticated_peer:false});
const review=()=>({schema:'phimotion.handoff-review.v1',offer_sha256:result().offer_sha256,result:envelope(result()),
  state:'REVIEW_READY_UNAUTHENTICATED',output_bytes_independently_verified:true,peer_execution_authenticated:false,authority:'none'});
test('portable offer retains full precision and review remains unauthenticated',async()=>{
  assert.equal((await verifyHandoffReport(canonical(envelope(offer())))).body.expires_unix_ns,offer().expires_unix_ns);
  assert.equal((await verifyHandoffReport(canonical(envelope(result())))).body.authenticated_peer,false);
  assert.equal((await verifyHandoffReport(canonical(envelope(review())))).body.state,'REVIEW_READY_UNAUTHENTICATED');
});
test('rehashed authority, wrong lease or result lineage cannot become accepted',async()=>{
  for(const mutate of [b=>b.authority='execute',b=>b.request.adapter='cuda',b=>b.expires_unix_ns='1790000999000000000',b=>b.target_peer=b.coordinator]){
    const b=offer();mutate(b);await assert.rejects(verifyHandoffReport(canonical(envelope(b))));
  }
  for(const mutate of [b=>b.peer_execution_authenticated=true,b=>b.offer_sha256='f'.repeat(64),b=>b.output_bytes_independently_verified=false,b=>{b.result.body.authenticated_peer=true;b.result=envelope(b.result.body)}]){
    const b=review();mutate(b);await assert.rejects(verifyHandoffReport(canonical(envelope(b))));
  }
});
