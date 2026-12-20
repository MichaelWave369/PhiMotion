# R07 · First Continuity: local scene memory and prompt proposals

PhiMotion now has one canonical local scene ledger. It uses the existing
canonical SHA-bound records, verified R02/R06 media receipts and RGB
decoding. Studio is a read-only viewer of an explicitly exported report,
not a competing browser memory database. This is deterministic prompt
composition and visual-reference custody, **not model inference**.

## Create a scene sequence

From the checkout root, with an existing local runs directory:

```sh
python -m phimotion scene-init --root runs/my-scene --title "Voyage" --intent "Explore the coast" --style "Warm film" --beat "Approach the shore" --beat "Enter the harbor" --beat "Nightfall"
python -m phimotion scene-next --root runs/my-scene --seconds 3
# The command prints the proposal and exact plan_sha256. Replace placeholder
# with the SHA of the plan the human reviewed. Attach a verified local clip.
python -m phimotion scene-record --root runs/my-scene --plan-sha REVIEWED_PLAN_SHA256 --clip runs/first-r02-clip
python -m phimotion scene-status --root runs/my-scene
python -m phimotion scene-next --root runs/my-scene --seconds 6
# For an R06 interpolated clip pass the exact original receipt directories.
python -m phimotion scene-record --root runs/my-scene --plan-sha REVIEWED_SECOND_PLAN_SHA256 --clip runs/interpolated-six --source runs/original-six
# Explicitly abandon a failed proposal without erasing it or advancing the beat.
python -m phimotion scene-abandon --root runs/my-scene --plan-sha REVIEWED_PLAN_SHA256 --reason "Candidate incomplete"
```

A project contains a unique local identity, bounded title, intent, style
and one to twelve frozen human-authored beats. The ledger is bounded to
48 events (maximum 12 accepted scenes). At most one pending proposal.
Scene-next selects the next authored beat, composes a deterministic prompt
using prior accepted beat and source anchor, assigns a stable seed, and
records exactly the chosen 3/6-second target. A failed attempt can be
abandoned; it does not advance the beat. Reattempting the same beat has
the same prompt and seed if its context/duration are identical, but a
new event identity. Successfully recording a clip immediately returns an
unrecorded next-preview, also available via status; explicit scene-next
makes that preview a persistent proposal; the preview defaults to 3 s
while scene-next can explicitly select 3 or 6 s. Exhausted authored beats stop,
rather than inventing or dispatching further objectives.

A plan is **PROPOSAL_ONLY**, authority none. It names a pinned local
visual reference for a compatible image-conditioned adapter. It does
not establish that arbitrary models accept text, image or seed settings,
and it cannot launch a model or grant GPU permission. User explicitly
associates the reviewed proposal with a clip; the ledger verifies
technical media evidence but records semantic_match_verified=false.
Do not infer that a clip depicts the prompt, that a video model created
it, or that a visual reference guarantees identity consistency.

## Immutable visual anchors

Scene-record accepts a complete verified R02 3/6-second clip (3/6 s at
12 FPS) or R06 duration-preserving interpolation at 24 FPS with all exact
ordered R06 input receipts supplied. Standalone 0.5/1-second bridges are
not complete scene segments. It verifies the clip receipt, SHA and
actual native decoded sample count and timestamps, captures the first
and final 320×180 RGB samples and records each 172,800-byte fingerprint,
sample index and rational timestamp. The hash-addressed anchor bytes
are copied exactly into the local ledger independently of the Studio
three-slot buffer. Anchor reuse is deduplicated by SHA; repeated clip
bytes or the same media receipt cannot manufacture a new scene.
This is exact-byte lineage, not perceptual duplicate detection.
Source artifacts are not overwritten or re-encoded; source rights
declarations remain linked by receipt digests. The ledger stores no
absolute source paths. Original clips, original photos and their receipts
should be preserved separately; anchors and receipts are not a backup
of the full video.

The first/last anchor is a decoded frame, not a model embedding or an
AI-reconstructed scene. The current prompt carries the previous
recorded end-anchor hash; a future authorized image adapter can open
the corresponding anchors/<sha>.rgb and verify its bytes. No adapter
receives this file automatically.

## Durable journal and recovery

Project and each event have canonical SHA-256 envelopes. Events are
linked to the previous event and project before append. Replay checks
the sequence, exact deterministic proposal, active proposal identity,
duration, duplicate lineage, first/last anchor metadata and all stored
anchor bytes. New events are flushed into exclusive pending files before
atomic replacement; source directories are not modified. One cooperative
workspace-local writer lock prevents concurrent updates. A successful
action returns only after replay succeeds. If a crash leaves a lock,
partial event or orphan anchor, the ledger refuses additional writes.
No automatic deletion, uncertain process termination, lock clearing
or redispatch. A failure before mutation may safely release a lock;
an invalid post-write state retains the lock. No hostile same-user
filesystem race resistance, authenticated identity or power-loss
guarantee: hashes establish internal integrity, not authorship. A
coherently replaced history or removed event tail can require comparison
against a previously retained head. Preserve verified backups.

```sh
python -m phimotion scene-backup --root runs/my-scene --out runs/my-scene-backup
python -m phimotion scene-status --root runs/my-scene-backup
```

