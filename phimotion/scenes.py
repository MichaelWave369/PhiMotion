"""R07: bounded local scene history, content-addressed anchors, prompt proposals.
No model invocation, permission grant or semantic inference.
"""
import base64
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import re
import uuid
import os
from .core import canonical,digest,FPS
from .guardian import read_record,write_record
from .adapters import local_root,plain
from .media import verify_video,tool,hash_file,WIDTH,HEIGHT,MAX_VIDEO
from .transitions import verify_motion,decode,SCHEMA as MOTION_SCHEMA,STRIDE
from .segment import read_bounded

PROJECT="phimotion.scene-project.v1"
EVENT="phimotion.scene-event.v1"
REPORT="phimotion.scene-report.v1"
MAX_BEATS=12
MAX_EVENTS=48
HEX=re.compile(r"^[a-f0-9]{64}$")


def valid_hash(value):
    return type(value) is str and HEX.fullmatch(value) is not None


def text_field(value,limit):
    if (type(value) is not str or not value.strip() or len(value)>limit
            or any(ord(c)<32 or 0xd800<=ord(c)<=0xdfff for c in value)):
        raise ValueError("expected bounded single-line scene text")
    return value


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def project_valid(p):
    if (type(p) is not dict or set(p)!={"schema","id","title","intent","style","beats","authority"}
            or p["schema"]!=PROJECT or p["authority"]!="none"
            or type(p["id"]) is not str or not re.fullmatch(r"[a-f0-9]{32}",p["id"])
            or type(p["beats"]) is not list or not 1<=len(p["beats"])<=MAX_BEATS):
        raise ValueError("invalid scene project")
    text_field(p["title"],128);text_field(p["intent"],600);text_field(p["style"],300)
    for beat in p["beats"]:text_field(beat,400)
    return p


def init(root,title,intent,style,beats):
    if not isinstance(beats,(list,tuple)):raise ValueError("expected authored beat sequence")
    body=project_valid({"schema":PROJECT,"id":uuid.uuid4().hex,"title":title,
               "intent":intent,"style":style,"beats":list(beats),"authority":"none"})
    root=Path(root).absolute()
    local_root(root.parent)
    root.mkdir(exist_ok=False)
    (root/"events").mkdir();(root/"anchors").mkdir()
    write_record(root/"project.json",body)
    return {"state":"PROJECT_CREATED","project_sha256":digest(canonical(body)),"project":body}


def proposal(p,project_sha,scenes,seconds):
    if type(seconds) is not int or seconds not in (3,6):
        raise ValueError("scene target must be 3 or 6 seconds")
    ordinal=len(scenes)+1
    if ordinal>len(p["beats"]):raise ValueError("all authored beats are complete")
    beat=p["beats"][ordinal-1]
    prior=scenes[-1] if scenes else None
    anchor=prior["payload"]["anchors"]["last"]["sha256"] if prior else None
    prior_event=prior["sha256"] if prior else None
    prompt=f"Project intent: {p['intent']}\nVisual style: {p['style']}\n"
    if prior:
        prompt+=f"Previous authored beat: {p['beats'][ordinal-2]}\nContinuity reference: use the prior decoded end-frame anchor ({anchor}) if the selected adapter supports image conditioning. Preserve visual identity unless the next beat changes it.\n"
    else:
        prompt+="First scene: establish the authored setting and visual identity. No previous anchor.\n"
    prompt+=f"Next authored beat {ordinal}: {beat}\nTarget duration: {seconds} seconds. The result requires human review."
    seed=int(digest(canonical({"project_sha256":project_sha,"ordinal":ordinal,"prior_anchor":anchor,"beat":beat}))[:8],16)
    return {"ordinal":ordinal,"beat":beat,"seconds":seconds,"seed":seed,
            "prior_scene_event_sha256":prior_event,"prior_anchor_sha256":anchor,
            "prompt":prompt,"state":"PROPOSAL_ONLY","authority":"none"}


def anchor_validate(row,index,fps):
    if (type(row) is not dict or set(row)!={"sha256","bytes","width","height","sample_index","pts_num","pts_den"}
            or not valid_hash(row["sha256"]) or any(type(row[k]) is not int for k in ("bytes","width","height","sample_index","pts_num","pts_den")) or row["bytes"]!=STRIDE
            or row["width"]!=WIDTH or row["height"]!=HEIGHT or row["sample_index"]!=index
            or row["pts_num"]!=index or row["pts_den"]!=fps):
        raise ValueError("invalid anchor descriptor")
    return row["sha256"]


