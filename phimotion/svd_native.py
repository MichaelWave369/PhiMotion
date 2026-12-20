"""Phase II: pinned native ComfyUI SVD-XT preflight; never loads a model or starts a server."""
from pathlib import Path
from .core import canonical,digest,exact_int
from .adapters import local_root,plain,weight_metadata
from .comfy_inventory import comfy_inventory,source,optional
from .media import hash_file,inspect_image,validate_provenance,MAX_INPUT
from .segment import read_bounded

SCHEMA="phimotion.svd-native-preflight.v1"
MODEL={"repository":"stabilityai/stable-video-diffusion-img2vid-xt",
       "filename":"svd_xt.safetensors","bytes":9559625980,
       "sha256":"b2652c23d64a1da5f14d55011b9b6dce55f2e72e395719f1cd1f8a079b00a451",
       "pointer":"https://huggingface.co/stabilityai/stable-video-diffusion-img2vid-xt/raw/main/svd_xt.safetensors",
       "license":"stable-video-diffusion-community"}
# Observed WaveLab source slice, not complete runtime authentication.
SOURCE_PINS={
    "main.py":"aa9fa70e8cc0c7acdd04f4491086ed5068e0838a3b333a8b9b7ba42066dc7753",
    "comfyui_version.py":"9f83643d25a6a969d2fcaa3e9cedc6715b7cdf3d4b6fad180cadde4636ebeb4d",
    "nodes.py":"88ce0aba2e87827579ae4a007adfd3d0b6b6391334d85ed2895d02922c4767d2",
    "comfy_extras/nodes_video_model.py":"a033eb35de6450ae56ba333f2808ce1e9f083b8ad3e13e70044836afd3a39d87",
    "comfy/cli_args.py":"071f854b7e20fce49df0af4c0e59699b5a4753a53f6a052df60f2839b584c3f8",
    "server.py":"4b2db33872d37235353e2bee6d173f3316e720b4e4e99aef79d9e7deeed0d767",
    "comfy/model_management.py":"cd6df88a3b9d043de40d3f2dd12996d40c39e4b00b20080fcd58e6a642de70f6",
}
CANARY={"width":512,"height":288,"video_frames":25,"conditioning_fps":6,
        "motion_bucket_id":127,"augmentation_level":0,"steps":12,"cfg":2.5,
        "min_cfg":1,"sampler":"euler","scheduler":"normal","denoise":1,
        "output":"native-frame-sequence","experimental_resolution":True}
NODES={"ImageOnlyCheckpointLoader","SVD_img2vid_Conditioning","VideoLinearCFGGuidance",
       "LoadImage","KSampler","VAEDecode","SaveImage"}
def graph_template(seed,image_name):
    """Bounded native API-graph shape, nested inside a non-executable proposal."""
    exact_int(seed,0,2**32-1)
    if image_name not in ("source.png","source.jpg"):
        raise ValueError("expected fixed staged source name")
    c=CANARY
    return {
        "1":{"class_type":"ImageOnlyCheckpointLoader","inputs":{"ckpt_name":MODEL["filename"]}},
        "2":{"class_type":"LoadImage","inputs":{"image":image_name}},
        "3":{"class_type":"SVD_img2vid_Conditioning","inputs":{
            "clip_vision":["1",1],"init_image":["2",0],"vae":["1",2],
            "width":c["width"],"height":c["height"],"video_frames":c["video_frames"],
            "motion_bucket_id":c["motion_bucket_id"],"fps":c["conditioning_fps"],
            "augmentation_level":c["augmentation_level"]}},
        "4":{"class_type":"VideoLinearCFGGuidance","inputs":{"model":["1",0],"min_cfg":c["min_cfg"]}},
        "5":{"class_type":"KSampler","inputs":{"model":["4",0],"seed":seed,"steps":c["steps"],
            "cfg":c["cfg"],"sampler_name":c["sampler"],"scheduler":c["scheduler"],
            "positive":["3",0],"negative":["3",1],"latent_image":["3",2],"denoise":c["denoise"]}},
        "6":{"class_type":"VAEDecode","inputs":{"samples":["5",0],"vae":["1",2]}},
        "7":{"class_type":"SaveImage","inputs":{"images":["6",0],"filename_prefix":"phimotion_svd_canary"}},
    }

