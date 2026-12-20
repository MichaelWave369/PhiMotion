"""R04: one explicit, bounded synthetic CPU worker; GPU remains observation-only."""
import ctypes
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import uuid
from .adapters import local_root, plain
from .core import Request, canonical, digest, exact_int
from .media import hash_file
from .segment import read_bounded, unique_pairs, verify

MIB = 1024**2
RAM_MIN = 128 * MIB
RAM_MARGIN = 256 * MIB
WITNESS_MAX_AGE_NS = 2_000_000_000
TERMINAL = {"REVIEW_READY", "FAILED", "CANCELLED", "EXPIRED"}
TRANSITIONS = {
    "PROPOSED": {"RESERVED"},
    "RESERVED": {"RUNNING", "FAILED", "CANCELLED", "EXPIRED"},
    "RUNNING": {"VERIFYING", "FAILED", "CANCELLED", "EXPIRED"},
    "VERIFYING": TERMINAL,
}
SCHEMA = "phimotion.guardian-mission.v1"
HEX = re.compile(r"^[a-f0-9]{64}$")
JOB = re.compile(r"^[a-f0-9]{32}$")


def memory_bytes():
    if sys.platform == "win32":
        class Status(ctypes.Structure):
            _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [
                (k, ctypes.c_uint64) for k in ("total", "free", "page_total",
                    "page_free", "virtual_total", "virtual_free", "extended")]
        result = Status()
        result.length = ctypes.sizeof(result)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(result)):
            return None
        return int(result.free)
    if sys.platform.startswith("linux"):
        try:
            with open("/proc/meminfo", encoding="ascii") as f:
                value = next(int(line.split()[1])*1024 for line in f if line.startswith("MemAvailable:"))
            # Where the unified cgroup exposes its effective limit, apply it.
            # This remains an observation, not process-level enforcement.
            cg = Path("/sys/fs/cgroup")
            try:
                maximum = (cg / "memory.max").read_text().strip()
                if maximum != "max":
                    value = min(value, max(0, int(maximum) - int((cg/"memory.current").read_text())))
            except (OSError, ValueError):
                pass
            return value
        except (OSError, ValueError, StopIteration):
            return None
    return None


def gpu_observation():
    exe = shutil.which("nvidia-smi")
    if not exe:
        return {"state":"UNAVAILABLE","devices":[],"enforcement":False}
    try:
        p = subprocess.run([exe, "--query-gpu=uuid,name,memory.total,memory.free,temperature.gpu",
                            "--format=csv,noheader,nounits"], capture_output=True, text=True,
                           timeout=4, check=True)
        if len(p.stdout) > 16384:
            raise ValueError("oversized GPU observation")
        rows = []
        for line in p.stdout.splitlines():
            identity, name, total, free, temp = (s.strip() for s in line.split(","))
            total, free, temp = int(total), int(free), int(temp)
            if not identity.startswith("GPU-") or not name or not 0 <= free <= total or not 0 <= temp <= 150:
                raise ValueError("invalid GPU observation")
            rows.append({"uuid":identity,"name":name,"vram_total_mib":total,
                         "vram_free_mib":free,"temperature_c":temp})
        if not rows or len({x["uuid"] for x in rows}) != len(rows):
            raise ValueError("ambiguous GPU identities")
        return {"state":"OBSERVED","devices":rows,"enforcement":False}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {"state":"UNAVAILABLE_OR_AMBIGUOUS","devices":[],"enforcement":False}


def witness(gpu=False):
    began = time.monotonic_ns()
    available = memory_bytes()
    return {"schema":"phimotion.resource-witness.v1","ram_available_bytes":available,
            "gpu":gpu_observation() if gpu else {"state":"NOT_REQUESTED","devices":[],"enforcement":False},
            "observed_monotonic_ns":began,"observed_unix_ns":time.time_ns(),
            "authority":"none","physical_limit_enforced":False}


