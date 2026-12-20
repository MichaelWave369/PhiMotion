import json
import struct
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from phimotion import svd_native
from phimotion.core import canonical,digest
from test_media import png


class NativeSvdTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.app=self.root/"ComfyUI"
        self.app.mkdir()
        (self.root/"python_embeded").mkdir()
        (self.root/"python_embeded"/"python.exe").write_bytes(b"never executable")
        self.checkpoint=self.app/"models/checkpoints"
        self.checkpoint.mkdir(parents=True)
        self.image=self.root/"chart.png"
        self.image.write_bytes(png())
        self.pins={}
        for relative in svd_native.SOURCE_PINS:
            p=self.app.joinpath(*relative.split("/"))
            p.parent.mkdir(parents=True,exist_ok=True)
            code="raise RuntimeError('must never import')\n"
            if relative=="comfyui_version.py":code+='__version__ = "0.15.1"\n'
            if relative=="nodes.py":
                code+="\n".join("class "+n+": pass" for n in ("LoadImage","KSampler","VAEDecode","SaveImage"))+"\n"
            if relative=="comfy_extras/nodes_video_model.py":
                code+="\n".join("class "+n+": pass" for n in ("ImageOnlyCheckpointLoader","SVD_img2vid_Conditioning","VideoLinearCFGGuidance"))+"\n"
            p.write_bytes(code.encode());self.pins[relative]=digest(p.read_bytes())

    def test_missing_model_and_source_never_load_or_dispatch(self):
        before=set(self.root.rglob("*"))
        with patch.object(svd_native,"SOURCE_PINS",self.pins),patch.object(svd_native,"hash_file",side_effect=AssertionError("no full read")):
            r=svd_native.preflight(self.root)
        b=r["body"]
        self.assertTrue(b["runtime_source_slice_match"])
        self.assertEqual(b["checkpoint"]["state"],"MISSING")
        self.assertIn("CHECKPOINT_MISSING",b["blockers"])
        self.assertFalse(b["model_loaded"]);self.assertFalse(b["device_initialized"])
        self.assertIsNone(b["graph_proposal"]);self.assertEqual(set(self.root.rglob("*")),before)
        self.assertEqual(r["sha256"],digest(canonical(b)))

    def test_fixed_graph_only_from_local_source(self):
        r=svd_native.preflight(self.root,image=self.image,rights="owned",credit="fixture")["body"]
        graph=r["graph_proposal"]
        self.assertEqual(set(x["class_type"] for x in graph.values()),svd_native.NODES)
        self.assertEqual(graph["3"]["inputs"]["video_frames"],25)
        self.assertEqual(graph["3"]["inputs"]["width"],512)
        self.assertEqual(graph["5"]["inputs"]["seed"],369)
        self.assertEqual(graph["2"]["inputs"]["image"],"source.png")
        self.assertEqual(r["graph_sha256"],digest(canonical(graph)))
        self.assertEqual(r["source"]["sha256"],digest(self.image.read_bytes()))
        self.assertFalse(r["text_prompt_supported"])
        self.assertNotIn(str(self.root),json.dumps(r))
        self.assertEqual(r["dispatch"],"BLOCKED_R04_ADMISSION")
        with self.assertRaises(ValueError):svd_native.preflight(self.root,image=self.image)
        with self.assertRaises(ValueError):svd_native.graph_template(1,"../source.png")

    def test_source_drift_and_custom_model_path_config_block(self):
        with patch.object(svd_native,"SOURCE_PINS",self.pins):
            (self.app/"extra_model_paths.yaml").write_text("not read")
            r=svd_native.preflight(self.root)["body"]
            self.assertFalse(r["runtime_source_slice_match"])
            (self.app/"extra_model_paths.yaml").unlink()
            (self.app/"nodes.py").write_text("raise RuntimeError('never execute')")
            r=svd_native.preflight(self.root)["body"]
            self.assertFalse(r["runtime_source_slice_match"])

    def test_truncated_and_wrong_filename_not_fingerprinted(self):
        p=self.checkpoint/"svd_xt.safetensors";p.write_bytes(b"truncated")
        with patch.object(svd_native,"hash_file",side_effect=AssertionError("size first")):
            self.assertEqual(svd_native.preflight(self.root,p,True)["body"]["checkpoint"]["state"],"SIZE_MISMATCH")
        with self.assertRaises(ValueError):svd_native.preflight(self.root,fingerprint=True)
        with self.assertRaises(ValueError):svd_native.checkpoint_evidence(self.checkpoint/"other.safetensors",False)

    def test_small_synthetic_fingerprint_fixture_never_claims_execution(self):
        # Dependency injection exercises real header/hash code, not publisher weights.
        header=json.dumps({"tensor":{"dtype":"U8","shape":[2],"data_offsets":[0,2]}}).encode()
        raw=struct.pack("<Q",len(header))+header+b"ab"
        p=self.checkpoint/"svd_xt.safetensors";p.write_bytes(raw)
        fixture=svd_native.MODEL|{"bytes":len(raw),"sha256":digest(raw)}
        with patch.object(svd_native,"MODEL",fixture):
            self.assertEqual(svd_native.checkpoint_evidence(p,False)["state"],"SIZE_MATCH_ONLY")
            b=svd_native.preflight(self.root,p,True)["body"]
            self.assertEqual(b["checkpoint"]["state"],"PUBLISHER_SHA256_MATCH")
            self.assertIn("GPU_PHYSICAL_ENFORCEMENT_UNQUALIFIED",b["blockers"])
            self.assertIn("MODEL_LICENSE_REVIEW_REQUIRED",b["blockers"])
            self.assertFalse(b["model_inference"])
            p.write_bytes(raw[:-1]+b"c")
            self.assertEqual(svd_native.checkpoint_evidence(p,True)["state"],"SHA256_MISMATCH")

    def test_cli_preflight_is_read_only_and_refuses_implicit_full_read(self):
        args=[sys.executable,"-m","phimotion","svd-native-preflight","--portable-dir",str(self.root)]
        p=subprocess.run(args,capture_output=True,text=True,check=True)
        self.assertEqual(json.loads(p.stdout)["body"]["dispatch"],"BLOCKED_R04_ADMISSION")
        denied=subprocess.run(args+["--fingerprint"],capture_output=True,text=True)
        self.assertEqual(denied.returncode,2)
        self.assertIn("explicitly selected checkpoint",denied.stderr)
