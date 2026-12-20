"""R02: bounded local JPEG/PNG decode and procedural H.264/MP4 export.

No AI inference, hardware encoding, model downloads, network inputs or auto-install.
"""
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import zlib
from .core import canonical, digest, FPS
from .segment import read_bounded, unique_pairs

SCHEMA = "phimotion.photo-video-receipt.v1"
MAX_INPUT = 16 * 1024 * 1024
MAX_SIDE = 4096
MAX_PIXELS = 12_000_000
WIDTH, HEIGHT = 320, 180
MAX_VIDEO = 64 * 1024 * 1024
RIGHTS = {"owned", "licensed", "public-domain"}

def dimensions(width, height):
    if type(width) is not int or type(height) is not int or not (1 <= width <= MAX_SIDE and 1 <= height <= MAX_SIDE and width * height <= MAX_PIXELS):
        raise ValueError("image dimensions exceed R02 bounds")
    return width, height

def inspect_image(raw):
    if type(raw) is not bytes or len(raw) > MAX_INPUT:
        raise ValueError("image exceeds byte limit")
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        pos = 8
        size = None
        seen_data = False
        while pos + 12 <= len(raw):
            n = struct.unpack_from(">I", raw, pos)[0]
            if n > len(raw) - pos - 12:
                raise ValueError("truncated PNG chunk")
            kind = raw[pos+4:pos+8]
            data = raw[pos+8:pos+8+n]
            check = struct.unpack_from(">I", raw, pos+8+n)[0]
            if zlib.crc32(kind + data) & 0xffffffff != check:
                raise ValueError("PNG chunk CRC mismatch")
            if pos == 8:
                if kind != b"IHDR" or n != 13:
                    raise ValueError("missing PNG header")
                size = dimensions(*struct.unpack_from(">II", data))
            elif kind == b"IHDR":
                raise ValueError("duplicate PNG header")
            if kind in (b"acTL", b"fcTL", b"fdAT"):
                raise ValueError("animated PNG is unsupported")
            if kind == b"IDAT":
                seen_data = True
            pos += 12+n
            if kind == b"IEND":
                if n or pos != len(raw) or not seen_data or size is None:
                    raise ValueError("invalid PNG termination")
                return {"format":"png","width":size[0],"height":size[1]}
        raise ValueError("missing PNG end")
    if raw.startswith(b"\xff\xd8") and raw.endswith(b"\xff\xd9"):
        pos = 2
        size = None
        # Parse length-delimited pre-scan JPEG metadata. Accept baseline/progressive
        # stills only; decoder independently validates compressed data.
        while pos < len(raw)-2:
            if raw[pos] != 0xff:
                raise ValueError("invalid JPEG marker")
            while pos < len(raw) and raw[pos] == 0xff:
                pos += 1
            if pos >= len(raw):
                break
            marker = raw[pos]; pos += 1
            if marker in (0, 0xd8, 0xd9) or 0xd0 <= marker <= 0xd7:
                raise ValueError("unexpected JPEG marker")
            if pos+2 > len(raw):
                break
            n = struct.unpack_from(">H",raw,pos)[0]
            if n < 2 or pos+n > len(raw):
                raise ValueError("truncated JPEG segment")
            if marker in (0xc0,0xc2):
                if size is not None or n < 8 or raw[pos+2] != 8:
                    raise ValueError("unsupported JPEG frame")
                h,w=struct.unpack_from(">HH",raw,pos+3)
                size=dimensions(w,h)
            elif marker in (0xc1,0xc3,0xc5,0xc6,0xc7,0xc9,0xca,0xcb,0xcd,0xce,0xcf):
                raise ValueError("unsupported JPEG coding")
            elif marker == 0xda:
                if size is None:
                    raise ValueError("JPEG scan without frame")
                return {"format":"jpeg","width":size[0],"height":size[1]}
            pos += n
        raise ValueError("missing JPEG scan")
    raise ValueError("only bounded static PNG/JPEG bytes are supported")

def hash_file(path, limit=None):
    if path.is_symlink() or not path.is_file():
        raise ValueError("expected a regular local non-symlink file")
    h=sha256(); count=0
    with path.open("rb") as handle:
        while True:
            buf=handle.read(1024*1024)
            if not buf: break
            count+=len(buf)
            if limit is not None and count>limit:
                raise ValueError("file exceeds bound")
            h.update(buf)
    return h.hexdigest(), count

def tool(name):
    # No arbitrary executable/argument supplied via media request.
    location=shutil.which(name)
    if not location:
        raise ValueError(f"{name} unavailable; install separately")
    path=Path(location).resolve(strict=True)
    return path

def call(exe, args, payload=None, timeout=30, max_output=2*1024*1024):
    try:
        result=subprocess.run([str(exe),*args],input=payload,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                              timeout=timeout,check=False)
    except subprocess.TimeoutExpired as exc:
        raise ValueError("media process exceeded deadline") from exc
    if result.returncode:
        # Never print a raw media file, source path, metadata or tool stderr.
        raise ValueError(f"media process refused or failed (exit {result.returncode})")
    if len(result.stdout)>max_output:
        raise ValueError("media process output exceeded bound")
    return result.stdout

