import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {canonical} from '../src/sceneReport.mjs';
import {verifyRouteReport} from '../src/routeReport.mjs';
const env=body=>canonical({body,sha256:createHash('sha256').update(canonical(body)).digest('hex')});
function fixture(){
  const row={adapter:'mock-rgb-v1',seconds:3,benchmark_sha256:'a'.repeat(64),source_sha256:null,
    samples:[{receipt_sha256:'b'.repeat(64),payload_bytes:200,end_to_end_ns:100000000}],
    worst_reported_ns:100000000,max_verified_payload_bytes:200,timing_independently_verified:false};
  const candidate={adapter:row.adapter,seconds:3,benchmark_sha256:row.benchmark_sha256,reasons:[]};
  const model_candidates=['diffusers-svd-local-v1','comfyui-portable-local-v1'].map(adapter=>({adapter,state:'BLOCKED_UNQUALIFIED_GPU_AND_MODEL'}));
  return {schema:'phimotion.route-plan.v1',classification:'CPU_ROUTE_PLANNING_NOT_MODEL_BENCHMARK',authority:'none',dispatch:false,model_inference:false,perceptual_quality_verified:false,timing_guaranteed:false,
    request:{intent:'synthetic',seconds:6,allow_shorter:true,deadline_ms:200,payload_budget_bytes:300,source_sha256:null,scene:null},
    evidence:[row],resource_observation:{ram_floor_met:true,ram_available_bytes:536870912,physical_limit_enforced:false},
    adaptive:{state:'RECOMMENDATION_ONLY',selected:candidate,candidates:[candidate],authority:'none',model_candidates},
    fixed:{state:'NO_QUALIFIED_ROUTE',selected:null,candidates:[{...candidate,reasons:['DURATION_NOT_ALLOWED']}],authority:'none',model_candidates}};
}
test('route envelope and decision are independently recomputed',async()=>{
  const b=await verifyRouteReport(env(fixture()));assert.equal(b.adaptive.selected.seconds,3);assert.equal(b.fixed.selected,null);
});
test('rehashed selection, false authority and false measurement refused',async()=>{
  for(const mutate of [b=>b.adaptive.selected.seconds=6,b=>b.dispatch=true,b=>b.evidence[0].max_verified_payload_bytes=1,b=>b.request.intent='model',b=>b.resource_observation.physical_limit_enforced=true]){
    const b=fixture();mutate(b);await assert.rejects(verifyRouteReport(env(b)));
  }
});
