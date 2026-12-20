import {chromium} from 'playwright';
import {createServer} from 'node:http';
import {readFile} from 'node:fs/promises';
import {resolve,extname,sep} from 'node:path';
import assert from 'node:assert/strict';
const root=resolve('dist'),media=process.argv.includes('--media');
const server=createServer(async(req,res)=>{
  try{
    const pathname=new URL(req.url,'http://127.0.0.1').pathname;
    let path;
    if(['/fx.mjs','/fxRenderer.mjs'].includes(pathname))path=resolve('src','.'+pathname);
    else{path=resolve(root,pathname==='/'?'index.html':'.'+pathname);if(!path.startsWith(root+sep))throw Error('outside fixture');}
    const types={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css'};
    if(!types[extname(path)])throw Error('unsupported');
    res.setHeader('content-type',types[extname(path)]);res.end(await readFile(path));
  }catch{res.statusCode=404;res.end('not found');}
});
await new Promise((ok,fail)=>{server.once('error',fail);server.listen(0,'127.0.0.1',ok);});
const url='http://127.0.0.1:'+server.address().port;
function wav(){
  const rate=16000,count=rate*8,b=Buffer.alloc(44+count*2);
  b.write('RIFF',0);b.writeUInt32LE(b.length-8,4);b.write('WAVEfmt ',8);b.writeUInt32LE(16,16);
  b.writeUInt16LE(1,20);b.writeUInt16LE(1,22);b.writeUInt32LE(rate,24);b.writeUInt32LE(rate*2,28);
  b.writeUInt16LE(2,32);b.writeUInt16LE(16,34);b.write('data',36);b.writeUInt32LE(count*2,40);
  for(let i=0;i<count;i++)b.writeInt16LE(Math.round(21000*Math.sin(i*2*Math.PI*100/rate)),44+i*2);
  return b;
}
let browser;
try{
  // Explicit software WebGL for isolated local CI; not a hardware benchmark.
  browser=await chromium.launch({headless:true,args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'],...(process.env.PHIMOTION_CHROMIUM?{executablePath:process.env.PHIMOTION_CHROMIUM}:{})});
  for(const viewport of [{width:1280,height:900},{width:390,height:844}]){
    const page=await browser.newPage({viewport});const external=[],errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    page.on('request',r=>{if(!r.url().startsWith(url+'/')&&!r.url().startsWith('blob:'))external.push(r.url());});
    await page.route('**/*',route=>route.request().url().startsWith(url+'/')||route.request().url().startsWith('blob:')?route.continue():route.abort());
    await page.addInitScript(()=>{
      window.fxWitness={created:0,closed:0,urls:[],revoked:[]};
      const C=window.AudioContext;window.AudioContext=class extends C{constructor(){super();window.fxWitness.created++;}close(){window.fxWitness.closed++;return super.close();}};
      const create=URL.createObjectURL.bind(URL),revoke=URL.revokeObjectURL.bind(URL);
      URL.createObjectURL=f=>{const u=create(f);window.fxWitness.urls.push(u);return u;};
      URL.revokeObjectURL=u=>{window.fxWitness.revoked.push(u);return revoke(u);};
    });
    await page.goto(url);
    const parity=await page.evaluate(async()=>{
      const {makeGl}=await import('/fxRenderer.mjs'),{cpuEffects}=await import('/fx.mjs');
      const c=document.createElement('canvas');c.width=4;c.height=3;
      const r=makeGl(c),gl=r.gl,w=c.width,h=c.height;
      let prior=null,checked=0;
      try{
        for(let i=0;i<3;i++){
          const input=new Uint8Array(w*h*4).map((_,k)=>(k*31+i*47)%256);
          const settings={symmetry:[1,2,4][i],color:35,trail:60,reactivity:85},level=i*39;
          prior=cpuEffects(input,prior,w,h,settings,level);
          r.render(input,settings,level);
          const data=new Uint8Array(w*h*4);gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,data);
          for(let y=0;y<h;y++)for(let k=0;k<w*4;k++){
            if(data[(h-1-y)*w*4+k]!==prior[y*w*4+k])throw Error('Shader/CPU pixel mismatch '+i+' '+y+' '+k);
            checked++;
          }
        }
        return checked;
      }finally{r.dispose();}
    });
    assert.equal(parity,144);
    const rack=page.getByRole('region',{name:'Visual effects rack'});
    await rack.getByRole('button',{name:'Enable visual effects'}).click();
    await rack.getByLabel('Effects renderer').filter({hasText:'WebGL2 shader'}).waitFor();
    await rack.getByLabel('Effects source').selectOption('synthetic');
    await page.getByRole('button',{name:'Enqueue synthetic segment'}).click();
    await page.getByText('Loop last segment',{exact:true}).click();
    await page.getByRole('button',{name:'Play',exact:true}).click();
    const count=()=>rack.getByTestId('fx-frames').innerText().then(Number);
    await page.waitForFunction(()=>Number(document.querySelector('[data-testid=fx-frames]')?.textContent)>3);
    await rack.getByLabel('Effect symmetry').selectOption('4');
    await rack.getByLabel('Choose local audio').setInputFiles({name:'tone.wav',mimeType:'audio/wav',buffer:wav()});
    assert.equal(await page.evaluate(()=>window.fxWitness.created),0);
    await rack.getByRole('button',{name:'Play local audio'}).click();
    await rack.getByLabel('Local audio status').filter({hasText:'Playing local audio'}).waitFor();
    await page.waitForFunction(()=>Number(document.querySelector('meter[aria-label="Audio bass"]')?.value)>0);
    await page.waitForFunction(()=>parseInt(document.querySelector('[data-testid=fx-drive]')?.textContent)>0);
    await rack.getByRole('button',{name:'Pause local audio'}).click();
    await page.waitForFunction(()=>Number(document.querySelector('meter[aria-label="Audio rms"]')?.value)===0);
    await page.getByRole('button',{name:'Pause',exact:true}).click();
    await page.waitForTimeout(220);const held=await count();await page.waitForTimeout(250);assert.equal(await count(),held);
    await rack.getByLabel('WebGL effects output').evaluate(c=>c.getContext('webgl2').getExtension('WEBGL_lose_context').loseContext());
    await rack.getByLabel('Effects renderer').filter({hasText:'CPU Canvas 2D'}).waitFor();
    await page.getByRole('button',{name:'Play',exact:true}).click();
    await page.waitForFunction(n=>Number(document.querySelector('[data-testid=fx-frames]')?.textContent)>n,held);
    const ctx=await rack.getByLabel('CPU effects output').evaluate(c=>Array.from(c.getContext('2d').getImageData(0,0,1,1).data));
    assert.equal(ctx[3],255);assert(ctx.slice(0,3).some(n=>n>0));
    if(media){
      await rack.getByLabel('Effects source').selectOption('cinema');
      await page.getByLabel('Queue local MP4').setInputFiles(resolve('../runs/r02-browser/clip.mp4'));
      await page.getByRole('button',{name:'Play cinema'}).click();
      await page.getByLabel('Cinema state').filter({hasText:'PLAYING'}).waitFor();
      const before=await count();await page.waitForFunction(n=>Number(document.querySelector('[data-testid=fx-frames]')?.textContent)>n,before);
      await page.getByLabel('Cinema state').filter({hasText:'FALLBACK'}).waitFor({timeout:10000});
      const f=await count();await page.waitForFunction(n=>Number(document.querySelector('[data-testid=fx-frames]')?.textContent)>n,f);
      await page.getByRole('button',{name:'Pause cinema'}).click();
    }
    await rack.getByRole('button',{name:'Stop effects and audio'}).click();
    const witness=await page.evaluate(()=>window.fxWitness);
    assert.equal(witness.created,1);assert.equal(witness.closed,1);assert(witness.revoked.includes(witness.urls[0]));
    assert.equal(await rack.getByLabel('CPU effects output').count(),0);
    await page.reload();assert.equal(await rack.getByRole('button',{name:'Enable visual effects'}).count(),1);
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
    console.log(`R09 ${viewport.width}×${viewport.height}: 144 shader/CPU channel comparisons, audio FFT, pause, context-loss fallback, local URL/context cleanup${media?', real clip and gap source':''} PASS`);
    await page.close();
  }
  const denied=await browser.newPage();
  await denied.addInitScript(()=>{
    const original=HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext=function(type,...args){return type==='webgl2'?null:original.call(this,type,...args)};
  });
  await denied.goto(url);
  const rack=denied.getByRole('region',{name:'Visual effects rack'});
  await rack.getByRole('button',{name:'Enable visual effects'}).click();
  await rack.getByLabel('Effects renderer').filter({hasText:'CPU Canvas 2D · WebGL2 unavailable'}).waitFor();
  await rack.getByLabel('Effects backend').selectOption('cpu');
  await rack.getByLabel('Effects renderer').filter({hasText:'CPU Canvas 2D · selected'}).waitFor();
  await rack.getByRole('button',{name:'Stop effects and audio'}).click();
  await denied.close();
  console.log('R09 injected unavailable WebGL2 and explicit CPU selection PASS');
}finally{if(browser)await browser.close();await new Promise(ok=>server.close(ok));}
