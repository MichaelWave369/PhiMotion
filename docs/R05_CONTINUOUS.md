# R05 · Continuous cinema and graceful starvation

Two local playback paths share the R05 fallback effect. Neither is a
model runner, scheduler, automatic generator or network service.

## Synthetic monitor
Select **Continuous procedural fallback** in the existing monitor.
The alternative **Loop last segment** is mutually exclusive. With both
off, the R01 behavior is preserved: hold the final frame until the
operator adds a clip and presses Play. Existing 3/6-second R00 segment
bytes, queue capacity and frame clock are unchanged.

When no queued clip is ready at the next sample, continuous mode holds
the last original RGB frame as the anchor. A three-second, periodic
lighting wave is evaluated at 12 logical samples/s. The phase-zero
sample is exactly the original frame, and every 36 samples returns
to it. The envelope is continuous at the phase boundary; pixels are
quantized and no perceptual seamlessness is claimed. The anchor and
all original frames stay unchanged. Only one sampled fallback frame
is computed on demand; a long clock jump does not generate a backlog,
mutate the original or reserve a new segment slot. Capacity remains
three total slots (anchor/current plus two queued).

An arrival in continuous mode includes a monotonic timestamp: settle
time first, then admit the new clip. The next scheduled sample starts
that clip from frame zero without another Play press, in FIFO order.
This is a scheduling boundary, not interpolation or a crossfade.
If the fallback policy is disabled during an active episode it changes
at the next running sample; with no queued clip or loop mode, the last
actual fallback pixel is retained in the held state. Pause excludes
inactive elapsed time; Clear drops in-memory segments and counters
without changing the chosen policy. There is no autonomous generation.

Metrics are logical sample observations: starvation episodes, scheduled
fallback sample count/duration (including the first anchor sample),
recoveries to real queued segments, and clock steps skipped when a tick
advances multiple samples. These are not physical display presentation,
decode throughput or measured neural latency. Exposure to an inactive
browser tab can result in skipped clock samples. The renderer only draws
the most recent sample instead of trying to replay skipped frames.

## Real local MP4 queue
Use **Continuous cinema** for actual files, separately from the original
single-file Photo export preview. The cinema queue accepts at most three
user-selected MP4 files, each at most 64 MiB (192 MiB logical input cap).
It checks the local file suffix and ftyp header, then relies on the
browser's real decoder. Only the current clip has a native video element;
others are retained as local blob URLs, not eagerly decoded by PhiMotion.
Files are selected explicitly and never uploaded. No audio plays: the
cinema player is muted. A signature/header is not a security scanner,
and the queue does not verify the R02 media receipt automatically.
Use trusted local files; arbitrary MP4 durations are accepted as
reported by the decoder, not claimed to be canonical encoded output.

One Play initiates sequential playback. The native **ended** event
retires exactly the current clip and releases its URL; next clip
starts automatically if intent is still active. While opening another
clip or when starved, the canvas displays the bounded lighting wave,
anchored to a best-effort 64×36 copy of the last available decoded RGB
frame. If a capture is unavailable, an explicitly synthetic anchor is
used. An actual browser **playing** event (not the call to play) removes
fallback. The UI distinguishes STARTING, PLAYING, FALLBACK, PAUSED
FALLBACK, READY, EMPTY and BLOCKED. Native decoder startup is variable;
the fallback masks gaps but does not guarantee uninterrupted native
video or gapless audio. New clips may visibly cut when ready; R06 owns
interpolation/transition experiments. The independent native queue
reports completed clips, fallback episodes and resumptions; an episode
can start/end before a displayed sample and does not prove physical
display stall duration.

If decoding or playback fails, the exact clip stays queued, intent
stops, and the operator can retry or discard it. No automatic
skip/retry/provider fallback. Pause freezes the current fallback
and excludes paused time. Release pauses current media, removes all
queue references, revokes owned URLs, cancels outstanding file-selection
admissions and resets the metrics. Leaving the component also releases
its URLs. No persistent file writes or automatic source copying.

## Verification

```sh
python -m unittest discover -s tests -v
python -m scripts.r02_browser_fixture
python -m phimotion photo-video --image runs/r02-browser.png --out runs/r02-cli-six --seconds 6 --rights owned --credit "Synthetic chart"
cd studio
npm ci --ignore-scripts --no-audit --no-fund
npm test
npm run build
# Use an existing Chrome binary that supports H.264:
PHIMOTION_CHROMIUM="$(command -v google-chrome)" node tests/cinema.browser.mjs
PHIMOTION_CHROMIUM="$(command -v google-chrome)" node tests/media.browser.mjs
npm run test:browser
```

Eleven new unit tests cover identity at phase zero/periodicity, dynamic
pixels, starvation and sample counts, queue priority and late arrivals,
pause, policy switch, clear, large clock jumps and capacity, local
clip ownership and malformed/remote-input refusal. All ten existing
synthetic tests, 12 cross-language raster pins and 52 Python tests
remain required. Browser checks use real clock and actual CPU-encoded
H.264 3/6 second clips, not a simulated ended event. Desktop and mobile
viewport qualification is not proof of physical-phone playback.
Dedicated R02 codec CI uses the installed Google Chrome and now adds
the real cinema check. R01 still tests its pinned Chromium UI.

Local initial regression found the old unscoped ".state" selector now
matched both player statuses. It was corrected to the original monitor's
scope; all assertions about the original monitor remain unchanged.
No application assertion was suppressed.

## Remaining gates
Synthetic fallback and browser-controlled MP4 queue are distinct from
live AI video. No model was loaded, no VRAM enforcement was relaxed,
and no inference, external request, hardware acceleration, general
video interpolation, automatic sequential prompting, file persistence
or production deployment is introduced. R04 GPU refusal remains intact.

### Observed final local evidence
- Python 3.12.16: 52 tests passed, no skips. Node: 21 unit tests passed;
  all 12 cross-language Python raster pins passed; Vite production build
  succeeded.
- FFmpeg/ffprobe 7.1.6: original public chart produced actual 36/72-frame
  H.264 clips; input SHA-256
  `202a417c7ad3e3026357ee174d62ec13ea0970c76e04757d11e28c4a8e42a870`.
  The 3-second MP4 SHA-256 was
  `7ceafec41385f70a655fd5026a660ee7d005b4bbfa11188859db12556eaf3c01`;
  the 6-second MP4 SHA-256 was
  `6e12c10950743f81057e4e750df40deb88380e93848384c2dcfccbba1d6c0c4c`.
- Chrome headless shell 151.0.7922.34, real elapsed time, both 1280×900
  and 390×844 viewports: actual 3-second → 6-second automatic playback,
  queue exhaustion, independently captured final 64×36 decoded RGB
  exactly matching first fallback sample, visibly evolving fallback,
  pause retaining pixels, late third clip automatically resuming without
  another Play press, corrupt MP4 blocked, exact URL release, zero observed
  external page requests or errors, no horizontal overflow.
  Synthetic monitor fallback/late admission and prior R01 desktop/mobile
  assertions also passed; single-file R02 preview independently passed.
- No WaveLab application, installed models or local user photos changed.
