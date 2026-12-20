import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from phimotion import guardian as g
from phimotion.core import Request, canonical, digest

class GuardianTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/"office"
        g.init(self.root)

    def propose(self, request=None, deadline=15000):
        p=g.prepare(self.root,request or Request(),deadline)
        self.assertEqual(p["state"],"PROPOSED")
        return p["mission"]["job_id"],p["approval_sha256"]

    def target(self,job):
        return self.root/"jobs"/job

    def test_stale_future_low_and_missing_ram(self):
        now=10_000_000_000
        good={"observed_monotonic_ns":now,"ram_available_bytes":g.RAM_MIN+g.RAM_MARGIN}
        self.assertTrue(g.validate_admission(good,now))
        for sample in (good|{"observed_monotonic_ns":now+1},
                       good|{"observed_monotonic_ns":now-g.WITNESS_MAX_AGE_NS-1},
                       good|{"ram_available_bytes":None},good|{"ram_available_bytes":1},
                       good|{"ram_available_bytes":True}):
            with self.assertRaises(ValueError):
                g.validate_admission(sample,now)

    def test_gpu_observed_still_blocked(self):
        now=time.monotonic_ns()
        sample={"observed_monotonic_ns":now,"gpu":{"state":"OBSERVED","devices":[{"uuid":"GPU-test","vram_free_mib":12000,"temperature_c":40}],"enforcement":False}}
        with patch.object(g,"witness",return_value=sample):
            p=g.prepare(self.root,Request(),device="cuda",requested_mib=4096,gpu_uuid="GPU-test")
        self.assertEqual(p["state"],"BLOCKED_GPU_ENFORCEMENT")
        self.assertFalse(p["inference_started"])
        self.assertEqual(p["reason"],"GPU_PHYSICAL_ENFORCEMENT_UNQUALIFIED")
        for free,temp,expected in [(4000,40,"GPU_VRAM_HEADROOM_INSUFFICIENT"),(12000,90,"GPU_TEMPERATURE_UNKNOWN_OR_HIGH")]:
            sample["gpu"]["devices"][0].update(vram_free_mib=free,temperature_c=temp)
            self.assertEqual(g.gpu_preview(sample,now,4096,"GPU-test")["reason"],expected)
        self.assertEqual(list((self.root/"jobs").iterdir()),[])

    def test_gpu_parser_negative_controls(self):
        with patch.object(g.shutil,"which",return_value="fixture-nvidia-smi"):
            with patch.object(g.subprocess,"run",return_value=subprocess.CompletedProcess([],0,"GPU-test, Test GPU, 12288, 9000, 42\n","")):
                seen=g.gpu_observation()
                self.assertEqual(seen["state"],"OBSERVED")
                self.assertFalse(seen["enforcement"])
            for data in ("GPU-test, Test GPU, 12288, N/A, 42",
                         "GPU-test, Test GPU, 12288, 13000, 42",
                         "GPU-test, Test GPU, 12288, 9000, 42\nGPU-test, Test GPU, 12288, 9000, 42"):
                with patch.object(g.subprocess,"run",return_value=subprocess.CompletedProcess([],0,data,"")):
                    self.assertEqual(g.gpu_observation()["state"],"UNAVAILABLE_OR_AMBIGUOUS")

    def test_exact_approval_and_worker_drift(self):
        job,approval=self.propose()
        with self.assertRaisesRegex(ValueError,"approval"):
            g.run(self.root,job,"0"*64)
        with patch.object(g,"source_identity",return_value={}):
            with self.assertRaisesRegex(ValueError,"identity"):
                g.run(self.root,job,approval)
        self.assertEqual(g.status(self.root,job)["state"],"PROPOSED")
        self.assertFalse((self.root/"active").exists())

    def test_expired_approval(self):
        job,approval=self.propose()
        with patch.object(g.time,"time_ns",return_value=time.time_ns()+700_000_000_000):
            with self.assertRaisesRegex(ValueError,"expired"):
                g.run(self.root,job,approval)
        self.assertFalse((self.root/"active").exists())

    def test_admission_refusal_no_execution(self):
        job,approval=self.propose()
        with patch.object(g,"witness",return_value={"observed_monotonic_ns":0,"ram_available_bytes":0}):
            with self.assertRaises(ValueError):
                g.run(self.root,job,approval)
        self.assertFalse((self.root/"active").exists())
        self.assertFalse((self.target(job)/"output").exists())

    def test_contended_workspace_refuses(self):
        job,approval=self.propose()
        lock=self.root/"active";lock.mkdir()
        g.write_record(lock/"owner.json",{"job_id":"a"*32,"mission_sha256":"b"*64})
        with self.assertRaises(FileExistsError):
            g.run(self.root,job,approval)
        self.assertTrue(lock.exists())
        self.assertEqual(g.status(self.root,job)["reservation_owner"]["job_id"],"a"*32)

    def test_real_cpu_execution_restart_and_duplicate(self):
        job,approval=self.propose()
        result=g.run(self.root,job,approval)
        self.assertEqual(result["state"],"REVIEW_READY")
        self.assertTrue(result["output_verified"])
        self.assertFalse(result["reservation_present"])
        self.assertEqual([e["body"]["state"] for e in result["events"]],
                         ["RESERVED","RUNNING","VERIFYING","REVIEW_READY"])
        recovered=subprocess.run([sys.executable,"-m","phimotion","guardian-status",
                                  "--root",str(self.root),"--job",job],capture_output=True,text=True,check=True)
        self.assertTrue(json.loads(recovered.stdout)["output_verified"])
        with self.assertRaisesRegex(ValueError,"consumed"):
            g.run(self.root,job,approval)
        pathlib=self.target(job)/"output/frame-0000.ppm";pathlib.write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            g.status(self.root,job,True)

    def test_actual_short_deadline_refuses_review(self):
        job,approval=self.propose(Request(6,369,128,128),50)
        result=g.run(self.root,job,approval)
        self.assertEqual(result["state"],"EXPIRED")
        self.assertFalse(result["reservation_present"])
        self.assertNotIn("output_verified",result)

    def test_real_worker_cancellation(self):
        job,approval=self.propose(Request(6,369,128,128),15000)
        cmd=[sys.executable,"-m","phimotion","guardian-run","--root",str(self.root),
             "--job",job,"--approve-sha",approval]
        p=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            end=time.monotonic()+10
            while time.monotonic()<end and p.poll() is None:
                result=g.status(self.root,job)
                if result["state"]=="RUNNING":
                    g.request_cancel(self.root,job,approval)
                    break
                time.sleep(.005)
            stdout,stderr=p.communicate(timeout=20)
            self.assertEqual(p.returncode,0,stderr)
            result=json.loads(stdout)
            self.assertEqual(result["state"],"CANCELLED",stdout)
            self.assertTrue(result["events"][-1]["body"]["detail"]["worker_reaped"])
            self.assertFalse(result["reservation_present"])
        finally:
            if p.poll() is None:
                # Do not kill an active supervisor and orphan its child.
                # Request cancellation and let the bounded supervisor retire it.
                try:g.request_cancel(self.root,job,approval)
                except (OSError,ValueError):pass
                p.communicate(timeout=70)

    def test_live_mock_pressure_refusal(self):
        job,approval=self.propose(Request(6,369,128,128))
        count=0
        def sample():
            nonlocal count
            count+=1
            return {"observed_monotonic_ns":time.monotonic_ns(),
                    "ram_available_bytes":g.RAM_MIN+g.RAM_MARGIN if count==1 else 0}
        with patch.object(g,"witness",side_effect=sample):
            result=g.run(self.root,job,approval)
        self.assertEqual(result["state"],"FAILED")
        self.assertEqual(result["events"][-1]["body"]["detail"]["pressure_witness"]["ram_available_bytes"],0)
        self.assertFalse(result["reservation_present"])

    def test_interrupted_reservation_retained_and_readable(self):
        job,approval=self.propose()
        lock=self.root/"active";lock.mkdir()
        g.write_record(lock/"owner.json",{"job_id":job,"mission_sha256":approval})
        g.append_event(self.target(job),approval,"RESERVED",{"fixture":True})
        recovered=g.status(self.root,job)
        self.assertEqual(recovered["recovery"],"ACTIVE_OR_INTERRUPTED_UNCERTAIN_NO_REDISPATCH")
        with self.assertRaises(ValueError):
            g.run(self.root,job,approval)
        self.assertTrue(lock.exists())

    def test_partial_and_corrupt_event_refused(self):
        job,approval=self.propose()
        (self.target(job)/"event-01.json.pending").write_bytes(b"partial")
        with self.assertRaises(ValueError):
            g.run(self.root,job,approval)
        self.assertFalse((self.root/"active").exists())
        (self.target(job)/"event-01.json").write_bytes(b"{}")
        with self.assertRaises(ValueError):
            g.status(self.root,job)

if __name__=="__main__": unittest.main()
