import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
from phimotion.adapters import (discover, svd_candidate, prepare_model, benchmark,
                                CONFIGS, SVD_COMPONENTS, WEIGHTS, verify_benchmark)
from phimotion.core import canonical, digest
from phimotion.segment import verify


def fixture(root):
    (root / "model_index.json").write_bytes(canonical({"_class_name":"StableVideoDiffusionPipeline", **SVD_COMPONENTS}))
    for component, name in CONFIGS.items():
        (root / component).mkdir()
        (root / component / name).write_text("{}")
    for component, stem in WEIGHTS.items():
        raw = canonical({"dummy":{"dtype":"F32","shape":[1],"data_offsets":[0,4]}})
        (root/component/(stem+".fp16.safetensors")).write_bytes(struct.pack("<Q",len(raw))+raw+b"\0"*4)
    return root


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def model(self):
        return fixture(self.root)

    def test_no_model_discovery(self):
        with patch("phimotion.adapters.runtime_inventory",return_value={}):
            result=discover()
        self.assertIsNone(result["candidate"])
        self.assertFalse(result["network"])
        self.assertFalse(result["model_download"])
        self.assertEqual(result["authority"],"none")
        with self.assertRaises(ValueError):
            discover(fingerprint=True)

    def test_explicit_candidate_no_loading(self):
        m=self.model()
        a=svd_candidate(m)
        self.assertEqual(a["state"],"LAYOUT_CANDIDATE")
        self.assertFalse(a["model_bytes_fingerprinted"])
        self.assertFalse(a["inference_qualified"])
        self.assertEqual(a["dispatch"],"BLOCKED_R04_ADMISSION")
        self.assertNotIn(str(m),json.dumps(a))
        self.assertEqual(len(a["files"]),9)
        self.assertTrue(all(v["sha256"] is None for k,v in a["files"].items() if k.endswith(".safetensors")))

    def test_fingerprint_changes_with_payload(self):
        m=self.model()
        before=svd_candidate(m,fingerprint=True)
        weight=m/"unet/diffusion_pytorch_model.fp16.safetensors"
        weight.write_bytes(weight.read_bytes()[:-1]+b"x")
        after=svd_candidate(m,fingerprint=True)
        self.assertNotEqual(before["inventory_sha256"],after["inventory_sha256"])
        self.assertTrue(before["model_bytes_fingerprinted"])
        with self.assertRaisesRegex(ValueError,"fingerprint drift"):
            prepare_model(m,m/"no.png",3,369,"fp16",before["inventory_sha256"],"owned","fixture")

    def test_unknown_pipeline_and_class_refused(self):
        m=self.model()
        index=m/"model_index.json"
        index.write_text('{"_class_name":"CustomPipeline"}')
        with self.assertRaises(ValueError):
            svd_candidate(m)
        index.write_bytes(canonical({"_class_name":"StableVideoDiffusionPipeline",**SVD_COMPONENTS,"custom":"x"}))
        with self.assertRaises(ValueError):
            svd_candidate(m)

    def test_missing_or_malformed_weight_refused(self):
        m=self.model()
        w=m/"unet/diffusion_pytorch_model.fp16.safetensors"
        w.write_bytes(b"bad")
        with self.assertRaises(ValueError):
            svd_candidate(m)
        w.unlink()
        with self.assertRaises(OSError):
            svd_candidate(m)

    def test_malformed_offsets_and_duplicate_keys_refused(self):
        m=self.model()
        w=m/"unet/diffusion_pytorch_model.fp16.safetensors"
        for raw in (b'{"dummy":{"dtype":"F32","shape":[1],"data_offsets":[1,4]}}',
                    b'{"dummy":{},"dummy":{}}'):
            w.write_bytes(struct.pack("<Q",len(raw))+raw+b"\0"*4)
            with self.assertRaises(ValueError):
                svd_candidate(m)

    def test_plan_rejects_missing_runtime_and_source_rights(self):
        m=self.model()
        pin=svd_candidate(m,fingerprint=True)["inventory_sha256"]
        with patch("phimotion.adapters.runtime_inventory",return_value={p:None for p in ("torch","diffusers","transformers","safetensors","Pillow","accelerate")}):
            with self.assertRaisesRegex(ValueError,"missing local runtime"):
                prepare_model(m,m/"no.png",3,369,"fp16",pin,"owned","fixture")
            with self.assertRaisesRegex(ValueError,"source rights"):
                prepare_model(m,m/"no.png",3,369,"fp16",pin,"unknown","fixture")

    def test_default_variant_not_silently_substituted(self):
        with self.assertRaises(OSError):
            svd_candidate(self.model(),"default")

    def test_symlink_refused(self):
        m=self.model()
        w=m/"unet/diffusion_pytorch_model.fp16.safetensors"
        moved=m/"copy.safetensors"
        w.rename(moved)
        try:
            w.symlink_to(moved)
        except OSError:
            # On Windows non-admin symlink creation may be disabled.
            self.skipTest("test runner cannot create symlink")
        with self.assertRaises(ValueError):
            svd_candidate(m)

    def test_plan_never_dispatches_even_if_packages_reported(self):
        from test_media import png
        m=self.model()
        photo=m/"source.png"
        photo.write_bytes(png())
        pin=svd_candidate(m,fingerprint=True)["inventory_sha256"]
        with patch("phimotion.adapters.runtime_inventory",return_value={p:"fixture" for p in ("torch","diffusers","transformers","safetensors","Pillow","accelerate")}):
            result=prepare_model(m,photo,6,369,"fp16",pin,"owned","fixture")
        self.assertEqual(result["state"],"BLOCKED_R04_ADMISSION")
        self.assertFalse(result["inference_started"])
        self.assertFalse(result["model_loaded"])
        self.assertIsNone(result["native_frame_count"])

    def test_measured_repeatable_mock(self):
        out=self.root/"benchmark"
        result=benchmark(out,"mock-rgb-v1",3,repeats=2)
        self.assertEqual(result["classification"],"CPU_BASELINE_NOT_MODEL_BENCHMARK")
        for row in result["samples"]:
            self.assertGreater(row["generation_ns"],0)
            self.assertGreater(row["verification_ns"],0)
            self.assertEqual(row["receipt_sha256"],verify(out/f'sample-{row["sample"]}')["receipt_sha256"])
        self.assertEqual(result["samples"][0]["receipt_sha256"],result["samples"][1]["receipt_sha256"])
        receipt=json.loads((out/"benchmark.json").read_bytes())
        self.assertEqual(receipt["sha256"],digest(canonical(result)))
        self.assertEqual(verify_benchmark(out)["samples"],2)
        self.assertFalse(verify_benchmark(out)["timing_independently_verified"])
        with self.assertRaises(FileExistsError):
            benchmark(out,"mock-rgb-v1",3)
        frame=out/"sample-2/frame-0000.ppm"
        frame.write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            verify_benchmark(out)

    def test_model_benchmark_refused(self):
        target=self.root/"refused"
        with self.assertRaisesRegex(ValueError,"not admitted"):
            benchmark(target,"diffusers-svd-local-v1",3)
        self.assertFalse(target.exists())

    def test_invalid_repeat_refused(self):
        with self.assertRaises(ValueError):
            benchmark(self.root/"bad","mock-rgb-v1",3,repeats=True)


if __name__=="__main__":
    unittest.main()
