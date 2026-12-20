"""R10 offline, single-slot, synthetic-only peer handoff. No transport or trust delegation."""
from pathlib import Path
import re
import time
import uuid
from . import guardian
from .adapters import local_root, plain
from .core import Request, exact_int, canonical, digest
from .segment import verify

OFFER="phimotion.peer-offer.v1"
RESULT="phimotion.peer-result.v1"
IDENT=re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,47}")
MAX_JOBS=64


def identity(value):
    if type(value) is not str or not IDENT.fullmatch(value):
        raise ValueError("invalid peer identity")
    return value


def hexid(value):
    if type(value) is not str or not guardian.JOB.fullmatch(value):
        raise ValueError("invalid offer id")
    return value


def fingerprint(value):
    if type(value) is not str or not guardian.HEX.fullmatch(value):
        raise ValueError("invalid fingerprint")
    return value


def read(path):
    path=Path(path).absolute()
    local_root(path.parent)
    plain(path)
    return guardian.read_record(path)


def init(root,role,peer):
    if role not in ("coordinator","peer"):
        raise ValueError("invalid handoff role")
    identity(peer)
    root=Path(root).absolute();local_root(root.parent);root.mkdir(exist_ok=False)
    (root/"jobs").mkdir()
    if role=="peer":guardian.init(root/"guardian")
    guardian.write_record(root/"handoff.json",{"schema":"phimotion.handoff-root.v1","role":role,"peer":peer})
    return {"state":"INITIALIZED","role":role,"peer":peer,"authority":"none"}


def workspace(root,role=None):
    root=local_root(root);plain(root/"jobs",True)
    b=read(root/"handoff.json")["body"]
    if (type(b) is not dict or set(b)!={"schema","role","peer"} or b["schema"]!="phimotion.handoff-root.v1"
            or b["role"] not in ("coordinator","peer") or (role is not None and b["role"]!=role)):
        raise ValueError("workspace role mismatch")
    identity(b["peer"])
    return root,b


def timestamp(value):
    if type(value) is not str or not re.fullmatch(r"[1-9][0-9]{17,19}",value):
        raise ValueError("invalid portable timestamp")
    return int(value)


def validate_offer(e):
    b=e["body"]
    if (type(b) is not dict or set(b)!={"schema","offer_id","coordinator","target_peer","request","deadline_ms",
            "issued_unix_ns","expires_unix_ns","authority","transport"} or b["schema"]!=OFFER
            or b["authority"]!="none" or b["transport"]!="manual-offline"):
        raise ValueError("unsupported peer offer")
    hexid(b["offer_id"]);identity(b["coordinator"]);identity(b["target_peer"])
    if b["coordinator"]==b["target_peer"]:raise ValueError("same peer identity")
    Request.parse(b["request"]);exact_int(b["deadline_ms"],50,60000)
    t=timestamp(b["issued_unix_ns"]);x=timestamp(b["expires_unix_ns"])
    if type(t) is not int or type(x) is not int or not 0<t<x<=t+600_000_000_000 or x-t<b["deadline_ms"]*1_000_000:
        raise ValueError("invalid lease interval")
    return b


def live(b):
    now=time.time_ns()
    if not timestamp(b["issued_unix_ns"])<=now or now+b["deadline_ms"]*1_000_000>=timestamp(b["expires_unix_ns"]):
        raise ValueError("lease expired, future, or insufficient time for full deadline")


def reserve(root,offer):
    job=offer["body"]["offer_id"];target=root/"jobs"/job
    if target.exists():raise ValueError("offer already recorded; no duplicate")
    if len(list((root/"jobs").iterdir()))>=MAX_JOBS:raise ValueError("handoff history capacity reached")
    lock=root/"active";lock.mkdir(exist_ok=False)
    # Any interrupted/partial claim stays occupied. Never infer a safe replay.
    guardian.write_record(lock/"owner.json",{"offer_id":job,"offer_sha256":offer["sha256"]})
    target.mkdir(exist_ok=False)
    guardian.write_record(target/"offer.json",offer["body"])
    return target


def recorded(root,job):
    target=root/"jobs"/hexid(job);plain(target,True)
    e=read(target/"offer.json");b=validate_offer(e)
    if b["offer_id"]!=job:raise ValueError("offer id drift")
    return target,e,b


def owner(root,e):
    return read(root/"active"/"owner.json")["body"]=={"offer_id":e["body"]["offer_id"],"offer_sha256":e["sha256"]}


def release(root,e):
    if not owner(root,e):raise ValueError("reservation identity drift; retained")
    (root/"active"/"owner.json").unlink();(root/"active").rmdir()


