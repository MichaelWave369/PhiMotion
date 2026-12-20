import {chromium} from 'playwright';
import {createServer} from 'node:http';
import {readFile} from 'node:fs/promises';
import {resolve,extname,sep} from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {canonical} from '../src/sceneReport.mjs';
import {verifyRouteReport} from '../src/routeReport.mjs';
const root=resolve('dist'),report=resolve('../runs/r08-route.json');
const data=await readFile(report);
await verifyRouteReport(data.toString('utf8'));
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
    const notebook=page.getByRole('region',{name:'Routing notebook'});
    const input=notebook.getByLabel('Open route report'),status=notebook.getByLabel('Route report status');
    await input.setInputFiles(report);
    await status.filter({hasText:/Checksum and route decision verified/}).waitFor({timeout:10000});
    assert.match(await notebook.innerText(),/Adaptive: mock-rgb-v1 · 3s/);
    assert.match(await notebook.innerText(),/Fixed: No qualified route/);
    const forged=JSON.parse(data);
    forged.body.adaptive.selected.seconds=6;
    forged.sha256=createHash('sha256').update(canonical(forged.body)).digest('hex');
    await input.setInputFiles({name:'forged.json',mimeType:'application/json',buffer:Buffer.from(canonical(forged))});
    await status.filter({hasText:/Routing policy differs/}).waitFor();
    await input.setInputFiles(report);
    await status.filter({hasText:/Checksum and route decision verified/}).waitFor();
    await notebook.getByRole('button',{name:'Release route report'}).click();
    assert.doesNotMatch(await notebook.innerText(),/Adaptive:/);
    await page.reload();assert.doesNotMatch(await notebook.innerText(),/Adaptive:/);
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
    console.log(`R08 ${viewport.width}×${viewport.height}: actual route report, decision recomputation, rehashed refusal, release PASS`);
    await page.close();
  }
}finally{if(browser)await browser.close();await new Promise(ok=>server.close(ok));}