def validate_admission(sample, now_ns):
    t = sample.get("observed_monotonic_ns")
    value = sample.get("ram_available_bytes")
    if type(t) is not int or type(now_ns) is not int or not 0 <= now_ns-t <= WITNESS_MAX_AGE_NS:
        raise ValueError("stale or future resource witness")
    if type(value) is not int or value < RAM_MIN + RAM_MARGIN:
        raise ValueError("missing or insufficient available RAM")
    return True


def source_identity():
    base = Path(__file__).resolve().parent
    files = {p.name:hash_file(p,1024*1024)[0] for p in sorted(base.glob("*.py"))}
    exe = Path(sys.executable).resolve(strict=True)
    return {"python_sha256":hash_file(exe,256*MIB)[0],
            "source_sha256":digest(canonical(files))}


def write_record(path, body):
    # One owned writer per event; the pending file survives partial writes.
    if path.exists():
        raise ValueError("record already exists")
    pending = path.with_suffix(path.suffix+".pending")
    with pending.open("xb") as f:
        f.write(canonical({"body":body,"sha256":digest(canonical(body))}))
        f.flush()
        os.fsync(f.fileno())
    os.replace(pending,path)


def read_record(path):
    raw = read_bounded(path,65536)
    e = json.loads(raw,object_pairs_hook=unique_pairs)
    if type(e) is not dict or set(e)!={"body","sha256"} or canonical(e)!=raw or digest(canonical(e["body"]))!=e["sha256"]:
        raise ValueError("noncanonical or corrupt guardian record")
    return e


def init(root):
    root = Path(root).absolute()
    local_root(root.parent)
    root.mkdir(exist_ok=False)
    (root/"jobs").mkdir()
    write_record(root/"guardian.json",{"schema":"phimotion.guardian-root.v1","id":uuid.uuid4().hex})
    return {"state":"INITIALIZED","authority":"none"}


def workspace(root):
    root = local_root(root)
    plain(root/"jobs",True)
    r = read_record(root/"guardian.json")["body"]
    if type(r) is not dict or set(r)!={"schema","id"} or r["schema"]!="phimotion.guardian-root.v1" or not JOB.fullmatch(r["id"]):
        raise ValueError("invalid guardian root")
    return root,r["id"]


def gpu_preview(sample, now_ns, requested_mib=None, gpu_uuid=None):
    """No authority: aggregate observations never establish enforceable VRAM."""
    if requested_mib is not None:
        exact_int(requested_mib,1,65536)
    t=sample.get("observed_monotonic_ns")
    rows=sample.get("gpu",{}).get("devices",[])
    reason="GPU_PHYSICAL_ENFORCEMENT_UNQUALIFIED"
    observed=None
    if type(t) is not int or not 0<=now_ns-t<=WITNESS_MAX_AGE_NS:
        reason="GPU_WITNESS_STALE_OR_MISSING"
    elif requested_mib is None or not gpu_uuid:
        reason="EXPLICIT_GPU_AND_VRAM_BUDGET_REQUIRED"
    else:
        selected=[r for r in rows if r.get("uuid")==gpu_uuid]
        if len(selected)!=1:
            reason="GPU_IDENTITY_UNAVAILABLE_OR_AMBIGUOUS"
        else:
            observed=selected[0]
            free=observed.get("vram_free_mib")
            temp=observed.get("temperature_c")
            if type(temp) is not int or not 0<=temp<=85:
                reason="GPU_TEMPERATURE_UNKNOWN_OR_HIGH"
            elif type(free) is not int or free<requested_mib+512:
                reason="GPU_VRAM_HEADROOM_INSUFFICIENT"
    return {"state":"BLOCKED_GPU_ENFORCEMENT","reason":reason,"requested_vram_mib":requested_mib,
            "selected_gpu_observation":observed,"witness":sample,"authority":"none",
            "model_loaded":False,"inference_started":False,"residency":"UNQUALIFIED"}


