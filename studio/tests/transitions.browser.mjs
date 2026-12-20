import {chromium} from 'playwright';
import {createServer} from 'node:http';
import {readFile} from 'node:fs/promises';
import {resolve,extname,sep} from 'node:path';
import assert from 'node:assert/strict';
const root=resolve('dist');
const short=resolve('../runs/r02-browser/clip.mp4');
const long=resolve('../runs/r02-cli-six/clip.mp4');
const bridge=resolve('../runs/r06-bridge/clip.mp4');
const interpolated=resolve('../runs/r06-interp/clip.mp4');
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
  for(const [viewport,style] of [[{width:1280,height:900},'crossfade'],[{width:390,height:844},'slide-reveal']]){
    const page=await browser.newPage({viewport});
    const errors=[],external=[];
    page.on('pageerror',e=>errors.push(e.message));
    page.on('request',r=>{if(!r.url().startsWith(url+'/')&&!r.url().startsWith('blob:'))external.push(r.url());});
    await page.route('**/*',route=>route.request().url().startsWith(url+'/')||route.request().url().startsWith('blob:')?route.continue():route.abort());
    await page.goto(url);
    const cinema=page.getByRole('region',{name:'Continuous cinema'});
    const state=cinema.getByLabel('Cinema state');
    const input=cinema.getByLabel('Queue local MP4');
    const add=async(path,name)=>{
      await input.setInputFiles({name,mimeType:'video/mp4',buffer:await readFile(path)});
      await cinema.getByText(new RegExp(name.replace('.','\\.'))).first().waitFor();
    };
    await cinema.getByLabel('Cinema transition',{exact:true}).selectOption(style);
    await cinema.getByLabel('Transition duration').selectOption('1000');
    await add(short,'short.mp4');await add(long,'long.mp4');
    // Observe the brief transition before starting playback, then pause in
    // the same browser frame that proves the original strict alpha window.
    // Avoid a separate automation round trip or scroll racing the transition.
    await page.evaluate(()=>{
      window.r06Sample=null;
      const start=performance.now();let firstClip=false;
      const observe=()=>{
        const v=document.querySelector('[aria-label="Cinema local video"]');
        const c=document.querySelector('[aria-label="Cinema procedural fallback"]');
        const state=document.querySelector('[aria-label="Cinema state"]');
        if(v?.duration===3&&v.currentTime>0.2)firstClip=true;
        const alpha=Number(c?.style.opacity);
        if(firstClip&&state?.textContent==='TRANSITION'&&c&&v?.duration===6&&v.currentTime>0&&alpha<.95&&alpha>.5){
          const pause=[...document.querySelectorAll('button')].find(b=>b.textContent==='Pause cinema'&&!b.disabled);
          if(pause){window.r06Sample={alpha,transform:c.style.transform,time:v.currentTime};pause.click();return;}
        }
        if(performance.now()-start<15000)requestAnimationFrame(observe);
        else window.r06Sample={timeout:true,firstClip,alpha,state:state?.textContent,time:v?.currentTime};
      };requestAnimationFrame(observe);
    });
    await cinema.getByRole('button',{name:'Play cinema',exact:true}).click();
    await page.waitForFunction(()=>window.r06Sample!==null);
    const observed=await page.evaluate(()=>window.r06Sample);
    assert.equal(observed.timeout,undefined,JSON.stringify(observed));
    assert(observed.alpha<.95&&observed.alpha>.5&&observed.time>0);
    const overlay=cinema.getByLabel('Cinema procedural fallback');
    if(style==='slide-reveal')assert.match(observed.transform,/translateX/);
    await state.filter({hasText:/^PAUSED TRANSITION$/}).waitFor();
    await page.waitForTimeout(100);
    const opacity=await overlay.evaluate(c=>c.style.opacity);
    const time=await cinema.locator('video').evaluate(v=>v.currentTime);
    await page.waitForTimeout(400);
    assert.equal(await overlay.evaluate(c=>c.style.opacity),opacity);
    assert.equal(await cinema.locator('video').evaluate(v=>v.currentTime),time);
    await cinema.getByRole('button',{name:'Play cinema',exact:true}).click();
    await state.filter({hasText:/^PLAYING$/}).waitFor({timeout:6000});
    assert.equal(await overlay.count(),0);
    assert.match(await cinema.getByLabel('Cinema queue metrics').innerText(),/RESUMED\s+1/);
    await cinema.getByRole('button',{name:'Release cinema queue'}).click();
    // Actual derived artifacts: independent ffprobe already checked fps/PTS.
    await cinema.getByLabel('Cinema transition',{exact:true}).selectOption('cut');
    await add(bridge,'bridge.mp4');await add(interpolated,'interpolated.mp4');
    await cinema.getByRole('button',{name:'Play cinema',exact:true}).click();
    await page.waitForFunction(()=>{const v=document.querySelector('[aria-label="Cinema local video"]');return v&&v.duration===.5&&v.currentTime>0;});
    await page.waitForFunction(()=>{const v=document.querySelector('[aria-label="Cinema local video"]');return v&&v.duration===3&&v.currentTime>0.2;});
    await cinema.getByRole('button',{name:'Release cinema queue'}).click();
    assert.equal(await cinema.locator('video').count(),0);assert.equal(await cinema.locator('canvas').count(),0);
    assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    console.log(`R06 ${viewport.width}×${viewport.height} ${style}: actual video overlay progression, paused alpha, resume, bridge decode, 24fps artifact decode, release PASS`);
    await page.close();
  }
}finally{if(browser)await browser.close();await new Promise(ok=>server.close(ok));}
