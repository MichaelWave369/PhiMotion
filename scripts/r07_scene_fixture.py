"""Public synthetic two-clip continuity, portable report and backup fixture."""
import argparse
from pathlib import Path
from phimotion import scenes
from phimotion.core import canonical


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--derived",action="store_true",help="use independently qualified R06 six-second clip")
    a=p.parse_args()
    root=Path("runs/r07-ledger")
    scenes.init(root,"ΦVoyage","Explore a synthetic chart","Original procedural color field",
                ["Establish the scene","Move toward the next view","Continue from the decoded end frame"])
    first=scenes.next_scene(root,3)
    scenes.record_scene(root,first["plan_sha256"],Path("runs/r02-browser"))
    second=scenes.next_scene(root,6)
    if a.derived:
        scenes.record_scene(root,second["plan_sha256"],Path("runs/r06-interp-six"),[Path("runs/r02-cli-six")])
    else:
        scenes.record_scene(root,second["plan_sha256"],Path("runs/r02-cli-six"))
    third=scenes.next_scene(root,3)
    report=scenes.report(root,Path("runs/r07-report.json"),True)
    backup=scenes.backup(root,Path("runs/r07-backup"))
    assert scenes.status(root)==scenes.status("runs/r07-backup")
    print(canonical({"report":report,"backup":backup,"pending_plan":third["plan_sha256"],
                     "recorded_scenes":2}).decode("ascii"),end="")

if __name__=="__main__":main()
