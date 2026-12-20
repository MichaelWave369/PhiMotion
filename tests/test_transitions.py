from pathlib import Path
import json
import shutil
import tempfile
import unittest
from phimotion.core import canonical,digest
from phimotion.media import media_capabilities,photo_video,hash_file
from phimotion.transitions import blend,reference,frames,specification,generate_motion,verify_motion,STRIDE
from test_media import png

class TransitionMath(unittest.TestCase):
    def test_endpoints_and_independent_rounding(self):
        a=bytes(range(24));b=bytes(reversed(a))
        for kind in ("crossfade","slide-morph"):
            self.assertEqual(blend(a,b,4,2,0,7,kind),a)
            self.assertEqual(blend(a,b,4,2,7,7,kind),b)
            for i in range(8):
                self.assertEqual(blend(a,b,4,2,i,7,kind),reference(a,b,4,2,i,7,kind))
        self.assertEqual(blend(b"\0\x01\xff",b"\x01\x02\0",1,1,1,2),b"\x01\x02\x80")

    def test_morph_differs_from_crossfade_at_middle(self):
        a=bytes(range(24));b=bytes(reversed(a))
        self.assertNotEqual(blend(a,b,8,1,1,2,"slide-morph"),blend(a,b,8,1,1,2,"crossfade"))

    def test_closed_contract(self):
        for args in [(b"",b"",1,1,1,2), (bytes(3),bytes(3),1,1,3,2),
                     (bytes(3),bytes(3),1,1,True,2), (bytes(3),bytes(3),1,1,1,0)]:
            with self.assertRaises(ValueError):blend(*args)
        for args in [("unknown",6,2),("crossfade",8,2),("linear-2x",6,1),("slide-morph",12,1)]:
            with self.assertRaises(ValueError):specification(*args)

    def test_nested_output_refused_before_media_execution(self):
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/"source";source.mkdir()
            output=source/"derived"
            with self.assertRaisesRegex(ValueError,"inside a source"):
                generate_motion([source],output,"linear-2x")
            self.assertFalse(output.exists())

    def test_interpolation_raw_originals_and_tail(self):
        a=bytes([10])*STRIDE;b=bytes([21])*STRIDE
        values=list(frames({"method":"linear-2x","bridge_frames":None},[a+b]))
        self.assertEqual(values,[a,bytes([16])*STRIDE,b,b])

@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg and ffprobe not installed")
class MotionExport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if media_capabilities()["state"]!="observed":raise unittest.SkipTest("libx264 unavailable")
        cls.tmp=tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root=Path(cls.tmp.name)
        for name,raw in [("a",png()),("b",png(64,96))]:
            src=cls.root/(name+".png");src.write_bytes(raw)
            photo_video(src,cls.root/name,3,"owned","synthetic chart")
        cls.sources=[cls.root/"a",cls.root/"b"]
        cls.original=[hash_file(p/"clip.mp4") for p in cls.sources]
    def test_actual_24fps_and_even_source_samples(self):
        out=self.root/"interp"
        body=generate_motion([self.sources[0]],out,"linear-2x")
        observed=body["output"]["observed"]
        self.assertEqual((observed["fps"],observed["frames"],observed["seconds"]),(24,72,3))
        self.assertTrue(body["quality"]["original_samples_exact_raw"])
        self.assertTrue(verify_motion(out,[self.sources[0]])["source_rechecked"])
        self.assertEqual([hash_file(p/"clip.mp4") for p in self.sources],self.original)
        # A rehashed forged receipt cannot make modified raw bytes valid.
        raw=out/"frames.rgb"
        data=raw.read_bytes();altered=bytes([data[0]^1])+data[1:];raw.write_bytes(altered)
        receipt=out/"receipt.json";e=json.loads(receipt.read_bytes());e["body"]["raw"]["sha256"]=digest(altered)
        e["body"]["raw"]["frame_sha256"][0]=digest(altered[:STRIDE]);e["sha256"]=digest(canonical(e["body"]))
        receipt.write_bytes(canonical(e))
        with self.assertRaises(ValueError):verify_motion(out,[self.sources[0]])
    def test_real_half_second_crossfade_and_source_refusal(self):
        out=self.root/"fade"
        b=generate_motion(self.sources,out,"crossfade",6)
        self.assertEqual((b["output"]["observed"]["frames"],b["output"]["observed"]["seconds"]),(6,.5))
        q=b["quality"]
        self.assertLess(q["raw_entry"]["mean_absolute_rgb_milli"],q["direct_cut"]["mean_absolute_rgb_milli"])
        self.assertLess(q["raw_exit"]["mean_absolute_rgb_milli"],q["direct_cut"]["mean_absolute_rgb_milli"])
        self.assertTrue(verify_motion(out,self.sources)["source_rechecked"])
        with self.assertRaises(ValueError):verify_motion(out,list(reversed(self.sources)))
        with self.assertRaises(FileExistsError):generate_motion(self.sources,out,"crossfade",6)
    def test_morph_one_second_and_tampered_encoded_output(self):
        out=self.root/"morph"
        b=generate_motion(self.sources,out,"slide-morph",12)
        self.assertEqual((b["output"]["observed"]["frames"],b["output"]["observed"]["seconds"]),(12,1))
        self.assertTrue(verify_motion(out,self.sources)["source_rechecked"])
        self.assertEqual([hash_file(p/"clip.mp4") for p in self.sources],self.original)
        clip=out/"clip.mp4"
        clip.write_bytes(clip.read_bytes()+b"tamper")
        with self.assertRaises(ValueError):verify_motion(out,self.sources)
    def test_receipt_corruption_and_incomplete(self):
        out=self.root/"partial";out.mkdir()
        (out/"frames.rgb").write_bytes(b"partial")
        with self.assertRaises(ValueError):verify_motion(out,self.sources)

if __name__=="__main__":unittest.main()
