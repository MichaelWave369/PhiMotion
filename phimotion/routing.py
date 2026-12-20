"""R08: deterministic, evidence-linked route recommendations, never dispatch."""
from pathlib import Path
import time
from . import guardian, scenes
from .adapters import verify_benchmark, local_root, plain
from .core import canonical, digest, exact_int, Request
from .media import hash_file, MAX_INPUT, MAX_VIDEO

SCHEMA = "phimotion.route-plan.v1"
ADAPTERS = {"synthetic": "mock-rgb-v1", "photo": "photo-zoom-ffmpeg-v1"}
MODELS = ("diffusers-svd-local-v1", "comfyui-portable-local-v1")


def observation(directory, image=None):
    """Read only: reverify outputs, preserve the original reported timing."""
    root = local_root(directory)
    plain(root / "benchmark.json")
    record = guardian.read_record(root / "benchmark.json")
    b = record["body"]
    adapter = b.get("adapter")
    if adapter not in ADAPTERS.values():
        raise ValueError("unsupported benchmark lane")
    photo = adapter == ADAPTERS["photo"]
    if photo and image is None:
        raise ValueError("photo benchmark requires exact local source")
    # Check plain paths before existing native verifiers read the data.
    samples = b.get("samples")
    if type(samples) is not list or not 1 <= len(samples) <= 3:
        raise ValueError("invalid benchmark sample count")
    if {p.name for p in root.iterdir()} != {"benchmark.json"} | {f"sample-{i+1}" for i in range(len(samples))}:
        raise ValueError("unexpected benchmark artifacts")
    for child in root.iterdir():
        if child.name == "benchmark.json":
            continue
        plain(child, True)
        for file in child.iterdir():
            plain(file)
    source = None
    if photo:
        image = Path(image).absolute()
        local_root(image.parent)
        plain(image)
        source = hash_file(image, MAX_INPUT)[0]
    verdict = verify_benchmark(root, image if photo else None)
    if verdict["receipt_sha256"] != record["sha256"]:
        raise ValueError("benchmark changed during verification")
    rows = []
    for sample in b["samples"]:
        path = root / f"sample-{sample['sample']}"
        inner = guardian.read_record(path / "receipt.json")
        if inner["sha256"] != sample["receipt_sha256"]:
            raise ValueError("sample receipt changed")
        if photo:
            if inner["body"]["source"]["sha256"] != source:
                raise ValueError("source identity changed during observation")
            h, n = hash_file(path / "clip.mp4", MAX_VIDEO)
            if (h, n) != (inner["body"]["output"]["sha256"], inner["body"]["output"]["bytes"]):
                raise ValueError("encoded output changed")
            payload = n
        else:
            payload = sum(f["bytes"] for f in inner["body"]["frames"])
        rows.append({"receipt_sha256": inner["sha256"], "payload_bytes": payload,
                     "end_to_end_ns": sample["end_to_end_ns"]})
    if photo and hash_file(image, MAX_INPUT)[0] != source:
        raise ValueError("source changed during observation")
    if guardian.read_record(root / "benchmark.json") != record:
        raise ValueError("benchmark changed during observation")
    return {"adapter": adapter, "seconds": b["seconds"], "source_sha256": source,
            "benchmark_sha256": record["sha256"], "samples": rows,
            "worst_reported_ns": max(r["end_to_end_ns"] for r in rows),
            "max_verified_payload_bytes": max(r["payload_bytes"] for r in rows),
            "timing_independently_verified": False}


