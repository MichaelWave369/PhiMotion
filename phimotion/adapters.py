"""R03: explicit local inventory and measured adapter baselines.

Discovery is metadata-only unless full byte fingerprinting is requested.
Neither a declared pipeline nor a fingerprint authorizes model execution.
"""
from importlib.metadata import version, PackageNotFoundError
import json
import os
from pathlib import Path
import stat
import struct
from time import monotonic_ns
from .core import Request, canonical, digest
from .media import hash_file, photo_video, verify_video
from .segment import generate, verify, read_bounded, unique_pairs

SCHEMA = "phimotion.adapter-inventory.v1"
PACKAGES = ("diffusers", "torch", "transformers", "safetensors", "Pillow", "accelerate")
SVD_COMPONENTS = {
    "feature_extractor": ["transformers", "CLIPImageProcessor"],
    "image_encoder": ["transformers", "CLIPVisionModelWithProjection"],
    "scheduler": ["diffusers", "EulerDiscreteScheduler"],
    "unet": ["diffusers", "UNetSpatioTemporalConditionModel"],
    "vae": ["diffusers", "AutoencoderKLTemporalDecoder"],
}
CONFIGS = {"feature_extractor": "preprocessor_config.json",
           "image_encoder": "config.json", "scheduler": "scheduler_config.json",
           "unet": "config.json", "vae": "config.json"}
WEIGHTS = {"image_encoder": "model", "unet": "diffusion_pytorch_model",
           "vae": "diffusion_pytorch_model"}
MAX_CONFIG = 1024 * 1024
MAX_HEADER = 8 * 1024 * 1024
MAX_WEIGHT_BYTES = 32 * 1024**3


def runtime_inventory():
    result = {}
    for name in PACKAGES:
        try:
            result[name] = version(name)
        except PackageNotFoundError:
            result[name] = None
    return result


def plain(path, directory=False):
    s = path.lstat()
    if (stat.S_ISLNK(s.st_mode) or
            getattr(s, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 1024) or
            not (stat.S_ISDIR(s.st_mode) if directory else stat.S_ISREG(s.st_mode))):
        raise ValueError("linked or non-regular model object")
    return s


def local_root(path):
    path = Path(path).absolute()
    # Reject UNC and device paths as well as linked ancestors; the user selects
    # a specific local directory rather than a repo identifier or remote URL.
    if str(path).startswith(("//", "\\\\")) or ".." in path.parts:
        raise ValueError("model directory must be an explicit local path")
    for parent in reversed([path, *path.parents]):
        plain(parent, directory=True)
    return path


def config(path):
    plain(path)
    raw = read_bounded(path, MAX_CONFIG)
    value = json.loads(raw, object_pairs_hook=unique_pairs)
    if type(value) is not dict:
        raise ValueError("expected model configuration object")
    return value, {"bytes": len(raw), "sha256": digest(raw)}


def weight_metadata(path):
    s = plain(path)
    if not 8 < s.st_size <= MAX_WEIGHT_BYTES:
        raise ValueError("weight size outside inspection bound")
    with path.open("rb") as f:
        prefix = f.read(8)
        if len(prefix) != 8:
            raise ValueError("truncated SafeTensors header")
        n = struct.unpack("<Q", prefix)[0]
        if not 2 <= n <= min(MAX_HEADER, s.st_size - 8):
            raise ValueError("invalid SafeTensors header length")
        raw = f.read(n)
    value = json.loads(raw, object_pairs_hook=unique_pairs)
    if type(value) is not dict or not value:
        raise ValueError("invalid SafeTensors header")
    ranges = []
    for name, tensor in value.items():
        if name == "__metadata__":
            continue
        if (type(tensor) is not dict or set(tensor) != {"dtype", "shape", "data_offsets"}
                or type(tensor["dtype"]) is not str or type(tensor["shape"]) is not list
                or any(type(x) is not int or x < 0 for x in tensor["shape"])):
            raise ValueError("invalid tensor descriptor")
        off = tensor["data_offsets"]
        if (type(off) is not list or len(off) != 2 or any(type(x) is not int for x in off)
                or not 0 <= off[0] <= off[1] <= s.st_size - 8 - n):
            raise ValueError("invalid tensor offsets")
        ranges.append(tuple(off))
    if not ranges:
        raise ValueError("no tensor entries")
    cursor = 0
    for start, end in sorted(ranges):
        if start != cursor:
            raise ValueError("missing or overlapping tensor payload")
        cursor = end
    if cursor != s.st_size - 8 - n:
        raise ValueError("unreferenced tensor payload")
    return {"bytes": s.st_size, "header_sha256": digest(prefix + raw),
            "tensor_entries": len(ranges), "sha256": None}