Backup copies only the exact verified project, events and anchor bytes
into an exclusive new directory outside the source project and replays
it. It retains the same identity, pending plan and verified head. No
silent overwrite. Original source videos remain separately preserved.

## Studio scene notebook

```sh
python -m phimotion scene-report --root runs/my-scene --out runs/my-report.json
# Optional: explicitly include a single 64×36 downsample of the latest anchor.
python -m phimotion scene-report --root runs/my-scene --out runs/my-preview.json --include-preview
```

Select the exported report in Studio → Scene notebook. Report export is
explicit and local; by default contains no pixel bytes. Optional
preview is a nearest-neighbor projection of the exact retained anchor,
with its own digest and source-anchor link. Reports can contain private
authored prompts and optional visual information; do not publish them
without authorization. Export path must be outside the ledger and new.
Browser locally verifies canonical ASCII JSON, outer checksum, project
and event checksums/link order, consistency of the summarized scene and
pending proposal, duplicate lineage and optional preview digest. It
does not have the original clip files, and cannot independently
reconstruct the full-resolution anchor from the thumbnail or
authenticate the author. Python ledger replay is the canonical
verification. The report viewer does not persist browser data, upload,
dispatch or accept editing of the source journal. Release or reload
clears the in-memory preview. A pending plan is distinct from a
read-only next preview; both remain unapproved for dispatch.

## Verification

```sh
python -m unittest discover -s tests -v
python -m scripts.r02_browser_fixture
python -m phimotion photo-video --image runs/r02-browser.png --out runs/r02-cli-six --seconds 6 --rights owned --credit "Synthetic chart"
python -m scripts.r07_scene_fixture
cd studio
npm ci --ignore-scripts --no-audit --no-fund
npm test
npm run build
node tests/scene.browser.mjs
```

Hosted media CI additionally uses the independently verified R06
six-second interpolated clip as its second scene, ensuring the
derivative-source path is exercised rather than inferred. The report
browser test imports the actual Python-exported file, verifies the
preview pixels, exact pending prompt, rehashed corruption refusal,
release/reload and no external page requests for each desktop/mobile
viewport. Synthetic ledger fixtures cover duplicate/stale events,
rehashed prompt alteration, interrupted writer/partial anchors, wrong
duration, authored sequence exhaustion, abandonment and cold backup
replay; they are not evidence of model output. Actual R02 clip tests
independently decode anchor bytes and compare them with stored samples.

### Observed local public fixture
Two actual R02 CPU H.264 clips (36 and 72 frames, 3 and 6 seconds),
five linked events, two scenes recorded, third authored beat pending.
The cold backup replay returned identical project, head and pending
proposal. Latest end-frame SHA-256:
`2036142ebe7755aa7de9a6be3edad7edf641cef59262079097d89eb4cadd455b`
(sample 71, PTS 71/12s). Third plan's prior-anchor field matched
exactly. Head:
`e2f67edd337421dad617036d1b95d460bd6d52aa7f6c1fc0990ab69d72578a95`;
report digest:
`b341d6ad5fbe2878bc8e326b35d14bb39c4360cebd53349ac6154b1e9c1a2bc5`.
Optional preview digest:
`834d8c03802ef996f91b2af78457733df80eca505af47d6ef7f1b1081f07afbb`.
These identifiers describe one generated synthetic project; a new
project has a different identity and event timestamp. Real pinned
Chromium 141.0.7390.37 validated the exact Python report on 1280×900
and 390×844 viewports. No photos, private prompts or model weights
were uploaded. R04 remains the admission boundary.

Final local revision also recorded two actual clips into a fresh ledger,
returned the next anchored preview immediately after each recorded
scene, backed up the pending third plan and re-opened the backup in a
separate Python CLI process. Cold-reopen head matched:
`05cf8aa99f7712eaad82e6615c944e66bdf4cacd35efde833157751e8d40ee9e`.
All 12 R07 focused Python tests (11 journal tests plus one native media
anchor test) passed in local runs. All 28 JavaScript tests, all 12
cross-language RGB pins, Vite and final exact scene-report browser tests
passed; original synthetic Studio browser checks passed both viewports.
Local development used lockfile-pinned frontend dependencies and the
Playwright-pinned headless browser in workspace-local caches, after
the default cache location and first browser CDN request refused.
No lockfile or system-wide installation was changed. Existing H.264
browser checks are retained in hosted CI using the licensed-codec-capable
preinstalled Chrome; the pinned local Chromium was used for the
non-codec scene notebook and synthetic monitor tests.

Full local regression run: 71 Python tests passed, no skips (61 inherited
plus ten initial R07 tests). The final two recovery/refusal tests and
updated writer/next-preview logic were subsequently exercised in all
11 focused journal tests and the final actual two-clip cold replay.
73 distinct Python tests and 28 JavaScript tests have passed locally.
Hosted CI reruns the complete final tree.

### Windows containment correction

The initial R07 Windows CI failed the inside-ledger report refusal; its paired Linux job was cancelled. Output validation now checks the filesystem identity of each existing destination-parent directory against the ledger root, including short-name aliases, after plain local ancestor checks. The original refusal is retained; nested outputs and same-name-prefix siblings have dedicated coverage. A Windows 8.3 alias fixture is conditional on volume support. This is local path validation, not protected filesystem custody against concurrent adversarial replacement. The R00 matrix now runs both jobs independently even if one fails.
