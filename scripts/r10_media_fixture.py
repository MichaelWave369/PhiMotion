"""Synthetic video with PhiTrip R0.17 documented geometry/timing, not PhiTrip capture."""
import subprocess
from pathlib import Path
from phimotion.media import tool
from phimotion.core import canonical,digest
def main():
    root=Path("runs/r10-media");root.mkdir(parents=True,exist_ok=False)
    target=root/"phitrip-compatible.mp4"
    subprocess.run([tool("ffmpeg"),"-v","error","-nostdin","-n","-f","lavfi","-i","testsrc=size=640x360:rate=20",
                    "-t","3","-an","-c:v","libx264","-pix_fmt","yuv420p","-threads","1",str(target)],check=True,timeout=30)
    print(canonical({"classification":"SYNTHETIC_PHITRIP_COMPATIBLE_SHAPE","clip_sha256":digest(target.read_bytes()),"authority":"none"}).decode(),end="")
if __name__=="__main__":main()