def svd_candidate(directory, variant="fp16", fingerprint=False):
    if variant not in ("default", "fp16") or type(fingerprint) is not bool:
        raise ValueError("unsupported model variant")
    root = local_root(directory)
    model, row = config(root / "model_index.json")
    if model.get("_class_name") != "StableVideoDiffusionPipeline":
        raise ValueError("unsupported pipeline; expected StableVideoDiffusionPipeline")
    if any(model.get(k) != v for k, v in SVD_COMPONENTS.items()):
        raise ValueError("unexpected SVD components")
    if set(model) - set(SVD_COMPONENTS) - {"_class_name", "_diffusers_version", "_name_or_path"}:
        raise ValueError("unknown model index fields")
    files = {"model_index.json": row}
    for component, name in CONFIGS.items():
        plain(root / component, directory=True)
        _, row = config(root / component / name)
        files[f"{component}/{name}"] = row
    for component, stem in WEIGHTS.items():
        name = stem + (".fp16" if variant == "fp16" else "") + ".safetensors"
        relative = f"{component}/{name}"
        files[relative] = weight_metadata(root / relative)
    total = sum(f["bytes"] for f in files.values())
    if total > MAX_WEIGHT_BYTES:
        raise ValueError("combined model exceeds explicit inspection bound")
    if fingerprint:
        # Full hashes are explicit, streamed, and refer only to these fixed files.
        for relative, row in files.items():
            h, n = hash_file(root / relative, row["bytes"])
            if n != row["bytes"] or (row["sha256"] is not None and h != row["sha256"]):
                raise ValueError("model object changed during fingerprinting")
            if "header_sha256" in row:
                current = weight_metadata(root / relative)
                if any(current[k] != row[k] for k in ("bytes", "header_sha256", "tensor_entries")):
                    raise ValueError("weight header changed during fingerprinting")
            row["sha256"] = h
    runtime = runtime_inventory()
    required = [p for p in PACKAGES if p != "accelerate"]
    missing = [p for p in required if not runtime[p]]
    return {"adapter": "diffusers-svd-local-v1",
            "state": "FINGERPRINTED_CANDIDATE" if fingerprint else "LAYOUT_CANDIDATE",
            "variant": variant, "files": files, "bytes": total,
            "inventory_sha256": digest(canonical(files)),
            "model_bytes_fingerprinted": fingerprint, "runtime_metadata": runtime, "missing_runtime": missing,
            "model_loaded": False, "inference_qualified": False,
            "dispatch": "BLOCKED_R04_ADMISSION", "authority": "none"}


def discover(directory=None, variant="fp16", fingerprint=False):
    runtime = runtime_inventory()
    candidate = None
    if directory is not None:
        # Do not include local absolute paths in portable inventory.
        candidate = svd_candidate(directory, variant, fingerprint)
    elif fingerprint:
        raise ValueError("fingerprinting requires an explicitly selected model directory")
    return {"schema": SCHEMA, "authority": "none", "model_download": False,
            "network": False, "runtime_metadata": runtime,
            "adapters": [
                {"id": "mock-rgb-v1", "state": "BUILTIN_CPU_SYNTHETIC"},
                {"id": "photo-zoom-ffmpeg-v1", "state": "LOCAL_PROCEDURAL_R02"},
                {"id": "comfyui-portable-local-v1", "state": "DISCOVERY_ONLY",
                 "model_inference": False, "dispatch": "BLOCKED_R04_ADMISSION"},
                {"id": "diffusers-svd-local-v1", "state": "DISCOVERY_ONLY",
                 "model_inference": False, "dispatch": "BLOCKED_R04_ADMISSION"}],
            "candidate": candidate}


def prepare_model(directory, image, seconds, seed, variant, expected_sha256, rights, credit):
    """Make a non-executable proposal with exact source/model byte pins."""
    from .media import inspect_image, MAX_INPUT, validate_provenance
    validate_provenance(seconds, rights, credit)
    r = Request(seconds, seed)
    candidate = svd_candidate(directory, variant, fingerprint=True)
    if candidate["inventory_sha256"] != expected_sha256:
        raise ValueError("model fingerprint drift or unreviewed model")
    if candidate["missing_runtime"]:
        raise ValueError("missing local runtime dependencies")
    raw = read_bounded(Path(image), MAX_INPUT)
    info = inspect_image(raw)
    return {"schema": "phimotion.local-model-proposal.v1", "authority": "none",
            "state": "BLOCKED_R04_ADMISSION", "model": candidate,
            "source": info | {"sha256": digest(raw), "bytes": len(raw),
                              "rights_declared": rights, "credit": credit},
            "target": {"seconds": r.seconds, "fps": 12, "seed": r.seed},
            "native_frame_count": None, "resampling": "NOT_QUALIFIED",
            "model_loaded": False, "inference_started": False}


