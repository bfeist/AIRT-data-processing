# Running the rolling 30-track pipeline

The scheduler owns one Apollo mission. It discovers the catalog, registered originals, ZIP central directories, local receipts, verified clocks, delivery manifests and cleanup journals. It performs no sample extraction in planning mode. The planner reads the standard roots even from a separate checkout. The execution command publishes to the standard archive and reclaims **verified working files**.

## Switching from the previous runner

1. Let the existing mission finish and return to the prompt. Keep the old checkout unchanged until then. The old runner launches new subprocesses from it. Only the new scheduler supports the two-step interrupt below.
2. Check for remaining mission, tape, pool or Genus work from that run. The old monitor may remain open to check activity. If a stage or remote job is still running, let it finish. Leave the metadata, journals, planning locks, partially processed directories and incoming ZIPs in place.
3. Run the scheduler from the active repository on `main`. Use only one runner for the mission.

```powershell
Set-Location F:\_repos\AIRT-data-processing
git status --short --branch
```

4. Close Excel copies of the delivery workbooks. Check that the mapped incoming, working and archive drives are accessible under the account running the command. Keep the existing qualified environment and noninteractive SSH credentials. Genus uses Linux python3, GNU tar, flock and the configured uv runtime. The worker scripts travel with each job.
5. Run the read-only assessment in the chosen checkout. Check that the listed archives, partial tapes and holds match the latest run. A plan made during the previous run describes a hypothetical takeover. The new runner discovers state again under the mission lock.

```powershell
uv run python scripts/30-track/one_tape.py mission 7 --backend numba --workers 10 --genus-workers 12
```

6. Start the mission, then open the [dashboard](rolling_dashboard.md) in a separate Windows Terminal with `.\30-track-dashboard.cmd`. Close any older monitor to avoid confusing the two displays.

```powershell
uv run python scripts/30-track/one_tape.py mission 7 --execute --backend numba --workers 10 --genus-workers 12
```

Repeat the execution command after a restart. The worker limits may change. A completed run exits zero. Remaining failures, dependencies and review holds produce a nonzero exit and a list of reasons. If only unavailable resources remain, restore capacity or connectivity and repeat the command. Use the [single-tape recovery commands](../scripts/30-track/README.md) after the mission releases its lock. The historical Apollo 15 release is available only for planning.

## Resuming a tape during a rolling run

While the scheduler is running, it rechecks held or failed work when it sees
new or changed contents in a started tape's `capture-offsets.json`,
`timing/plan.json` or mission catalog `timing/<tape>/` records
(`intervals.json`, `reference.json`, `markers.json`, `motion_gap.json`). Publish a complete review
atomically. Keep single-tape workers out of the live mission's working directories.
Unchanged files and deletions do not trigger retries.

After a worker fix or another change outside those files, use a second shell
to request one recheck of specific held or failed tapes. For example, run

```powershell
uv run python scripts/30-track/one_tape.py mission 14 --resume-tapes A14_T509091 A14_T509098
```

The command sends a request to the current rolling scheduler. Check its events
for receipt checks and dispatch. The scheduler restores parked WAVs through
the usual transfer queue, checks available receipts and schedules eligible work
as slots become available. An explicit request allows one new stage 02
measurement on unresolved capture evidence. All verification gates still apply.
An unresolved tape can return to hold. Unread requests expire with the run.
Once the rolling scheduler publishes a queued restore, the next rolling run
recovers it if the same parking journal is still in effect.
Batch runs use the existing startup options.

## Parking held tapes

The rolling queue keeps active processing and metadata on F. When a registered tape
stops for review, the queue can move its original and intermediate working WAVs
to `D:/30-track-parking/<tape>/`. This frees space for other tapes. The queue
leaves deliveries, active references, unregistered audio, checkpoints and
unrecognized files in place. Missing inputs, ordinary resource waits and
failed workers do not trigger parking. An unresolved alignment eligible for
another recovery attempt gets that attempt first. Use `--no-parking` to
disable new parking transfers for a run.

One parking job consumes one bulk I/O slot. Parking and restore share an
exclusive lock across missions. Keep unrelated D workloads separate. The
transfer reads or writes one file at a time, checks source SHA-256 and reads
back the destination before removing any source WAVs. The destination must
have room for the transfer plus 64 GiB. No transfer scratch is placed on C.
The striped array is temporary storage. Retain the incoming ZIPs and archive.

