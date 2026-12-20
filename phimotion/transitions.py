"""R06: bounded CPU frame interpolation and procedural bridge export.
Only actual verified R02 input artifacts; no model dispatch or optical flow.
"""
from pathlib import Path
import json
import os
from .core import canonical, digest, FPS
from .media import (WIDTH, HEIGHT, MAX_VIDEO, hash_file, tool, call,
                    media_capabilities, inspect_timed_video, verify_video)
from .segment import read_bounded, unique_pairs

SCHEMA="phimotion.motion-receipt.v1"
STRIDE=WIDTH*HEIGHT*3
MAX_RAW=6*24*STRIDE
METHODS={"crossfade","slide-morph","linear-2x"}

def blend(a,b,width,height,n,d,method="crossfade"):
    if (type(a) is not bytes or type(b) is not bytes or type(width) is not int
            or type(height) is not int or not 1<=width<=WIDTH or not 1<=height<=HEIGHT
            or len(a)!=width*height*3 or len(b)!=len(a) or type(n) is not int
            or type(d) is not int or not 1<=d<=144 or not 0<=n<=d
            or method not in ("crossfade","slide-morph")):
        raise ValueError("invalid RGB blend contract")
    if n==0:return a
    if n==d:return b
    if method=="crossfade":
        return bytes(((d-n)*x+n*y+d//2)//d for x,y in zip(a,b))
    # Small opposing, edge-clamped horizontal spatial warp. Not learned
    # correspondence, depth, or optical flow. Zero displacement at endpoints.
    offset=(16*n*(d-n)+d*d//2)//(d*d)
    result=bytearray(len(a))
    for y in range(height):
        row=y*width*3
        for x in range(width):
            ai=row+min(width-1,x+offset)*3
            bi=row+max(0,x-offset)*3
            i=row+x*3
            for c in range(3):
                result[i+c]=((d-n)*a[ai+c]+n*b[bi+c]+d//2)//d
    return bytes(result)

def reference(a,b,width,height,n,d,method):
    # Independent scalar addressing and quotient/remainder rounding.
    if method=="crossfade":
        def rounded(x,y):
            q,r=divmod(x*(d-n)+y*n,d)
            return q+int(2*r>=d)
        return bytes(rounded(x,y) for x,y in zip(a,b))
    offset=(16*n*(d-n)*2+d*d)//(2*d*d)
    out=bytearray(len(a))
    for i in range(len(a)):
        pixel,channel=divmod(i,3)
        y,x=divmod(pixel,width)
        ax=max(0,min(width-1,x+offset));bx=max(0,min(width-1,x-offset))
        q,r=divmod(a[(y*width+ax)*3+channel]*(d-n)+b[(y*width+bx)*3+channel]*n,d)
        out[i]=q+int(2*r>=d)
    return bytes(out)

def decode(ff,path,count):
    if type(count) is not int or not 1<=count<=144:
        raise ValueError("invalid frame count")
    data=call(ff,["-hide_banner","-loglevel","error","-xerror","-nostdin",
                  "-max_alloc","67108864","-protocol_whitelist","file","-threads","1",
                  "-f","mov","-i",str(path.resolve(strict=True)),"-map","0:v:0",
                  "-frames:v",str(count),"-c:v","rawvideo","-threads","1",
                  "-pix_fmt","rgb24","-f","rawvideo","pipe:1"],timeout=60,max_output=count*STRIDE)
    if len(data)!=count*STRIDE:raise ValueError("decoded RGB frame bytes mismatch")
    return data

def input_clip(directory,ff):
    root=Path(directory)
    verdict=verify_video(root)
    clip=root/"clip.mp4"
    identity=hash_file(clip,MAX_VIDEO)
    meta={"receipt_sha256":verdict["receipt_sha256"],"clip_sha256":identity[0],
          "bytes":identity[1],"frames":verdict["observed"]["frames"],
          "seconds":verdict["observed"]["seconds"]}
    data=decode(ff,clip,meta["frames"])
    # Revalidate file custody after decode; not a hostile same-user race defense.
    if hash_file(clip,MAX_VIDEO)!=identity or verify_video(root)["receipt_sha256"]!=meta["receipt_sha256"]:
        raise ValueError("source changed during decode")
    return meta,data

def specification(method,bridge_frames,source_count):
    if method not in METHODS:raise ValueError("unsupported transform")
    if method=="linear-2x":
        if source_count!=1 or bridge_frames is not None:raise ValueError("interpolation needs exactly one source")
    elif source_count!=2 or type(bridge_frames) is not int or bridge_frames not in (6,12):
        raise ValueError("bridge requires two sources and six or twelve samples")
    return {"method":method,"bridge_frames":bridge_frames}

def frames(spec,decoded,independent=False):
    transform=reference if independent else blend
    method=spec["method"]
    if method=="linear-2x":
        raw=decoded[0]
        for offset in range(0,len(raw),STRIDE):
            a=raw[offset:offset+STRIDE]
            b=raw[offset+STRIDE:offset+2*STRIDE] or a
            yield a
            yield transform(a,b,WIDTH,HEIGHT,1,2,"crossfade")
    else:
        a=decoded[0][-STRIDE:];b=decoded[1][:STRIDE]
        n=spec["bridge_frames"]
        for i in range(1,n+1):
            yield transform(a,b,WIDTH,HEIGHT,i,n+1,method)

def timing(spec,metas):
    if spec["method"]=="linear-2x":
        return metas[0]["frames"]*2,24,metas[0]["seconds"]
    count=spec["bridge_frames"]
    return count,FPS,0.5 if count==6 else 1

def metrics(a,b):
    if len(a)!=len(b) or not a:raise ValueError("metric shape mismatch")
    total=0;maximum=0
    for x,y in zip(a,b):
        error=abs(x-y);total+=error
        if error>maximum:maximum=error
    return {"mean_absolute_rgb_milli":(1000*total+len(a)//2)//len(a),"max_absolute_channel":maximum}

def quality(spec,decoded,raw,encoded):
    result={"encoded_vs_raw":metrics(raw,encoded)}
    if spec["method"]=="linear-2x":
        original=decoded[0]
        count=len(original)//STRIDE
        result["original_samples_exact_raw"]=all(
            raw[2*i*STRIDE:(2*i+1)*STRIDE]==original[i*STRIDE:(i+1)*STRIDE] for i in range(count))
        if not result["original_samples_exact_raw"]:raise ValueError("original decoded samples altered")
    else:
        a=decoded[0][-STRIDE:];b=decoded[1][:STRIDE]
        result["direct_cut"]=metrics(a,b)
        result["raw_entry"]=metrics(a,raw[:STRIDE])
        result["raw_exit"]=metrics(raw[-STRIDE:],b)
        result["encoded_entry"]=metrics(a,encoded[:STRIDE])
        result["encoded_exit"]=metrics(encoded[-STRIDE:],b)
    return result

def encode(ff,pending,raw,count,fps):
    call(ff,["-hide_banner","-loglevel","error","-xerror","-nostdin","-n","-max_alloc","67108864",
             "-protocol_whitelist","pipe,file","-threads","1","-f","rawvideo","-pixel_format","rgb24",
             "-video_size",f"{WIDTH}x{HEIGHT}","-framerate",str(fps),"-i","pipe:0",
             "-map","0:v:0","-an","-sn","-dn","-frames:v",str(count),"-c:v","libx264",
             "-preset","fast","-crf","20","-pix_fmt","yuv420p","-threads","1","-map_metadata","-1",
             "-map_chapters","-1","-movflags","+faststart","-f","mp4",str(pending.resolve())],
         raw,timeout=90)

def generate_motion(sources,out,method,bridge_frames=None):
    spec=specification(method,bridge_frames,len(sources))
    out=Path(out)
    if out.exists() or out.is_symlink():raise FileExistsError("motion output already exists")
    resolved=out.resolve()
    if any(resolved.is_relative_to(Path(source).resolve(strict=True)) for source in sources):
        raise ValueError("motion output cannot be inside a source artifact")
    caps=media_capabilities()
    if caps["state"]!="observed":raise ValueError("FFmpeg/ffprobe/libx264 unavailable")
    ff=tool("ffmpeg");probe=tool("ffprobe")
    pairs=[input_clip(p,ff) for p in sources]
    metas=[p[0] for p in pairs];decoded=[p[1] for p in pairs]
    count,fps,seconds=timing(spec,metas)
    raw=b"".join(frames(spec,decoded))
    if len(raw)!=count*STRIDE or len(raw)>MAX_RAW:raise ValueError("transform frame count mismatch")
    # Store raw RGB evidence separately; source artifacts are untouched.
    out.mkdir(exist_ok=False)
    with (out/"frames.rgb").open("xb") as f:
        f.write(raw);f.flush();os.fsync(f.fileno())
    pending=out/"clip.pending.mp4"
    encode(ff,pending,raw,count,fps)
    actual=inspect_timed_video(probe,pending,count,fps,seconds)
    encoded=decode(ff,pending,count)
    h,size=hash_file(pending,MAX_VIDEO)
    for source,meta in zip(sources,metas):
        if verify_video(Path(source))["receipt_sha256"]!=meta["receipt_sha256"]:
            raise ValueError("source changed before completion")
    body={"schema":SCHEMA,"authority":"none","state":"CPU_MOTION_COMPLETE",
          "model_inference":False,"spec":spec,"sources":metas,
          "raw":{"file":"frames.rgb","bytes":len(raw),"sha256":digest(raw),
                 "frame_sha256":[digest(raw[i:i+STRIDE]) for i in range(0,len(raw),STRIDE)]},
          "output":{"file":"clip.mp4","bytes":size,"sha256":h,"observed":actual},
          "quality":quality(spec,decoded,raw,encoded),
          "tools":{"ffmpeg":caps["ffmpeg"],"ffprobe":caps["ffprobe"]}}
    os.rename(pending,out/"clip.mp4")
    with (out/"receipt.pending").open("xb") as f:
        f.write(canonical({"body":body,"sha256":digest(canonical(body))}));f.flush();os.fsync(f.fileno())
    os.replace(out/"receipt.pending",out/"receipt.json")
    return body

def verify_motion(out,sources):
    out=Path(out)
    if out.is_symlink() or not out.is_dir() or {p.name for p in out.iterdir()}!={"receipt.json","frames.rgb","clip.mp4"}:
        raise ValueError("incomplete or unexpected motion artifact")
    payload=read_bounded(out/"receipt.json",65536)
    e=json.loads(payload,object_pairs_hook=unique_pairs)
    if (type(e) is not dict or set(e)!={"body","sha256"} or canonical(e)!=payload
            or digest(canonical(e["body"]))!=e["sha256"]):
        raise ValueError("invalid motion receipt")
    b=e["body"]
    if (type(b) is not dict or set(b)!={"schema","authority","state","model_inference","spec","sources","raw","output","quality","tools"}
            or b["schema"]!=SCHEMA or b["authority"]!="none" or b["state"]!="CPU_MOTION_COMPLETE"
            or b["model_inference"] is not False):
        raise ValueError("unsupported motion evidence")
    spec=specification(b["spec"]["method"],b["spec"]["bridge_frames"],len(sources))
    if spec!=b["spec"]:raise ValueError("unexpected transform specification")
    ff=tool("ffmpeg");probe=tool("ffprobe")
    pairs=[input_clip(p,ff) for p in sources]
    metas=[p[0] for p in pairs];decoded=[p[1] for p in pairs]
    if metas!=b["sources"]:raise ValueError("source receipt mismatch")
    count,fps,seconds=timing(spec,metas)
    raw=read_bounded(out/"frames.rgb",MAX_RAW)
    if len(raw)!=count*STRIDE:
        raise ValueError("independent raw scalar reconstruction length mismatch")
    seen=0
    for i,expected in enumerate(frames(spec,decoded,True)):
        if raw[i*STRIDE:(i+1)*STRIDE]!=expected:
            raise ValueError("independent raw scalar reconstruction mismatch")
        seen+=1
    if seen!=count:raise ValueError("independent raw scalar reconstruction count mismatch")
    raw_meta={"file":"frames.rgb","bytes":len(raw),"sha256":digest(raw),
              "frame_sha256":[digest(raw[i:i+STRIDE]) for i in range(0,len(raw),STRIDE)]}
    if raw_meta!=b["raw"]:raise ValueError("raw digest mismatch")
    h,size=hash_file(out/"clip.mp4",MAX_VIDEO)
    actual=inspect_timed_video(probe,out/"clip.mp4",count,fps,seconds)
    if b["output"]!={"file":"clip.mp4","bytes":size,"sha256":h,"observed":actual}:
        raise ValueError("encoded output or timing mismatch")
    encoded=decode(ff,out/"clip.mp4",count)
    if quality(spec,decoded,raw,encoded)!=b["quality"]:
        raise ValueError("decoded quality witness mismatch")
    return {"schema":"phimotion.verify-motion.v1","state":"MOTION_INTEGRITY_VERIFIED",
            "receipt_sha256":e["sha256"],"observed":actual,"quality":b["quality"],
            "source_rechecked":True,"authority":"none"}
