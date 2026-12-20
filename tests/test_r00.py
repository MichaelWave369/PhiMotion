import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from phimotion.core import Request,MockAdapter,capabilities,canonical,digest
from phimotion.segment import generate,verify

class Contract(unittest.TestCase):
    def test_round_trip(self):
        r=Request(6,0,8,12)
        self.assertEqual(r,Request.parse(r.wire()))
        self.assertEqual(r.count,72)

    def test_malformed(self):
        for args in [(4,369,64,36),(3,-1,64,36),(3,True,64,36),(3,369,129,36),(3,369,64,0)]:
            with self.subTest(args=args),self.assertRaises(ValueError):
                Request(*args)

    def test_unknown_and_authority(self):
        for patch in [{"adapter":"real"},{"authority":"execute"},{"fps":12.0},{"image":"foo"},{"seconds":3.0},{"schema":"v2"}]:
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                Request.parse(Request().wire()|patch)

    def test_discovery_honest(self):
        a=capabilities()["adapters"][0]
        for key in ("image_input","encoded_video","network","model_inference","hardware_acceleration"):
            self.assertIs(a[key],False)
        self.assertEqual(a["evidence"],"synthetic_cpu")

    def test_periodic_and_seed(self):
        a=MockAdapter();r=Request(3,369,8,8)
        self.assertEqual(a.frame(r,0),a.frame(r,r.count))
        self.assertNotEqual(a.frame(r,0),a.frame(r,1))
        self.assertNotEqual(a.frame(r,0),a.frame(Request(3,370,8,8),0))

class Output(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def test_two_lengths_deterministic(self):
        for seconds in (3,6):
            r=Request(seconds,369,8,12)
            a=self.root/f"a{seconds}";b=self.root/f"b{seconds}"
            self.assertEqual(generate(a,r),generate(b,r))
            self.assertEqual(verify(a)["frames"],r.count)
            self.assertEqual(verify(a),verify(b))
            self.assertEqual((a/"receipt.json").read_bytes(),(b/"receipt.json").read_bytes())

    def test_frozen_reference_digests(self):
        for seconds, expected in (
            (3,"59fcde49867ee9d3ee2f70ec700207ba7f77a41769c95030d8db320a5806e7f2"),
            (6,"3328668feb7f8cc8f3e63b45286b19694d53fcb6788e747e9073aa74d6061603"),
        ):
            p=self.root/str(seconds)
            receipt=generate(p,Request(seconds))
            self.assertEqual(receipt["sha256"],expected)
            self.assertEqual(verify(p)["receipt_sha256"],expected)

    def test_existing_output_refused(self):
        p=self.root/"a";generate(p,Request())
        pre=(p/"receipt.json").read_bytes()
        with self.assertRaises(FileExistsError):
            generate(p,Request(seed=0))
        self.assertEqual(pre,(p/"receipt.json").read_bytes())

    def test_metadata_and_file_tamper(self):
        p=self.root/"a";generate(p,Request())
        f=p/"frame-0000.ppm";original=f.read_bytes();f.write_bytes(original[:-1]+bytes([original[-1]^1]))
        with self.assertRaises(ValueError): verify(p)
        f.write_bytes(original)
        rec=json.loads((p/"receipt.json").read_bytes())
        rec["body"]["frames"][0]["file"]="../outside.ppm";rec["sha256"]=digest(canonical(rec["body"]))
        (p/"receipt.json").write_bytes(canonical(rec))
        with self.assertRaises(ValueError): verify(p)

    def test_forged_rehashed_pixels(self):
        p=self.root/"a";generate(p,Request())
        f=p/"frame-0000.ppm"; data=f.read_bytes();f.write_bytes(data[:-1]+bytes([data[-1]^1]))
        rec=json.loads((p/"receipt.json").read_bytes())
        rec["body"]["frames"][0]["sha256"]=digest(f.read_bytes());rec["sha256"]=digest(canonical(rec["body"]))
        (p/"receipt.json").write_bytes(canonical(rec))
        with self.assertRaises(ValueError): verify(p)

    def test_missing_receipt(self):
        p=self.root/"a";p.mkdir();(p/"receipt.pending").write_bytes(b"partial")
        with self.assertRaises(ValueError): verify(p)

    def test_extra_file(self):
        p=self.root/"a";generate(p,Request())
        (p/"extra").touch()
        with self.assertRaises(ValueError): verify(p)

    def test_cli_and_error_exit(self):
        p=self.root/"a"
        for cmd in [["generate","--out",str(p),"--width","8","--height","8"],["verify","--out",str(p)]]:
            result=subprocess.run([sys.executable,"-m","phimotion",*cmd],capture_output=True,check=True)
            self.assertIsInstance(json.loads(result.stdout),dict)
        r=subprocess.run([sys.executable,"-m","phimotion","generate","--out",str(p)],capture_output=True)
        self.assertEqual(r.returncode,2)
