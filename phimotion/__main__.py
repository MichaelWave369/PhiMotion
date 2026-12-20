import argparse
import sys
from pathlib import Path
from .core import Request, canonical, capabilities
from .segment import generate, verify
from .media import media_capabilities, photo_video, verify_video
from .adapters import discover, prepare_model, benchmark, verify_benchmark
from .comfy_inventory import comfy_inventory
from . import guardian
from .transitions import generate_motion, verify_motion
from . import scenes, routing, handoff, svd_native

def main(argv=None):
    p=argparse.ArgumentParser(description="PhiMotion local research CLI")
    commands=p.add_subparsers(dest="command",required=True)
    commands.add_parser("capabilities")
    render=commands.add_parser("generate")
    render.add_argument("--out",type=Path,required=True)
    render.add_argument("--seconds",type=int,choices=(3,6),default=3)
    render.add_argument("--seed",type=int,default=369)
    render.add_argument("--width",type=int,default=64)
    render.add_argument("--height",type=int,default=36)
    check=commands.add_parser("verify")
    check.add_argument("--out",type=Path,required=True)
    commands.add_parser("media-capabilities")
    photo=commands.add_parser("photo-video")
    photo.add_argument("--image",type=Path,required=True)
    photo.add_argument("--out",type=Path,required=True)
    photo.add_argument("--seconds",type=int,choices=(3,6),default=3)
    photo.add_argument("--rights",choices=("owned","licensed","public-domain"),required=True)
    photo.add_argument("--credit",required=True)
    media_verify=commands.add_parser("verify-video")
    media_verify.add_argument("--out",type=Path,required=True)
    media_verify.add_argument("--image",type=Path)
    inventory=commands.add_parser("discover-models")
    inventory.add_argument("--model-dir",type=Path)
    inventory.add_argument("--variant",choices=("fp16","default"),default="fp16")
    inventory.add_argument("--fingerprint",action="store_true")
    comfy=commands.add_parser("discover-comfy")
    comfy.add_argument("--portable-dir",type=Path,required=True)
    plan=commands.add_parser("prepare-model")
    plan.add_argument("--model-dir",type=Path,required=True)
    plan.add_argument("--model-sha256",required=True)
    plan.add_argument("--image",type=Path,required=True)
    plan.add_argument("--variant",choices=("fp16","default"),default="fp16")
    plan.add_argument("--seconds",type=int,choices=(3,6),default=3)
    plan.add_argument("--seed",type=int,default=369)
    plan.add_argument("--rights",choices=("owned","licensed","public-domain"),required=True)
    plan.add_argument("--credit",required=True)
    bench=commands.add_parser("benchmark")
    bench.add_argument("--adapter",choices=("mock-rgb-v1","photo-zoom-ffmpeg-v1"),required=True)
    bench.add_argument("--out",type=Path,required=True)
    bench.add_argument("--seconds",type=int,choices=(3,6),default=3)
    bench.add_argument("--seed",type=int,default=369)
    bench.add_argument("--repeats",type=int,choices=(1,2,3),default=2)
    bench.add_argument("--image",type=Path)
    bench.add_argument("--rights",choices=("owned","licensed","public-domain"))
    bench.add_argument("--credit")
    benchmark_check=commands.add_parser("verify-benchmark")
    benchmark_check.add_argument("--out",type=Path,required=True)
    benchmark_check.add_argument("--image",type=Path)
    resources=commands.add_parser("resources")
    resources.add_argument("--gpu",action="store_true")
    initialize=commands.add_parser("guardian-init")
    initialize.add_argument("--root",type=Path,required=True)
    proposal=commands.add_parser("guardian-prepare")
    proposal.add_argument("--root",type=Path,required=True)
    proposal.add_argument("--device",choices=("cpu","cuda"),default="cpu")
    proposal.add_argument("--seconds",type=int,choices=(3,6),default=3)
    proposal.add_argument("--seed",type=int,default=369)
    proposal.add_argument("--width",type=int,default=64)
    proposal.add_argument("--height",type=int,default=36)
    proposal.add_argument("--deadline-ms",type=int,default=15000)
    proposal.add_argument("--vram-mib",type=int)
    proposal.add_argument("--gpu-uuid")
    for name in ("guardian-run","guardian-cancel","guardian-status"):
        action=commands.add_parser(name)
        action.add_argument("--root",type=Path,required=True)
        action.add_argument("--job",required=True)
        if name!="guardian-status":
            action.add_argument("--approve-sha",required=True)
    bridge=commands.add_parser("bridge-video")
    bridge.add_argument("--from-clip",type=Path,required=True)
    bridge.add_argument("--to-clip",type=Path,required=True)
    bridge.add_argument("--out",type=Path,required=True)
    bridge.add_argument("--style",choices=("crossfade","slide-morph"),default="crossfade")
    bridge.add_argument("--frames",type=int,choices=(6,12),default=12)
    interp=commands.add_parser("interpolate-video")
    interp.add_argument("--clip",type=Path,required=True)
    interp.add_argument("--out",type=Path,required=True)
    motion_check=commands.add_parser("verify-motion")
    motion_check.add_argument("--out",type=Path,required=True)
    motion_check.add_argument("--source",type=Path,action="append",required=True)
    project=commands.add_parser("scene-init")
    project.add_argument("--root",type=Path,required=True)
    project.add_argument("--title",required=True)
    project.add_argument("--intent",required=True)
    project.add_argument("--style",required=True)
    project.add_argument("--beat",action="append",required=True)
    scene_next=commands.add_parser("scene-next")
    scene_next.add_argument("--root",type=Path,required=True)
    scene_next.add_argument("--seconds",type=int,choices=(3,6),default=3)
    scene_record=commands.add_parser("scene-record")
    scene_record.add_argument("--root",type=Path,required=True)
    scene_record.add_argument("--plan-sha",required=True)
    scene_record.add_argument("--clip",type=Path,required=True)
    scene_record.add_argument("--source",type=Path,action="append",default=[])
    scene_abandon=commands.add_parser("scene-abandon")
    scene_abandon.add_argument("--root",type=Path,required=True)
    scene_abandon.add_argument("--plan-sha",required=True)
    scene_abandon.add_argument("--reason",required=True)
    scene_status=commands.add_parser("scene-status")
    scene_status.add_argument("--root",type=Path,required=True)
    for name in ("scene-report","scene-backup"):
        scene_output=commands.add_parser(name)
        scene_output.add_argument("--root",type=Path,required=True)
        scene_output.add_argument("--out",type=Path,required=True)
        if name=="scene-report":scene_output.add_argument("--include-preview",action="store_true")
    route=commands.add_parser("route-preview")
    route.add_argument("--intent",choices=("synthetic","photo","model"),required=True)
    route.add_argument("--seconds",type=int,choices=(3,6),required=True)
    route.add_argument("--deadline-ms",type=int,required=True)
    route.add_argument("--payload-budget-bytes",type=int,required=True)
    route.add_argument("--benchmark",type=Path,action="append",default=[])
    route.add_argument("--image",type=Path)
    route.add_argument("--allow-shorter",action="store_true")
    route.add_argument("--scene-root",type=Path)
    commands.add_parser("ecosystem-capabilities")
    hi=commands.add_parser("handoff-init")
    hi.add_argument("--root",type=Path,required=True)
    hi.add_argument("--role",choices=("coordinator","peer"),required=True)
    hi.add_argument("--peer",required=True)
    ho=commands.add_parser("handoff-offer")
    ho.add_argument("--root",type=Path,required=True)
    ho.add_argument("--target-peer",required=True)
    ho.add_argument("--seconds",type=int,choices=(3,6),default=3)
    ho.add_argument("--seed",type=int,default=369)
    ho.add_argument("--deadline-ms",type=int,default=15000)
    ho.add_argument("--ttl-seconds",type=int,default=120)
    for name in ("handoff-accept","handoff-review"):
        h=commands.add_parser(name)
        h.add_argument("--root",type=Path,required=True)
        h.add_argument("--packet",type=Path,required=True)
        h.add_argument("--packet-sha",required=True)
        if name=="handoff-review":h.add_argument("--output-dir",type=Path)
    for name in ("handoff-run","handoff-result","handoff-status","handoff-expire","handoff-peer-expire"):
        h=commands.add_parser(name)
        h.add_argument("--root",type=Path,required=True)
        h.add_argument("--offer-id",required=True)
        if name=="handoff-run":h.add_argument("--approve-sha",required=True)
    svd=commands.add_parser("svd-native-preflight",help="Read-only native SVD-XT proposal; no inference")
    svd.add_argument("--portable-dir",type=Path,required=True)
    svd.add_argument("--checkpoint",type=Path)
    svd.add_argument("--fingerprint",action="store_true")
    svd.add_argument("--image",type=Path)
    svd.add_argument("--rights",choices=("owned","licensed","public-domain"))
    svd.add_argument("--credit")
    svd.add_argument("--seed",type=int,default=369)
    a=p.parse_args(argv)
    try:
        if a.command=="capabilities":
            result=capabilities()
        elif a.command=="generate":
            result=generate(a.out,Request(a.seconds,a.seed,a.width,a.height))
        elif a.command=="verify":
            result=verify(a.out)
        elif a.command=="media-capabilities":
            result=media_capabilities()
        elif a.command=="photo-video":
            result=photo_video(a.image,a.out,a.seconds,a.rights,a.credit)
        elif a.command=="verify-video":
            result=verify_video(a.out,a.image)
        elif a.command=="discover-models":
            result=discover(a.model_dir,a.variant,a.fingerprint)
        elif a.command=="discover-comfy":
            result=comfy_inventory(a.portable_dir)
        elif a.command=="prepare-model":
            result=prepare_model(a.model_dir,a.image,a.seconds,a.seed,a.variant,a.model_sha256,a.rights,a.credit)
        elif a.command=="verify-benchmark":
            result=verify_benchmark(a.out,a.image)
        elif a.command=="resources":
            result=guardian.witness(a.gpu)
        elif a.command=="guardian-init":
            result=guardian.init(a.root)
        elif a.command=="guardian-prepare":
            result=guardian.prepare(a.root,Request(a.seconds,a.seed,a.width,a.height),a.deadline_ms,a.device,a.vram_mib,a.gpu_uuid)
        elif a.command=="guardian-run":
            result=guardian.run(a.root,a.job,a.approve_sha)
        elif a.command=="guardian-cancel":
            result=guardian.request_cancel(a.root,a.job,a.approve_sha)
        elif a.command=="guardian-status":
            result=guardian.status(a.root,a.job,check_output=True)
        elif a.command=="bridge-video":
            result=generate_motion([a.from_clip,a.to_clip],a.out,a.style,a.frames)
        elif a.command=="interpolate-video":
            result=generate_motion([a.clip],a.out,"linear-2x")
        elif a.command=="verify-motion":
            result=verify_motion(a.out,a.source)
        elif a.command=="svd-native-preflight":
            result=svd_native.preflight(a.portable_dir,a.checkpoint,a.fingerprint,a.image,a.rights,a.credit,a.seed)
        elif a.command=="ecosystem-capabilities":
            result=handoff.ecosystem()
        elif a.command=="handoff-init":
            result=handoff.init(a.root,a.role,a.peer)
        elif a.command=="handoff-offer":
            result=handoff.offer(a.root,a.target_peer,Request(a.seconds,a.seed),a.deadline_ms,a.ttl_seconds)
        elif a.command=="handoff-accept":
            result=handoff.accept(a.root,a.packet,a.packet_sha)
        elif a.command=="handoff-run":
            result=handoff.run(a.root,a.offer_id,a.approve_sha)
        elif a.command=="handoff-result":
            result=handoff.result(a.root,a.offer_id)
        elif a.command=="handoff-review":
            result=handoff.review(a.root,a.packet,a.packet_sha,a.output_dir)
        elif a.command=="handoff-expire":
            result=handoff.expire(a.root,a.offer_id)
        elif a.command=="handoff-peer-expire":
            result=handoff.peer_expire(a.root,a.offer_id)
        elif a.command=="handoff-status":
            result=handoff.status(a.root,a.offer_id)
        elif a.command=="route-preview":
            result=routing.preview(a.intent,a.seconds,a.deadline_ms,a.payload_budget_bytes,
                                   a.benchmark,a.image,a.allow_shorter,a.scene_root)
        elif a.command=="scene-init":
            result=scenes.init(a.root,a.title,a.intent,a.style,a.beat)
        elif a.command=="scene-next":
            result=scenes.next_scene(a.root,a.seconds)
        elif a.command=="scene-record":
            result=scenes.record_scene(a.root,a.plan_sha,a.clip,a.source)
        elif a.command=="scene-abandon":
            result=scenes.abandon(a.root,a.plan_sha,a.reason)
        elif a.command=="scene-status":
            result=scenes.status(a.root)
        elif a.command=="scene-report":
            result=scenes.report(a.root,a.out,a.include_preview)
        elif a.command=="scene-backup":
            result=scenes.backup(a.root,a.out)
        else:
            result=benchmark(a.out,a.adapter,a.seconds,a.seed,a.repeats,a.image,a.rights,a.credit)
        print(canonical(result).decode("ascii"),end="")
        return 0
    except (ValueError,OSError,TypeError,KeyError,SyntaxError) as e:
        print("REFUSED:",str(e),file=sys.stderr)
        return 2

if __name__=="__main__":
    sys.exit(main())