The local transfer record lives under
`F:/30-track-processing-metadata/_processing/<mission>/parking/<tape>.json`.
Keep it with the working metadata. During a rolling run, use the live
resume procedure above. For a standalone restore, wait for the mission to
release its lock, then restore the tape and repeat the normal mission command.
For example, for a parked A7_T100 run

```powershell
uv run python scripts/30-track/tape_parking.py restore A7_T100
```

The restore verifies the F copies before clearing their D counterparts.
Repeat the same command after an interrupted restore. The next mission run
resumes interrupted parking automatically. A conflicting file or checksum
failure stops the transfer for inspection. Keep the transfer record and both
copies until the conflict is resolved.

To restore several tapes and continue scheduling in one command, append
`--retry-parked A7_T89 A7_T98` to the usual `mission 7 --execute` command.
Wait for the existing scheduler to exit first. Ctrl+C once requests a drain.
The rolling scheduler reserves F space and restores one named tape at a time
under the mission and tape locks. Other tapes can use the remaining slots.
Each restore checks SHA-256 on copy and readback, then rechecks stage
receipts before resuming work. The batch scheduler restores its named tapes
before starting the batch.
A rolling restart resumes a restore already in progress and reserves only
the missing copies. Check the queue for pending restores recovered from the
previous snapshot. Repeat the request for any missing names.
Already restored tapes are skipped.
Other parked tapes stay on D. Omit the option on subsequent normal runs.

## Automatic recovery

- Cleanup retries a locked file only after checking its identity. After a
  restart it verifies the journal, originals, stage 05b renders and remaining
  intermediates before reclaiming space. Changed files still stop cleanup.
- Rolling and batch workers retry recognized temporary Windows and model
  service failures after 30, 120 and 300 seconds. A new verified companion
  can reopen a timing hold. Checksum mismatches still require inspection.
- Stage 02 reuses prior measurements to check alternative starts against
  independent donors. Consistent weak peaks can trigger three longer checks.
  A shorter ending alone never establishes a delayed start.
- For degradation-only failures stage 05 retains the failed report and
  checks original Quindar burst durations. It requires both tone families
  in the decision set and repeats the same held-out criteria. Inspect
  confirmed and unconfirmed events in `flutter-burst-validation.json`.