def validate_clip(row,seconds):
    if (type(row) is not dict or set(row)!={"schema","receipt_sha256","clip_sha256","bytes","observed"}
            or row["schema"] not in ("phimotion.photo-video-receipt.v1",MOTION_SCHEMA)
            or not valid_hash(row["receipt_sha256"]) or not valid_hash(row["clip_sha256"])
            or type(row["bytes"]) is not int or not 0<row["bytes"]<=MAX_VIDEO):
        raise ValueError("invalid clip evidence")
    o=row["observed"]
    if (type(o) is not dict or set(o)!={"codec","pixel_format","width","height","frames","fps","seconds","pts","audio"}
            or any(type(o[k]) is not int for k in ("width","height","frames","fps","seconds"))
            or o["codec"]!="h264" or o["pixel_format"]!="yuv420p" or o["width"]!=WIDTH or o["height"]!=HEIGHT
            or type(o["fps"]) is not int or o["fps"] not in (12,24) or o["seconds"]!=seconds
            or type(o["seconds"]) is not int or o["frames"]!=seconds*o["fps"]
            or o["pts"]!="exact-i-over-fps" or o["audio"] is not False
            or (row["schema"]=="phimotion.photo-video-receipt.v1" and o["fps"]!=FPS)):
        raise ValueError("scene clip does not match verified duration or media contract")
    return o


def replay(root,allow_writer=False):
    root=local_root(root)
    plain(root/"events",True);plain(root/"anchors",True)
    if not allow_writer and (root/"writer").exists():
        raise ValueError("writer present; interrupted or active scene operation; recovery required")
    p=read_record(root/"project.json")
    project=project_valid(p["body"])
    prev=p["sha256"];pending=None;accepted=[];rows=[];abandoned=0
    anchor_hashes=set();clip_hashes=set();receipt_hashes=set()
    files=sorted((root/"events").iterdir())
    if len(files)>MAX_EVENTS:raise ValueError("scene journal capacity reached")
    for i,path in enumerate(files,1):
        if path.name!=f"{i:03d}.json":raise ValueError("unexpected, missing or incomplete event")
        e=read_record(path);b=e["body"]
        if (type(b) is not dict or set(b)!={"schema","seq","previous","project_sha256","kind","utc","payload"}
                or b["schema"]!=EVENT or type(b["seq"]) is not int or b["seq"]!=i or b["previous"]!=prev or b["project_sha256"]!=p["sha256"]
                or type(b["utc"]) is not str or len(b["utc"])>40 or type(b["payload"]) is not dict):
            raise ValueError("invalid scene event chain")
        data=b["payload"];kind=b["kind"]
        if kind=="PLAN":
            if pending is not None or canonical(data)!=canonical(proposal(project,p["sha256"],accepted,data["seconds"])):
                raise ValueError("invalid or conflicting next-scene proposal")
            pending=e
        elif kind=="ABANDON":
            if (pending is None or set(data)!={"plan_sha256","reason"} or data["plan_sha256"]!=pending["sha256"]):
                raise ValueError("abandonment does not match active proposal")
            text_field(data["reason"],300);pending=None;abandoned+=1
        elif kind=="RECORD":
            if (pending is None or set(data)!={"plan_sha256","ordinal","clip","anchors","semantic_match_verified"}
                    or data["plan_sha256"]!=pending["sha256"] or type(data["ordinal"]) is not int or data["ordinal"]!=len(accepted)+1
                    or data["semantic_match_verified"] is not False):
                raise ValueError("scene record does not match pending proposal")
            o=validate_clip(data["clip"],pending["body"]["payload"]["seconds"])
            ck=data["clip"]["clip_sha256"];rk=data["clip"]["receipt_sha256"]
            if ck in clip_hashes or rk in receipt_hashes:raise ValueError("duplicate source lineage")
            clip_hashes.add(ck);receipt_hashes.add(rk)
            if type(data["anchors"]) is not dict or set(data["anchors"])!={"first","last"}:
                raise ValueError("missing visual anchors")
            for key,idx in (("first",0),("last",o["frames"]-1)):
                h=anchor_validate(data["anchors"][key],idx,o["fps"])
                if h not in anchor_hashes:
                    raw=read_bounded(root/"anchors"/(h+".rgb"),STRIDE)
                    if len(raw)!=STRIDE or digest(raw)!=h:raise ValueError("anchor bytes mismatch")
                    anchor_hashes.add(h)
            accepted.append({"sha256":e["sha256"],"payload":data});pending=None
        else:raise ValueError("unknown scene event")
        rows.append(e);prev=e["sha256"]
    if {q.name for q in (root/"anchors").iterdir()}!={h+".rgb" for h in anchor_hashes}:
        raise ValueError("unexpected or incomplete anchor evidence; recovery required")
    if {q.name for q in root.iterdir()}!=({"project.json","events","anchors"}|({"writer"} if allow_writer and (root/"writer").exists() else set())):
        raise ValueError("unexpected scene workspace entries")
    if not allow_writer and (root/"writer").exists():raise ValueError("scene writer appeared during replay")
    return {"root":root,"project":p,"head":prev,"events":rows,"scenes":accepted,"pending":pending,
            "abandoned":abandoned,"clip_hashes":clip_hashes,"receipt_hashes":receipt_hashes}


