import {FX_WIDTH,FX_HEIGHT,cpuEffects,effectParameters} from './fx.mjs';
const VERT=`#version 300 es
void main(){vec2 p=vec2((gl_VertexID==1)?3.:-1.,(gl_VertexID==2)?3.:-1.);gl_Position=vec4(p,0.,1.);}`;
const FRAG=`#version 300 es
precision highp float;precision highp int;
uniform sampler2D frameTex,priorTex;
uniform ivec2 size;
uniform int symmetry,tint,trail,gain,hasPrior;
out vec4 color;
void main(){
 ivec2 p=ivec2(gl_FragCoord.xy);ivec2 q=p;
 if(symmetry>=2)q.x=min(q.x,size.x-1-q.x);
 if(symmetry==4)q.y=min(q.y,size.y-1-q.y);
 ivec3 raw=ivec3(round(texelFetch(frameTex,q,0).rgb*255.0));
 ivec3 mixed=(raw*(100-tint)+raw.gbr*tint+50)/100;
 ivec3 boosted=min(ivec3(255),(mixed*gain+50)/100);
 ivec3 prev=ivec3(round(texelFetch(priorTex,p,0).rgb*255.0));
 ivec3 result=hasPrior==0?boosted:(boosted*(100-trail)+prev*trail+50)/100;
 color=vec4(vec3(result)/255.0,1.0);
}`;
export function makeCpu(canvas){
  const ctx=canvas.getContext('2d',{alpha:false});
  if(!ctx)throw Error('Canvas 2D unavailable');
  let prior=null;
  return {kind:'CPU Canvas 2D',render(input,s,l){
    prior=cpuEffects(input,prior,canvas.width,canvas.height,s,l);
    ctx.putImageData(new ImageData(prior,canvas.width,canvas.height),0,0);
  },reset(){prior=null;ctx.clearRect(0,0,canvas.width,canvas.height)},dispose(){prior=null;ctx.clearRect(0,0,canvas.width,canvas.height)}};
}
export function makeGl(canvas){
  const gl=canvas.getContext('webgl2',{alpha:false,antialias:false,depth:false,stencil:false,preserveDrawingBuffer:true});
  if(!gl||gl.isContextLost())throw Error('WebGL2 unavailable');
  const w=canvas.width,h=canvas.height;
  if(w<1||h<1||w>FX_WIDTH||h>FX_HEIGHT)throw Error('WebGL frame outside bound');
  const shaders=[],textures=[],fbos=[];let program=null,vao=null,disposed=false,previous=0,hasPrior=false;
  function dispose(){
    if(disposed)return;disposed=true;
    if(!gl.isContextLost()){
      gl.bindFramebuffer(gl.FRAMEBUFFER,null);
      for(const f of fbos)gl.deleteFramebuffer(f);
      for(const t of textures)gl.deleteTexture(t);
      for(const s of shaders)gl.deleteShader(s);
      if(vao)gl.deleteVertexArray(vao);if(program)gl.deleteProgram(program);
      gl.clearColor(0,0,0,1);gl.clear(gl.COLOR_BUFFER_BIT);
    }
  }
  function shader(type,source){
    const s=gl.createShader(type);if(!s)throw Error('Shader allocation failed');shaders.push(s);
    gl.shaderSource(s,source);gl.compileShader(s);
    if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error('Shader compile failed');
    return s;
  }
  function texture(){
    const t=gl.createTexture();if(!t)throw Error('Texture allocation failed');textures.push(t);
    gl.bindTexture(gl.TEXTURE_2D,t);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA8,w,h,0,gl.RGBA,gl.UNSIGNED_BYTE,null);
    return t;
  }
  try{
    program=gl.createProgram();if(!program)throw Error('Program allocation failed');
    gl.attachShader(program,shader(gl.VERTEX_SHADER,VERT));gl.attachShader(program,shader(gl.FRAGMENT_SHADER,FRAG));
    gl.linkProgram(program);if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error('Shader link failed');
    vao=gl.createVertexArray();if(!vao)throw Error('VAO allocation failed');gl.bindVertexArray(vao);
    gl.useProgram(program);gl.disable(gl.DITHER);gl.disable(gl.BLEND);
    const inputTex=texture(),history=[texture(),texture()];
    for(const t of history){
      const f=gl.createFramebuffer();if(!f)throw Error('Framebuffer allocation failed');fbos.push(f);
      gl.bindFramebuffer(gl.FRAMEBUFFER,f);gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,t,0);
      if(gl.checkFramebufferStatus(gl.FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE)throw Error('Framebuffer incomplete');
    }
    const uniform=Object.fromEntries(['frameTex','priorTex','size','symmetry','tint','trail','gain','hasPrior'].map(k=>[k,gl.getUniformLocation(program,k)]));
    gl.uniform1i(uniform.frameTex,0);gl.uniform1i(uniform.priorTex,1);gl.uniform2i(uniform.size,w,h);
    gl.viewport(0,0,w,h);gl.bindFramebuffer(gl.FRAMEBUFFER,null);
    if(gl.getError()!==gl.NO_ERROR)throw Error('WebGL initialization failed');
    return {kind:'WebGL2 shader',gl,render(input,s,l){
      if(disposed||gl.isContextLost())throw Error('WebGL context lost');
      if(!(input instanceof Uint8Array||input instanceof Uint8ClampedArray)||input.length!==w*h*4)throw Error('Invalid RGBA frame');
      const p=effectParameters(s,l),next=1-previous;
      gl.bindFramebuffer(gl.FRAMEBUFFER,fbos[next]);
      gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,inputTex);
      gl.texSubImage2D(gl.TEXTURE_2D,0,0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,input);
      gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,history[previous]);
      for(const k of ['symmetry','tint','trail','gain'])gl.uniform1i(uniform[k],p[k]);
      gl.uniform1i(uniform.hasPrior,hasPrior?1:0);gl.drawArrays(gl.TRIANGLES,0,3);
      // FBO y=0 is source top row. Flip only when presenting to the canvas.
      gl.bindFramebuffer(gl.READ_FRAMEBUFFER,fbos[next]);gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER,null);
      gl.blitFramebuffer(0,0,w,h,0,h,w,0,gl.COLOR_BUFFER_BIT,gl.NEAREST);
      gl.bindFramebuffer(gl.FRAMEBUFFER,null);
      if(gl.isContextLost()||gl.getError()!==gl.NO_ERROR)throw Error('WebGL render refused');
      previous=next;hasPrior=true;
    },reset(){hasPrior=false;gl.bindFramebuffer(gl.FRAMEBUFFER,null);gl.clearColor(0,0,0,1);gl.clear(gl.COLOR_BUFFER_BIT)},dispose};
  }catch(e){dispose();throw e;}
}
