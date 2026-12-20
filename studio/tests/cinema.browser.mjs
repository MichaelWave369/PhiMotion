import {chromium} from 'playwright';
import {createServer} from 'node:http';
import {readFile} from 'node:fs/promises';
import {resolve,extname,sep} from 'node:path';
import assert from 'node:assert/strict';
const root=resolve('dist');
const short=resolve('../runs/r02-browser/clip.mp4');
const long=resolve('../runs/r02-cli-six/clip.mp4');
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
    const page=await browser.newPage({viewport});
    const external=[],errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    page.on('request',r=>{if(!r.url().startsWith(url+'/')&&!r.url().startsWith('blob:'))external.push(r.url());});
    await page.route('**/*',route=>route.request().url().startsWith(url+'/')||route.request().url().startsWith('blob:')?route.continue():route.abort());
    await page.addInitScript(()=>{
      const create=URL.createObjectURL.bind(URL),revoke=URL.revokeObjectURL.bind(URL);
      window.cinemaEvidence={created:[],revoked:[],firstFallback:null,endedAnchor:null};
      URL.createObjectURL=(blob)=>{const u=create(blob);window.cinemaEvidence.created.push(u);return u;};
      URL.revokeObjectURL=u=>{window.cinemaEvidence.revoked.push(u);return revoke(u);};
      // Independent capture of the last decoded frame at each actual ended event.
      document.addEventListener('ended',e=>{
        if(e.target.getAttribute?.('aria-label')!=='Cinema local video')return;
        const c=document.createElement('canvas');c.width=64;c.height=36;
        const ctx=c.getContext('2d');ctx.drawImage(e.target,0,0,64,36);
        window.cinemaEvidence.endedAnchor=Array.from(ctx.getImageData(0,0,64,36).data);
        window.cinemaEvidence.firstFallback=null;
      },true);
      const put=CanvasRenderingContext2D.prototype.putImageData;
      CanvasRenderingContext2D.prototype.putImageData=function(img,...args){
        if(this.canvas.getAttribute('aria-label')==='Cinema procedural fallback'&&window.cinemaEvidence.firstFallback===null)
          window.cinemaEvidence.firstFallback=Array.from(img.data);
        return put.call(this,img,...args);
      };
    });
    await page.goto(url);
    const screen=page.locator('.screen');
    await page.getByLabel('Continuous procedural fallback').check();
    await page.getByRole('button',{name:'Enqueue synthetic segment'}).click();
    await screen.getByRole('button',{name:'Play',exact:true}).click();
    await screen.locator('.state').filter({hasText:'FALLBACK'}).waitFor({timeout:10000});
    const syntheticPixels=()=>screen.locator('canvas').evaluate(c=>Array.from(c.getContext('2d').getImageData(0,0,1,1).data));
    const original=await syntheticPixels();
    await page.waitForTimeout(650);
    assert.notDeepEqual(await syntheticPixels(),original);
    await page.getByLabel('Deterministic seed').fill('900');
    await page.getByRole('button',{name:'Enqueue synthetic segment'}).click();
    await page.locator('.slot.active').filter({hasText:'Segment 2'}).waitFor({timeout:5000});
    assert.equal(await screen.locator('.state').innerText(),'PLAYING');
    await page.getByRole('button',{name:'Clear in-memory buffer'}).click();
    assert.equal(await screen.locator('.state').innerText(),'EMPTY');
    const cinema=page.getByRole('region',{name:'Continuous cinema'});
    const input=cinema.getByLabel('Queue local MP4');
    const state=cinema.getByLabel('Cinema state');
    const add=async(path,name)=>{
      await input.setInputFiles({name,mimeType:'video/mp4',buffer:await readFile(path)});
      await cinema.getByText(new RegExp(name.replace('.','\\.'))).first().waitFor();
    };
    const metric=async()=>cinema.getByLabel('Cinema queue metrics').innerText();
    await input.setInputFiles({name:'bad.mp4',mimeType:'video/mp4',buffer:Buffer.from('bad signature file')});
    await cinema.getByLabel('Cinema playback status').filter({hasText:/signature/}).waitFor();
    assert.equal(await cinema.locator('video').count(),0);
    await add(short,'short.mp4');await add(long,'long.mp4');
    await cinema.getByRole('button',{name:'Play cinema',exact:true}).click();
    await page.waitForFunction(()=>{const v=document.querySelector('[aria-label="Cinema local video"]');return v&&v.duration===3&&v.currentTime>0.2;});
    await page.waitForFunction(()=>{const v=document.querySelector('[aria-label="Cinema local video"]');return v&&v.duration===6&&v.currentTime>0.2;},{},{timeout:12000});
    assert.match(await metric(),/COMPLETED\s+1/);
    await state.filter({hasText:'FALLBACK'}).waitFor({timeout:15000});
    await page.waitForFunction(()=>{const v=document.querySelector('[aria-label="Cinema local video"]');const m=document.querySelector('[aria-label="Cinema queue metrics"]');return !v&&m?.textContent.includes('COMPLETED 2');});
    const canvas=cinema.getByLabel('Cinema procedural fallback');
    await page.waitForFunction(()=>window.cinemaEvidence.firstFallback!==null&&window.cinemaEvidence.endedAnchor!==null);
    const anchor=await page.evaluate(()=>({a:window.cinemaEvidence.endedAnchor,b:window.cinemaEvidence.firstFallback}));
    assert.deepEqual(anchor.a,anchor.b,'first fallback sample must equal actual last decoded frame at 64x36');
    const pixels=()=>canvas.evaluate(c=>Array.from(c.getContext('2d').getImageData(0,0,c.width,c.height).data));
    const before=await pixels();
    await page.waitForTimeout(650);
    assert.notDeepEqual(await pixels(),before);
    await cinema.getByRole('button',{name:'Pause cinema',exact:true}).click();
    const paused=await pixels();
    await page.waitForTimeout(450);
    assert.deepEqual(await pixels(),paused);
    await cinema.getByRole('button',{name:'Play cinema',exact:true}).click();
    await add(short,'late.mp4');
    await page.waitForFunction(()=>{const v=document.querySelector('[aria-label="Cinema local video"]');return v&&v.duration===3&&v.currentTime>0.2;});
    assert.equal(await state.innerText(),'PLAYING');
    assert.match(await metric(),/RESUMED\s+[1-9]/);
    await cinema.getByRole('button',{name:'Release cinema queue'}).click();
    assert.equal(await cinema.locator('video').count(),0);
    assert.equal(await cinema.locator('canvas').count(),0);
    const invalid=Buffer.from([0,0,0,16,102,116,121,112,0,0,0,0,0,0,0,0]);
    await input.setInputFiles({name:'invalid.mp4',mimeType:'video/mp4',buffer:invalid});
    await state.filter({hasText:'BLOCKED'}).waitFor({timeout:15000});
    await cinema.getByRole('button',{name:'Discard blocked clip'}).click();
    assert.equal(await cinema.locator('video').count(),0);
    const receipts=await page.evaluate(()=>window.cinemaEvidence);
    assert.deepEqual([...receipts.created].sort(),[...receipts.revoked].sort());
    assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    console.log(`Cinema ${viewport.width}×${viewport.height}: genuine 3/6s playback, exact last-frame anchor, moving fallback, pause, late automatic resume, blocked decode, URL cleanup PASS`);
    await page.close();
  }
}finally{if(browser)await browser.close();await new Promise(ok=>server.close(ok));}