def offer(root,target_peer,request,deadline_ms=15000,ttl_seconds=120):
    root,meta=workspace(root,"coordinator")
    if type(request) is not Request:raise ValueError("expected bounded synthetic request")
    exact_int(ttl_seconds,1,600);exact_int(deadline_ms,50,60000)
    now=time.time_ns()
    body={"schema":OFFER,"offer_id":uuid.uuid4().hex,"coordinator":meta["peer"],
          "target_peer":identity(target_peer),"request":request.wire(),"deadline_ms":deadline_ms,
          "issued_unix_ns":str(now),"expires_unix_ns":str(now+ttl_seconds*1_000_000_000),
          "authority":"none","transport":"manual-offline"}
    e={"body":body,"sha256":digest(canonical(body))}
    validate_offer(e);live(body);reserve(root,e)
    return {"state":"OFFER_RECORDED","offer":e,"authority":"none"}


def accept(root,packet,expected_sha):
    root,meta=workspace(root,"peer")
    e=read(packet);b=validate_offer(e)
    if fingerprint(expected_sha)!=e["sha256"] or b["target_peer"]!=meta["peer"]:
        raise ValueError("offer digest or destination mismatch")
    live(b)
    target=reserve(root,e)
    p=guardian.prepare(root/"guardian",Request.parse(b["request"]),b["deadline_ms"],lease_expires_unix_ns=timestamp(b["expires_unix_ns"]))
    mapping={"offer_sha256":e["sha256"],"guardian_job":p["mission"]["job_id"],
             "guardian_approval_sha256":p["approval_sha256"],"authority":"none"}
    guardian.write_record(target/"mapping.json",mapping)
    return {"state":"LOCAL_APPROVAL_REQUIRED","offer_id":b["offer_id"],"mapping":mapping,
            "guardian_mission":p["mission"],"authority":"none"}


def peer_mission(root,job):
    target,e,b=recorded(root,job)
    m=read(target/"mapping.json")["body"]
    if (type(m) is not dict or set(m)!={"offer_sha256","guardian_job","guardian_approval_sha256","authority"}
            or m["authority"]!="none" or m["offer_sha256"]!=e["sha256"]):
        raise ValueError("peer mapping drift")
    _,g,mission=guardian.mission(root/"guardian",m["guardian_job"])
    if (mission["sha256"]!=m["guardian_approval_sha256"] or mission["body"]["request"]!=b["request"]
            or mission["body"]["deadline_ms"]!=b["deadline_ms"] or mission["body"]["expires_unix_ns"]!=timestamp(b["expires_unix_ns"])):
        raise ValueError("guardian scope drift")
    return target,e,b,m,g


def run(root,job,approval):
    root,meta=workspace(root,"peer")
    target,e,b,m,g=peer_mission(root,job)
    if b["target_peer"]!=meta["peer"] or not owner(root,e) or (target/"result.json").exists():
        raise ValueError("peer reservation or result mismatch")
    if fingerprint(approval)!=m["guardian_approval_sha256"]:
        raise ValueError("separate local mission approval required")
    live(b)
    return guardian.run(root/"guardian",m["guardian_job"],approval)


def result(root,job):
    root,meta=workspace(root,"peer");target,e,b,m,g=peer_mission(root,job)
    if b["target_peer"]!=meta["peer"]:raise ValueError("peer identity drift")
    if (target/"result.json").exists():
        if (root/"active").exists():raise ValueError("interrupted result release; no automatic clear")
        return read(target/"result.json")
    if not owner(root,e):raise ValueError("reservation lost")
    status=guardian.status(root/"guardian",m["guardian_job"],check_output=True)
    if status["reservation_present"] or status["state"] not in guardian.TERMINAL:
        raise ValueError("local mission not terminal or uncertain")
    terminal=status["events"][-1]
    finish=terminal["body"]["utc_ns"]
    timely=timestamp(b["issued_unix_ns"])<=finish<=timestamp(b["expires_unix_ns"])
    # Late local completion is preserved but cannot be imported as successful.
    out=terminal["body"]["detail"].get("output_receipt_sha256") if status["state"]=="REVIEW_READY" else None
    body={"schema":RESULT,"offer_id":job,"offer_sha256":e["sha256"],"peer":meta["peer"],
          "guardian_job":m["guardian_job"],"guardian_mission_sha256":m["guardian_approval_sha256"],
          "terminal_event_sha256":terminal["sha256"],"reported_state":status["state"],
          "reported_finished_unix_ns":str(finish),"timely_reported":timely,"output_receipt_sha256":out,
          "authority":"none","authenticated_peer":False}
    guardian.write_record(target/"result.json",body);release(root,e)
    return read(target/"result.json")


