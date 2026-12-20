# R04 · Resource Guardian / bounded execution

This is the first **supervised synthetic CPU lane**, not general model
execution. R03 discovery remains separate. The actual ComfyUI/Diffusers
video backend, CUDA resource enforcement, model residency and independent
process isolation are **not qualified**. No automatic dispatch, fallback,
model downloads or production modification.

## Run one approved local mission

From an existing trusted checkout with Python 3.10+:

```sh
python -m phimotion resources
python -m phimotion guardian-init --root runs/guardian
python -m phimotion guardian-prepare --root runs/guardian --seconds 6 --deadline-ms 15000
# Review returned mission, job_id and approval_sha256. These are placeholders:
python -m phimotion guardian-run --root runs/guardian --job JOB_ID --approve-sha REVIEWED_SHA256
python -m phimotion guardian-status --root runs/guardian --job JOB_ID
# From another terminal, while active, only for the exact approved job:
python -m phimotion guardian-cancel --root runs/guardian --job JOB_ID --approve-sha REVIEWED_SHA256
```

The parent of the new guardian root must exist. Use a private local
workspace, not an untrusted shared directory. The proposal commits to
the workspace identity, job ID, existing R00 request, exact Python binary
and source-tree fingerprints, deadline, logical 128 MiB RAM and zero VRAM
reservation, and a ten-minute approval expiry. Approval is the exact
digest explicitly passed by the local operator, not authenticated identity
or a remotely verifiable signature. No authority to run arbitrary commands,
invoke providers, execute repository jobs or install models. Existing R00
commands are still explicit direct synthetic tools, not guardian-managed.

One workspace-local exclusive directory lock prevents concurrent
reservations. Prepare doesn't start the worker. A consumed job cannot be
replayed; a new job requires a new proposal and approval. Reservation
ownership and lifecycle events are canonical SHA-linked receipts.
They are appended through exclusive pending files and flushed before
atomic replacement. Cancellation requires the exact job/digest and
records a request. Supervisor starts a fixed isolated Python invocation
of the existing deterministic generator, monitors only its own
subprocess handle, captures stderr/stdout and reaps it before releasing
the reservation. No process-name kill, arbitrary command, descendant
scan or production service modification.

States: PROPOSED → RESERVED → RUNNING → VERIFYING → REVIEW_READY.
Other terminal states: FAILED, CANCELLED, EXPIRED. All terminal outcomes
are recorded; cancellation or expiry does not imply a valid clip.
Independent scalar output verification occurs in the supervisor, not the
worker. Status reopens the journal and rechecks review-ready output.
Return state, not shell success alone, determines job success.

## Admission and limits

The CPU lane requires a fresh actual RAM observation (Linux MemAvailable
and a visible cgroup v2 root limit when readable; Windows GlobalMemoryStatusEx),
at least 128 MiB plus 256 MiB headroom. Missing, stale, invalid or
insufficient values refuse. While the fixed mock job is active, RAM is
rechecked approximately every 250 ms. The bounded raster request is
still subject to R00 dimensions/frame limits. The RAM reservation is a
logical budget; **not** an OS-enforced RAM quota or a guarantee against
another program allocating memory. Nested cgroups, host-wide concurrent
workers and hostile same-user file replacement remain unqualified.

Deadline starts at admission, includes child execution and independent
verification. Worker polling is approximately 10 ms. On cancellation,
pressure or deadline, terminate only the owned process, wait, then kill
that exact child only if it has not exited; reaping can add bounded wait
time. The bounded synchronous verifier cannot be forcibly interrupted
mid-frame; expiry is checked before review-ready publication. Therefore
this is an acceptance deadline plus owned-child cancellation, **not**
a hard real-time process/tree limit. The mock uses no subprocesses or
inference. Future general-purpose workers require protected executable
custody, descendants containment, stronger memory enforcement and
independent release witnesses. Source/executable hashing is not protected
launch custody; concurrent replacement is outside this research boundary.

