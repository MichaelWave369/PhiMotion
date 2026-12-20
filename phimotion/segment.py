"""Exclusive local output and strict receipt verification."""
from pathlib import Path
import json
import os
from .core import ADAPTER, RECEIPT, Request, MockAdapter, canonical, digest, header

def frame_name(i):
    return f"frame-{i:04d}.ppm"

def generate(out, request, *, adapter=None):
    # R00 explicitly accepts only the built-in fixed implementation.
    if type(request) is not Request or adapter is not None:
        raise ValueError("unsupported adapter or request")
    out = Path(out)
    out.mkdir(parents=False, exist_ok=False)
    entries = []
    for i, data in enumerate(MockAdapter().frames(request)):
        name = frame_name(i)
        with (out/name).open("xb") as f:
            f.write(data)
        entries.append({"index":i,"file":name,"bytes":len(data),"sha256":digest(data)})
    body = {"schema":RECEIPT,"state":"SYNTHETIC_COMPLETE","authority":"none","request":request.wire(),"request_sha256":digest(canonical(request.wire())),"frames":entries}
    receipt = canonical({"body":body,"sha256":digest(canonical(body))})
    with (out/"receipt.pending").open("xb") as f:
        f.write(receipt)
        f.flush()
        os.fsync(f.fileno())
    os.replace(out/"receipt.pending",out/"receipt.json")
    return json.loads(receipt)

def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result

def read_bounded(path, maximum):
    if path.is_symlink() or not path.is_file():
        raise ValueError("not a regular non-symlink file")
    with path.open("rb") as f:
        data = f.read(maximum+1)
    if len(data)>maximum:
        raise ValueError("file exceeds bound")
    return data

def reference_frame(r, index):
    # Independent scalar expression, not calling the producer.
    t=(index*256)//r.count
    out=bytearray(header(r))
    for offset in range(r.width*r.height):
        y,x=divmod(offset,r.width)
        out.extend(((7*x+3*y+t+(r.seed%256))%256,
                    (2*x+11*y+2*t+((r.seed//256)%256))%256,
                    (13*(x^y)-t+((r.seed//65536)%256))%256))
    return bytes(out)

def verify(out):
    out=Path(out)
    if out.is_symlink() or not out.is_dir():
        raise ValueError("invalid segment directory")
    raw=read_bounded(out/"receipt.json",65536)
    record=json.loads(raw,object_pairs_hook=unique_pairs)
    if type(record) is not dict or set(record)!={"body","sha256"} or canonical(record)!=raw:
        raise ValueError("receipt structure or noncanonical bytes")
    body=record["body"]
    if type(body) is not dict or set(body)!={"schema","state","authority","request","request_sha256","frames"} or digest(canonical(body))!=record["sha256"]:
        raise ValueError("receipt digest mismatch")
    if body["schema"]!=RECEIPT or body["state"]!="SYNTHETIC_COMPLETE" or body["authority"]!="none":
        raise ValueError("invalid evidence class")
    request=Request.parse(body["request"])
    if digest(canonical(request.wire()))!=body["request_sha256"]:
        raise ValueError("request digest mismatch")
    rows=body["frames"]
    if type(rows) is not list or len(rows)!=request.count:
        raise ValueError("frame count mismatch")
    expected_names={"receipt.json"}|{frame_name(i) for i in range(request.count)}
    if {p.name for p in out.iterdir()}!=expected_names:
        raise ValueError("unexpected or missing output files")
    for i,row in enumerate(rows):
        name=frame_name(i)
        expected=reference_frame(request,i)
        data=read_bounded(out/name,len(expected))
        target={"index":i,"file":name,"bytes":len(expected),"sha256":digest(data)}
        if type(row) is not dict or canonical(row)!=canonical(target) or data!=expected:
            raise ValueError("frame integrity or deterministic parity failed")
    return {"schema":"phimotion.verify.v1","state":"SYNTHETIC_VERIFIED","receipt_sha256":record["sha256"],"frames":len(rows),"authority":"none"}
