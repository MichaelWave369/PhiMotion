# R01 · First Screen

A static React Studio uses a bounded, three-segment in-memory buffer. Each
segment contains actual precomputed RGB8 frames, not placeholders. The
JavaScript implementation uses the original R00 12 FPS sample contract;
12 frozen PPM fingerprints cover 3/6 s, max uint32 seed, zero seed, and
boundary frames. Verify the fixture independently from repository root:
`python -m studio.tests.verify_python_pins`. Node tests compare full PPM bytes.

The playback controller consumes elapsed monotonic time, transitions at
exact sample-count boundaries, preserves fractional frame timing during
pause, refuses a full queue before frame allocation and displays the last
frame on underrun. Adding a new segment after underrun creates a paused
buffer (user must resume), avoiding stale wall-time debt. An optional
loop repeats the last segment after the queue runs out. Loop sample
periodicity is not perceptual scene continuity or real rendered FPS.
Browser throttling can skip intermediate samples; the interface reports
12 FPS target, not observed display cadence. No automatic generation.

Use `npm ci --ignore-scripts --no-audit --no-fund`, `npm test`,
`npm run build` in studio. To reproduce the browser test, install the
lockfile-pinned Playwright Chromium test browser (`npx playwright install chromium`)
then run `npm run test:browser`. Alternatively set PHIMOTION_CHROMIUM to an
explicit known local Chromium executable. The test server binds an
ephemeral 127.0.0.1 port, serves only the built dist files and closes on exit.
The browser blocks and records any non-fixture request, tests actual
canvas pixel data, timing, queue transition, pause, buffer hold, manual
recovery, loop, and viewport overflow. Device emulation is not physical
phone acceptance. No published site or Windows desktop installation is
introduced by this PR.

No model, FFmpeg, photo (including private photo) handling, cloud API,
external inference, video encoding, or persistent scene memory yet.
The studio has no outbound networking or filesystem mutation feature.
The Python implementation and evidence custody remain unchanged.

## Local verification
Linux development environment, Python 3.12.16, Node 24.24.0, React 19.2.3,
Vite 7.3.0 and Playwright 1.56.1. All 13 inherited Python tests, all 12
Python frame pins and 10 JavaScript tests passed. Production build passed
with workspace-local lockfile-pinned dependencies; lifecycle scripts were
disabled. All 70 package entries had canonical registry URLs and integrity
metadata. The first browser test used Playwright's virtual clock and
failed to observe canvas motion. The corrected test used real elapsed
browser time instead; it passed on desktop 1280×900 and mobile viewport
390×844 with Chrome headless shell 151.0.7922.34. The first pixel was
[113,1,0,255], changed to [205,185,164,255] at frame 14, and froze on pause.
Both browser tests reported zero uncaught page errors or external requests.
These are synthetic playback tests, not live inference or GPU benchmarks.
