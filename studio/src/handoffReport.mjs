import {canonical} from './sceneReport.mjs';
const hash=/^[a-f0-9]{64}$/,id=/^[a-f0-9]{32}$/,name=/^[a-zA-Z0-9][a-zA-Z0-9_-]{0,47}$/,stamp=/^[1-9][0-9]{17,19}$/;
const valid=(re,x)=>typeof x==='string'&&re.test(x);
const check=(ok,m)=>{if(!ok)throw Error(m)};
const keys=(x,expected)=>x&&typeof x==='object'&&Object.keys(x).sort().join(',')===expected.split(',').sort().join(',');
const integer=(x,a,b)=>Number.isSafeInteger(x)&&x>=a&&x<=b;
async function envelope(e){
  check(keys(e,'body,sha256')&&valid(hash,e.sha256),'Invalid packet envelope');
  const bytes=new TextEncoder().encode(canonical(e.body));
  const h=[...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(x=>x.toString(16).padStart(2,'0')).join('');
  check(h===e.sha256,'Packet checksum mismatch');return e.body;
}
function verifyOffer(b){
  const r=b.request;
  check(keys(b,'schema,offer_id,coordinator,target_peer,request,deadline_ms,issued_unix_ns,expires_unix_ns,authority,transport')&&valid(id,b.offer_id)&&valid(name,b.coordinator)&&valid(name,b.target_peer)&&b.coordinator!==b.target_peer&&b.transport==='manual-offline'&&b.authority==='none','Invalid offer scope');
  check(keys(r,'schema,adapter,authority,seconds,seed,width,height,fps')&&r.schema==='phimotion.segment-request.v1'&&r.adapter==='mock-rgb-v1'&&r.authority==='none'&&[3,6].includes(r.seconds)&&integer(r.seed,0,4294967295)&&integer(r.width,8,128)&&integer(r.height,8,128)&&r.fps===12,'Unsupported request');
  check(valid(stamp,b.issued_unix_ns)&&typeof b.issued_unix_ns==='string'&&valid(stamp,b.expires_unix_ns)&&typeof b.expires_unix_ns==='string'&&integer(b.deadline_ms,50,60000),'Invalid lease');
  const span=BigInt(b.expires_unix_ns)-BigInt(b.issued_unix_ns);
  check(span>0n&&span<=600000000000n&&span>=BigInt(b.deadline_ms)*1000000n,'Invalid lease interval');
}
function verifyResult(b){
  check(keys(b,'schema,offer_id,offer_sha256,peer,guardian_job,guardian_mission_sha256,terminal_event_sha256,reported_state,reported_finished_unix_ns,timely_reported,output_receipt_sha256,authority,authenticated_peer')&&b.schema==='phimotion.peer-result.v1'&&valid(id,b.offer_id)&&valid(hash,b.offer_sha256)&&valid(name,b.peer)&&valid(id,b.guardian_job)&&valid(hash,b.guardian_mission_sha256)&&valid(hash,b.terminal_event_sha256)&&typeof b.reported_finished_unix_ns==='string'&&valid(stamp,b.reported_finished_unix_ns)&&typeof b.timely_reported==='boolean'&&b.authority==='none'&&b.authenticated_peer===false,'Invalid or authoritative result');
  check(['REVIEW_READY','FAILED','CANCELLED','EXPIRED'].includes(b.reported_state)&&(b.reported_state==='REVIEW_READY'?valid(hash,b.output_receipt_sha256):b.output_receipt_sha256===null),'Unsupported terminal state');
}
export async function verifyHandoffReport(raw){
  check(typeof raw==='string'&&new TextEncoder().encode(raw).length<=65536,'Packet exceeds 64 KiB');
  const e=JSON.parse(raw);check(canonical(e)===raw,'Noncanonical packet');
  const b=await envelope(e);
  if(b.schema==='phimotion.peer-offer.v1')verifyOffer(b);
  else if(b.schema==='phimotion.peer-result.v1')verifyResult(b);
  else if(b.schema==='phimotion.handoff-review.v1'){
    check(b.authority==='none'&&b.peer_execution_authenticated===false&&valid(hash,b.offer_sha256),'Invalid review authority');
    if(b.state==='EXPIRED'){
      check(keys(b,'schema,offer_sha256,state,output_bytes_independently_verified,peer_execution_authenticated,authority')&&b.output_bytes_independently_verified===false,'Invalid expiry');
    }else{
      check(keys(b,'schema,offer_sha256,result,state,output_bytes_independently_verified,peer_execution_authenticated,authority'),'Invalid review fields');
      const result=await envelope(b.result);verifyResult(result);
      check(result.offer_sha256===b.offer_sha256&&result.timely_reported===true,'Review lineage mismatch');
      check(result.reported_state==='REVIEW_READY'?(b.state==='REVIEW_READY_UNAUTHENTICATED'&&b.output_bytes_independently_verified===true):(b.state==='REPORTED_TERMINAL_UNVERIFIED'&&b.output_bytes_independently_verified===false),'Review state mismatch');
    }
  }else throw Error('Unsupported packet schema');
  return e;
}