def benchmark(out, adapter, seconds, seed=369, repeats=2, image=None,
              rights=None, credit=None):
    """Measured end-to-end local generation and separate independent verification."""
    if type(repeats) is not int or not 1 <= repeats <= 3:
        raise ValueError("repeat count outside bound")
    r = Request(seconds, seed)
    if adapter == "mock-rgb-v1":
        if any(v is not None for v in (image, rights, credit)):
            raise ValueError("mock adapter cannot consume photos")
    elif adapter == "photo-zoom-ffmpeg-v1":
        from .media import validate_provenance
        if image is None:
            raise ValueError("photo adapter requires user-selected source")
        validate_provenance(seconds, rights, credit)
    else:
        raise ValueError("adapter not admitted; no model dispatch or fallback")
    out = Path(out)
    out.mkdir(exist_ok=False)
    rows = []
    for i in range(repeats):
        target = out / f"sample-{i+1}"
        start = monotonic_ns()
        if adapter == "mock-rgb-v1":
            generate(target, r)
        else:
            photo_video(Path(image), target, seconds, rights, credit)
        produced = monotonic_ns()
        evidence = verify(target) if adapter == "mock-rgb-v1" else verify_video(target, image)
        checked = monotonic_ns()
        rows.append({"sample": i+1, "frames": r.count,
                     "generation_ns": max(1, produced-start),
                     "verification_ns": max(1, checked-produced),
                     "end_to_end_ns": max(1, checked-start),
                     "receipt_sha256": evidence["receipt_sha256"],
                     "verified_state": evidence["state"]})
    body = {"schema":"phimotion.adapter-benchmark.v1", "adapter":adapter,
            "authority":"none", "model_inference":False, "hardware_acceleration":False,
            "seconds":seconds, "seed":seed if adapter=="mock-rgb-v1" else None,
            "samples":rows, "classification":"CPU_BASELINE_NOT_MODEL_BENCHMARK",
            "measurement":"wall-clock including output writes; separate verify"}
    # Final receipt only when all samples complete independently verified.
    with (out / "benchmark.pending").open("xb") as f:
        f.write(canonical({"body": body, "sha256":digest(canonical(body))}))
        f.flush(); os.fsync(f.fileno())
    os.replace(out / "benchmark.pending", out / "benchmark.json")
    return body


def verify_benchmark(out, image=None):
    """Verify receipt custody and actual output; timing remains a reported witness."""
    out = Path(out)
    plain(out, directory=True)
    raw = read_bounded(out / "benchmark.json", 65536)
    envelope = json.loads(raw, object_pairs_hook=unique_pairs)
    if (type(envelope) is not dict or set(envelope) != {"body", "sha256"}
            or raw != canonical(envelope) or digest(canonical(envelope["body"])) != envelope["sha256"]):
        raise ValueError("benchmark receipt mismatch")
    body = envelope["body"]
    if (type(body) is not dict or body.get("schema") != "phimotion.adapter-benchmark.v1"
            or body.get("authority") != "none" or body.get("model_inference") is not False
            or body.get("hardware_acceleration") is not False
            or body.get("classification") != "CPU_BASELINE_NOT_MODEL_BENCHMARK"):
        raise ValueError("unsupported benchmark evidence")
    adapter = body["adapter"]
    if adapter not in ("mock-rgb-v1", "photo-zoom-ffmpeg-v1"):
        raise ValueError("unsupported benchmark adapter")
    r = Request(body["seconds"], body["seed"] if adapter == "mock-rgb-v1" else 0)
    rows = body["samples"]
    if type(rows) is not list or not 1 <= len(rows) <= 3:
        raise ValueError("invalid benchmark sample count")
    if {p.name for p in out.iterdir()} != {"benchmark.json"} | {f"sample-{i+1}" for i in range(len(rows))}:
        raise ValueError("missing or unexpected benchmark artifacts")
    for i, row in enumerate(rows):
        if (type(row) is not dict or row.get("sample") != i+1 or row.get("frames") != r.count
                or any(type(row[k]) is not int or row[k] <= 0 for k in
                       ("generation_ns", "verification_ns", "end_to_end_ns"))
                or abs(row["generation_ns"] + row["verification_ns"] - row["end_to_end_ns"]) > 2):
            raise ValueError("invalid timing or sample sequence")
        target = out / f"sample-{i+1}"
        evidence = verify(target) if adapter == "mock-rgb-v1" else verify_video(target, image)
        # Bind the claimed workload to the independently checked constituent receipt.
        if adapter == "mock-rgb-v1":
            inner = json.loads(read_bounded(target / "receipt.json",65536))
            if inner["body"]["request"] != r.wire():
                raise ValueError("benchmark request mismatch")
        elif evidence["observed"]["seconds"] != r.seconds:
            raise ValueError("benchmark media duration mismatch")
        if row["receipt_sha256"] != evidence["receipt_sha256"] or row["verified_state"] != evidence["state"]:
            raise ValueError("benchmark output evidence mismatch")
    return {"schema":"phimotion.verify-benchmark.v1", "state":"OUTPUT_INTEGRITY_VERIFIED",
            "samples":len(rows), "receipt_sha256":envelope["sha256"],
            "timing_independently_verified":False, "authority":"none"}
