import {canonical} from './sceneReport.mjs';
const HASH=/^[a-f0-9]{64}$/;
const ids={synthetic:'mock-rgb-v1',photo:'photo-zoom-ffmpeg-v1'};
const models=['diffusers-svd-local-v1','comfyui-portable-local-v1'];
const check=(x,m)=>{if(!x)throw Error(m)};
const integer=(x,min,max)=>Number.isSafeInteger(x)&&x>=min&&x<=max;
export async function verifyRouteReport(raw){
  check(typeof raw==='string'&&new TextEncoder().encode(raw).length<=65536,'Route report too large');
  const e=JSON.parse(raw),b=e.body,r=b?.request,w=b?.resource_observation;
  check(canonical(e)===raw&&Object.keys(e).length===2&&HASH.test(e.sha256),'Noncanonical route report');
  const hash=[...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(canonical(b))))].map(n=>n.toString(16).padStart(2,'0')).join('');
  check(hash===e.sha256,'Route checksum mismatch');
  check(b.schema==='phimotion.route-plan.v1'&&b.classification==='CPU_ROUTE_PLANNING_NOT_MODEL_BENCHMARK'&&b.authority==='none'&&b.dispatch===false&&b.model_inference===false&&b.perceptual_quality_verified===false&&b.timing_guaranteed===false,'Unsupported route authority');
  check(['synthetic','photo','model'].includes(r?.intent)&&[3,6].includes(r.seconds)&&typeof r.allow_shorter==='boolean'&&(!r.allow_shorter||r.seconds===6)&&integer(r.deadline_ms,50,60000)&&integer(r.payload_budget_bytes,1,64*1024*1024)&&(r.source_sha256===null||HASH.test(r.source_sha256)),'Invalid route request');
  check((r.intent!=='photo'||HASH.test(r.source_sha256))&&(r.intent!=='synthetic'||r.source_sha256===null),'Invalid source intent');
  check(r.scene===null||(!r.allow_shorter&&r.intent!=='synthetic'&&HASH.test(r.scene?.plan_sha256)&&HASH.test(r.scene?.journal_head)&&r.scene.anchor_conditioning_verified===false&&(r.scene.prior_anchor_sha256===null||HASH.test(r.scene.prior_anchor_sha256))),'Invalid scene binding');
  check(w?.physical_limit_enforced===false&&typeof w.ram_floor_met==='boolean'&&(!w.ram_floor_met||integer(w.ram_available_bytes,384*1024*1024,Number.MAX_SAFE_INTEGER)),'Invalid resource observation');
  check(Array.isArray(b.evidence)&&b.evidence.length<=4,'Invalid calibration evidence');
  const keys=new Set();
  for(const row of b.evidence){
    const key=row.adapter+':'+row.seconds;
    check(Object.values(ids).includes(row.adapter)&&[3,6].includes(row.seconds)&&!keys.has(key)&&HASH.test(row.benchmark_sha256)&&row.timing_independently_verified===false,'Invalid or duplicate route evidence');keys.add(key);
    check((row.adapter===ids.photo?HASH.test(row.source_sha256):row.source_sha256===null)&&Array.isArray(row.samples)&&row.samples.length>=1&&row.samples.length<=3&&row.samples.every(s=>HASH.test(s.receipt_sha256)&&integer(s.end_to_end_ns,1,Number.MAX_SAFE_INTEGER)&&integer(s.payload_bytes,1,64*1024*1024)),'Invalid samples');
    check(row.worst_reported_ns===Math.max(...row.samples.map(s=>s.end_to_end_ns))&&row.max_verified_payload_bytes===Math.max(...row.samples.map(s=>s.payload_bytes)),'Summary differs from samples');
  }
  for(const fixed of [false,true]){
    const policy=fixed?b.fixed:b.adaptive;
    const candidates=[...b.evidence].sort((a,b)=>a.adapter.localeCompare(b.adapter)||b.seconds-a.seconds).map(row=>{
      const reasons=[];
      if(row.adapter!==ids[r.intent])reasons.push('INCOMPATIBLE_INTENT');
      if(row.seconds!==r.seconds&&!(r.allow_shorter&&!fixed&&row.seconds===3))reasons.push('DURATION_NOT_ALLOWED');
      if(row.source_sha256!==r.source_sha256)reasons.push('SOURCE_MISMATCH');
      if(row.worst_reported_ns>r.deadline_ms*1000000)reasons.push('REPORTED_TIME_OVER_BUDGET');
      if(row.max_verified_payload_bytes>r.payload_budget_bytes)reasons.push('OBSERVED_PAYLOAD_OVER_BUDGET');
      if(!w.ram_floor_met)reasons.push('RAM_OBSERVATION_INSUFFICIENT');
      return {adapter:row.adapter,seconds:row.seconds,benchmark_sha256:row.benchmark_sha256,reasons};
    });
    const selected=candidates.find(c=>!c.reasons.length)??null;
    const expected={state:selected?'RECOMMENDATION_ONLY':'NO_QUALIFIED_ROUTE',selected,candidates,
      authority:'none',model_candidates:models.map(adapter=>({adapter,state:'BLOCKED_UNQUALIFIED_GPU_AND_MODEL'}))};
    check(canonical(policy)===canonical(expected),'Routing policy differs from evidence');
  }
  return b;
}
