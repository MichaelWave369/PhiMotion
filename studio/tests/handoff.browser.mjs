import {chromium} from 'playwright';
import {createServer} from 'node:http';
import {readFile} from 'node:fs/promises';
import {resolve,extname,sep} from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {canonical} from '../src/sceneReport.mjs';
import {verifyHandoffReport} from '../src/handoffReport.mjs';
const root=resolve('dist'),offer=resolve('../runs/r10-offer.json'),review=resolve('../runs/r10-review.json');
const actual=await verifyHandoffReport(await readFile(review,'utf8'));
assert.equal(actual.body.output_bytes_independently_verified,true);
const server=createServer(async(req,res)=>{
  try{
    const pathname=new URL(req.url,'http://127.0.0.1').pathname;
    const path=resolve(root,pathname==='/'?'index.html':'.'+pathname);
    if(!path.startsWith(root+sep))throw Error('outside fixture');
    const types={'.html':'text/html','.js':'text/javascript','.css':'text/css'};
    if(!types[extname(path)])throw Error('unsupported');
    res.setHeader('content-type',types[extname(path)]);res.end(await readFile(path));
  }catch{res.statusCode=404;res.end('not found');}
});
await new Promise((ok,fail)=>{server.once('error',fail);server.listen(0,'127.0.0.1',ok);});
const url='http://127.0.0.1:'+server.address().port;
let browser;
try{
  browser=await chromium.launch({headless:true,...(process.env.PHIMOTION_CHROMIUM?{executablePath:process.env.PHIMOTION_CHROMIUM}:{})});
  for(const viewport of [{width:1280,height:900},{width:390,height:844}]){
    const page=await browser.newPage({viewport});const external=[],errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    page.on('request',r=>{if(!r.url().startsWith(url+'/')&&!r.url().startsWith('blob:'))external.push(r.url());});
    await page.route('**/*',route=>route.request().url().startsWith(url+'/')||route.request().url().startsWith('blob:')?route.continue():route.abort());
    await page.goto(url);
    const desk=page.getByRole('region',{name:'Ecosystem desk'}),input=desk.getByLabel('Open handoff packet'),status=desk.getByLabel('Handoff packet status');
    await input.setInputFiles(offer);
    await status.filter({hasText:'Packet checksum and scope verified'}).waitFor();
    assert.match(await desk.innerText(),/office-fixture → worker-fixture/);
    await input.setInputFiles(review);
    await status.filter({hasText:'Packet checksum and scope verified'}).waitFor();
    assert.match(await desk.innerText(),/REVIEW_READY_UNAUTHENTICATED/);
    assert.match(await desk.innerText(),/Authority: NONE/);
    const forged=JSON.parse(await readFile(review,'utf8'));forged.body.peer_execution_authenticated=true;
    forged.sha256=createHash('sha256').update(canonical(forged.body)).digest('hex');
    await input.setInputFiles({name:'forged.json',mimeType:'application/json',buffer:Buffer.from(canonical(forged))});
    await status.filter({hasText:'Packet refused'}).waitFor();
    await input.setInputFiles(review);
    await status.filter({hasText:'Packet checksum and scope verified'}).waitFor();
    await desk.getByRole('button',{name:'Release handoff packet'}).click();
    assert.doesNotMatch(await desk.innerText(),/REVIEW_READY_UNAUTHENTICATED/);
    if(process.argv.includes('--media')){
      const cinema=page.getByRole('region',{name:'Continuous cinema'});
      await cinema.getByLabel('Queue local MP4').setInputFiles(resolve('../runs/r10-media/phitrip-compatible.mp4'));
      await cinema.getByRole('button',{name:'Play cinema',exact:true}).click();
      await page.waitForFunction(()=>{const v=document.querySelector('[aria-label="Cinema local video"]');return v&&v.currentTime>0.1&&v.videoWidth===640&&v.videoHeight===360&&v.duration===3;});
      await cinema.getByRole('button',{name:'Release cinema queue'}).click();
      assert.equal(await cinema.locator('video').count(),0);
    }
    await page.reload();assert.doesNotMatch(await desk.innerText(),/REVIEW_READY_UNAUTHENTICATED/);
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
    console.log(`R10 ${viewport.width}×${viewport.height}: actual Python offer and coordinator review, rehashed authority refusal, release${process.argv.includes('--media')?', synthetic PhiTrip-shape MP4 playback':''} PASS`);
    await page.close();
  }
}finally{if(browser)await browser.close();await new Promise(ok=>server.close(ok));}