@contextmanager
def writer(root):
    root=replay(root)["root"];lock=root/"writer"
    lock.mkdir(exist_ok=False)
    try:
        yield replay(root,allow_writer=True)
    except BaseException:
        # If an incomplete record or orphan anchor exists, keep the lock.
        # Never erase evidence or infer that a lost writer can be retried.
        try:replay(root,allow_writer=True)
        except (ValueError,OSError,KeyError,TypeError):pass
        else:lock.rmdir()
        raise
    else:
        # Success is returned only after a complete independent replay.
        # A corrupt final state raises and leaves the reservation intact.
        replay(root,allow_writer=True)
        lock.rmdir()


def append(state,kind,payload):
    seq=len(state["events"])+1
    if seq>MAX_EVENTS:raise ValueError("scene journal capacity reached")
    body={"schema":EVENT,"seq":seq,"previous":state["head"],"project_sha256":state["project"]["sha256"],
          "kind":kind,"utc":utc(),"payload":payload}
    write_record(state["root"]/"events"/f"{seq:03d}.json",body)
    return {"body":body,"sha256":digest(canonical(body))}


def next_scene(root,seconds=3):
    with writer(root) as s:
        if s["pending"] is not None:raise ValueError("existing scene proposal must be recorded or abandoned")
        if len(s["events"])>=MAX_EVENTS-1:raise ValueError("no room for proposal and terminal evidence")
        payload=proposal(s["project"]["body"],s["project"]["sha256"],s["scenes"],seconds)
        e=append(s,"PLAN",payload)
    return {"state":"PROPOSAL_ONLY","plan_sha256":e["sha256"],"proposal":payload,"authority":"none"}


def abandon(root,plan_sha,reason):
    text_field(reason,300)
    with writer(root) as s:
        if s["pending"] is None or s["pending"]["sha256"]!=plan_sha:raise ValueError("stale or unknown proposal")
        e=append(s,"ABANDON",{"plan_sha256":plan_sha,"reason":reason})
    return {"state":"ABANDONED","event_sha256":e["sha256"],"authority":"none"}


def clip_evidence(directory,sources):
    clip=local_root(directory)
    initial=read_record(clip/"receipt.json")
    schema=initial["body"].get("schema")
    if schema=="phimotion.photo-video-receipt.v1":
        if sources:raise ValueError("R02 clip does not accept derivative source arguments")
        verdict=verify_video(clip)
    elif schema==MOTION_SCHEMA:
        verdict=verify_motion(clip,sources)
    else:raise ValueError("unsupported clip receipt")
    h,size=hash_file(clip/"clip.mp4",MAX_VIDEO)
    output=initial["body"]["output"]
    if (h,size)!=(output["sha256"],output["bytes"]) or verdict["receipt_sha256"]!=initial["sha256"]:
        raise ValueError("clip identity changed before anchor capture")
    row={"schema":schema,"receipt_sha256":verdict["receipt_sha256"],"clip_sha256":h,
         "bytes":size,"observed":verdict["observed"]}
    validate_clip(row,verdict["observed"]["seconds"])
    if row["observed"]["seconds"] not in (3,6):
        raise ValueError("bridges are not complete scene segments")
    raw=decode(tool("ffmpeg"),clip/"clip.mp4",row["observed"]["frames"])
    if hash_file(clip/"clip.mp4",MAX_VIDEO)!=(h,size) or read_record(clip/"receipt.json")!=initial:
        raise ValueError("clip identity changed during anchor capture")
    return row,{"first":raw[:STRIDE],"last":raw[-STRIDE:]}


