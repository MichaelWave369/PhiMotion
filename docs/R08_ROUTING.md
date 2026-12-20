# R08 · First Selection

## Qualification and boundaries

Routing is a deterministic proposal, not a scheduler, new adapter, or inference authorization. The two existing backend lanes are explicitly separate: R00 synthetic RGB (no photo consumption) and R02 CPU procedural photo zoom (not AI). A user requesting actual learned motion receives NO_QUALIFIED_ROUTE, regardless of reported GPU memory or benchmark availability. SVD and ComfyUI are discovery-only and retain R04's model and physical VRAM blockers. No cross-intent substitution, download, model promotion, network, or automatic execution.

For a six-second preview, the caller may explicitly permit a three-second alternative. Prefer the requested duration whenever the compatible benchmark's worst reported end-to-end duration and maximum verified output payload fit the planning budgets. If not, consider the shorter route. No route if no compatible evidence or RAM observation below the existing 384 MiB floor; the floor is a coarse screening observation, not proof that FFmpeg or a future model fits. No extrapolation from 3s to 6s, no memory peak claim, and no predicted real-time guarantee. A fixed baseline applies the same checks to the requested duration only.

R03 receipts are re-read and actual outputs independently verified using existing native verifiers. Payload is PPM bytes or MP4 bytes (not filesystem allocation, total I/O, process memory or VRAM); reported latency includes original generation and separate verification. Benchmarks do not authenticate timing, host, freshness, executable identity or model weights. Use local calibration from the intended machine; a route receipt is historical planning evidence, never an admission token. Photo evidence must revalidate against the exact selected source. At most four benchmark directories; no duplicate adapter/duration. No benchmark creation in route-preview.

A pending R07 plan can bind its exact journal head, plan and prior anchor fingerprint. Shortening is refused and PPM cannot satisfy the scene clip contract. The reference is provenance only; source-anchor correspondence/conditioning and semantic consistency are not established. No ledger changes. Original R07/Guardian authorizations remain unchanged.

## Reproduction

In a disposable workspace with existing FFmpeg/ffprobe, run:

```sh
python -m scripts.r08_route_fixture
python -m phimotion route-preview --intent synthetic --seconds 6 --allow-shorter --deadline-ms 60000 --payload-budget-bytes 300000 --benchmark runs/r08-routing/synthetic-cal-3 --benchmark runs/r08-routing/synthetic-cal-6 > runs/r08-route.json
python -m phimotion route-preview --intent model --seconds 6 --deadline-ms 1000 --payload-budget-bytes 1000000
```

Open route-preview JSON in Studio's Adaptive route notebook. Web Crypto validates canonical envelope; client recomputes policy from samples and checks budget/intent/authority. This does not recreate native artifact validation or authenticate the report. No automatic storage or upload. The comparison archive is separate, not a Studio route-plan envelope.

## Comparison protocol and observed local result

Two compatible CPU lanes, both durations, one calibration run and one fresh repeat for each (eight actual R03 benchmarks); synthetic repeat uses seed 370 instead of 369, photo repeat uses the same synthetic chart (not a held-out image). Five scenarios per lane: full budget, midpoint payload, midpoint deadline, exact long at midpoint payload, impossible. Midpoints use calibration only. Fixed and adaptive policies share the same fresh-repeat evidence for a given choice, so these ten cases are **counterfactual comparisons**, not ten independent live dispatches. RAM floor assumed met in comparison, independently checked for actual route-preview. Quality proxy is verified seconds within both scenario budgets, never perceptual quality. Preserve failed budgets, timing reversals, and no-route cases.

Local run: synthetic 3s vs 6s repeat took 201 vs 404 ms, payload 249,300 vs 498,600 bytes; photo 3s vs 6s repeat took 2,629 vs 2,444 ms, payload 26,005 vs 38,415 bytes. The shorter photo took longer in this repeat; do not assume time scales with duration. Adaptive delivered additional 3s within midpoint payload for each lane and midpoint deadline for synthetic; photo midpoint deadline tied fixed. Both exact-long and impossible cases refused. Fixed 18s vs adaptive 27s total across the ten scenario replays; a scenario design explicitly favoring duration flexibility, not a general performance claim. Raw receipts and all comparisons remain in gitignored runs/r08-routing. Hosted CI reproduces with its own timings; no assertion of speed superiority.

Public synthetic comparison receipt: [R08_COMPARISON.json](R08_COMPARISON.json), exact file SHA-256 `fe29f2e084f2e3702bf4a63df8540258b93c86f2bee8f30ca3c75352e58005c1`. This records measured CPU repeats, not a model benchmark; raw output clips/frames are regenerated locally. This comparison was obtained before the final redundant source-identity recheck was added; that recheck is verified separately on the original artifacts.
