import {chromium} from 'playwright';
import {createServer} from 'node:http';
import {readFile} from 'node:fs/promises';
import {resolve,extname,sep} from 'node:path';
import assert from 'node:assert/strict';

const root=resolve('dist');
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
try {
  browser=await chromium.launch({headless:true,...(process.env.PHIMOTION_CHROMIUM?{executablePath:process.env.PHIMOTION_CHROMIUM}:{})});
  for(const viewport of [{width:1280,height:900},{width:390,height:844}]){
    const page=await browser.newPage({viewport});
    const errors=[],external=[];
    page.on('pageerror',e=>errors.push(e.message));
    page.on('request',req=>{if(!req.url().startsWith(url+'/'))external.push(req.url());});
    await page.route('**/*',route=>route.request().url().startsWith(url+'/')?route.continue():route.abort());
    await page.goto(url);
    await page.getByRole('heading',{name:'Preview monitor'}).waitFor();
    await page.getByRole('button',{name:'Enqueue synthetic segment'}).click();
    const canvas=page.locator('canvas');
    assert.deepEqual(await canvas.evaluate(c=>Array.from(c.getContext('2d').getImageData(0,0,1,1).data)),[113,1,0,255]);
    await page.getByLabel('Segment duration').selectOption('6');
    await page.getByLabel('Deterministic seed').fill('370');
    await page.getByRole('button',{name:'Enqueue synthetic segment'}).click();
    assert.equal(await page.getByText('Segment 2 · 6s',{exact:true}).count(),1);
    await page.getByRole('button',{name:'Play',exact:true}).click();
    await page.waitForTimeout(1100);
    const moving=await canvas.evaluate(c=>Array.from(c.getContext('2d').getImageData(0,0,1,1).data));
    console.log("moving witness",await page.locator(".screen .state").innerText(),await page.locator(".metrics").innerText(),moving,errors);assert.notDeepEqual(moving,[113,1,0,255]);
    await page.getByRole('button',{name:'Pause',exact:true}).click();
    const held=await canvas.evaluate(c=>Array.from(c.getContext('2d').getImageData(0,0,1,1).data));
    await page.waitForTimeout(2100);
    assert.deepEqual(await canvas.evaluate(c=>Array.from(c.getContext('2d').getImageData(0,0,1,1).data)),held);
    await page.getByRole('button',{name:'Play',exact:true}).click();
    await page.waitForTimeout(2500);
    assert.match(await page.locator('.slot.active').innerText(),/Segment 2/);
    await page.waitForTimeout(8000);
    assert.equal(await page.locator('.screen .state').innerText(),'HELD');
    assert.match(await page.locator('.screen [role=status]').innerText(),/Buffer exhausted/);
    await page.getByRole('button',{name:'Enqueue synthetic segment'}).click();
    assert.equal(await page.locator('.screen .state').innerText(),'PAUSED');
    await page.getByLabel('Loop last segment').check();
    await page.getByRole('button',{name:'Play',exact:true}).click();
    await page.waitForTimeout(7000);
    assert.equal(await page.locator('.screen .state').innerText(),'PLAYING');
    await page.getByRole('button',{name:'Pause',exact:true}).click();
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    assert.deepEqual(external,[]);assert.deepEqual(errors,[]);
    console.log(`Chromium ${viewport.width}×${viewport.height}: pixel, timing, pause, queue, held, rebuffer, loop, isolation and layout PASS`);
    await page.close();
  }
} finally {
  if(browser)await browser.close();
  await new Promise(ok=>server.close(ok));
}
