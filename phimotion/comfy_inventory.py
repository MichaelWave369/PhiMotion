"""Read-only portable ComfyUI adapter discovery; never import or launch it."""
import ast
from pathlib import Path
import re
from .adapters import local_root, plain, PACKAGES
from .core import digest, canonical
from .segment import read_bounded

NODE_FILES = {
    "nodes_video_model.py": ("ImageOnlyCheckpointLoader", "SVD_img2vid_Conditioning"),
    "nodes_wan.py": ("WanImageToVideo", "Wan22ImageToVideoLatent"),
    "nodes_hunyuan.py": ("HunyuanImageToVideo", "HunyuanVideo15ImageToVideo"),
    "nodes_lt.py": ("LTXVImgToVideo",),
}
CATEGORIES = ("checkpoints", "diffusion_models", "unet", "vae", "text_encoders",
              "clip", "clip_vision")
EXTENSIONS = {".safetensors", ".gguf", ".ckpt", ".pt", ".pth", ".bin"}
VIDEO_HINT = re.compile(r"(?:svd|stable.video|wan[0-9._-]|hunyuan.video|ltx.video|cogvideo)", re.I)


def source(path):
    plain(path)
    raw = read_bounded(path, 1024*1024)
    tree = ast.parse(raw, filename=path.name)
    return tree, {"sha256":digest(raw), "bytes":len(raw)}


def optional(path, directory=False):
    # lstat rather than exists so dangling or unexpected links fail closed.
    try:
        return plain(path, directory)
    except FileNotFoundError:
        return None


def bounded_entries(path, bound):
    yield_count = 0
    for entry in path.iterdir():
        yield_count += 1
        if yield_count > bound:
            raise ValueError("directory exceeds bounded discovery scope")
        yield entry


def comfy_inventory(directory):
    root = local_root(directory)
    app = root / "ComfyUI"
    embedded = root / "python_embeded"
    plain(app, True)
    plain(embedded, True)
    plain(embedded / "python.exe")
    # Only these known source objects are read; no custom nodes or startup.
    _, main_row = source(app / "main.py")
    tree, version_row = source(app / "comfyui_version.py")
    versions = [n.value.value for n in tree.body if isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "__version__" for t in n.targets)
                and isinstance(n.value, ast.Constant) and type(n.value.value) is str]
    if len(versions) != 1 or not re.fullmatch(r"[0-9][0-9A-Za-z.+-]{0,63}", versions[0]):
        raise ValueError("unrecognized ComfyUI version declaration")
    extras = app / "comfy_extras"
    plain(extras, True)
    nodes = {}
    for name, expected in NODE_FILES.items():
        path = extras / name
        if optional(path) is None:
            continue
        tree, row = source(path)
        classes = {n.name for n in tree.body if isinstance(n, ast.ClassDef)}
        nodes[name] = row | {"recognized_classes": sorted(classes.intersection(expected))}
    site = embedded / "Lib" / "site-packages"
    packages = {}
    if optional(embedded / "Lib", True) is not None and optional(site, True) is not None:
        for entry in bounded_entries(site, 4000):
            for name in PACKAGES:
                prefix = name.lower() + "-"
                if entry.name.lower().startswith(prefix) and entry.name.endswith(".dist-info"):
                    plain(entry, True)
                    if name in packages:
                        raise ValueError("ambiguous portable package metadata")
                    packages[name] = entry.name[len(prefix):-len(".dist-info")]
    models = app / "models"
    plain(models, True)
    files = []
    nested = False
    for category in CATEGORIES:
        folder = models / category
        if optional(folder, True) is None:
            continue
        for entry in bounded_entries(folder, 200):
            if entry.is_symlink():
                raise ValueError("linked model entry")
            if entry.is_dir():
                plain(entry, True)
                nested = True
                continue
            if entry.suffix.lower() in EXTENSIONS:
                s = plain(entry)
                files.append({"category":category,"filename":entry.name,"bytes":s.st_size,
                              "video_name_hint":bool(VIDEO_HINT.search(entry.name)),
                              "weights_fingerprinted":False})
    files.sort(key=lambda x:(x["category"], x["filename"]))
    extra_paths = optional(app / "extra_model_paths.yaml") is not None
    body = {"schema":"phimotion.comfy-portable-inventory.v1",
            "version":versions[0], "source": {"main.py":main_row,
                "comfyui_version.py":version_row, **nodes},
            "runtime_metadata":packages, "model_files":files,
            "extra_paths_uninspected":extra_paths, "nested_model_folders_uninspected":nested,
            "state":"SOURCE_AND_FILE_METADATA_OBSERVED",
            "model_inference":False, "device_initialized":False, "authority":"none",
            "dispatch":"BLOCKED_R04_ADMISSION", "network":False}
    return body | {"inventory_sha256":digest(canonical(body))}
