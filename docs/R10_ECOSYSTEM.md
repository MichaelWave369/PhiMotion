# R10 · First Interconnection — Operation Infinite Cinema baseline

## Actual connection matrix

Inspected public repository README files at this rung. Blob SHAs identify the reviewed documentation, not installed software or live connections.

| Project | Observed contract | PhiMotion implementation / remaining gate |
|---|---|---|
| PhiStream (`93861c09664f9eb0c1c302cabbcc03dda9a9c6a7`) | Local experimental memory-tiered Llama-family inference and guarded scratch trials; no video provider, no production remote scheduler established | Offline synthetic peer offer/result rehearsal. Actual distributed transport, identity, device isolation, model compatibility, host admission and bilateral authorization remain BLOCKED. |
| PhiTrip (`8407c42831f7aa6939782df51e7bff89966fd42f`) | R0.17 Windows silent 640×360, 20 FPS MP4 share clip | Select a local MP4 in Continuous cinema. Hosted synthetic clip in that geometry tests intake only; actual PhiTrip export and its cadence may differ. Not a verified R07 scene. No native API or runtime connection. |
| MoreBounceLabs (`2f5e5fec477af7687ead18fbf82c5e476a340351`) | Local audio playback and visual lab; remote Suno availability is not guaranteed | R09 explicit local audio selection only, no album access, Suno interception, rehosting or native link. |
| PhiMadaPrime (`0edc405bc75acff7d0adf111da16da75c437472e`) | Governed private office and local human review | Export exact portable receipt; Office native importer and authority integration require separate implementation and approval. |
| SuperPhiVessel (`229afeb7b4e743d81a2f61138ef86dcac8c9244f`) | Separate local evidence-review console, governed opt-in inference | Same portable review candidate; no actual Vessie runtime contact/importer or dispatch capability. |

## R10 bounded offline handoff

A coordinator and a peer each create an isolated local workspace with an explicit short label. A single outstanding offer or claim per workspace; maximum 64 historical jobs. A coordinator offer pins target, UUID, R00 request, 50–60,000ms execution deadline and 1–600s expiry. Use independent copies over a human-controlled channel (the demonstration uses two directories on one machine) and supply the digest separately. SHA256 establishes integrity, NOT identity, trusted clocks, authorization or authenticated transport.

An accepted peer offer only prepares an existing R04 Guardian CPU mission. Its approval digest is separate and its expiry is bound to the offer. The existing Guardian checks the full deadline fits the expiry before reservation, and checks monotonic deadline, observed RAM and expiry until verification. No code, shell, GPU, model, external URL, file paths or new execution authority in packets. The receiver must manually approve the exact Guardian digest before `handoff-run`. A result is emitted only after terminal state and verified reservation release; if the lease expired, success cannot be imported. The receiver must separately inspect/authorize any future work. Cancellation uses existing R04 `guardian-cancel` with the separately approved local job ID and digest.

The coordinator reviews the exact result digest, offer scope, reported terminal completion and local deadline; successful results require a separately copied output directory and independent R00 byte reconstruction. Result is REVIEW_READY_UNAUTHENTICATED, not proof of remote execution. Failure/expiry reports remain unverified reported facts. Receipt checksum isn't cryptographic identity or non-repudiation; peer identifiers are labels. Clock synchronization, adversarial filesystem custody, cross-workspace global duplicate prevention and multi-host authentication/enforcement are NOT qualified.

Reserve first, atomically record offer and mapping; one exclusive active directory holds backpressure. Ambiguous partial records block rather than clearing or redispatching. Terminal decision recorded before release. Read-only status reconstructs after restart. An unstarted expired peer claim and expired coordinator lease can be retired explicitly; uncertain launched workers require human review. No automatic deletion, retry, lease refresh, remote dispatch, paid services or installation.

## Reproduce

```sh
python -m phimotion ecosystem-capabilities
python -m scripts.r10_handoff_fixture
python -m scripts.r10_media_fixture
# Fresh processes perform the explicit public synthetic approval in the fixture.
# View runs/r10-offer.json and runs/r10-review.json in Studio Ecosystem desk.
python -m phimotion handoff-init --help
python -m phimotion handoff-offer --help
python -m phimotion handoff-accept --help
python -m phimotion handoff-run --help
python -m phimotion handoff-result --help
python -m phimotion handoff-review --help
python -m phimotion handoff-status --help
python -m phimotion handoff-expire --help
python -m phimotion handoff-peer-expire --help
```

The fixture explicitly copies offer/result/output across two local workspace roots, refuses backpressure, wrong approval, duplicate acceptance/execution/review, invokes a real R04 synthetic worker, independently verifies 36 original frame bytes and checks cold replay. The browser recomputes portable envelope hashes and scope checks; it does not re-read original pixels, authenticate a peer or authorize dispatch. Raw evidence retained under gitignored runs/; no private work or machine paths published. Additional negative tests include forged authority, wrong destination, expired lease (including direct Guardian execution refusal), interrupted claim, tampered output, and unknown integration claims.

## R09 merge retry observation

Original main media job 156107952603 timed out at R06 mobile opacity sampling (line 46); unchanged retry 156111384355 passed every gate. This is consistent with transient observation timing, not evidence of a deterministic code failure. R10 arms a page-frame observer before playback and clicks the real pause control within the exact original opacity/time condition, retaining desktop/mobile, paused-state/alpha/video-time, resume and artifact assertions. No softened tolerance, increased retry count or skipped test. Hosted Chrome must qualify this final fixture against actual H.264 input.

## Closure limits

R00–R10 provide a reproducible CPU/procedural cinema research baseline. No actual AI video model has passed WaveLab execution, model residency, physical VRAM ceilings, acceleration, or visual semantic continuity qualification. WebGL2 shader tested on software rendering; WebGPU and physical GPU not qualified. Continuous playback consumes local clips/fallback, not perpetual live generation. Audio-reactive effects are local preview, not encoded export or system audio capture. Live Office/Vessie import, PhiStream multi-host execution, private transport and production release are separate missions.

Local public synthetic evidence: [offer](r10-evidence/offer.json), [coordinator review](r10-evidence/review.json), [original output manifest](r10-evidence/output-receipt.json), [file checksums](r10-evidence/SHA256SUMS.txt). The nested review binds output receipt SHA-256 `59fcde49867ee9d3ee2f70ec700207ba7f77a41769c95030d8db320a5806e7f2`. These expired historical packets are not reusable authorization. Raw frame payloads can be reproduced with the pinned synthetic request and independently compared, not supplied as a live remote job. Existing Guardian approvals remain source-fingerprint bound; old approval digests must not be reissued silently after code changes.