- Stage 07 can recover [partial timecode](../scripts/30-track/README.md#partial-irig-and-mixed-processing)
  from strict readings. Stage 10 can resolve a near tie using the dominant
  annotation channel, consecutive sheet readouts, measured rows and
  independent timecode. Conflicts stay in the mapping evidence.

## How work advances

`mission_evidence.py` reconstructs each tape from artifacts and produces candidate stages and explicit waits. The Tapes worksheet supplies provisional recorder relationships and order. Local mission records provide a fallback if the archive share is unavailable. Extra deliveries, ingests and sources can extend the list. Historical job status never authorizes a stage skip. The inventory checks identity, size, receipt consistency and coverage. Full WAV hashing stays in processing, matched reference checks, archive verification and cleanup. Startup avoids a full reread of all archive audio.

| Work | Eligibility and resource use |
| --- | --- |
| 01 ingest | One source extraction and disk slot. Reuse a registered ingest. Validate the ZIP when adopting an existing unregistered directory. |
| Original IRIG | Reuse current full surveys. Screen the first 30 minutes starting with CH30. After three misses Genus can check lossless excerpts in parallel. Fully verify promising tracks. Search entire recordings for late code only after opening checks fail. Preserve partial-clock neighbor checks. |
| 02 registration | One local worker. Preserve acquisition times and use measured offsets for subsequent stages. |
| 03 and 04 | Local and Genus pools share channel work. Complete all denoised donors before repeat scans. Local processing permits also cover validation, subtraction and local fallback. |
| 05 census | After alignment on tapes with missing IRIG or mixed coverage. The independent Genus lock allows overlap with 03 and 04. Validate transferred blocks before planning. Local 05 can perform the survey when Genus is unavailable. |
| 05 and 05b | After stage 04 and any active census. The existing scientific code selects one qualified tape map and renders channels locally and on Genus. |
| Native timing and 06 | Verify corrected IRIG and GET first for a native waveform edition. Otherwise transcribe corrected audio before reference fitting. ASR uses its own GPU slot and bounded preparation. |
| Reference fitting | A verified native clock also needs usable transcripts and measured rows or a verified archive. Read local 05b or matched archived windows. Hold the reference against archival transition or cleanup during fitting. |
| Row measurement and 07b | Native rows consume aligned transcripts. Apply the measured shifts in the selected timing edition. Non-native retime uses one local renderer. Genus can assist both routes. |
| 10 and 08 | Reuse a selected or reviewed map. Automatic identification uses at most two HGX requests per tape. Normalization uses local and Genus slots and stops at local delivery. |
| Archive and cleanup | One archive operation at a time. Check the original ZIP, copy and hash delivery files, verify the archive and record the journal. Finalization rechecks that edition and local hashes before deleting allowlisted files. |
| Native cross-check | Once both independent archives exist, compare shared speech and clock placement. Reuse evidence bound to both clocks and the solver. The check can use archive audio after cleanup. |

A [mixed tape](../scripts/30-track/README.md#partial-irig-and-mixed-processing) advances through full ASR independently. Its row job verifies native intervals before any companion fit. Two mixed companions can each use the other’s independently verified spans. The resulting timing candidate remains separate from selected delivery metadata.

Once a mixed tape has a single verified native span with no review flags and at most 1,200 seconds of unsupported ends, timing can run without waiting for other recorders. The queue uses the measured duration after stage 05b. A catalogued review of an exact native interval map also goes directly to the timing worker for replay and verification.

A missing original clock promotes outstanding companion surveys, prioritizing assigned recorders and then estimated overlap. Pause the recipient until there is a promising native reference or all relevant surveys have resolved. A positive survey lets both restorations advance. Before fitting, wait for relevant pending surveys and independent native verification, transcripts and measured rows. Multiple validated references can contribute to a fit. Missing or held sources remain explicit. Two missing clocks never wait on one another. A derived clock cannot lend authority. If no fit is usable, the existing timing path can use configured external evidence or retain tape-relative work.

**Leave `--select-companion` off.** Validation of an experimental fit does not qualify it for release. The [pilot report](39_companion_queue.md) describes the failed independent test and the `--sg-reference` and `--prior` options. Review unresolved timing after restoration. Conflicting IRIG chains still stop at survey.

### When an IRIG survey stops

A completed search with no usable track reports `missing` and proceeds to alignment. A zero count in a 30-minute preview or on CH30 alone cannot establish that result. A survey that still needs full recordings reports `unknown`. Check the latest `_processing/<mission>/jobs/<tape>/logs/*-irig-scan.log` for the last completed channel and any traceback. Keep the saved scans and repeat the mission command after resolving the error. The scheduler replays the full records and requests outstanding checks.

On Windows, a small Genus result can finish while waiting for a download slot. If SSH exits, a buffered heartbeat can fail again at `stdin.close()` with `[Errno 22] Invalid argument`. The worker flushes the upload before sending heartbeat bytes directly to the pipe. It still checks the SSH exit status, result hashes and scan evidence. For a recurrence, check the traceback before attributing the error to the pipe. Run `uv run python -m pytest tests/test_genus_jobs.py tests/test_irig_preview.py` to check heartbeat shutdown and survey recovery.

## Admission and priorities

`mission_queue.py` supervises stage subprocesses and polls for exits at roughly 150 ms intervals. It rechecks evidence on completion, redistributes released capacity and publishes the queue approximately every 1.5 seconds. The first eligible tape gets as many local and Genus workers as its stages can use. It keeps first claim across stage changes, even when another denoise has waited for hours. A blocked tape loses that precedence. A restart rebuilds the order from the current evidence and queue priorities. Running denoise pools can gain Proprius and Genus workers and return unused slots at the end of their queue. Other pools retain their assignments until stage exit. Slots can therefore be idle during serial setup, channel tails, transfer and verification. Tape-level CPU assignments count DSP workers. File copying, checksums, GPU preparation and light coordination have separate limits and still consume host CPU.

At startup the scheduler fills up to four tape slots from existing work identified by receipts and working files. A tape keeps its slot between stages and while waiting for workers, GPU or bulk I/O. Two stages on the same tape share one slot. When a tape finishes or becomes blocked by a hold, failure, dependency or insufficient space, another unfinished tape gets first claim. Only spare slots can start fresh ZIPs, including those requested for clock discovery. If all existing tapes are blocked, the scheduler can still open new ZIPs. The dashboard lists the whole mission even when only four tapes are admitted.

Within existing work, space-releasing work takes priority under storage pressure. After tapes already using workers, the scheduler favors requested surveys, promising native references and then other work. Continuous eligibility advances a waiting operation one priority tier per hour, up to discovery priority. A job waiting for one pool does not stop allocation on other pools within the admitted tapes.

| Option | Default | Scope |
| --- | ---: | --- |
| `--workers` | 1 | Mission local processing slots, use 6 on Proprius |
| `--genus-workers` | off | Mission Genus processing slots, 1�16 |
| `--genus-stage-limit STAGE=N` | see below | Override a stage limit across all tapes, repeatable |
| `--max-active-tapes` | 4 | Distinct tapes including those waiting for workers. Legacy `--jobs` sets this cap. |
| `--max-ingests` | 1 | ZIP extractions, plus one independent archive lane |
| `--ingest-lookahead` | 3 | Speculative tapes ahead of denoise. Discovery can take priority. |
| `--min-free-gib` | 64 | Working-drive safety floor |
| `--disk-operations` | 3 | Concurrent bulk file operations (ingest, archive, finalize and parking) |
| `--transcriptions` | 1 | GPU sessions. Check VRAM headroom before increasing. |
| `--hgx-requests` | 2 | Simultaneous model requests |
| `--genus-transfers` | 2 | Concurrent SSH upload and download leases |

The dashboard’s **Bulk I/O** counter shows stage reservations. Processing, surveys and matching use worker limits and can read or write in bursts without holding a bulk slot. Genus transfers have their own limit. Disk space reservations still apply. **Legacy I/O** identifies a running older dispatcher that also counts processing stages. The new policy takes effect on dispatcher restart.

For a mixed workload on the 16-core Genus host, start with `--genus-workers 12`. A census and denoise can each use six workers at the same time. The scheduler enforces both the host limit and these stage limits across tapes, including mid-stage increases. The read-only plan and dashboard resource view show the effective limits.

| Mission stage | Genus workers | Basis |
| --- | ---: | --- |
| `denoise` | 6 | [Apollo 15 fused benchmark](07_2026-11-15_denoise_cluster.md) measured 103.7, 103.2, 98.7 and 95.4 source-hours per wall-hour at 6, 8, 12 and 16 workers |
| `crosstalk` | 6 | [Apollo 15 discovery configuration](06_2026-11-13_crosstalk_stage.md) |
| `genus-census` | 8 | [Apollo 15 shared SSD benchmark](10_2026-11-15_deflutter_detection.md) |
| `flutter` | 10 | Historical 05b archive renderer default |
| `retime`, `deliver` | 12 each | [Retiming](23_2026-11-26_head_rows_and_real_time.md) and [normalization](05_2026-11-13_speech_normalization.md) examples |
| `irig-scan`, `irig-rows` | Host limit | Subject to available work |

These are starting points. The original benchmarks used different staging and CPU affinity. For a controlled denoise trial, add `--genus-stage-limit denoise=10` with at least ten host slots. Compare verified source-hours per wall-hour and transfer waits. Standalone stages use the explicit `--genus-workers` count directly.

The defaults target the 16-core Proprius host with about 126 GiB RAM and one 24 GiB RTX 4090. With a simultaneous tone census and denoise sharing six remote slots on one tape, the allocator aims for two and four respectively. With ten local and six Genus workers, a full denoise can take all sixteen. If receipts show only three channels left to denoise, it gets three local workers and the next tape can use the rest. Transcription uses the GPU and leaves both CPU pools available. A serial timing step takes one local worker. Worker counts are reservations. Scheduled denoise reserves checkpointed and previously rendered channels for local recovery and verification.

Running denoise stages return local reservations as soon as the number of locally assigned and still queued channels falls below their allocation. This includes local-only recovery and verification work. Genus reservations fall with outstanding remote jobs once the eligible queue empties. The dispatcher offers free slots to running denoise stages in launch order before admitting another tape. Pools check their log-specific `.local-grant` and `.grant` files every two seconds while work is queued. Grants can grow a pool within the configured limits. They never interrupt a running channel. Restart the dispatcher and its children together at the next planned stop to load these changes. Each launch uses new grants and rechecks existing receipts.

Each scheduled denoise stage with remote work may send one extra channel ahead. The uploaded channel waits in private Genus scratch under the SSH heartbeat until a compute permit is available. The first result bytes release the permit so the next render can overlap the download. Uploads and downloads share `--genus-transfers` (default two). The detailed dashboard shows queued copies, wait times and average MB/s during streamed transfers. Census copies through SCP report occupancy and waits only. These rates measure the application stream and include archive overhead.

After a scheduled 05b render, the worker checks the entire tape before removing any intermediate WAV. It verifies the shared map, original WAVs, denoised WAVs, crosstalk WAVs and rendered WAVs against the selected receipts. It writes `jobs/<tape>/restoration-cleanup.json` before removing only the stage 03 and 04 working WAVs. Keep the receipts, originals and stage 05b audio. The mission scheduler recognizes retired inputs only with matching evidence and a complete 05b generation. If rendering needs to run again, missing inputs must be rebuilt. Interrupted cleanup can leave extra WAVs for finalization. Standalone commands retain their existing cleanup policy.

For a tape with PCM16 size S, reserve S for missing originals, 1.5 S plus 2 GiB for scratch and metadata, and 2.1 S per overlapping float generation. Use the larger unfinished count from stages 03 through 05b or stages 07b through delivery. A fresh tape therefore needs room for three float generations at peak. Existing WAVs count against actual free space until removed. Unfinished generations receive no partial credit. Held files reduce actual measured free space. Alignment, original IRIG surveys and Genus tone censuses can run with just the scratch allowance (1.5 S plus 2 GiB). Writers get first claim on full reservations. Where space permits, the scheduler also protects downstream capacity for started survey tapes before speculative ingest. A concurrent audio writer must fit the full reservation, which includes the survey allowance once. The queue shows worker, concurrency and lookahead limits before disk shortages. Recompute on each dispatch and keep all stage-specific filesystem and path checks. Measurements can temporarily count an in-flight write against free space and its reservation. The conservative result can postpone a new ingest. Archive and verified cleanup remain eligible to release space.

## Recovery and monitoring

Press **Ctrl+C once in the mission runner** to stop launching stages and assigning new channels. Each local and Genus worker finishes its current channel, including verification and publication. A prefetched denoise upload waiting for a Genus compute slot does not start processing. The dispatcher records partially finished stages as interrupted. Repeat the mission command to verify completed channels and resume the rest. A stage that finishes its last channel can still complete normally. Tape-wide operations such as archive copies and batched transcription can still take time to finish. The dispatcher and stage processes must have started with this version for channel draining to work.

A second Ctrl+C terminates the supervised process trees. Uncommitted channels may need to rerun. On Windows a kill-on-close Job contains each subprocess and its pools. The worker waits for assignment before starting. SSH sessions use private channel scratch and a lifetime signal. Disconnection ends the remote process group, with a two-minute timeout for lost renewals. Census runs additionally lock shared remote staging and check hashes before reuse. Explicit SSH connection loss triggers a local retry and ten-minute remote cooldown. Verification failures retain their review gates. Never manually delete locks or partial evidence to force a restart.

Stage status lives at `_processing/<mission>/jobs/<tape>/stages/<stage>.json`. Each invocation has a separate file under `jobs/<tape>/logs`. The atomic `mission.json` contains the current queue, progress, resource reservations, history and events. The scheduler owns the existing mission lock. Standalone tape jobs check that lock as well as their own. Shared settings, catalogs and workbook replacement use short writer locks. ASR recovery is scoped to the selected tape. Summary publication skips tapes under archive verification or already journaled. If a workbook remains locked, close it and run `uv run python scripts/30-track/one_tape.py master-catalog`.

## Reproducible scheduling example

Run `uv run python -m pytest -q -s tests/test_rolling_queue.py` for the deterministic simulation and supervised subprocess fixtures. These examples use synthetic time units, two initial denoise jobs, one GPU and six local and six remote processing slots.

| Time | Starts | Local | Genus | GPU |
| ---: | --- | ---: | ---: | ---: |
| 0 | T1 denoise and T3 transcription | 6 | 6 | 1 |
| 2 | T5 transcription | 6 | 6 | 1 |
| 6 | T5 transcription complete | 6 | 6 | 0 |
| 8 | T1 crosstalk | 6 | 6 | 0 |
| 13 | T2 denoise and T4 ingest | 6 | 6 | 0 |
| 14 | T4 ingest complete | 6 | 6 | 0 |
| 16 | T2 crosstalk | 6 | 6 | 0 |
| 20 | T6 mapping and T3 rows | 6 | 6 | 0 |
| 22 | T6 delivery | 6 | 6 | 0 |
| 23 | T4 survey | 3 | 6 | 0 |
| 25 | T4 survey complete | 2 | 0 | 0 |
| 27 | Complete | 0 | 0 | 0 |

The test tries another admission at each event and verifies that no further eligible job fits. A separate real-process test makes T1 wait for T2's crosstalk marker and makes T3 fail. Both independent tapes must finish. Another drains and resumes at different worker limits. The stage suite also exercises a real denoise process pool with synthetic PCM.
