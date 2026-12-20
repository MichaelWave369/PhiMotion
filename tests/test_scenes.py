import base64
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from phimotion import scenes
from phimotion.core import canonical,digest
from phimotion.guardian import read_record
from phimotion.media import media_capabilities,photo_video,hash_file
from phimotion.transitions import STRIDE
from test_media import png


def fixture_clip(seed=1,seconds=3):
    row={"schema":"phimotion.photo-video-receipt.v1","receipt_sha256":digest(bytes([seed])),
         "clip_sha256":digest(bytes([seed+1])),"bytes":100,
         "observed":{"codec":"h264","pixel_format":"yuv420p","width":320,"height":180,
                     "frames":seconds*12,"fps":12,"seconds":seconds,"pts":"exact-i-over-fps","audio":False}}
    return row,{"first":bytes([seed])*STRIDE,"last":bytes([seed+1])*STRIDE}


class SceneLedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name);self.root=self.base/"ledger"
        scenes.init(self.root,"Voyage Φ","Explore safely","Warm film",["Approach","Arrive","Rest"])

    def plan(self,seconds=3):
        return scenes.next_scene(self.root,seconds)

    def record(self,seed=1,seconds=3):
        p=self.plan(seconds)
        with patch.object(scenes,"clip_evidence",return_value=fixture_clip(seed,seconds)):
            return scenes.record_scene(self.root,p["plan_sha256"],"unused")

    def test_sequential_proposal_and_explicit_anchor_lineage(self):
        a=self.record()
        self.assertEqual(a["next_preview"]["prior_anchor_sha256"],a["scene"]["anchors"]["last"]["sha256"])
        self.assertEqual(a["next_preview"]["beat"],"Arrive")
        p=self.plan(6)
        self.assertEqual(p["proposal"]["prior_anchor_sha256"],a["scene"]["anchors"]["last"]["sha256"])
        self.assertEqual(p["proposal"]["prior_scene_event_sha256"],a["event_sha256"])
        self.assertIn("Previous authored beat: Approach",p["proposal"]["prompt"])
        self.assertIn("Next authored beat 2: Arrive",p["proposal"]["prompt"])
        self.assertEqual(p["proposal"]["authority"],"none")
        self.assertEqual(scenes.status(self.root)["pending"]["sha256"],p["plan_sha256"])

    def test_pending_refusal_abandon_and_deterministic_repeat(self):
        first=self.plan()
        with self.assertRaises(ValueError):self.plan()
        with self.assertRaises(ValueError):scenes.abandon(self.root,"0"*64,"wrong")
        scenes.abandon(self.root,first["plan_sha256"],"Candidate incomplete")
        retry=self.plan()
        self.assertEqual(first["proposal"],retry["proposal"])
        self.assertNotEqual(first["plan_sha256"],retry["plan_sha256"])
        self.assertEqual(scenes.status(self.root)["abandoned"],1)

    def test_duplicate_and_wrong_duration_refuse_without_mutation(self):
        a=self.record()
        p=self.plan(6)
        head=scenes.status(self.root)["head"]
        with patch.object(scenes,"clip_evidence",return_value=fixture_clip(1)):
            with self.assertRaisesRegex(ValueError,"duplicate"):scenes.record_scene(self.root,p["plan_sha256"],"unused")
        with patch.object(scenes,"clip_evidence",return_value=fixture_clip(5,3)):
            with self.assertRaises(ValueError):scenes.record_scene(self.root,p["plan_sha256"],"unused")
        self.assertEqual(scenes.status(self.root)["head"],head)
        self.assertFalse((self.root/"writer").exists())

    def test_completed_beats_stop_no_automatic_dispatch(self):
        for seed in (1,4,7):self.record(seed)
        s=scenes.status(self.root)
        self.assertEqual(s["remaining_beats"],0)
        self.assertIsNone(s["next_preview"])
        self.assertFalse(s["model_inference"])
        with self.assertRaises(ValueError):self.plan()

    def test_anchor_tampering_refusal(self):
        a=self.record()
        anchor=self.root/"anchors"/(a["scene"]["anchors"]["last"]["sha256"]+".rgb")
        anchor.write_bytes(b"tampered")
        with self.assertRaises(ValueError):scenes.status(self.root)

    def test_missing_interior_event_and_stale_record_refusal(self):
        self.record();p=self.plan()
        with self.assertRaisesRegex(ValueError,"stale"):
            scenes.record_scene(self.root,"0"*64,"unused")
        (self.root/"events"/"002.json").unlink()
        with self.assertRaises(ValueError):scenes.status(self.root)
        self.assertTrue((self.root/"events"/"003.json").exists())

    def test_chain_refuses_rehashed_plan_with_invented_prompt(self):
        p=self.plan()
        path=self.root/"events/001.json"
        envelope=json.loads(path.read_bytes())
        envelope["body"]["payload"]["prompt"]="Invented memory"
        envelope["sha256"]=digest(canonical(envelope["body"]))
        path.write_bytes(canonical(envelope))
        with self.assertRaises(ValueError):scenes.status(self.root)

    def test_writer_interruption_and_orphan_anchor_fail_closed(self):
        (self.root/"writer").mkdir()
        with self.assertRaises(ValueError):self.plan()
        self.assertTrue((self.root/"writer").exists())

    def test_failed_post_write_replay_retains_lock(self):
        with self.assertRaises(ValueError):
            with scenes.writer(self.root):
                (self.root/"anchors"/"unfinished.rgb").write_bytes(b"partial")
        self.assertTrue((self.root/"writer").exists())

    def test_orphan_and_partial_refusal(self):
        (self.root/"anchors"/"orphan.rgb").write_bytes(b"partial")
        with self.assertRaises(ValueError):scenes.status(self.root)
        self.assertTrue((self.root/"anchors"/"orphan.rgb").exists())

    def test_report_privacy_and_backup_cold_replay(self):
        self.record();p=self.plan(6)
        report=self.base/"question.json"
        scenes.report(self.root,report)
        data=read_record(report)
        self.assertIsNone(data["body"]["preview"])
        self.assertNotIn(str(self.root),json.dumps(data))
        self.assertEqual(data["body"]["status"]["pending"]["sha256"],p["plan_sha256"])
        shown=self.base/"preview.json";scenes.report(self.root,shown,True)
        preview=read_record(shown)["body"]["preview"]
        self.assertEqual(base64.b64decode(preview["rgb_base64"]),bytes([2])*(64*36*3))
        restored=self.base/"restored"
        result=scenes.backup(self.root,restored)
        self.assertEqual(result["head"],scenes.status(self.root)["head"])
        cold=subprocess.run([sys.executable,"-m","phimotion","scene-status","--root",str(restored)],capture_output=True,text=True,check=True)
        self.assertEqual(json.loads(cold.stdout),scenes.status(self.root))
        with self.assertRaises(FileExistsError):scenes.report(self.root,shown)
        with self.assertRaises(ValueError):scenes.report(self.root,self.root/"leak.json")
        with self.assertRaises(ValueError):scenes.backup(self.root,self.root/"nested")

    def test_export_containment_checks_existing_directory_identity(self):
        # Direct/nested outputs and a backup targeting the ledger itself are
        # refused before any write; a sibling with a similar name is allowed.
        before=scenes.status(self.root)
        for parent in (self.root,self.root/"events",self.root/"anchors"):
            with self.subTest(parent=parent):
                with self.assertRaisesRegex(ValueError,"outside"):
                    scenes.report(self.root,parent/"leak.json")
                with self.assertRaisesRegex(ValueError,"outside"):
                    scenes.backup(self.root,parent/"nested")
                self.assertFalse((parent/"leak.json").exists())
                self.assertFalse((parent/"nested").exists())
        with self.assertRaisesRegex(ValueError,"outside"):
            scenes.backup(self.root,self.root)
        sibling=self.base/"ledger-sibling"
        sibling.mkdir()
        scenes.report(self.root,sibling/"report.json")
        scenes.backup(self.root,sibling/"backup")
        self.assertEqual(scenes.status(self.root),before)
        self.assertEqual(scenes.status(sibling/"backup"),before)

    @unittest.skipUnless(sys.platform=="win32","Windows short-name alias fixture")
    def test_windows_short_path_alias_refusal(self):
        import ctypes
        # 8.3 aliases are volume-dependent; record absence rather than
        # fabricate one. The cross-platform test above always runs.
        long_root=self.base/"Long Scene Ledger Directory"
        scenes.init(long_root,"Alias","Coast","Film",["Approach"])
        buf=ctypes.create_unicode_buffer(32768)
        short_path=ctypes.windll.kernel32.GetShortPathNameW
        short_path.argtypes=(ctypes.c_wchar_p,ctypes.POINTER(ctypes.c_wchar),ctypes.c_uint32)
        short_path.restype=ctypes.c_uint32
        n=short_path(str(long_root),buf,len(buf))
        if not 0<n<len(buf) or Path(buf.value).name==long_root.name:
            self.skipTest("volume did not expose a distinct 8.3 alias")
        alias=Path(buf.value)
        self.assertTrue(alias.samefile(long_root))
        for root,dest in ((alias,long_root),(long_root,alias)):
            with self.assertRaisesRegex(ValueError,"outside"):
                scenes.report(root,dest/"leak.json")
            with self.assertRaisesRegex(ValueError,"outside"):
                scenes.backup(root,dest/"events"/"nested")
        self.assertEqual(scenes.status(alias),scenes.status(long_root))