## GPU witness, not permission

```sh
python -m phimotion resources --gpu
python -m phimotion guardian-prepare --root runs/guardian --device cuda --gpu-uuid GPU-REVIEWED-ID --vram-mib 4096
```

If already installed, the fixed nvidia-smi query reads device UUID, model,
aggregate total/free VRAM and temperature with a four-second timeout.
No CUDA inference context is created by PhiMotion. Target UUID and
proposed VRAM budget are explicit. Freshness (two seconds), 512 MiB
headroom and a conservative 85°C observation threshold are checked,
not enforced. Absent/untrusted telemetry refuses. Even positive
observations can never grant a GPU reservation: **BLOCKED_GPU_ENFORCEMENT**
always. No automatic switching to CPU, model load, unload, production
process termination, memory residency claim or live GPU admission.
A device UUID and aggregate free VRAM do not demonstrate a process
physical-memory ceiling. No change to any existing PHI369 CUDA guard.

## Recovery

Normal completion survives CLI exit and cold status replay. A corrupt,
missing, reordered or partial event refuses. A crash with an unfinished
reservation is classified ACTIVE_OR_INTERRUPTED_UNCERTAIN; the lock and
historical evidence remain, **no automatic cleanup or redispatch**.
If the supervisor dies between spawn and event recording, process
ownership is uncertain. Leave the reservation blocked pending human
inspection; do not terminate unrelated processes. No automated orphan
cleanup, protected storage, authenticated receipts, power-loss durability
or system-wide resource reservation is claimed. This conservative
recovery design is intentional until independent OS containment is
qualified.

## Verification

```sh
python -m unittest discover -s tests -v
```

The R04 tests execute real bounded Python mock workers and verify
normal output, cold CLI recovery, duplicate refusal, short deadline,
cancellation during real worker activity, and a live worker with a
synthetic low-memory witness. Separate synthetic fixtures verify stale/
future/missing/low RAM, contended ownership, exact digest and drift,
expired approval, corrupt/partial state, and interrupted reservation
retention. GPU observations in tests are fixtures only. Hosted
Windows and Linux regression jobs must execute these tests, not substitute
a model or mock the worker. Actual GPU model execution stays blocked.

### Local evidence
Linux Python 3.12.16: 52 Python tests passed with zero skips (13 R04
and all 39 inherited). The CLI smoke started a real three-second
synthetic worker, independently verified its 36 RGB frames, and
reopened review-ready evidence in a separate Python process. The
output receipt SHA-256 was
`59fcde49867ee9d3ee2f70ec700207ba7f77a41769c95030d8db320a5806e7f2`.
Cancellation/pressure/deadline fixtures retained terminal states and
released their exact workspace-local reservations. One interruption
scenario uses a synthetic interrupted reservation; it does not kill
an actual supervisor or demonstrate orphan cleanup.

### WaveLab read-only field observation
2026-12-20 04:16:09 UTC: already installed nvidia-smi returned a single
RTX 5070, 12,227 MiB reported total, 10,858 MiB free, 33°C, exit code 0.
An independent Windows CIM RAM query returned unavailable in this
context, preserved rather than inferred. The same native
GlobalMemoryStatusEx structure used by the guardian subsequently
returned success: 21,479,464,960 bytes available and 33,776,513,024
bytes total. These are sequential aggregate observations, not a
simultaneous admission receipt; no GPU UUID is published. No worker or
inference was launched on WaveLab, no model was loaded, and no runtime,
firewall, driver, system or repository checkout was changed on WaveLab.
Per-process VRAM, residency, actual model resource use and release remain
unqualified. Neither observation grants GPU admission.

Final six-second CLI smoke on the exact R04 worker source:
REVIEW_READY, 72 generated frames, independent receipt
`3328668feb7f8cc8f3e63b45286b19694d53fcb6788e747e9073aa74d6061603`,
owned worker reaped and reservation absent. Cold CLI status reverified
the output and a second execution of the same job refused.
