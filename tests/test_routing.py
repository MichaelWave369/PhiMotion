import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from phimotion import routing, scenes, guardian
from phimotion.adapters import benchmark
from phimotion.core import canonical, digest

def row(seconds,adapter="mock-rgb-v1",source=None,ns=None,payload=None):
    return {"adapter":adapter,"seconds":seconds,"source_sha256":source,
            "benchmark_sha256":digest(str((seconds,adapter)).encode()),
            "worst_reported_ns":ns or seconds*100000000,
            "max_verified_payload_bytes":payload or seconds*1000}

def request(**changes):
    r={"intent":"synthetic","seconds":6,"allow_shorter":True,
       "deadline_ms":500,"payload_budget_bytes":10000,"source_sha256":None,"scene":None}
    return r|changes

class RoutingPolicy(unittest.TestCase):
    def test_deadline_adaptation_and_fixed_baseline(self):
        e=[row(3),row(6)]
        a=routing.decide(request(),e,True)
        self.assertEqual(a["selected"]["seconds"],3)
        self.assertIsNone(routing.decide(request(),e,True,True)["selected"])
        self.assertEqual(a,routing.decide(request(),list(reversed(e)),True))
        self.assertEqual(a["authority"],"none")

    def test_prefer_full_duration_and_payload_limit(self):
        e=[row(3),row(6)]
        self.assertEqual(routing.decide(request(deadline_ms=1000),e,True)["selected"]["seconds"],6)
        self.assertEqual(routing.decide(request(deadline_ms=1000,payload_budget_bytes=4000),e,True)["selected"]["seconds"],3)
        self.assertIsNone(routing.decide(request(allow_shorter=False),e,True)["selected"])

    def test_never_substitute_photo_or_model(self):
        e=[row(3),row(6)]
        for intent in ("photo","model"):
            self.assertIsNone(routing.decide(request(intent=intent),e,True)["selected"])
        self.assertIsNone(routing.decide(request(),e,False)["selected"])
        photo=row(3,"photo-zoom-ffmpeg-v1","a"*64)
        self.assertIsNone(routing.decide(request(intent="photo",source_sha256="b"*64),[photo],True)["selected"])

    def test_scene_exact_and_no_ppm_clip(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"scene"
            scenes.init(root,"Voyage","Coast","Film",["Arrive"])
            p=scenes.next_scene(root,6)
            with self.assertRaises(ValueError):routing.preview("model",6,1000,10000,allow_shorter=True,scene_root=root)
            with self.assertRaises(ValueError):routing.preview("synthetic",6,1000,10000,scene_root=root)
            with self.assertRaises(ValueError):routing.preview("model",3,1000,10000,scene_root=root)
            body=routing.preview("model",6,1000,10000,scene_root=root)["body"]
            self.assertEqual(body["request"]["scene"]["plan_sha256"],p["plan_sha256"])
            self.assertIsNone(body["adaptive"]["selected"])
            self.assertEqual(scenes.status(root)["pending"]["sha256"],p["plan_sha256"])

    def test_bad_bounds_and_inputs_refused(self):
        for seconds,deadline,budget in ((4,1000,1000),(6,0,1000),(6,1000,0),(6,True,1000)):
            with self.assertRaises(ValueError):routing.preview("model",seconds,deadline,budget)
        with self.assertRaises(ValueError):routing.preview("photo",6,1000,10000)

class MeasuredRoute(unittest.TestCase):
    def test_actual_cpu_benchmark_and_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            b=Path(d)/"bench"
            benchmark(b,"mock-rgb-v1",3,repeats=1)
            result=routing.preview("synthetic",3,60000,2**20,[b])
            self.assertEqual(digest(canonical(result["body"])),result["sha256"])
            self.assertEqual(result["body"]["evidence"][0]["samples"][0]["payload_bytes"],
                             sum(p.stat().st_size for p in (b/"sample-1").glob("*.ppm")))
            self.assertFalse(result["body"]["dispatch"])
            with self.assertRaises(ValueError):routing.preview("synthetic",3,60000,2**20,[b,b])
            p=b/"sample-1/frame-0000.ppm";p.write_bytes(b"tampered")
            with self.assertRaises(ValueError):routing.preview("synthetic",3,60000,2**20,[b])

    def test_cli_model_gated_and_no_outputs(self):
        p=subprocess.run([sys.executable,"-m","phimotion","route-preview","--intent","model",
                          "--seconds","6","--deadline-ms","1000","--payload-budget-bytes","10000"],
                         capture_output=True,check=True)
        body=json.loads(p.stdout)["body"]
        self.assertEqual(body["adaptive"]["state"],"NO_QUALIFIED_ROUTE")
        self.assertFalse(body["model_inference"])
        self.assertEqual(len(body["adaptive"]["model_candidates"]),2)

    def test_missing_witness_blocks_even_verified_evidence(self):
        with patch.object(routing,"observation",return_value=row(3)),patch.object(guardian,"memory_bytes",return_value=None):
            self.assertIsNone(routing.preview("synthetic",3,1000,10000,["unused"])["body"]["adaptive"]["selected"])
