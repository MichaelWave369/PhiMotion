import json
from pathlib import Path
import shutil
import struct
import tempfile
import unittest
import zlib
from unittest.mock import patch
from phimotion.core import canonical,digest
from phimotion.media import (inspect_image,photo_video,verify_video,media_capabilities,
                             call,tool,WIDTH,HEIGHT)

def chunk(kind,data):
    return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data)&0xffffffff)

def png(width=96,height=64):
    raw=b"".join(b"\x00"+bytes(v for x in range(width) for v in ((x*3)%256,(y*5)%256,(x^y)%256)) for y in range(height))
    ihdr=struct.pack(">IIBBBBB",width,height,8,2,0,0,0)
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",ihdr)+chunk(b"IDAT",zlib.compress(raw))+chunk(b"IEND",b"")

class Intake(unittest.TestCase):
    def test_png(self):
        self.assertEqual(inspect_image(png()),{"format":"png","width":96,"height":64})
    def test_corruption_and_format_refused(self):
        data=png()
        for invalid in (b"GIF89a",data[:-1],data+b"x",data[:-1]+bytes([data[-1]^1])):
            with self.assertRaises(ValueError):inspect_image(invalid)
    def test_oversized_header_and_animated(self):
        with self.assertRaises(ValueError):inspect_image(png(4097,1))
        data=png(); animated=data[:33]+chunk(b"acTL",struct.pack(">II",2,0))+data[33:]
        with self.assertRaises(ValueError):inspect_image(animated)
    def test_missing_runtime_truthful(self):
        with patch("phimotion.media.shutil.which",return_value=None):
            self.assertEqual(media_capabilities()["state"],"unavailable")
    def test_refuse_bad_rights_without_output(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=root/"a.png";source.write_bytes(png())
            for rights in ("unknown",""):
                with self.assertRaises(ValueError):photo_video(source,root/"new",3,rights,"test")
                self.assertFalse((root/"new").exists())

@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg and ffprobe not installed")
class Encoding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if media_capabilities()["state"]!="observed":
            raise unittest.SkipTest("libx264 unavailable")
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.source=self.root/"photo.png"
        self.source.write_bytes(png())
    def test_png_three_seconds_exact_timing_motion_and_source(self):
        out=self.root/"three"; before=self.source.read_bytes()
        result=photo_video(self.source,out,3,"owned","synthetic test chart")
        self.assertEqual(result["output"]["observed"]["frames"],36)
        self.assertEqual(self.source.read_bytes(),before)
        verdict=verify_video(out,self.source)
        self.assertTrue(verdict["source_rechecked"])
        self.assertEqual(verdict["observed"]["seconds"],3)
        # Decode all 36 output frames independently, compare first and last RGB.
        clip=out/"clip.mp4";frame_bytes=WIDTH*HEIGHT*3
        raw=call(tool("ffmpeg"),["-v","error","-i",str(clip),"-f","rawvideo","-pix_fmt","rgb24","-threads","1","pipe:1"],timeout=30,max_output=36*frame_bytes)
        self.assertEqual(len(raw),36*frame_bytes)
        self.assertNotEqual(digest(raw[:frame_bytes]),digest(raw[-frame_bytes:]))
    def test_jpeg_six_seconds(self):
        jpg=self.root/"test.jpg"
        jpg.write_bytes(call(tool("ffmpeg"),["-v","error","-f","image2pipe","-c:v","png","-i","pipe:0","-frames:v","1","-c:v","mjpeg","-f","image2pipe","pipe:1"],png()))
        self.assertEqual(inspect_image(jpg.read_bytes())["format"],"jpeg")
        out=self.root/"six"
        result=photo_video(jpg,out,6,"owned","synthetic encoded JPEG")
        self.assertEqual(result["output"]["observed"]["frames"],72)
        self.assertEqual(verify_video(out,jpg)["observed"]["seconds"],6)
    def test_tamper_and_collision(self):
        out=self.root/"three";photo_video(self.source,out,3,"owned","synthetic")
        original=(out/"clip.mp4").read_bytes()
        with self.assertRaises(FileExistsError):photo_video(self.source,out,3,"owned","synthetic")
        self.assertEqual((out/"clip.mp4").read_bytes(),original)
        (out/"clip.mp4").write_bytes(original[:-1]+bytes([original[-1]^1]))
        with self.assertRaises(ValueError):verify_video(out)
    def test_modified_photo_and_forged_timing(self):
        out=self.root/"three";photo_video(self.source,out,3,"owned","synthetic")
        self.source.write_bytes(png(80,64))
        with self.assertRaises(ValueError):verify_video(out,self.source)
        r=json.loads((out/"receipt.json").read_text())
        r["body"]["output"]["observed"]["seconds"]=6
        r["sha256"]=digest(canonical(r["body"]))
        (out/"receipt.json").write_bytes(canonical(r))
        with self.assertRaises(ValueError):verify_video(out)
    def test_interrupted_output_refused(self):
        out=self.root/"partial";out.mkdir();(out/"clip.pending.mp4").write_bytes(b"partial")
        with self.assertRaises(ValueError):verify_video(out)
