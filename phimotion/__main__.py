import argparse
import sys
from pathlib import Path
from .core import Request, canonical, capabilities
from .segment import generate, verify
from .media import media_capabilities, photo_video, verify_video

def main(argv=None):
    p=argparse.ArgumentParser(description="PhiMotion synthetic R00 CLI")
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
        else:
            result=verify_video(a.out,a.image)
        print(canonical(result).decode("ascii"),end="")
        return 0
    except (ValueError,OSError,TypeError,KeyError) as e:
        print("REFUSED:",str(e),file=sys.stderr)
        return 2

if __name__=="__main__":
    sys.exit(main())
