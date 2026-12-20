"""Fresh CLI processes, two local workspaces and explicit file copies only."""
import json
import shutil
import subprocess
import sys
from pathlib import Path
from phimotion import guardian
from phimotion.core import canonical,digest

def cli(*args,refuse=False):
    p=subprocess.run([sys.executable,"-m","phimotion",*map(str,args)],capture_output=True,text=True,timeout=30)
    if refuse:
        if p.returncode!=2:raise RuntimeError("expected refusal: "+p.stdout+p.stderr)
        return p.stderr.strip()
    if p.returncode:raise RuntimeError(p.stderr)
    return json.loads(p.stdout)

def main():
    base=Path("runs/r10-handoff");base.mkdir(parents=True,exist_ok=False)
    c=base/"coordinator";p=base/"peer";mail=base/"manual-transfer";mail.mkdir()
    cli("handoff-init","--root",c,"--role","coordinator","--peer","office-fixture")
    cli("handoff-init","--root",p,"--role","peer","--peer","worker-fixture")
    offer=cli("handoff-offer","--root",c,"--target-peer","worker-fixture","--ttl-seconds",600)["offer"]
    job=offer["body"]["offer_id"];packet=mail/"offer.json"
    shutil.copyfile(c/"jobs"/job/"offer.json",packet)
    backpressure=cli("handoff-offer","--root",c,"--target-peer","worker-fixture",refuse=True)
    accepted=cli("handoff-accept","--root",p,"--packet",packet,"--packet-sha",offer["sha256"])
    m=accepted["mapping"]
    duplicate=cli("handoff-accept","--root",p,"--packet",packet,"--packet-sha",offer["sha256"],refuse=True)
    wrong=cli("handoff-run","--root",p,"--offer-id",job,"--approve-sha",offer["sha256"],refuse=True)
    # This script is explicitly a public synthetic test, not an authorization API.
    state=cli("handoff-run","--root",p,"--offer-id",job,"--approve-sha",m["guardian_approval_sha256"])
    assert state["state"]=="REVIEW_READY"
    duplicate_run=cli("handoff-run","--root",p,"--offer-id",job,"--approve-sha",m["guardian_approval_sha256"],refuse=True)
    r=cli("handoff-result","--root",p,"--offer-id",job)
    result=mail/"result.json";shutil.copyfile(p/"jobs"/job/"result.json",result)
    out=mail/"output";shutil.copytree(p/"guardian"/"jobs"/m["guardian_job"]/"output",out)
    reviewed=cli("handoff-review","--root",c,"--packet",result,"--packet-sha",r["sha256"],"--output-dir",out)
    assert reviewed["state"]=="REVIEW_READY_UNAUTHENTICATED" and reviewed["output_bytes_independently_verified"]
    cold=cli("handoff-status","--root",c,"--offer-id",job)
    assert cold["decision"]["body"]==reviewed and cold["reservation_present"] is False
    refused=cli("handoff-review","--root",c,"--packet",result,"--packet-sha",r["sha256"],"--output-dir",out,refuse=True)
    shutil.copyfile(packet,"runs/r10-offer.json")
    shutil.copyfile(c/"jobs"/job/"decision.json","runs/r10-review.json")
    summary={"schema":"phimotion.r10-fixture.v1","classification":"TWO_LOCAL_WORKSPACES_NOT_REMOTE_HOSTS",
             "offer_sha256":offer["sha256"],"result_sha256":r["sha256"],"decision_sha256":cold["decision"]["sha256"],
             "frames":36,"backpressure":backpressure,"duplicate_accept":duplicate,"wrong_approval":wrong,
             "duplicate_run":duplicate_run,"duplicate_review":refused,"authority":"none","remote_dispatch":False}
    guardian.write_record(base/"fixture.json",summary)
    print(canonical(summary).decode(),end="")
if __name__=="__main__":main()
