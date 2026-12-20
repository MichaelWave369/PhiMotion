"""Measured public CPU calibration vs fresh repeat, not an AI benchmark."""
import json
import struct,zlib
from pathlib import Path
from phimotion import routing
from phimotion.adapters import benchmark
from phimotion.core import canonical, digest
from phimotion import guardian
from scripts.r02_browser_fixture import chunk

def png():
    w,h=96,64
    raw=b"".join(b"\0"+bytes(v for x in range(w) for v in (x*3%256,y*5%256,(x^y)%256)) for y in range(h))
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",w,h,8,2,0,0,0))+chunk(b"IDAT",zlib.compress(raw))+chunk(b"IEND",b"")

def main():
    root=Path("runs/r08-routing")
    root.mkdir(parents=True,exist_ok=False)
    image=root/"chart.png"
    image.write_bytes(png())
    comparison=[]
    for intent,adapter in routing.ADAPTERS.items():
        source=image if intent=="photo" else None
        kwargs={"image":source,"rights":"owned","credit":"Synthetic chart"} if source else {}
        cal=[];repeat=[]
        for stage,seed,collection in (("cal",369,cal),("repeat",370,repeat)):
            for seconds in (3,6):
                d=root/f"{intent}-{stage}-{seconds}"
                benchmark(d,adapter,seconds,seed=seed,repeats=1,**kwargs)
                collection.append(routing.observation(d,source))
        # Predeclared cases: full, payload-constrained, deadline-constrained,
        # exact scene-like, impossible. Thresholds derive only from calibration.
        short,long=cal
        mid_payload=(short["max_verified_payload_bytes"]+long["max_verified_payload_bytes"])//2
        mid_ms=max(50,min(60000,(short["worst_reported_ns"]+long["worst_reported_ns"])//2000000))
        cases=[("full",60000,64*1024*1024,True),
               ("payload-midpoint",60000,mid_payload,True),
               ("deadline-midpoint",mid_ms,64*1024*1024,True),
               ("exact-long",60000,mid_payload,False),
               ("impossible",50,1,True)]
        for name,ms,cap,shorter in cases:
            request={"intent":intent,"seconds":6,"deadline_ms":ms,"payload_budget_bytes":cap,
                     "source_sha256":short["source_sha256"],"allow_shorter":shorter,"scene":None}
            body={"request":request,"evidence":cal,"adaptive":routing.decide(request,cal,True),
                  "fixed":routing.decide(request,cal,True,True),"authority":"none"}
            report={"body":body,"sha256":digest(canonical(body))}
            if name=="payload-midpoint" and intent=="synthetic":
                assert body["adaptive"]["selected"]["seconds"]==3 and body["fixed"]["selected"] is None
            if name in ("exact-long","impossible"):
                assert body["adaptive"]["selected"]==body["fixed"]["selected"]
            def outcome(policy):
                selected=body[policy]["selected"]
                if selected is None:
                    return {"selected_seconds":None,"delivered_seconds_within_budgets":0}
                actual=next(x for x in repeat if x["seconds"]==selected["seconds"])
                within=actual["worst_reported_ns"]<=ms*1000000 and actual["max_verified_payload_bytes"]<=cap
                return {"selected_seconds":selected["seconds"],"repeat_ns":actual["worst_reported_ns"],
                        "repeat_payload_bytes":actual["max_verified_payload_bytes"],
                        "within_budgets":within,"delivered_seconds_within_budgets":selected["seconds"] if within else 0,
                        "repeat_benchmark_sha256":actual["benchmark_sha256"]}
            comparison.append({"intent":intent,"case":name,"plan":report,"fixed":outcome("fixed"),"adaptive":outcome("adaptive")})
    body={"schema":"phimotion.route-comparison.v1","authority":"none",
          "classification":"MEASURED_CPU_REPEATS_NOT_MODEL_OR_PERCEPTUAL_QUALITY",
          "cases":comparison,"timing_independently_verified":False,
          "quality_proxy":"verified duration delivered within both planning budgets",
          "resource_scenario":"assumed RAM floor met for comparison only; not a live admission"}
    # Retain all outcomes, including missed budgets and refusals.
    raw=canonical(body)
    (root/"comparison.json").write_bytes(canonical({"body":body,"sha256":digest(raw)}))
    print(json.dumps([{"intent":c["intent"],"case":c["case"],"fixed":c["fixed"],"adaptive":c["adaptive"]} for c in comparison],indent=2))
if __name__=="__main__":main()
