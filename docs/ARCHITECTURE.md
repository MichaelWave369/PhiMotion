# Operation Infinite Cinema · R00–R10

## Boundaries
Python owns request validation, backend adapters, receipts and eventually admission. React Studio is a future local UI client, never an executor or secret store. A typed job specification binds immutable input and model fingerprints, scene anchors, time/frame limits, budgets and approval ID. Guardian owns authority; capability registry and resource witnesses cannot approve jobs. Keep inference, media transport and visual effects separate. No external service, model download or network listening at R00.

| Rung | Vertical slice | Independent gate |
|---|---|---|
| R00 | Mock RGB segment, contract, CLI, tests | fresh-process byte replay, malformed input and tamper refusal |
| R01 | Local React Studio and frame preview / rolling buffer | exact sample time, pause/resume, underrun and no-upload controls |
| R02 | Explicit photo ingest, image rights/provenance, FFmpeg adapter | decode bounds, output replay, exact 3/6s media duration, encoder failures |
| R03 | Local generation adapters, discovery and benchmarks | actual supported resident model, output evidence, no automatic download |
| R04 | VRAM and RAM admission, cancellation, deadlines, residency | independent resource measurements, contention and recovery; no fallback to cloud |
| R05 | Continuous playback and fallback | rolling buffer, measured underruns, timed procedural loop when generation lags |
| R06 | Interpolation, morphing, transitions | boundary artifacts and output timing; preserve original frames |
| R07 | Scene memory, immutable visual anchors, sequential prompting | context/identity lineage, restart and duplicate refusal |
| R08 | Adaptive routing | fixed baseline vs routed quality, time, demand; no unreviewed promotion |
| R09 | WebGL/WebGPU effects, audio-reactivity, controls | actual browser/device capability, CPU fallback and permission checks |
| R10 | Opt-in PhiStream/PHI ecosystem integrations | separate hardware/hosts, scoped leases, backpressure and receipts |

WaveLab RTX 5070 12GB is a candidate profile, not a hardcoded assumption. Start with one authorized bounded run and no external inference, paid services or weight changes. Node/React, FFmpeg and video-generation dependencies will be separately pinned in their respective rungs. Each rung is a reviewable PR with canonical automated checks, negative controls and explicit field limitations. Never use generated or downloaded media as evidence of real hardware execution.
