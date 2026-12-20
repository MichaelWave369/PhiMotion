# R06 · First Motion: temporal interpolation and procedural bridges

R06 adds explicit local CPU exports and opt-in live cinema transition
effects. It is not learned frame synthesis, optical flow, object
correspondence, motion compensation, model generation or GPU inference.

## Derived MP4s

Use existing independently verified R02 clip directories (not arbitrary
remote media). Each contains clip.mp4 and its R02 receipt. From the
repository root:

```sh
# Insert a half-second bridge between two local source segments.
python -m phimotion bridge-video --from-clip runs/first --to-clip runs/second --style crossfade --frames 6 --out runs/bridge
python -m phimotion verify-motion --out runs/bridge --source runs/first --source runs/second

# One second of opposing horizontal warp and blend.
python -m phimotion bridge-video --from-clip runs/first --to-clip runs/second --style slide-morph --frames 12 --out runs/morph
python -m phimotion verify-motion --out runs/morph --source runs/first --source runs/second

# Preserve duration, double sample rate from 12 to 24 fps.
python -m phimotion interpolate-video --clip runs/first --out runs/interpolated
python -m phimotion verify-motion --out runs/interpolated --source runs/first
```

The input R02 clip's SHA-256 and frame timing/stream properties are
checked before and after decoding; source receipt digests preserve
the original source-rights declaration lineage. The original MP4,
raw observations and receipt are never rewritten. The output directory
must not exist or be inside either source artifact directory. Actual CPU FFmpeg/libx264 encoding at 320×180, fixed
CRF 20, yuv420p with no audio. The derived clip is separately usable in
the local Studio cinema queue. No automatic queue dispatch or insertion.

- **Crossfade bridge:** for N=6 or 12 bridge frames, use strictly
  intermediate weights i/(N+1), i=1…N, between A's final decoded
  RGB sample and B's first decoded RGB sample. Rounded integer
  channel blending; no repeated endpoint frames. The standalone
  bridge adds N/12 seconds when placed between the two original
  clips. It does not shorten or overwrite either source. The same
  verified clip can explicitly be selected for both endpoints to create
  a loop bridge from its end back to its beginning.
- **Slide morph:** the same weights, with bounded opposing horizontal
  sample displacement, clamp at image edges. The shift at weight
  n/d is round(16 n(d−n)/d²), up to four pixels. This is a geometric
  effect (not inferred correspondence or a learned morph).
- **2× interpolation:** original decoded frame at every even index,
  rounded midpoint of consecutive decoded frames at every odd index.
  Final odd index repeats the final original sample, preserving
  3/6-second duration. Exactly 72/144 frames at 24 FPS. Midpoints
  may ghost moving objects. Original decoded RGB bytes are retained
  exactly at even indices in frames.rgb; the encoded H.264 copy
  is lossy and not pixel identical.

## Evidence and timing

The bounded raw RGB output frames.rgb (maximum 24,883,200 bytes)
and individual raw-frame hashes are separate from the derived clip.mp4.
A final SHA-bound receipt is written only after closed-media ffprobe
verification: one H.264 stream, actual decoded frame count, exact
rational PTS i/FPS, dimensions, pixel format, frame rate and duration.
No valid final receipt on an incomplete run; no automatic overwrite
or cleanup. Verify-motion requires the ordered original R02 directories;
it independently reconstructs raw samples using quotient/remainder
rounding and independently addressed spatial warp, checks each source
and output SHA, and repeats ffprobe/actual decode. It refuses corrupted
or rehashed raw data, switched source order, tampered encoded output
or incomplete evidence. Receipts are integrity observations, not
authenticated signatures or protected filesystem custody.

Encoded-vs-raw mean absolute RGB channel distance (milli-channel units,
i.e. 1000 × average absolute 8-bit channel difference) and maximum
channel error are observed from actual decoded bytes. Bridge reports
also compare direct cut, first bridge entry and last bridge exit
distances in raw and redecoded encoded output. Lower absolute
difference at a boundary is not proof of improved subjective video
quality, perceptual seamlessness or universal performance.

Fixed local demuxers, per-output frame and byte limits, timeouts and
FFmpeg max single allocation hints remain research bounds, not hard
physical RAM/VRAM quotas or decoder sandboxing. No CUDA context or
automatic model load. Trusted local inputs and no concurrent same-user
replacement are assumed. The original R02 verifier uses the same
shared timed-stream checks with unchanged 12 FPS/3 or 6 s contract.