def checkpoint_evidence(path,fingerprint):
    path=Path(path).absolute()
    local_root(path.parent)
    if path.name!=MODEL["filename"]:
        raise ValueError("checkpoint must have the exact official filename")
    s=optional(path)
    if s is None:
        if fingerprint:raise ValueError("cannot fingerprint missing checkpoint")
        return {"state":"MISSING","bytes":None,"sha256":None}
    if s.st_size!=MODEL["bytes"]:
        return {"state":"SIZE_MISMATCH","bytes":s.st_size,"sha256":None}
    if not fingerprint:
        return {"state":"SIZE_MATCH_ONLY","bytes":s.st_size,"sha256":None}
    # Only an explicit flag triggers a full 9.56 GB local sequential read.
    header=weight_metadata(path)
    h,n=hash_file(path,MODEL["bytes"])
    after=plain(path)
    if n!=s.st_size or after.st_size!=s.st_size or after.st_mtime_ns!=s.st_mtime_ns:
        raise ValueError("checkpoint changed during fingerprint")
    return {"state":"PUBLISHER_SHA256_MATCH" if h==MODEL["sha256"] else "SHA256_MISMATCH",
            "bytes":n,"sha256":h,"header_sha256":header["header_sha256"]}

def preflight(directory,checkpoint=None,fingerprint=False,image=None,rights=None,credit=None,seed=369):
    if type(fingerprint) is not bool:raise ValueError("invalid fingerprint option")
    if fingerprint and checkpoint is None:
        raise ValueError("full fingerprint requires explicitly selected checkpoint")
    exact_int(seed,0,2**32-1)
    inventory=comfy_inventory(directory)
    app=local_root(directory)/"ComfyUI"
    pins={}
    classes=set()
    for relative,expected in SOURCE_PINS.items():
        path=app.joinpath(*relative.split("/"))
        local_root(path.parent)
        if optional(path) is None:
            pins[relative]={"sha256":None,"matches":False}
            continue
        tree,row=source(path)
        pins[relative]=row|{"matches":row["sha256"]==expected}
        if relative in ("nodes.py","comfy_extras/nodes_video_model.py"):
            import ast
            classes.update(n.name for n in tree.body if isinstance(n,ast.ClassDef))
    runtime_match=(inventory["version"]=="0.15.1" and all(r["matches"] for r in pins.values())
                   and NODES<=classes and not inventory["extra_paths_uninspected"])
    model=checkpoint_evidence(checkpoint if checkpoint is not None else app/"models"/"checkpoints"/MODEL["filename"],fingerprint)
    src=None;graph=None
    if image is not None:
        validate_provenance(3,rights,credit)
        path=Path(image).absolute()
        local_root(path.parent);plain(path)
        raw=read_bounded(path,MAX_INPUT)
        info=inspect_image(raw)
        name="source.png" if info["format"]=="png" else "source.jpg"
        src=info|{"sha256":digest(raw),"bytes":len(raw),"staged_name":name,"rights_declared":rights,"credit":credit}
        graph=graph_template(seed,name)
    elif rights is not None or credit is not None:
        raise ValueError("source provenance without an image")
    blockers=["GPU_PHYSICAL_ENFORCEMENT_UNQUALIFIED","ISOLATED_RUNTIME_AND_WORKER_UNQUALIFIED",
              "SEPARATE_LIVE_APPROVAL_REQUIRED","MODEL_LICENSE_REVIEW_REQUIRED"]
    if not runtime_match:blockers.append("RUNTIME_SOURCE_SLICE_DRIFT_OR_MISSING_NODES")
    if model["state"]!="PUBLISHER_SHA256_MATCH":blockers.append("CHECKPOINT_"+model["state"])
    if src is None:blockers.append("SOURCE_IMAGE_REQUIRED")
    body={"schema":SCHEMA,"authority":"none","dispatch":"BLOCKED_R04_ADMISSION",
          "network":False,"model_loaded":False,"device_initialized":False,"model_inference":False,
          "publisher_model":MODEL,"checkpoint":model,"runtime_source_slice":pins,
          "runtime_source_slice_match":runtime_match,"comfy_version":inventory["version"],
          "inventory_sha256":inventory["inventory_sha256"],"recognized_nodes":sorted(classes&NODES),
          "source":src,"canary":CANARY|{"seed":seed},"graph_proposal":graph,
          "graph_sha256":digest(canonical(graph)) if graph is not None else None,
          "blockers":blockers,"text_prompt_supported":False}
    return {"body":body,"sha256":digest(canonical(body))}
