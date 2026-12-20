# R03 · Local model discovery and measured baselines
R03 separates available adapters, an observed local model layout, exact byte
custody, and independently qualified inference. Only the existing mock RGB
and procedural FFmpeg adapters can execute at this revision. No model is
loaded and no external request, model download, dependency installation,
automatic inference or cloud fallback is introduced.

## Local candidate discovery
```sh
python -m phimotion discover-models
python -m phimotion discover-models --model-dir /path/to/local-svd --variant fp16
python -m phimotion discover-models --model-dir /path/to/local-svd --variant fp16 --fingerprint
```
On Windows pass an existing explicit directory such as a user-selected
extracted model folder. The first command inspects installed Python
distribution metadata only, without importing torch or initializing a
device. The second checks one selected directory rather than searching the
entire machine. The path must be on a trusted local volume; mounted remote
volumes are not independently detected. The third explicitly reads the known files to hash all their
bytes (up to 32 GiB total), which can take time. No absolute model path is
emitted in the inventory. Metadata is not proof a package will import,
that a model is resident, or that any particular GPU can run it.

The first candidate is the fixed Diffusers StableVideoDiffusionPipeline
layout with image encoder, feature extractor, scheduler, temporal UNet
and VAE. See the upstream
[model index](https://huggingface.co/stabilityai/stable-video-diffusion-img2vid/blob/e13cc236324814d72542c62784b8acd584b5420d/model_index.json)
and [SVD interface](https://huggingface.co/docs/diffusers/main/en/api/pipelines/stable_diffusion/svd).
Only explicitly selected whole unsharded SafeTensors default or FP16
component files are supported. No pickle, custom pipeline, remote model
identifier, link/reparse point, implicit variant switch or model conversion.
Hugging Face symlink-based cache snapshots and other model layouts are
not accepted. Checked headers/offsets and config JSON are layout
observations only, not full tensor semantics, authorship, license
validation, dependency custody, or hostile-file sandboxing. Inspection
assumes a trusted local folder with no concurrent replacement. Recheck
the exact fingerprints immediately before a future admitted launch.

Use a reviewed fingerprint from the third command to prepare an exact,
non-executable proposal (replace the placeholder SHA with the returned
inventory_sha256):
```sh
python -m phimotion prepare-model --model-dir /path/to/local-svd --variant fp16 --model-sha256 REVIEWED_SHA256 --image my-photo.png --rights owned --credit "My photo" --seconds 3
```
The proposal requires all mandatory runtime distribution metadata,
recomputes the full selected model fingerprint, validates the source
photo metadata and binds its SHA, rights, requested duration and seed.
SVD itself is image-conditioned, not a text-prompt adapter. Its native
generated frame count and timing must be measured; the target 3/6-second
format is not an assertion about native model timing. Every proposal
remains BLOCKED_R04_ADMISSION. No public model-generation command exists.

## Measured baseline
```sh
python -m phimotion benchmark --adapter mock-rgb-v1 --seconds 3 --out runs/mock-bench
python -m phimotion verify-benchmark --out runs/mock-bench
python -m phimotion benchmark --adapter photo-zoom-ffmpeg-v1 --seconds 6 --image my-photo.png --rights owned --credit "My photo" --out runs/photo-bench
python -m phimotion verify-benchmark --out runs/photo-bench --image my-photo.png
```
One to three repeats, exclusive output directory, retained individual
receipts and separate monotonic timings for generation and independent
verification, including file writes. Final benchmark evidence is written
only after every output passes; no overwrite or implicit retry. The
verifier checks the receipt, workload and output on disk independently.
Timing is a historical process observation (not independently
reconstructible from output bytes). Compare like workloads only:
the mock is smaller and unencoded, and the photo baseline invokes
FFmpeg and ffprobe subprocesses. Neither measures ML throughput,
model loading, GPU memory, subjective image quality or real-time capacity.

## Observed local test evidence
Linux Python 3.12.16, FFmpeg/ffprobe 7.1.6, public synthetic RGB chart.
Two measured runs per condition (generation plus separate verification,
in seconds, rounded):
| Adapter | Target | Sample 1 | Sample 2 |
|---|---:|---:|---:|
| mock RGB (64×36) | 3 s | 0.243 | 0.270 |
| mock RGB (64×36) | 6 s | 0.505 | 0.523 |
| procedural H.264 (320×180) | 3 s | 5.439 | 3.378 |
| procedural H.264 (320×180) | 6 s | 4.041 | 2.663 |

These runs overlapped a local test process; they are not isolated or
hardware capacity benchmarks. Each pair produced matching constituent
receipt digests. The cloud test environment reported Pillow 13.0.0 but
no torch, diffusers, transformers, safetensors or accelerate distribution.
No local video model path was supplied. Full fixture fingerprint tests
use tiny fabricated SafeTensors-layout objects, not usable model weights.
The initial test failed on an incorrect test PNG import; the fixture
import was corrected and the corrected 34-test run passed. After two additional refusal tests,
36 Python tests passed (no skips), 10 JavaScript tests passed and Vite
built. All eight benchmark samples were verified again in a separate
CLI invocation. Benchmark verification also refuses tampered constituent
output.

Observed benchmark receipt SHA-256 values, in table order:
- `eae448c19ffe205231fd598f0b72b2526e36a8672841238de9ea1ca6c87eafe3`
- `cb8f5d347f498b04471ff88fa33bd158d1f63da5db1ee65a81f0eb751cef11c8`
- `a19d071963003cae0c9ea17e0634fb150399a354e2cc353f59187ec1c457e01c`
- `0add4034f568d1272b72e2dc309f5527c2e656d248e59868339eddb342d66d5d`

## Gate decision
Discovery, proposal binding, output verification and procedural baseline:
implemented; fixture-qualified. Real resident model execution, native
timing, CUDA admission and device placement: BLOCKED / not demonstrated.
WaveLab still needs an authorized, genuinely installed local video model
and compatible runtime, license review and explicit bounded admission.
R04 must supply independently trustworthy memory/resource witnesses,
deadline/cancellation, owned execution and recovery before any inference.
Do not install or download weights automatically. Do not infer that
Ollama language-model tags are image-to-video pipelines.

## WaveLab existing runtime: ComfyUI portable
The scoped, non-admin read-only field inventory found an existing portable
ComfyUI installation, version source declaring 0.15.1. The embedded Python
distribution metadata included Torch 2.10.0+cu130, Transformers 5.2.0,
SafeTensors 0.7.0 and Pillow 12.1.1. No Diffusers metadata was observed in
that embedded environment. The ordinary system Python had Pillow only
among those checked. This is metadata, not successful package import,
CUDA availability or device residency. FFmpeg and ffprobe were found on
PATH. The source files include the native SVD, Wan and Hunyuan video
node classes; selected file fingerprints observed on WaveLab:

- version source: `9f83643d25a6a969d2fcaa3e9cedc6715b7cdf3d4b6fad180cadde4636ebeb4d`
- video model nodes: `a033eb35de6450ae56ba333f2808ce1e9f083b8ad3e13e70044836afd3a39d87`
- Wan nodes: `b791dac9024ae04b174f7286141639d9d2e113fd694a32cc42beb0e7f6d3f5c4`
- Hunyuan nodes: `118e50c59f5ef168dec2f3b8b61d4022360c4e6c0afa4013334fd47abc59df3a`

The inspected default model folders contained two large files whose names
indicate the JuggernautXL and Flux image-model families; no video-specific
weight filename, nested directory or extra model-path configuration was
observed in those inspected folders. No full weight bytes were read.
This is not an exhaustive machine inventory or verification of the
checkpoint architecture. No installation, runtime launch, network request,
GPU initialization, inference or PC mutation occurred.

```sh
python -m phimotion discover-comfy --portable-dir /path/to/ComfyUI_windows_portable
```
The optional discovery adapter parses only the fixed version and known
native source files with Python AST (no code execution), inventories
embedded distribution metadata and file names/sizes in selected default
model categories. A filename hint is **not** a valid video model, and
source classes are not proven executable nodes. Extra paths, nested
folders and custom nodes are deliberately left uninspected. The
inventory is local and may contain model filenames; do not publish it
without review. The implementation has fixture tests for no import,
unknown version refusal and explicit video-name-hint classification.
R04 should prioritize the existing ComfyUI runtime and a separately
approved, compatible local video checkpoint rather than a second stack.
ComfyUI job submission, graph execution, output attribution and
GPU resource enforcement remain unqualified.

Final amended R03 tree: 39 Python tests passed (16 R03, 23 inherited),
10 JS tests and bundle unchanged. The portable discovery CLI was also
exercised against an inert synthetic source tree without importing it.
