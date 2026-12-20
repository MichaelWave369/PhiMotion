import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import shutil
from phimotion import guardian,handoff
from phimotion.core import Request,canonical,digest

class HandoffTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.base=Path(t.name);self.c=self.base/"coordinator";self.p=self.base/"peer"
        handoff.init(self.c,"coordinator","office");handoff.init(self.p,"peer","wave")
    def offer(self):
        o=handoff.offer(self.c,"wave",Request(3,369,32,18))
        e=o["offer"];job=e["body"]["offer_id"]
        packet=self.base/"offer.json";shutil.copyfile(self.c/"jobs"/job/"offer.json",packet)
        return job,e,packet
    def test_single_slot_duplicate_and_scope_refusal(self):
        job,e,packet=self.offer()
        with self.assertRaises(FileExistsError):handoff.offer(self.c,"wave",Request())
        with self.assertRaises(ValueError):handoff.accept(self.p,packet,"0"*64)
        a=handoff.accept(self.p,packet,e["sha256"])
        self.assertEqual(a["state"],"LOCAL_APPROVAL_REQUIRED")
        with self.assertRaises(ValueError):handoff.accept(self.p,packet,e["sha256"])
        with self.assertRaises(ValueError):handoff.run(self.p,job,e["sha256"])
        with self.assertRaises(ValueError):handoff.result(self.p,job)
        self.assertEqual(handoff.status(self.p,job)["guardian_status"]["state"],"PROPOSED")
        other_coord=self.base/"other-office"
        handoff.init(other_coord,"coordinator","other-office")
        second=handoff.offer(other_coord,"wave",Request())["offer"]
        second_packet=other_coord/"jobs"/second["body"]["offer_id"]/"offer.json"
        with self.assertRaises(FileExistsError):handoff.accept(self.p,second_packet,second["sha256"])
        # Same offer ID under a changed digest is not new work.
        forged=e["body"]|{"deadline_ms":1000}
        other=self.base/"other.json";guardian.write_record(other,forged)
        with self.assertRaises(ValueError):handoff.accept(self.p,other,digest(canonical(forged)))
    def test_forged_authority_and_wrong_peer_refused(self):
        job,e,packet=self.offer()
        other=self.base/"bad.json"
        guardian.write_record(other,e["body"]|{"authority":"execute"})
        with self.assertRaises(ValueError):handoff.accept(self.p,other,handoff.read(other)["sha256"])
        other2=self.base/"wrong-peer.json";guardian.write_record(other2,e["body"]|{"target_peer":"other"})
        with self.assertRaises(ValueError):handoff.accept(self.p,other2,handoff.read(other2)["sha256"])
        self.assertFalse((self.p/"active").exists())
    def test_expiration_and_restart_before_execution(self):
        job,e,packet=self.offer()
        a=handoff.accept(self.p,packet,e["sha256"])
        self.assertEqual(a["guardian_mission"]["expires_unix_ns"],int(e["body"]["expires_unix_ns"]))
        future=int(e["body"]["expires_unix_ns"])+1
        with patch.object(handoff.time,"time_ns",return_value=future):
            with self.assertRaises(ValueError):handoff.run(self.p,job,a["mapping"]["guardian_approval_sha256"])
            with self.assertRaises(ValueError):guardian.run(self.p/"guardian",a["mapping"]["guardian_job"],a["mapping"]["guardian_approval_sha256"])
            self.assertEqual(handoff.peer_expire(self.p,job)["state"],"EXPIRED_UNEXECUTED")
            self.assertEqual(handoff.expire(self.c,job)["state"],"EXPIRED")
        self.assertFalse((self.c/"active").exists());self.assertFalse((self.p/"active").exists())
        with self.assertRaises(ValueError):handoff.accept(self.p,packet,e["sha256"])
    def test_partial_claim_fails_closed(self):
        job,e,packet=self.offer()
        with patch.object(guardian,"prepare",side_effect=RuntimeError("simulated interruption")):
            with self.assertRaises(RuntimeError):handoff.accept(self.p,packet,e["sha256"])
        self.assertTrue((self.p/"active").exists())
        with self.assertRaises(ValueError):handoff.accept(self.p,packet,e["sha256"])
        self.assertNotIn("mapping",handoff.status(self.p,job))
    def test_real_guardian_roundtrip_output_validation_and_duplicate_refusal(self):
        job,e,packet=self.offer()
        a=handoff.accept(self.p,packet,e["sha256"]);m=a["mapping"]
        outcome=handoff.run(self.p,job,m["guardian_approval_sha256"])
        self.assertEqual(outcome["state"],"REVIEW_READY")
        with self.assertRaises(ValueError):handoff.run(self.p,job,m["guardian_approval_sha256"])
        r=handoff.result(self.p,job);self.assertIs(r["body"]["authenticated_peer"],False)
        rel=self.base/"result.json";shutil.copyfile(self.p/"jobs"/job/"result.json",rel)
        out=self.base/"copied-output";shutil.copytree(self.p/"guardian"/"jobs"/m["guardian_job"]/"output",out)
        with self.assertRaises(ValueError):handoff.review(self.c,rel,r["sha256"])
        # Tamper copy is refused, original output untouched.
        f=out/"frame-0000.ppm";original=f.read_bytes();f.write_bytes(b"altered")
        with self.assertRaises(ValueError):handoff.review(self.c,rel,r["sha256"],out)
        f.write_bytes(original)
        review=handoff.review(self.c,rel,r["sha256"],out)
        self.assertEqual(review["state"],"REVIEW_READY_UNAUTHENTICATED")
        self.assertTrue(review["output_bytes_independently_verified"])
        self.assertFalse(review["peer_execution_authenticated"])
        self.assertFalse(handoff.status(self.c,job)["reservation_present"])
        self.assertEqual(handoff.result(self.p,job),r)
        with self.assertRaises((ValueError,OSError)):handoff.review(self.c,rel,r["sha256"],out)
        # Backpressure clears only at the durable terminal step.
        self.assertEqual(handoff.offer(self.c,"wave",Request())["state"],"OFFER_RECORDED")
    def test_integration_inventory_no_live_authority(self):
        b=handoff.ecosystem()
        self.assertFalse(b["remote_dispatch"]);self.assertEqual(len(b["peers"]),5)
        self.assertTrue(all(not x["connection"] for x in b["peers"]))
