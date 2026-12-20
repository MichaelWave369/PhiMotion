"""Generate a public synthetic source chart and real local MP4 for browser tests."""
from pathlib import Path
import struct,zlib
from phimotion.media import photo_video,verify_video

def chunk(kind,data):
    return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data)&0xffffffff)

def main():
    root=Path('runs')
    root.mkdir(exist_ok=True)
    w,h=96,64
    raw=b"".join(b"\0"+bytes(v for x in range(w) for v in ((x*3)%256,(y*5)%256,(x^y)%256)) for y in range(h))
    source=root/'r02-browser.png'
    image=b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",w,h,8,2,0,0,0))+chunk(b"IDAT",zlib.compress(raw))+chunk(b"IEND",b"")
    with source.open('xb') as handle:handle.write(image)
    out=root/'r02-browser'
    photo_video(source,out,3,"owned","PhiMotion deterministic synthetic pixels")
    print(verify_video(out,source))

if __name__=='__main__':main()
