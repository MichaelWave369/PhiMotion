import {chromium} from 'playwright';
import {createServer} from 'node:http';
import {readFile} from 'node:fs/promises';
import {resolve,extname,sep} from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {canonical,verifySceneReport} from '../src/sceneReport.mjs';
const root=resolve('dist'),report=resolve('../runs/r07-report.json');
const data=await readFile(report);
const checked=await verifySceneReport(data.toString('utf8')); // actual Python serde/hash parity
const expected=checked.status.pending.body.payload.prompt;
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
    page.on('request',r=>{if(!r.url().startsWith(url+'/'))external.push(r.url());});
    await page.route('**/*',route=>route.request().url().startsWith(url+'/')?route.continue():route.abort());
    await page.goto(url);
    const notebook=page.getByRole('region',{name:'Scene notebook'});
    const input=notebook.getByLabel('Open scene report');
    const status=notebook.getByLabel('Scene report status');
    await input.setInputFiles(report);
    await status.filter({hasText:/checksums and linked event summary verified/}).waitFor({timeout:10000});
    assert.match(await notebook.innerText(),/RECORDED\s+2/);
    assert.match(await notebook.innerText(),/REMAINING\s+1/);
    assert.equal(await notebook.getByLabel('Scene prompt proposal').innerText(),expected);
    const preview=notebook.getByLabel('Scene end anchor preview');
    await preview.waitFor();
    const pixels=await preview.evaluate(c=>Array.from(c.getContext('2d').getImageData(0,0,64,36).data));
    const rgba=[];for(let i=0;i<checked.preview.length;i+=3)rgba.push(...checked.preview.slice(i,i+3),255);
    assert.deepEqual(pixels,rgba);
    const forged=JSON.parse(data);
    forged.body.preview.sha256='0'.repeat(64);
    forged.sha256=createHash('sha256').update(canonical(forged.body)).digest('hex');
    await input.setInputFiles({name:'forged.json',mimeType:'application/json',buffer:Buffer.from(canonical(forged))});
    await status.filter({hasText:/Preview checksum mismatch/}).waitFor();
    assert.equal(await preview.count(),0);
    await input.setInputFiles(report);
    await status.filter({hasText:/checksums and linked event summary verified/}).waitFor();
    await notebook.getByRole('button',{name:'Release scene report'}).click();
    assert.equal(await preview.count(),0);
    assert.equal(await notebook.getByLabel('Scene prompt proposal').count(),0);
    await page.reload();assert.equal(await preview.count(),0);
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
    console.log(`R07 ${viewport.width}×${viewport.height}: actual Python report, next prompt, pixel-exact preview, rehashed tamper refusal, release and no persistence PASS`);
    await page.close();
  }
}finally{if(browser)await browser.close();await new Promise(ok=>server.close(ok));}
