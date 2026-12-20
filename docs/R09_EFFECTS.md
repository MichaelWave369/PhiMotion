# R09 · First Resonance

Studio's opt-in Visual Effects Rack samples the existing decoded local cinema video or procedural fallback, or the existing synthetic Preview monitor. Both original pipelines stay visible and unchanged; no effect is encoded, persisted, dispatched, or written back to the scene ledger. During a crossfade, the rack samples the outgoing fallback until the incoming clip becomes active. The selected preview source's pause freezes the effect output. Releasing the cinema queue resets the rack and releases its audio.

- 320×180 RGBA, at most 24 requested render updates per second (not a physical frame-rate guarantee). Source capture is bounded Canvas 2D; the WebGL2 path uses an actual integer shader, two alternating RGBA8 history textures and a framebuffer blit. No per-frame GPU readback in production. CPU fallback uses equivalent integer pixel arithmetic. Context loss or renderer refusal is surfaced; history resets on backend/source switch, no hidden retries. WebGPU is feature-detected only, no adapter or device requested.
- Double and quad mirror, cyclic color-channel blending, previous-output liquid feedback, bounded audio modulation. Default 35% color, 30% trail, 50% audio sensitivity; all adjustable. Audio-driven brightness boost is bounded at 20%; RMS drive change is smoothed. Not a guarantee of photosensitivity safety. Stop at any time.
- Explicit local audio file of at most 64 MiB. Selecting never starts playback or creates an audio context. Play creates a local media source/1024-sample analyser, with gain 0.35, time-domain RMS and bass/mid/treble FFT bands; pause returns zero levels. No microphone, desktop/screen capture, system audio, network, or uploads. Media format support depends on the installed browser. Release/disable/unmount pauses audio, revokes object URL, disconnects graph and closes context. Audio is separate from the muted cinema, not muxed or synchronized into an export.

## Verification

```sh
cd studio
npm ci --ignore-scripts --no-audit --no-fund
npm test
npm run build
node tests/fx.browser.mjs
```

The browser fixture intentionally uses SwiftShader in an isolated local test to qualify the WebGL2 implementation, not hardware acceleration. It compares 144 rendered channel bytes across three shader frames (including mirror, palette, gain and feedback) with CPU output, runs a real generated 100 Hz PCM WAV through Web Audio, verifies no context until Play, live spectrum and RMS modulation, pause, actual context loss and CPU rendering, explicit release, local object URL revocation and context closure, and responsive 1280×900 / 390×844 layouts. An injected unavailable-WebGL2 negative control also verifies CPU selection. Hosted Chrome additionally reads actual R02 H.264 clip and procedural gap source using `--media`. No external network is allowed by the browser fixture; no model, WebGPU execution, physical RTX acceleration, real phone, system audio or export qualification is claimed.

R09 is preview-only visual and audio plumbing; R04 Guardian and R08 route proposals retain their existing boundaries.