def prepare(root, request, deadline_ms=15000, device="cpu", requested_mib=None, gpu_uuid=None, *, lease_expires_unix_ns=None):
    root,identity = workspace(root)
    if type(request) is not Request or device not in ("cpu","cuda"):
        raise ValueError("invalid request or explicit device")
    exact_int(deadline_ms,50,60000)
    if device=="cuda":
        if lease_expires_unix_ns is not None:raise ValueError("peer lease supports only synthetic CPU")
        sample=witness(gpu=True)
        return gpu_preview(sample,time.monotonic_ns(),requested_mib,gpu_uuid)
    if requested_mib is not None or gpu_uuid is not None:
        raise ValueError("GPU parameters not allowed for CPU lane")
    now=time.time_ns()
    expiry=now+600_000_000_000
    if lease_expires_unix_ns is not None:
        if type(lease_expires_unix_ns) is not int or not now+deadline_ms*1_000_000<lease_expires_unix_ns<=expiry:
            raise ValueError("peer lease cannot fit approved execution deadline")
        expiry=lease_expires_unix_ns
    job = uuid.uuid4().hex
    target = root/"jobs"/job
    target.mkdir(exist_ok=False)
    body = {"schema":SCHEMA,"root_id":identity,"job_id":job,"device":"cpu",
            "request":request.wire(),"deadline_ms":deadline_ms,
            "ram_reservation_bytes":RAM_MIN,"vram_reservation_bytes":0,
            "authority":"local_exact_digest_required","expires_unix_ns":expiry,
            "worker":source_identity()}
    write_record(target/"mission.json",body)
    return {"state":"PROPOSED","mission":body,"approval_sha256":digest(canonical(body))}


def mission(root,job):
    root,identity = workspace(root)
    if type(job) is not str or not JOB.fullmatch(job):
        raise ValueError("invalid job identity")
    target = root/"jobs"/job
    plain(target,True)
    e = read_record(target/"mission.json")
    b = e["body"]
    if (type(b) is not dict or set(b)!={"schema","root_id","job_id","device","request","deadline_ms",
            "ram_reservation_bytes","vram_reservation_bytes","authority","expires_unix_ns","worker"}
            or b["schema"]!=SCHEMA or b["root_id"]!=identity or b["job_id"]!=job or b["device"]!="cpu"
            or b["authority"]!="local_exact_digest_required" or b["ram_reservation_bytes"]!=RAM_MIN
            or b["vram_reservation_bytes"]!=0 or type(b["expires_unix_ns"]) is not int
            or type(b["worker"]) is not dict or set(b["worker"])!={"python_sha256","source_sha256"}
            or any(type(v) is not str or not HEX.fullmatch(v) for v in b["worker"].values())):
        raise ValueError("unsupported mission")
    Request.parse(b["request"])
    exact_int(b["deadline_ms"],50,60000)
    return root,target,e


def events(target, approval):
    rows = []
    previous = approval
    state = "PROPOSED"
    paths = sorted(target.glob("event-*.json"))
    if len(paths)>4:
        raise ValueError("too many events")
    for i,path in enumerate(paths,1):
        e = read_record(path)
        b = e["body"]
        if (path.name!=f"event-{i:02d}.json" or type(b) is not dict
                or set(b)!={"schema","index","previous","mission_sha256","state","utc_ns","detail"}
                or b["schema"]!="phimotion.guardian-event.v1" or b["index"]!=i
                or b["previous"]!=previous or b["mission_sha256"]!=approval
                or b["state"] not in TRANSITIONS.get(state,set())
                or type(b["utc_ns"]) is not int or type(b["detail"]) is not dict):
            raise ValueError("invalid lifecycle chain")
        state=b["state"]; previous=e["sha256"]; rows.append(e)
    return rows


def append_event(target, approval, state, detail):
    rows=events(target,approval)
    previous=rows[-1]["sha256"] if rows else approval
    last=rows[-1]["body"]["state"] if rows else "PROPOSED"
    if state not in TRANSITIONS.get(last,set()):
        raise ValueError("illegal lifecycle transition")
    row={"schema":"phimotion.guardian-event.v1","index":len(rows)+1,"previous":previous,
         "mission_sha256":approval,"state":state,"utc_ns":time.time_ns(),"detail":detail}
    write_record(target/f"event-{len(rows)+1:02d}.json",row)