@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg and ffprobe not installed")
class ActualSceneTests(unittest.TestCase):
    def test_real_anchor_and_cold_scene_sequence(self):
        if media_capabilities()["state"]!="observed":self.skipTest("libx264 unavailable")
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);root=base/"ledger"
            scenes.init(root,"Voyage","Coast","Warm film",["Approach","Arrive","Rest"])
            image=base/"photo.png";image.write_bytes(png())
            clip=base/"three"
            photo_video(image,clip,3,"owned","synthetic chart")
            original=hash_file(clip/"clip.mp4")
            p=scenes.next_scene(root,3)
            result=scenes.record_scene(root,p["plan_sha256"],clip)
            # Independent native decoder invocation, compare exact RGB sample bytes.
            raw=subprocess.run(["ffmpeg","-v","error","-i",str(clip/"clip.mp4"),"-frames:v","36",
                                "-c:v","rawvideo","-threads","1","-pix_fmt","rgb24","-f","rawvideo","pipe:1"],
                                capture_output=True,check=True).stdout
            self.assertEqual(len(raw),36*STRIDE)
            anchors=result["scene"]["anchors"]
            for key,data in (("first",raw[:STRIDE]),("last",raw[-STRIDE:])):
                h=anchors[key]["sha256"]
                self.assertEqual(h,digest(data))
                self.assertEqual((root/"anchors"/(h+".rgb")).read_bytes(),data)
            nextp=scenes.next_scene(root,6)
            self.assertEqual(nextp["proposal"]["prior_anchor_sha256"],anchors["last"]["sha256"])
            self.assertEqual(hash_file(clip/"clip.mp4"),original)
            self.assertFalse(result["scene"]["semantic_match_verified"])
            self.assertEqual(scenes.status(root)["recorded_scenes"],1)

if __name__=="__main__":unittest.main()
