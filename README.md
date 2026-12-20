# ΦMotion · Infinite Cinema

Local-first continuous video research. R00 is a CPU-only synthetic frame producer; R01 adds Studio playback; R02 adds local procedural MP4 export; R03 adds explicit local video-model discovery and CPU adapter benchmarks. No AI video generation or continuously running rendering service yet.

## First light (R00)
Requires Python 3.10+; no packages, model files, API keys, internet, FFmpeg or GPU required. Run from the repository root:

```sh
python -m unittest discover -s tests -v
python -m phimotion capabilities
python -c "from pathlib import Path; Path('runs').mkdir(exist_ok=True)"
python -m phimotion generate --out runs/demo --seconds 3 --seed 369
python -m phimotion verify --out runs/demo
```

The exact same request yields identical PPM RGB bytes at 12 frames/sec (36 or 72 frames). The deterministic color field wraps with a period of one segment. PPM files are actual generated pixels, not encoded video. The manifest binds the request and each numbered frame by SHA-256. Verification checks bytes and independently reconstructs the expected frame sequence; a manifest is integrity evidence, not identity authentication. Output directories must not exist; partial output without the final receipt is not a valid segment. Do not publish private inputs or outputs.

## R01 · Studio
A local React canvas preview of the exact R00 procedural pixels, with room for
three precomputed segments. It uses an independent JavaScript implementation
checked against Python frame hashes. Select 3/6 seconds, enqueue, press Play,
and optionally loop the last segment. A depleted buffer holds its last frame
until you enqueue another and resume. No media upload or model inference.

From the repository root, using Node 22+ and Python 3.10+:
```sh
cd studio
npm ci --ignore-scripts --no-audit --no-fund
npm test
npm run build
npm run dev
```
Open the local URL Vite prints (loopback only). See [R01 documentation](docs/R01_STUDIO.md) for browser tests and limitations.

## R02 · Photo export
With an already installed FFmpeg and ffprobe that advertise CPU libx264,
explicitly choose a local JPEG/PNG you have rights to use. The procedural
center zoom exports actual 320×180 H.264 MP4 at 12 fps for 3 or 6 seconds.
It is not AI image-to-video yet. No download, upload or model calls.

```sh
python -m phimotion media-capabilities
python -m phimotion photo-video --image my-photo.jpg --out runs/photo-demo --seconds 6 --rights owned --credit "My photograph"
python -m phimotion verify-video --out runs/photo-demo --image my-photo.jpg
```

Use a new output directory under an existing parent. In Studio, select the
resulting `clip.mp4` in **Photo export preview**. This is a separate
local-file preview, not automatic dispatch or a verified receipt.
See [R02 media contract](docs/R02_MEDIA.md) for limitations.

## R03 · Local model inventory
```sh
python -m phimotion discover-models
python -m phimotion benchmark --adapter mock-rgb-v1 --out runs/bench --seconds 3
python -m phimotion verify-benchmark --out runs/bench
```
An existing ComfyUI portable installation can also be inspected with
`python -m phimotion discover-comfy --portable-dir PATH`.
An explicitly selected existing Diffusers SVD model directory can be
inspected and optionally fingerprinted. No model is loaded or dispatched;
model proposals remain blocked pending admission. See
[R03 adapter contract](docs/R03_ADAPTERS.md) for the exact worker handoff
and measured baseline evidence.

## R04 · Resource guardian
Prepare a bounded synthetic CPU mission and approve its exact digest;
the local supervisor admits one worker, verifies output, preserves
receipts and can cancel or expire the job. NVIDIA observations, when
available, do not grant GPU authority. See the
[R04 guardian contract](docs/R04_GUARDIAN.md) for CLI and recovery limits.

## R05 · Continuous cinema
Studio now offers an opt-in procedural fallback in the synthetic monitor
and a separate three-slot **Continuous cinema** queue for real local MP4s.
One Play advances through the chosen clips; the last-frame lighting
wave fills gaps while waiting, and a newly queued clip resumes
automatically. See [R05 playback contract](docs/R05_CONTINUOUS.md).
No AI video inference or model dispatch.

## R06 · Motion and transitions
Generate verified 0.5/1-second standalone crossfade or slide-morph
bridges from two R02 exports, or interpolate a 3/6-second clip from
12 to 24 FPS without changing its duration. Studio also has opt-in
live cinema crossfade and slide-reveal presentation effects.
See [R06 transition contract](docs/R06_TRANSITIONS.md).
Procedural CPU interpolation is not learned motion prediction.

## R07 · Scene memory
Persist an authored beat sequence, exact technical scene receipts and
first/last decoded RGB anchors. The next prompt preview inherits the
previous pinned end-frame reference; recording a plan is not dispatch.
A local backup preserves the exact project and journal. Studio can
inspect explicit scene-report exports without browser persistence or
uploads. See [R07 scene memory contract](docs/R07_SCENES.md).

## Design
See [architecture and ladder](docs/ARCHITECTURE.md) and [capability contract](docs/CONTRACT.md). Model download, network inference and execution authority are not exposed at this rung. MIT code license; future model and source-media rights are independent.

### R08 · Adaptive route notebook

Use `python -m phimotion route-preview --help` to compare existing independently verified R03 CPU benchmark receipts. Optional shorter duration is explicit, scene proposals remain exact, and unqualified model routes stay blocked. Open the resulting local JSON in Studio to review the recommendation and fixed baseline. See [R08 evidence and reproducibility](docs/R08_ROUTING.md).

### R09 · Visual effects and audio reactivity

Enable the Visual Effects Rack under Continuous cinema, select the cinema or synthetic monitor, and adjust mirror symmetry, color, liquid feedback and audio reactivity. Automatic WebGL2 rendering falls back to Canvas 2D. Choose and play a local audio file to drive the effect, or leave audio off. See [R09 controls and evidence](docs/R09_EFFECTS.md).

### R10 · Ecosystem desk / portable peer review

See [R10 integration and closure](docs/R10_ECOSYSTEM.md) for a bounded offline synthetic handoff, separate Guardian approval, independent output review, and manual local media interchange. No remote participant is connected; actual AI-video generation and distributed execution remain qualification gates.

### Phase II · First Real Motion (P01)

See [native SVD-XT readiness and field evidence](docs/PHASE_II_FIRST_MOTION.md). Use the read-only `svd-native-preflight` command to check the exact official checkpoint candidate, existing portable ComfyUI source slice and an optional local image graph proposal. No inference, download, model install or dispatch authority is introduced.