def record_scene(root,plan_sha,directory,sources=()):
    with writer(root) as s:
        if s["pending"] is None or s["pending"]["sha256"]!=plan_sha:raise ValueError("stale or unknown proposal")
        if len(s["events"])>=MAX_EVENTS:raise ValueError("scene journal capacity reached")
        clip,pixels=clip_evidence(directory,sources)
        if clip["clip_sha256"] in s["clip_hashes"] or clip["receipt_sha256"] in s["receipt_hashes"]:
            raise ValueError("duplicate source lineage; do not count a repeated clip as a new scene")
        o=validate_clip(clip,s["pending"]["body"]["payload"]["seconds"])
        anchors={}
        for key,idx in (("first",0),("last",o["frames"]-1)):
            raw=pixels[key]
            if len(raw)!=STRIDE:raise ValueError("anchor length mismatch")
            h=digest(raw);path=s["root"]/"anchors"/(h+".rgb")
            if path.exists():
                if read_bounded(path,STRIDE)!=raw:raise ValueError("existing anchor content mismatch")
            else:
                pending=path.with_suffix(".rgb.pending")
                with pending.open("xb") as f:
                    f.write(raw);f.flush();os.fsync(f.fileno())
                os.replace(pending,path)
            anchors[key]={"sha256":h,"bytes":STRIDE,"width":WIDTH,"height":HEIGHT,
                          "sample_index":idx,"pts_num":idx,"pts_den":o["fps"]}
        data={"plan_sha256":plan_sha,"ordinal":len(s["scenes"])+1,"clip":clip,"anchors":anchors,
              "semantic_match_verified":False}
        e=append(s,"RECORD",data)
        # Immediately compose (but do not authorize or record) the next
        # prompt from the newly verified endpoint and frozen beat list.
        next_preview=summary(replay(s["root"],allow_writer=True))["next_preview"]
    return {"state":"SCENE_RECORDED","event_sha256":e["sha256"],"scene":data,
            "next_preview":next_preview,"authority":"none"}


def summary(s):
    p=s["project"]["body"]
    n=len(s["scenes"])
    next_preview=None
    if not s["pending"] and n<len(p["beats"]) and len(s["events"])<MAX_EVENTS-1:
        next_preview=proposal(p,s["project"]["sha256"],s["scenes"],3)
    return {"schema":"phimotion.scene-status.v1","project":s["project"],"head":s["head"],
            "recorded_scenes":n,"remaining_beats":len(p["beats"])-n,"abandoned":s["abandoned"],
            "pending":s["pending"],"scenes":s["scenes"],"next_preview":next_preview,
            "authority":"none","model_inference":False}


def status(root):
    return summary(replay(root))


def require_external_output(root,path):
    # Compare identities of existing directories, not a resolved destination
    # against an unresolved root. Windows TEMP may use a short-name alias.
    # local_root rejects linked/reparse ancestors before the identity checks.
    parent=local_root(path.parent)
    if any(directory.samefile(root) for directory in (parent,*parent.parents)):
        raise ValueError("output must be outside the source ledger")
    if path.exists() and path.samefile(root):
        raise ValueError("output must be outside the source ledger")


def report(root,out,include_preview=False):
    s=replay(root)
    path=Path(out).absolute()
    require_external_output(s["root"],path)
    if path.exists() or path.is_symlink():raise FileExistsError("report already exists")
    preview=None
    if include_preview and s["scenes"]:
        h=s["scenes"][-1]["payload"]["anchors"]["last"]["sha256"]
        image=read_bounded(s["root"]/"anchors"/(h+".rgb"),STRIDE)
        if digest(image)!=h:raise ValueError("last anchor changed")
        # Exact nearest-neighbor 5:1 projection, not a model embedding.
        rgb=b"".join(image[(y*5*WIDTH+x*5)*3:(y*5*WIDTH+x*5)*3+3] for y in range(36) for x in range(64))
        preview={"source_anchor_sha256":h,"width":64,"height":36,"sha256":digest(rgb),
                 "rgb_base64":base64.b64encode(rgb).decode("ascii")}
    body={"schema":REPORT,"status":summary(s),"events":s["events"],"preview":preview,
          "authority":"none"}
    # guardian.write_record uses a fixed size for read_record, but writing is
    # generic. Reports can be larger than individual scene events.
    if len(canonical(body))>512*1024:raise ValueError("report exceeds portable bound")
    write_record(path,body)
    return {"state":"REPORT_EXPORTED","sha256":digest(canonical(body)),"preview_included":preview is not None}


def backup(root,out):
    out=Path(out).absolute()
    with writer(root) as s:
        require_external_output(s["root"],out)
        out.mkdir(exist_ok=False);(out/"events").mkdir();(out/"anchors").mkdir()
        for folder,limit in (("events",65536),("anchors",STRIDE)):
            for src in (s["root"]/folder).iterdir():
                data=read_bounded(src,limit)
                with (out/folder/src.name).open("xb") as f:f.write(data);f.flush();os.fsync(f.fileno())
        write_record(out/"project.json",s["project"]["body"])
        copied=replay(out)
        if copied["head"]!=s["head"] or copied["project"]!=s["project"]:
            raise ValueError("backup replay differs")
        return {"state":"BACKUP_VERIFIED","head":copied["head"],"authority":"none"}