def identity(exe):
    version=call(exe,["-version"],timeout=10).decode("utf-8","replace").splitlines()[0]
    return {"version":version[:256],"sha256":hash_file(exe)[0]}

def media_capabilities():
    try:
        ff=tool("ffmpeg"); probe=tool("ffprobe")
        encoders=call(ff,["-hide_banner","-encoders"],timeout=10).decode("utf-8","replace")
        available=any(len(line.split())>=2 and line.split()[1]=="libx264" for line in encoders.splitlines())
        return {"schema":"phimotion.media-capabilities.v1","state":"observed" if available else "unavailable",
                "ffmpeg":identity(ff),"ffprobe":identity(probe),"libx264_advertised":available,
                "hardware_qualified":False,"model_inference":False,"authority":"none"}
    except (OSError,ValueError):
        return {"schema":"phimotion.media-capabilities.v1","state":"unavailable","hardware_qualified":False,
                "model_inference":False,"authority":"none"}

def decode_photo(ff, raw, info):
    codec="png" if info["format"]=="png" else "mjpeg"
    scale=f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2:black,setsar=1"
    data=call(ff,["-hide_banner","-loglevel","error","-xerror","-nostdin","-max_alloc","67108864",
                  "-protocol_whitelist","pipe","-threads","1","-filter_threads","1","-f","image2pipe","-c:v",codec,
                  "-i","pipe:0","-map","0:v:0","-frames:v","1","-vf",scale,
                  "-c:v","rawvideo","-threads","1","-pix_fmt","rgb24","-f","rawvideo","pipe:1"],
              raw,max_output=WIDTH*HEIGHT*3)
    if len(data)!=WIDTH*HEIGHT*3:
        raise ValueError("decoded RGB length mismatch")
    return data

def inspect_video(probe, path, seconds):
    return inspect_timed_video(probe,path,seconds*FPS,FPS,seconds)

def inspect_timed_video(probe, path, count, fps, seconds):
    # Fixed local mov demuxer; generated clips have one H264 stream and no audio.
    data=call(probe,["-v","error","-protocol_whitelist","file","-f","mov","-count_frames","-show_frames","-show_streams",
                    "-show_format","-show_entries",
                    "stream=index,codec_type,codec_name,width,height,pix_fmt,r_frame_rate,avg_frame_rate,time_base,nb_frames,nb_read_frames,duration_ts:frame=best_effort_timestamp,media_type:format=duration,format_name,size",
                    "-of","json",str(path.resolve(strict=True))],timeout=30,max_output=512*1024)
    report=json.loads(data,object_pairs_hook=unique_pairs)
    streams=report.get("streams",[])
    frames=report.get("frames",[])
    if len(streams)!=1 or len(frames)!=count:
        raise ValueError("unexpected stream or frame count")
    s=streams[0]
    if (s.get("codec_type"),s.get("codec_name"),s.get("width"),s.get("height"),s.get("pix_fmt"))!=("video","h264",WIDTH,HEIGHT,"yuv420p"):
        raise ValueError("unexpected media codec or dimensions")
    if int(s["nb_read_frames"])!=count or Fraction(s["avg_frame_rate"])!=fps or Fraction(s["r_frame_rate"])!=fps:
        raise ValueError("frame rate or decoded count mismatch")
    tb=Fraction(s["time_base"])
    if int(s["duration_ts"])*tb!=seconds or Decimal(report["format"]["duration"])!=Decimal(str(seconds)):
        raise ValueError("stream or container duration mismatch")
    for index,frame in enumerate(frames):
        if frame.get("media_type")!="video" or int(frame["best_effort_timestamp"])*tb!=Fraction(index,fps):
            raise ValueError("noncanonical frame timestamp")
    return {"codec":"h264","pixel_format":"yuv420p","width":WIDTH,"height":HEIGHT,
            "frames":len(frames),"fps":fps,"seconds":seconds,"pts":"exact-i-over-fps","audio":False}

def validate_provenance(seconds,rights,credit):
    if type(seconds) is not int or seconds not in (3,6):
        raise ValueError("duration must be 3 or 6 seconds")
    if type(rights) is not str or rights not in RIGHTS:
        raise ValueError("explicit source rights required")
    if type(credit) is not str or not credit.strip() or len(credit)>256 or any(ord(c)<32 for c in credit):
        raise ValueError("credit must be nonempty bounded single-line text")

