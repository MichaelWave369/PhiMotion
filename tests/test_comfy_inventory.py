import json
from pathlib import Path
import tempfile
import unittest
from phimotion.comfy_inventory import comfy_inventory


class PortableComfyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.app = self.root / "ComfyUI"
        self.app.mkdir()
        embedded = self.root / "python_embeded"
        embedded.mkdir()
        (embedded / "python.exe").write_bytes(b"fixture, not executable")
        site = embedded / "Lib/site-packages"
        site.mkdir(parents=True)
        (site / "torch-2.10.0+cu130.dist-info").mkdir()
        (self.app / "main.py").write_text("raise RuntimeError('must never execute')")
        (self.app / "comfyui_version.py").write_text('__version__ = "0.15.1"')
        extras = self.app / "comfy_extras"
        extras.mkdir()
        (extras / "nodes_video_model.py").write_text(
            "raise RuntimeError('must never import')\nclass SVD_img2vid_Conditioning: pass")
        self.checkpoint = self.app / "models/checkpoints"
        self.checkpoint.mkdir(parents=True)
        (self.checkpoint / "image-only.safetensors").write_bytes(b"fixture")

    def test_metadata_only(self):
        result = comfy_inventory(self.root)
        self.assertEqual(result["version"], "0.15.1")
        self.assertEqual(result["runtime_metadata"]["torch"], "2.10.0+cu130")
        self.assertEqual(result["source"]["nodes_video_model.py"]["recognized_classes"],
                         ["SVD_img2vid_Conditioning"])
        self.assertFalse(result["model_files"][0]["video_name_hint"])
        self.assertFalse(result["model_inference"])
        self.assertFalse(result["device_initialized"])
        self.assertTrue(result["dispatch"].startswith("BLOCKED"))
        self.assertNotIn(str(self.root), json.dumps(result))

    def test_candidate_hint_not_qualification(self):
        (self.checkpoint / "svd_xt.safetensors").write_bytes(b"not weights")
        (self.app / "extra_model_paths.yaml").write_text("never read")
        (self.checkpoint / "nested").mkdir()
        result = comfy_inventory(self.root)
        self.assertTrue(result["model_files"][1]["video_name_hint"])
        self.assertFalse(result["model_files"][1]["weights_fingerprinted"])
        self.assertTrue(result["extra_paths_uninspected"])
        self.assertTrue(result["nested_model_folders_uninspected"])

    def test_unexpected_source_refused(self):
        (self.app / "comfyui_version.py").write_text('__version__ = unknown()')
        with self.assertRaises(ValueError):
            comfy_inventory(self.root)


if __name__ == "__main__":
    unittest.main()