def cancelled(target,approval):
    path=target/"cancel.json"
    if not path.exists():
        return False
    if read_record(path)["body"]!={"mission_sha256":approval,"request":"cancel"}:
        raise ValueError("invalid cancellation record")
    return True


def request_cancel(root,job,approval):
    _,target,e=mission(root,job)
    if approval!=e["sha256"]:
        raise ValueError("approval mismatch")
    rows=events(target,approval)
    state=rows[-1]["body"]["state"] if rows else "PROPOSED"
    if state not in ("RESERVED","RUNNING","VERIFYING"):
        raise ValueError("no active reservation")
    if not cancelled(target,approval):
        write_record(target/"cancel.json",{"mission_sha256":approval,"request":"cancel"})
    return {"state":"CANCEL_REQUESTED","job_id":job}


def stop_owned(process):
    # No PID lookup, process tree traversal or kill-by-name.
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=2)
    return process.wait(timeout=2)


def status(root,job,check_output=False):
    root,target,e=mission(root,job)
    rows=events(target,e["sha256"])
    last=rows[-1]["body"]["state"] if rows else "PROPOSED"
    reservation=(root/"active").exists()
    reservation_owner=None
    if reservation:
        try:
            reservation_owner=read_record(root/"active"/"owner.json")["body"]
        except (OSError, ValueError):
            reservation_owner=None
    result={"schema":"phimotion.guardian-status.v1","job_id":job,"state":last,
            "reservation_present":reservation,"reservation_owner":reservation_owner,"events":rows,"authority":"none"}
    if last in ("RESERVED","RUNNING","VERIFYING"):
        result["recovery"]="ACTIVE_OR_INTERRUPTED_UNCERTAIN_NO_REDISPATCH"
    elif reservation:
        result["recovery"]="RESERVATION_PRESENT_NO_AUTOMATIC_CLEAR"
    if check_output and last=="REVIEW_READY":
        v=verify(target/"output")
        if rows[-1]["body"]["detail"].get("output_receipt_sha256")!=v["receipt_sha256"]:
            raise ValueError("output receipt drift")
        receipt=read_record(target/"output"/"receipt.json")["body"]
        if receipt["request"]!=e["body"]["request"]:
            raise ValueError("output request drift")
        result["output_verified"]=True
    return result


