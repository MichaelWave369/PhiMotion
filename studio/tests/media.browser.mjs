import {chromium} from 'playwright';
import {createServer} from 'node:http';
import {readFile} from 'node:fs/promises';
import {resolve,extname,sep} from 'node:path';
import assert from 'node:assert/strict';
const root=resolve('dist');
const fixture=resolve('../runs/r02-browser/clip.mp4');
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
  const page=await browser.newPage({viewport:{width:1280,height:900}});
  const external=[],errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{if(!r.url().startsWith(url+'/')&&!r.url().startsWith('blob:'))external.push(r.url());});
  await page.route('**/*',route=>route.request().url().startsWith(url+'/')||route.request().url().startsWith('blob:')?route.continue():route.abort());
  await page.goto(url);
  const input=page.getByLabel('Choose local MP4');
  await input.setInputFiles({name:'bad.mp4',mimeType:'video/mp4',buffer:Buffer.from('not a real video file')});
  await page.getByLabel('Media preview status').filter({hasText:/signature/}).waitFor();
  assert.equal(await page.locator('video').count(),0);
  await input.setInputFiles(fixture);
  await page.locator('video').waitFor();
  const video=page.locator('video');
  await page.waitForFunction(()=>{const v=document.querySelector('video');return v&&(v.readyState>=1||v.error);});
  const metadata=await video.evaluate(v=>({wire:v.currentSrc.startsWith('blob:'),error:v.error?.code??null,duration:v.duration,w:v.videoWidth,h:v.videoHeight}));
  assert.equal(metadata.wire,true);
  assert.equal(metadata.error,null);
  assert.equal(metadata.duration,3);
  assert.equal(metadata.w,320);assert.equal(metadata.h,180);
  await video.evaluate(v=>v.play());
  await page.waitForFunction(()=>document.querySelector('video').currentTime>0.2);
  await page.getByRole('button',{name:'Release video preview'}).click();
  assert.equal(await page.locator('video').count(),0);
  assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
  console.log('Local MP4 file selection, refuse wrong signature, exact browser metadata, actual playback, release and no external requests PASS');
  await page.close();
}finally{if(browser)await browser.close();await new Promise(ok=>server.close(ok));}
