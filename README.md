# ΦMotion · Infinite Cinema

Local-first continuous video research. R00 is a CPU-only **synthetic frame producer**, not photo-to-video AI, a video encoder or a continuously running rendering service.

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

## Design
See [architecture and ladder](docs/ARCHITECTURE.md) and [capability contract](docs/CONTRACT.md). Model download, network inference and execution authority are not exposed at this rung. MIT code license; future model and source-media rights are independent.