def photo_video(image, out, seconds, rights, credit):
    validate_provenance(seconds,rights,credit)
    image=Path(image)
    raw=read_bounded(image,MAX_INPUT)
    info=inspect_image(raw)
    caps=media_capabilities()
    if caps["state"]!="observed":
        raise ValueError("FFmpeg/FFprobe/libx264 unavailable")
    ff=tool("ffmpeg"); probe=tool("ffprobe")
    rgb=decode_photo(ff,raw,info)
    out=Path(out)
    out.mkdir(parents=False,exist_ok=False)
    pending=out/"clip.pending.mp4"
    count=seconds*FPS
    # Continuous 1.00→1.08 centered zoom, no hallucinated motion or generated frames.
    z=f"zoompan=z='1+0.08*on/{count-1}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={count}:s={WIDTH}x{HEIGHT}:fps={FPS}"
    call(ff,["-hide_banner","-loglevel","error","-xerror","-nostdin","-n","-max_alloc","67108864",
             "-protocol_whitelist","pipe,file","-threads","1","-filter_threads","1","-f","rawvideo",
             "-pixel_format","rgb24","-video_size",f"{WIDTH}x{HEIGHT}","-framerate",str(FPS),"-i","pipe:0",
             "-map","0:v:0","-an","-sn","-dn","-vf",z,"-frames:v",str(count),
             "-c:v","libx264","-preset","fast","-crf","20","-pix_fmt","yuv420p","-threads","1",
             "-map_metadata","-1","-map_chapters","-1","-movflags","+faststart","-f","mp4",str(pending.resolve())],
         rgb,timeout=60)
    clip_sha,num=hash_file(pending,MAX_VIDEO)
    observed=inspect_video(probe,pending,seconds)
    body={"schema":SCHEMA,"state":"PROCEDURAL_MEDIA_COMPLETE","authority":"none",
          "source":info|{"sha256":digest(raw),"bytes":len(raw),"rights_declared":rights,"credit":credit,
                         "decoded_rgb_sha256":digest(rgb)},
          "render":{"method":"center-zoom-1-to-1.08","model_inference":False,"hardware_acceleration":False},
          "tools":{"ffmpeg":caps["ffmpeg"],"ffprobe":caps["ffprobe"]},
          "output":{"file":"clip.mp4","bytes":num,"sha256":clip_sha,"observed":observed}}
    # No valid receipt until actual closed media independently passes verification.
    os.rename(pending,out/"clip.mp4")
    with (out/"receipt.pending").open("xb") as handle:
        handle.write(canonical({"body":body,"sha256":digest(canonical(body))}))
        handle.flush();os.fsync(handle.fileno())
    os.replace(out/"receipt.pending",out/"receipt.json")
    return body

def verify_video(out,image=None):
    out=Path(out)
    if out.is_symlink() or not out.is_dir() or {p.name for p in out.iterdir()}!={"receipt.json","clip.mp4"}:
        raise ValueError("incomplete or unexpected media output")
    raw=read_bounded(out/"receipt.json",65536)
    record=json.loads(raw,object_pairs_hook=unique_pairs)
    if type(record) is not dict or set(record)!={"body","sha256"} or raw!=canonical(record):
        raise ValueError("noncanonical media receipt")
    body=record["body"]
    if type(body) is not dict or set(body)!={"schema","state","authority","source","render","tools","output"} or record["sha256"]!=digest(canonical(body)):
        raise ValueError("receipt digest mismatch")
    if body["schema"]!=SCHEMA or body["state"]!="PROCEDURAL_MEDIA_COMPLETE" or body["authority"]!="none" or body["render"]!={"method":"center-zoom-1-to-1.08","model_inference":False,"hardware_acceleration":False}:
        raise ValueError("unsupported media receipt")
    source=body["source"];output=body["output"]
    if set(source)!={"format","width","height","sha256","bytes","rights_declared","credit","decoded_rgb_sha256"} or set(output)!={"file","bytes","sha256","observed"} or output["file"]!="clip.mp4":
        raise ValueError("invalid media receipt fields")
    seconds=output["observed"]["seconds"]
    validate_provenance(seconds,source["rights_declared"],source["credit"])
    dimensions(source["width"],source["height"])
    if source["format"] not in ("png","jpeg") or type(source["bytes"]) is not int or not 0<source["bytes"]<=MAX_INPUT:
        raise ValueError("invalid source fields")
    for value in (source["sha256"],source["decoded_rgb_sha256"],output["sha256"]):
        if type(value) is not str or len(value)!=64 or any(c not in "0123456789abcdef" for c in value):
            raise ValueError("invalid fingerprint")
    h,n=hash_file(out/"clip.mp4",MAX_VIDEO)
    if h!=output["sha256"] or n!=output["bytes"]:
        raise ValueError("media bytes mismatch")
    actual=inspect_video(tool("ffprobe"),out/"clip.mp4",seconds)
    if canonical(actual)!=canonical(output["observed"]):
        raise ValueError("media observation mismatch")
    source_checked=False
    if image is not None:
        image_raw=read_bounded(Path(image),MAX_INPUT)
        if digest(image_raw)!=source["sha256"] or len(image_raw)!=source["bytes"] or any(source[k]!=v for k,v in inspect_image(image_raw).items()):
            raise ValueError("source fingerprint mismatch")
        # Different tool versions may decode differently; never silently accept that drift.
        if digest(decode_photo(tool("ffmpeg"),image_raw,inspect_image(image_raw)))!=source["decoded_rgb_sha256"]:
            raise ValueError("decoded source RGB mismatch")
        source_checked=True
    return {"schema":"phimotion.verify-video.v1","state":"MEDIA_INTEGRITY_VERIFIED","receipt_sha256":record["sha256"],
            "observed":actual,"source_rechecked":source_checked,"authority":"none"}
