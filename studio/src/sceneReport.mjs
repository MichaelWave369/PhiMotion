// Read-only portable scene report validation; no localStorage, network or dispatch.
const HEX=/^[a-f0-9]{64}$/;
const SCHEMA='phimotion.scene-report.v1';
export const MAX_REPORT_BYTES=513*1024;
function assert(condition,message){if(!condition)throw new Error(message);}
const ascii=s=>JSON.stringify(s).replace(/[\u007f-\uffff]/g,c=>'\\u'+c.charCodeAt(0).toString(16).padStart(4,'0'));
export function canonical(value){
  function encode(x){
    if(x===null||typeof x==='boolean')return JSON.stringify(x);
    if(typeof x==='number'&&Number.isSafeInteger(x))return JSON.stringify(x);
    if(typeof x==='string')return ascii(x);
    if(Array.isArray(x))return '['+x.map(encode).join(',')+']';
    if(x&&typeof x==='object'&&Object.getPrototypeOf(x)===Object.prototype)
      return '{'+Object.keys(x).sort().map(k=>ascii(k)+':'+encode(x[k])).join(',')+'}';
    throw new Error('Unsupported report value');
  }
  return encode(value)+'\n';
}
async function digest(bytes){
  assert(globalThis.crypto?.subtle,'Local Web Crypto is unavailable; report not verified.');
  return [...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(x=>x.toString(16).padStart(2,'0')).join('');
}
const bytes=s=>new TextEncoder().encode(s);
const same=(a,b)=>canonical(a)===canonical(b);
async function verifyEnvelope(e){
  assert(e&&Object.keys(e).length===2&&HEX.test(e.sha256)&&e.body!==undefined,'Missing report envelope');
  assert(await digest(bytes(canonical(e.body)))===e.sha256,'Report or event checksum mismatch');
}
export async function verifySceneReport(raw){
  assert(typeof raw==='string'&&bytes(raw).length<=MAX_REPORT_BYTES,'Scene report exceeds local limit');
  const e=JSON.parse(raw);
  assert(canonical(e)===raw,'Noncanonical scene report');
  await verifyEnvelope(e);
  const b=e.body,s=b.status;
  assert(b.schema===SCHEMA&&b.authority==='none'&&s?.schema==='phimotion.scene-status.v1'&&s.authority==='none'&&s.model_inference===false,'Unsupported report authority or schema');
  await verifyEnvelope(s.project);
  const p=s.project.body;
  assert(p.schema==='phimotion.scene-project.v1'&&p.authority==='none'&&Array.isArray(p.beats)&&p.beats.length>=1&&p.beats.length<=12&&p.beats.every(x=>typeof x==='string'&&x.length<=800)&&typeof p.title==='string'&&p.title.length<=256&&typeof p.intent==='string'&&p.intent.length<=1200&&typeof p.style==='string'&&p.style.length<=600,'Invalid scene project');
  assert(Array.isArray(b.events)&&b.events.length<=48,'Invalid scene event bound');
  let head=s.project.sha256,pending=null,abandoned=0;
  const scenes=[],clips=new Set(),receipts=new Set();
  for(const [i,event] of b.events.entries()){
    await verifyEnvelope(event);
    const row=event.body,d=row.payload;
    assert(row.schema==='phimotion.scene-event.v1'&&row.seq===i+1&&row.previous===head&&row.project_sha256===s.project.sha256,'Scene event chain mismatch');
    if(row.kind==='PLAN'){
      const prior=scenes.at(-1);
      assert(!pending&&d.authority==='none'&&d.state==='PROPOSAL_ONLY'&&d.ordinal===scenes.length+1&&d.beat===p.beats[scenes.length]&&[3,6].includes(d.seconds)&&typeof d.prompt==='string'&&d.prior_anchor_sha256===(prior?.payload.anchors.last.sha256??null)&&d.prior_scene_event_sha256===(prior?.sha256??null),'Invalid continuity proposal');
      pending=event;
    }else if(row.kind==='ABANDON'){
      assert(pending&&d.plan_sha256===pending.sha256&&typeof d.reason==='string','Abandonment mismatch');
      pending=null;abandoned++;
    }else if(row.kind==='RECORD'){
      assert(pending&&d.plan_sha256===pending.sha256&&d.ordinal===scenes.length+1&&d.semantic_match_verified===false,'Invalid scene recording');
      assert(HEX.test(d.clip?.clip_sha256)&&HEX.test(d.clip?.receipt_sha256)&&d.clip.observed?.seconds===pending.body.payload.seconds&&HEX.test(d.anchors?.first?.sha256)&&HEX.test(d.anchors?.last?.sha256),'Invalid media/anchor evidence');
      assert(!clips.has(d.clip.clip_sha256)&&!receipts.has(d.clip.receipt_sha256),'Duplicate media lineage');
      clips.add(d.clip.clip_sha256);receipts.add(d.clip.receipt_sha256);
      scenes.push({sha256:event.sha256,payload:d});pending=null;
    }else throw new Error('Unknown scene event');
    head=event.sha256;
  }
  assert(s.head===head&&s.recorded_scenes===scenes.length&&s.remaining_beats===p.beats.length-scenes.length&&s.abandoned===abandoned&&same(s.pending,pending)&&same(s.scenes,scenes),'Scene summary differs from journal');
  if(s.next_preview!==null){
    const n=s.next_preview,prior=scenes.at(-1);
    assert(!pending&&n.authority==='none'&&n.state==='PROPOSAL_ONLY'&&n.beat===p.beats[scenes.length]&&n.ordinal===scenes.length+1&&n.prior_anchor_sha256===(prior?.payload.anchors.last.sha256??null)&&n.prior_scene_event_sha256===(prior?.sha256??null)&&typeof n.prompt==='string','Invalid next preview');
  }
  let preview=null;
  if(b.preview!==null){
    const v=b.preview;
    assert(v.width===64&&v.height===36&&v.source_anchor_sha256===scenes.at(-1)?.payload.anchors.last.sha256&&HEX.test(v.sha256)&&typeof v.rgb_base64==='string'&&v.rgb_base64.length===9216,'Preview descriptor mismatch');
    const decoded=atob(v.rgb_base64);
    assert(decoded.length===64*36*3,'Unexpected preview size');
    preview=Uint8Array.from(decoded,c=>c.charCodeAt(0));
    assert(await digest(preview)===v.sha256,'Preview checksum mismatch');
  }
  return {reportSha:e.sha256,status:s,preview};
}