def decide(request, evidence, ram_ok, fixed=False):
    """Rank only compatible evidence; prefer full requested duration.
    Time/payload are planning limits, not physical resource enforcement.
    """
    allowed = [request["seconds"]]
    if request["allow_shorter"] and request["seconds"] == 6 and not fixed:
        allowed.append(3)
    candidates = []
    for row in sorted(evidence, key=lambda r: (r["adapter"], -r["seconds"])):
        reasons = []
        if row["adapter"] != ADAPTERS.get(request["intent"]):
            reasons.append("INCOMPATIBLE_INTENT")
        if row["seconds"] not in allowed:
            reasons.append("DURATION_NOT_ALLOWED")
        if row["source_sha256"] != request["source_sha256"]:
            reasons.append("SOURCE_MISMATCH")
        if row["worst_reported_ns"] > request["deadline_ms"] * 1000000:
            reasons.append("REPORTED_TIME_OVER_BUDGET")
        if row["max_verified_payload_bytes"] > request["payload_budget_bytes"]:
            reasons.append("OBSERVED_PAYLOAD_OVER_BUDGET")
        if not ram_ok:
            reasons.append("RAM_OBSERVATION_INSUFFICIENT")
        candidates.append({"adapter": row["adapter"], "seconds": row["seconds"],
                           "benchmark_sha256": row["benchmark_sha256"], "reasons": reasons})
    chosen = next((r for r in candidates if not r["reasons"]), None)
    return {"state": "RECOMMENDATION_ONLY" if chosen else "NO_QUALIFIED_ROUTE",
            "selected": chosen, "candidates": candidates,
            "model_candidates": [{"adapter": m, "state": "BLOCKED_UNQUALIFIED_GPU_AND_MODEL"}
                                 for m in MODELS], "authority": "none"}


def preview(intent, seconds, deadline_ms, payload_budget_bytes, directories=(),
            image=None, allow_shorter=False, scene_root=None):
    if intent not in (*ADAPTERS, "model") or type(allow_shorter) is not bool:
        raise ValueError("invalid route intent or duration permission")
    Request(seconds)
    exact_int(deadline_ms, 50, 60000)
    exact_int(payload_budget_bytes, 1, 64*1024*1024)
    if allow_shorter and seconds != 6:
        raise ValueError("shorter option only applies to six seconds")
    if len(directories) > 4:
        raise ValueError("at most four calibration receipts")
    if intent == "photo" and image is None:
        raise ValueError("photo intent requires explicit image")
    if intent == "synthetic" and image is not None:
        raise ValueError("synthetic intent cannot consume image")
    source = None
    if image is not None:
        image = Path(image).absolute()
        local_root(image.parent)
        plain(image)
        source = hash_file(image, MAX_INPUT)[0]
    scene = None
    if scene_root is not None:
        s = scenes.replay(scene_root)
        p = s["pending"]
        if not p or p["body"]["payload"]["seconds"] != seconds or allow_shorter:
            raise ValueError("scene route requires exact pending duration; no shortening")
        scene = {"plan_sha256": p["sha256"], "journal_head": s["head"],
                 "prior_anchor_sha256": p["body"]["payload"]["prior_anchor_sha256"],
                 "anchor_conditioning_verified": False}
        # R00 PPM is not an admissible R07 recorded clip.
        if intent == "synthetic":
            raise ValueError("synthetic preview cannot satisfy scene clip contract")
    evidence = [observation(p, image) for p in directories]
    ids = [(r["adapter"], r["seconds"]) for r in evidence]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate calibration route")
    evidence.sort(key=lambda r: (r["adapter"], -r["seconds"]))
    sample = guardian.witness()
    try:
        guardian.validate_admission(sample, time.monotonic_ns())
        ram_ok = True
    except ValueError:
        ram_ok = False
    request = {"intent": intent, "seconds": seconds, "allow_shorter": allow_shorter,
               "deadline_ms": deadline_ms, "payload_budget_bytes": payload_budget_bytes,
               "source_sha256": source, "scene": scene}
    # No permission to substitute a shorter scene, infer, or run an adapter.
    body = {"schema": SCHEMA, "authority": "none", "dispatch": False,
            "classification": "CPU_ROUTE_PLANNING_NOT_MODEL_BENCHMARK",
            "request": request, "evidence": evidence,
            "resource_observation": {"ram_available_bytes": sample["ram_available_bytes"],
                                     "ram_floor_met": ram_ok, "physical_limit_enforced": False,
                                     "observed_unix_ns": str(sample["observed_unix_ns"])},
            "adaptive": decide(request, evidence, ram_ok),
            "fixed": decide(request, evidence, ram_ok, fixed=True),
            "perceptual_quality_verified": False, "timing_guaranteed": False,
            "model_inference": False}
    return {"body": body, "sha256": digest(canonical(body))}
