import argparse
import sys
from pathlib import Path
from .core import Request, canonical, capabilities
from .segment import generate, verify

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
    a=p.parse_args(argv)
    try:
        if a.command=="capabilities":
            result=capabilities()
        elif a.command=="generate":
            result=generate(a.out,Request(a.seconds,a.seed,a.width,a.height))
        else:
            result=verify(a.out)
        print(canonical(result).decode("ascii"),end="")
        return 0
    except (ValueError,OSError,TypeError,KeyError) as e:
        print("REFUSED:",str(e),file=sys.stderr)
        return 2

if __name__=="__main__":
    sys.exit(main())
