import argparse
import sys
from pathlib import Path
from .core import Request, canonical, capabilities
from .segment import generate, verify
from .media import media_capabilities, photo_video, verify_video
from .adapters import discover, prepare_model, benchmark, verify_benchmark
from .comfy_inventory import comfy_inventory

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
        else:
            result=benchmark(a.out,a.adapter,a.seconds,a.seed,a.repeats,a.image,a.rights,a.credit)
        print(canonical(result).decode("ascii"),end="")
        return 0
    except (ValueError,OSError,TypeError,KeyError,SyntaxError) as e:
        print("REFUSED:",str(e),file=sys.stderr)
        return 2

if __name__=="__main__":
    sys.exit(main())