def review(root,packet,expected_sha,output=None):
    root,meta=workspace(root,"coordinator")
    r=read(packet);b=r["body"]
    required={"schema","offer_id","offer_sha256","peer","guardian_job","guardian_mission_sha256",
              "terminal_event_sha256","reported_state","reported_finished_unix_ns","timely_reported",
              "output_receipt_sha256","authority","authenticated_peer"}
    if (type(b) is not dict or set(b)!=required or b["schema"]!=RESULT or b["authority"]!="none"
            or b["authenticated_peer"] is not False or b["reported_state"] not in guardian.TERMINAL
            or fingerprint(expected_sha)!=r["sha256"]):
        raise ValueError("unsupported or unpinned result")
    target,e,q=recorded(root,b["offer_id"])
    if (meta["peer"]!=q["coordinator"] or b["peer"]!=q["target_peer"] or b["offer_sha256"]!=e["sha256"]
            or (target/"decision.json").exists() or not owner(root,e)):
        raise ValueError("result scope, duplicate or reservation mismatch")
    hexid(b["guardian_job"]);fingerprint(b["guardian_mission_sha256"]);fingerprint(b["terminal_event_sha256"])
    t=timestamp(b["reported_finished_unix_ns"])
    if b["timely_reported"] is not (timestamp(q["issued_unix_ns"])<=t<=timestamp(q["expires_unix_ns"])):
        raise ValueError("inconsistent reported completion time")
    if time.time_ns()>timestamp(q["expires_unix_ns"]) or not b["timely_reported"]:
        raise ValueError("expired lease; preserve result separately")
    verified=False
    if b["reported_state"]=="REVIEW_READY":
        fingerprint(b["output_receipt_sha256"])
        if output is None:raise ValueError("explicit local output directory required")
        out=local_root(output)
        for child in out.iterdir():plain(child)
        v=verify(out)
        if v["receipt_sha256"]!=b["output_receipt_sha256"] or read(out/"receipt.json")["body"]["request"]!=q["request"]:
            raise ValueError("output fingerprint or exact workload mismatch")
        verified=True
    elif output is not None or b["output_receipt_sha256"] is not None:
        raise ValueError("non-success result cannot claim output")
    if time.time_ns()>timestamp(q["expires_unix_ns"]):raise ValueError("lease expired during verification")
    decision={"schema":"phimotion.handoff-review.v1","offer_sha256":e["sha256"],"result":r,
              "state":"REVIEW_READY_UNAUTHENTICATED" if verified else "REPORTED_TERMINAL_UNVERIFIED",
              "output_bytes_independently_verified":verified,"peer_execution_authenticated":False,"authority":"none"}
    guardian.write_record(target/"decision.json",decision);release(root,e)
    return decision


def expire(root,job):
    root,_=workspace(root,"coordinator");target,e,b=recorded(root,job)
    if time.time_ns()<=timestamp(b["expires_unix_ns"]) or not owner(root,e) or (target/"decision.json").exists():
        raise ValueError("lease not expired or already closed")
    decision={"schema":"phimotion.handoff-review.v1","offer_sha256":e["sha256"],"state":"EXPIRED",
              "output_bytes_independently_verified":False,"peer_execution_authenticated":False,"authority":"none"}
    guardian.write_record(target/"decision.json",decision);release(root,e);return decision


def status(root,job):
    root,meta=workspace(root);target,e,b=recorded(root,job)
    data={"role":meta["role"],"offer":e,"reservation_present":(root/"active").exists(),"authority":"none"}
    for name in ("mapping","result","decision"):
        path=target/(name+".json")
        if path.exists():data[name]=read(path)
    if meta["role"]=="peer" and "mapping" in data:
        _,_,_,m,_=peer_mission(root,job)
        data["guardian_status"]=guardian.status(root/"guardian",m["guardian_job"],check_output=True)
    return data


def peer_expire(root,job):
    root,_=workspace(root,"peer");target,e,b,m,g=peer_mission(root,job)
    if time.time_ns()<=timestamp(b["expires_unix_ns"]) or not owner(root,e):
        raise ValueError("peer lease not expired or wrong reservation")
    status=guardian.status(root/"guardian",m["guardian_job"])
    if status["state"]!="PROPOSED" or status["reservation_present"] or (g/"output").exists() or list(g.glob("*.pending")):
        raise ValueError("worker may have started; preserve reservation for review")
    decision={"schema":"phimotion.peer-expiry.v1","offer_sha256":e["sha256"],"state":"EXPIRED_UNEXECUTED",
              "authority":"none"}
    guardian.write_record(target/"decision.json",decision);release(root,e)
    return decision


def ecosystem():
    """Observed repository boundaries; no connected participant or endpoint."""
    return {"schema":"phimotion.ecosystem.v1","authority":"none","remote_dispatch":False,
            "peers":[
                {"project":"PhiStream","status":"PORTABLE_SYNTHETIC_REHEARSAL_ONLY","connection":False,
                 "contract":OFFER,"blocker":"Separate authenticated transport, remote device/resource enforcement and operator acceptance"},
                {"project":"PhiTrip","status":"LOCAL_MP4_INTAKE","connection":False,
                 "contract":"user-selected local silent MP4; not a verified R07 scene"},
                {"project":"MoreBounceLabs","status":"LOCAL_AUDIO_INTAKE","connection":False,
                 "contract":"user-selected local authorized audio; no Suno stream or catalog access"},
                {"project":"PhiMadaPrime","status":"PORTABLE_REVIEW_CANDIDATE","connection":False,
                 "contract":RESULT,"blocker":"Native Office importer and independently approved Guardian integration"},
                {"project":"SuperPhiVessel","status":"PORTABLE_REVIEW_CANDIDATE","connection":False,
                 "contract":RESULT,"blocker":"Vessie importer/approval and live connector not established"}]}