## Live presentation in Continuous cinema
Choose Cut (original R05 behavior), Crossfade from fallback, or Slide
morph reveal, 0.5 or 1 second. Selection applies to the next recovery
from a fallback episode. After the incoming video actually emits
playing, continue native decoding/playback underneath the procedural
64×36 last-frame canvas. Freeze the current fallback sample and
smoothly reduce its opacity to zero; slide reveal also translates and
scales the overlay a few percent. Native video is not reencoded or
delayed to match the effect. The overlay transition itself adds zero
intentional clip duration. It is a compositor/presentation effect,
distinct from the explicitly exported CPU RGB bridge. The low-resolution
fallback may be visibly softer. No claim of spatially coherent morphing
or physically gapless playback.

The UI distinguishes TRANSITION and PAUSED TRANSITION, preserves the
overlay progress during operator pause, and releases the canvas when
the fade completes. A fresh native waiting/error interrupts the
transition and restores fallback conservatively; no silent provider
retry. If a very short clip ends mid-transition, it is retired only
on its native ended event and the fallback anchor is refreshed.
Original local blob custody and three-slot limit remain in force.

## Verification

```sh
python -m unittest discover -s tests -v
python -m scripts.r02_browser_fixture
python -m phimotion photo-video --image runs/r02-browser.png --out runs/r02-cli-six --seconds 6 --rights owned --credit "Synthetic chart"
python -m phimotion bridge-video --from-clip runs/r02-browser --to-clip runs/r02-cli-six --out runs/r06-bridge --style crossfade --frames 6
python -m phimotion verify-motion --out runs/r06-bridge --source runs/r02-browser --source runs/r02-cli-six
python -m phimotion interpolate-video --clip runs/r02-browser --out runs/r06-interp
python -m phimotion verify-motion --out runs/r06-interp --source runs/r02-browser
cd studio
npm ci --ignore-scripts --no-audit --no-fund
npm test
npm run build
PHIMOTION_CHROMIUM="$(command -v google-chrome)" node tests/transitions.browser.mjs
```

R06 retains previous R00–R05 regression gates. Additional scalar tests,
actual H.264 CPU encode/decode, metadata timing, raw/source custody,
malformed methods, rehashed RGB tamper, source-order refusal and
incomplete outputs cover the new transform. Browser verification
actually presents two source clips, checks live opacity between
endpoints and pause/resume; it also decodes the derived 0.5-second
bridge and 24 FPS clip. No simulated video completion events.

## Observed public synthetic chart results

Local FFmpeg/ffprobe 7.1.6, 320×180:
- 0.5 s crossfade bridge: six 12 FPS frames, exact timestamps,
  raw/source verification. Receipt digest
  `972b25a78eb0b2ddcbb240d5f34e97314b5fa7491837982c5c461f7ba83f3e3b`.
  Direct cut mean distance 14.897; encoded bridge entry 3.134 and
  exit 3.317; decoded-vs-raw mean 1.714 (max 36). This result is
  for a specific clip pair, not a general claim.
- 3 s interpolated result: 72 samples at 24 FPS, exact timestamps,
  every decoded original sample exact at even raw indices, and
  decoded-vs-raw mean 1.568 (max 38). Receipt digest
  `697f5ee6e699f9910db5bdcb80d742408a42a4667d77e826cb6b8b6bc4b468e9`.
Original R02 source MP4s unchanged. No WaveLab model, production app,
driver, system or repository checkout was changed.

### Live browser observation

Chrome headless shell 151.0.7922.34, real elapsed clock:
desktop 1280×900 crossfade and emulated mobile 390×844 slide reveal both
passed. Each observed the incoming six-second video at nonzero playback
time while overlay opacity was between the endpoints, paused both
video and overlay, resumed to native playback, and played the actual
0.5-second bridge and 3-second 24 FPS artifacts. The final overlay and
video elements were removed on release; no external page requests,
page errors or horizontal overflow. Initial test failed to locate the
new selector by exact accessible name; explicit accessible labels
were added and the same test passed. Physical mobile devices and
actual model execution remain untested.

Local regression: 60 Python tests passed in the full suite (52
inherited plus eight R06 math/media tests, no skips). A final additional
nested-output refusal test and all five pure transform tests also passed
after the source-directory guard was tightened. Total distinct Python
tests: 61. All 24 JavaScript tests, the 12 Python→JS raster pins and
Vite build passed. The final hosted media workflow additionally
requires independent encoding/verification of a six-second
interpolated clip (144 samples at 24 FPS); the local CLI evidence
above covers the actual three-second interpolation.
