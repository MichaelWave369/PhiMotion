# R02 · First Photograph

A bounded, explicit local JPEG/PNG → RGB → CPU procedural center zoom →
H.264/MP4 pipeline. It reuses the R00 3/6-second and 12 FPS sample contract.
No AI motion, audio, model weights or external inference. Existing R01
synthetic queue remains independently usable. MP4 preview is a separate
browser local-file control, not an implicit queue admission or a way to
invoke FFmpeg from the browser.

- Input: max 16 MiB, max 4096 per source dimension, max 12 million pixels.
  Static PNG chunks have CRC, bounds and termination validation; APNG is
  refused. JPEG baseline/progressive pre-scan metadata is bounded and actual
  decoding uses a fixed MJPEG demuxer. This is a deliberately limited
  intake parser, not a general image security scanner. Input bytes are
  read only; no input path or original image is placed in the receipt.
- User explicitly declares owned, licensed or public-domain rights and
  supplies single-line credit. This is user attestation, not license
  adjudication. Avoid sensitive source images/credits in exported media.
- FFmpeg and ffprobe must already be installed, discoverable through
  the trusted local PATH and compatible with libx264. The tool inventory
  reports the observed binary version and SHA-256, not a signed runtime,
  verified DLL/dependency graph, or evidence of GPU availability.
- Decode via fixed pipe and decoder, RGB24, preserve aspect ratio and pad
  to 320×180. Then CPU libx264 at fixed CRF/preset, with a center zoom
  from 1.00 to 1.08, explicit frame cap and no audio or input metadata
  mapping. It is a procedural visual transform, not new imagined content
  or a seamless loop. Source orientation/rendering is decoder-dependent.
- New output directory only. Clip remains pending until ffprobe confirms
  one video stream, H.264/YUV420P, exact dimensions, actual 36/72 decoded
  frames, 12 fps and exact rational sample timestamps and duration. The
  final canonical SHA-bound receipt binds bytes, decoder fingerprint,
  source digest and declared rights. Independent verification recomputes
  output digest and actual media parameters; optional source argument
  checks source bytes and decoded RGB again. Receipt hashes are NOT
  cryptographic signatures, reproduction of encoder bytes across versions,
  or semantic proof every frame corresponds to the original photograph.
- On interruption or failure, incomplete output remains without a final
  receipt. Existing output is refused. No automatic retries/overwrites,
  no destructive cleanup. The code uses fixed invocations, timeouts,
  media limits and max single FFmpeg allocation hints; **not** a hard
  process RAM ceiling or hostile decoder sandbox. Use trusted source data
  and a patched FFmpeg. Concurrent same-user filesystem replacement and
  sudden-power-loss guarantees are not qualified.
- The browser accepts only user-selected local MP4 files at most 64 MiB,
  checks an MP4 ftyp signature, uses a revocable blob URL and displays
  actual metadata or decode error. Browser preview does not establish
  receipt validity. No file upload, persistence or external request.

## Verify
From repository root:
```sh
python -m phimotion media-capabilities
python -m unittest discover -s tests -v
python -m scripts.r02_browser_fixture
python -m phimotion verify-video --out runs/r02-browser --image runs/r02-browser.png
cd studio
npm ci --ignore-scripts --no-audit --no-fund
npm test && npm run build
npx playwright install chromium
node tests/media.browser.mjs
npm run test:browser
```
The fixture generates an original synthetic PNG chart. It is not a private
image or trained model example. Running the fixture twice in the same
directory refuses rather than replacing evidence. The dedicated hosted
Ubuntu 24.04 workflow installs distro FFmpeg only on its ephemeral runner,
requires real libx264 availability, runs the Python and real encoded MP4
browser test. Generic R00 workflow may skip media tests if the tools
aren't installed; it cannot replace the R02 media gate.
Windows FFmpeg/physical hardware and physical phone playback remain
separate field-acceptance work. No model download, install or GPU inference
on WaveLab is performed here.

## Local observed evidence (Linux)
FFmpeg/ffprobe 7.1.6 Debian, CPU libx264 observed; no hardware acceleration used.
23 Python tests (10 R02, 13 inherited) and 10 Studio JS tests all passed.
12 frozen Python frame pins matched; Vite bundle built. Actual PNG and JPEG
exports independently verified 36/72 decoded frames and 3/6-second timing.
An independent decode compared first/last RGB on the PNG output and found
different frame bytes. Byte tampering, incorrect declared timing, changed
source, duplicate output and incomplete output were refused.

Public synthetic browser fixture:
- Input SHA-256: `202a417c7ad3e3026357ee174d62ec13ea0970c76e04757d11e28c4a8e42a870`
- MP4 SHA-256: `7ceafec41385f70a655fd5026a660ee7d005b4bbfa11188859db12556eaf3c01`
- Receipt body SHA-256: `f428e95ac52dffd023568ed9a85669d72606e3a16ebab5cf040b33c5e5eba2d7`
- Output: 26,005 bytes, 320×180, 36 frames, 3 s. Source was rechecked.
- Chrome headless shell 151.0.7922.34: wrong signature refused; local MP4
  blob selected, exact 3 s metadata observed, actual playback crossed
  0.2 s, preview released, zero external requests/page errors.
These digests describe observed tool versions, not required cross-encoder
byte equality, and source credit is only fixture attestation.
The separate public CLI invocation of `photo-video --seconds 6` and
`verify-video --image` also passed (72 frames, exact sample timestamps,
receipt body `b89ad92aeda9274d807206c77d2a51ff89ca5b0d33ee96cb37541424718caf44`).