def run(root,job,approval):
    root,target,e=mission(root,job)
    b=e["body"]
    if approval!=e["sha256"]:
        raise ValueError("exact mission approval required")
    if time.time_ns() >= b["expires_unix_ns"]:
        raise ValueError("approval expired")
    if time.time_ns()+b["deadline_ms"]*1_000_000>=b["expires_unix_ns"]:
        raise ValueError("approval cannot fit approved execution deadline")
    if source_identity()!=b["worker"]:
        raise ValueError("worker identity changed")
    if events(target,approval) or list(target.glob("*.pending")) or (target/"output").exists():
        raise ValueError("job already consumed or incomplete")
    lock=root/"active"
    lock.mkdir(exist_ok=False)
    owner={"job_id":job,"mission_sha256":approval}
    write_record(lock/"owner.json",owner)
    process=None
    reserved=False
    terminal=False
    clean_before_reservation=False
    try:
        # Check same job after winning the workspace-local reservation.
        if events(target,approval) or list(target.glob("*.pending")) or (target/"output").exists():
            clean_before_reservation=True
            raise ValueError("job already consumed or incomplete")
        start=time.monotonic_ns()
        sample=witness()
        try:
            validate_admission(sample,time.monotonic_ns())
            if time.time_ns() >= b["expires_unix_ns"]:
                raise ValueError("approval expired")
            if time.time_ns()+b["deadline_ms"]*1_000_000>=b["expires_unix_ns"]:
                raise ValueError("approval expired before reservation")
        except ValueError:
            clean_before_reservation=True
            raise
        append_event(target,approval,"RESERVED",{"witness":sample,"ram_reservation_bytes":RAM_MIN,
            "vram_reservation_bytes":0,"supervisor_pid":os.getpid(),"physical_ram_enforced":False})
        reserved=True
        deadline=start+b["deadline_ms"]*1_000_000
        request=Request.parse(b["request"])
        last_ram_check=start
        pressure_witness=None
        def stop_reason():
            nonlocal last_ram_check, pressure_witness
            if cancelled(target,approval):
                return "CANCELLED"
            now=time.monotonic_ns()
            if now>=deadline or time.time_ns()>=b["expires_unix_ns"]:
                return "EXPIRED"
            if now-last_ram_check>=250_000_000:
                last_ram_check=now
                observed=witness()
                try:
                    validate_admission(observed,time.monotonic_ns())
                except ValueError:
                    pressure_witness=observed
                    return "FAILED"
            return None
        reason=stop_reason()
        if reason:
            append_event(target,approval,reason,{"worker_launched":False,"pressure_witness":pressure_witness})
            terminal=True
        else:
            package_root=str(Path(__file__).resolve().parent.parent)
            # Fixed, isolated Python bootstrap; no provider, arbitrary command, or child tools.
            bootstrap="import sys; sys.path.insert(0,sys.argv.pop(1)); from phimotion.__main__ import main; raise SystemExit(main())"
            command=[sys.executable,"-I","-B","-S","-c",bootstrap,package_root,
                     "generate","--out",str(target/"output"),"--seconds",str(request.seconds),
                     "--seed",str(request.seed),"--width",str(request.width),"--height",str(request.height)]
            with (target/"worker.stdout").open("xb") as stdout,(target/"worker.stderr").open("xb") as stderr:
                process=subprocess.Popen(command,cwd=package_root,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,
                                         creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0) if os.name=="nt" else 0)
                append_event(target,approval,"RUNNING",{"worker_pid":process.pid,"owned_process":True})
                while process.poll() is None:
                    reason=stop_reason()
                    if reason:
                        stop_owned(process)
                        break
                    time.sleep(0.01)
                rc=process.wait(timeout=2)
            reason=reason or stop_reason()
            if reason:
                append_event(target,approval,reason,{"worker_exit_code":rc,"worker_reaped":True,"pressure_witness":pressure_witness})
            elif rc:
                append_event(target,approval,"FAILED",{"worker_exit_code":rc,"worker_reaped":True})
            else:
                append_event(target,approval,"VERIFYING",{"worker_exit_code":0,"worker_reaped":True})
                verified=verify(target/"output")
                receipt=read_record(target/"output"/"receipt.json")["body"]
                if receipt["request"]!=request.wire():
                    raise ValueError("unexpected worker request")
                reason=stop_reason()
                if reason:
                    append_event(target,approval,reason,{"worker_reaped":True,"output_not_admitted":True,"pressure_witness":pressure_witness})
                else:
                    append_event(target,approval,"REVIEW_READY",{"worker_reaped":True,
                        "output_receipt_sha256":verified["receipt_sha256"],"independent_output_verification":True})
            terminal=True
    except BaseException:
        # On uncertainty retain reservation. Never release it before owned exit
        # and durable terminal event. A crash between spawn and receipt is blocked.
        if process is not None:
            stop_owned(process)
        if reserved and not terminal:
            append_event(target,approval,"FAILED",{"worker_reaped":process is None or process.poll() is not None,
                "reason":"supervisor_or_verifier_error"})
            terminal=True
        raise
    finally:
        if terminal or clean_before_reservation:
            if read_record(lock/"owner.json")["body"]!=owner:
                raise ValueError("reservation identity drift; retained")
            (lock/"owner.json").unlink()
            lock.rmdir()
    return status(root,job,check_output=True)
