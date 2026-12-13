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
uv run python scripts/30-track/one_tape.py mission 7 --backend numba --workers 6 --genus-workers 6
```

6. Start the mission, then open the [dashboard](rolling_dashboard.md) in a separate Windows Terminal with `.\30-track-dashboard.cmd`. Close any older monitor to avoid confusing the two displays.

```powershell
uv run python scripts/30-track/one_tape.py mission 7 --execute --backend numba --workers 6 --genus-workers 6
```

Repeat the execution command after a restart. The worker limits may change. A completed run exits zero. Remaining failures, dependencies and review holds produce a nonzero exit and a list of reasons. If only unavailable resources remain, restore capacity or connectivity and repeat the command. Use the [single-tape recovery commands](../scripts/30-track/README.md) after the mission releases its lock. The historical Apollo 15 release is available only for planning.

## Parking held tapes

The rolling queue keeps active processing and metadata on F. When a registered tape
stops for review, the queue can move its original and intermediate working WAVs
to `D:/30-track-parking/<tape>/`. This frees space for other tapes. The queue
leaves deliveries, active references, unregistered audio, checkpoints and
unrecognized files in place. Missing inputs, ordinary resource waits and
failed workers do not trigger parking. An unresolved alignment eligible for
another recovery attempt gets that attempt first. Use `--no-parking` to
disable new transfers for a run. Existing parked tapes stay held.

One parking job consumes one heavy disk slot. Parking and restore share an
exclusive lock across missions. Keep unrelated D workloads separate. The
transfer reads or writes one file at a time, checks source SHA-256 and reads
back the destination before removing any source WAVs. The destination must
have room for the transfer plus 64 GiB. No transfer scratch is placed on C.
The striped array is temporary storage. Retain the incoming ZIPs and archive.

The local transfer record lives under
`F:/30-track-processing-metadata/_processing/<mission>/parking/<tape>.json`.
Keep it with the working metadata. A parked tape stays out of ingest and
processing until explicitly restored. When ready to address the hold, wait
for the mission to release its lock, then restore the tape and repeat the
normal mission command. For example, for a parked A7_T100 run

```powershell
uv run python scripts/30-track/tape_parking.py restore A7_T100
```

The restore verifies the F copies before clearing their D counterparts.
Repeat the same command after an interrupted restore. The next mission run
resumes interrupted parking automatically. A conflicting file or checksum
failure stops the transfer for inspection. Keep the transfer record and both
copies until the conflict is resolved.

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

A missing original clock promotes outstanding companion surveys, prioritizing assigned recorders and then estimated overlap. Pause the recipient until there is a promising native reference or all relevant surveys have resolved. A positive survey lets both restorations advance. Before fitting, wait for relevant pending surveys and independent native verification, transcripts and measured rows. Multiple validated references can contribute to a fit. Missing or held sources remain explicit. Two missing clocks never wait on one another. A derived clock cannot lend authority. If no fit is usable, the existing timing path can use configured external evidence or retain tape-relative work.

**Leave `--select-companion` off.** Validation of an experimental fit does not qualify it for release. The [pilot report](39_companion_queue.md) describes the failed independent test and the `--sg-reference` and `--prior` options. Review unresolved timing after restoration. Conflicting IRIG chains still stop at survey.

## Admission and priorities

`mission_queue.py` supervises stage subprocesses and polls for exits at roughly 150 ms intervals. It rechecks evidence on completion, redistributes released capacity and publishes the queue approximately every 1.5 seconds. A single dispatcher reserves the minimum for every stage that fits, then shares spare slots across the newly admitted parallel stages. Running pools retain their assignments until stage exit. Slots can therefore be idle during serial setup, channel tails, transfer and verification. Tape-level CPU assignments count DSP workers. File copying, checksums, GPU preparation and light coordination have separate limits and still consume host CPU.

Space-releasing work takes priority under storage pressure, followed by requested surveys, promising native references, existing work and catalog order. Continuous eligibility advances a waiting operation one priority tier per hour, up to discovery priority. A job waiting for one pool does not stop allocation on other pools.

| Option | Default | Scope |
| --- | ---: | --- |
| `--workers` | 1 | Mission local processing slots, use 6 on Proprius |
| `--genus-workers` | off | Mission Genus processing slots, up to 6 |
| `--max-active-tapes` | 6 | Distinct active tapes. Legacy `--jobs` sets this cap. |
| `--max-ingests` | 1 | ZIP extractions, plus one independent archive lane |
| `--ingest-lookahead` | 3 | Speculative tapes ahead of denoise. Discovery can take priority. |
| `--min-free-gib` | 64 | Working-drive safety floor |
| `--disk-operations` | 3 | Heavy generation writers, census, matching, ingest and archive work |
| `--transcriptions` | 1 | GPU sessions. Check VRAM headroom before increasing. |
| `--hgx-requests` | 2 | Simultaneous model requests |
| `--genus-transfers` | 2 | Concurrent SSH upload and download leases |

The defaults target the 16-core Proprius host with about 126 GiB RAM and one 24 GiB RTX 4090. With a simultaneous tone census and denoise sharing six remote slots on one tape, the allocator aims for two and four respectively. If only one parallel stage is eligible, it may take the whole available pool.

For a tape with PCM16 size S, reserve S for any missing originals, 2.1 S per unfinished float generation, 1.5 S for metadata, scratch and transfer buffers, plus 2 GiB. Unfinished generations receive no partial credit. Held files reduce actual measured free space. One reservation covers both concurrent stages of a tape. Recompute on each dispatch and keep all stage-specific filesystem and path checks. Measurements can temporarily count an in-flight write against free space and its reservation. The conservative result can postpone a new ingest. Archive and verified cleanup remain eligible to release space.

## Recovery and monitoring

Press **Ctrl+C once in the new runner** to stop admitting work and drain active stages. This can take hours. A second Ctrl+C terminates the supervised process trees. Uncommitted channels may need to rerun. On Windows a kill-on-close Job contains each subprocess and its pools. The worker waits for assignment before starting. SSH sessions use private channel scratch and a lifetime signal. Disconnection ends the remote process group, with a two-minute timeout for lost renewals. Census runs additionally lock shared remote staging and check hashes before reuse. Explicit SSH connection loss triggers a local retry and ten-minute remote cooldown. Verification failures retain their review gates. Never manually delete locks or partial evidence to force a restart.

Stage status lives at `_processing/<mission>/jobs/<tape>/stages/<stage>.json`. Each invocation has a separate file under `jobs/<tape>/logs`. The atomic `mission.json` contains the current queue, progress, resource reservations, history and events. The scheduler owns the existing mission lock. Standalone tape jobs check that lock as well as their own. Shared settings, catalogs and workbook replacement use short writer locks. ASR recovery is scoped to the selected tape. Summary publication skips tapes under archive verification or already journaled. If a workbook remains locked, close it and run `uv run python scripts/30-track/one_tape.py master-catalog`.

## Reproducible scheduling example

Run `uv run python -m pytest -q -s tests/test_rolling_queue.py` for the deterministic simulation and supervised subprocess fixtures. These examples use synthetic time units, two initial denoise jobs, one GPU and six local and six remote processing slots.

| Time | Starts | Local | Genus | GPU |
| ---: | --- | ---: | ---: | ---: |
| 0 | T1 and T2 denoise, T3 transcription, T4 ingest and T6 identification | 6 | 6 | 1 |
| 1 | T4 ingest complete, survey waiting for CPU | 6 | 6 | 1 |
| 2 | T5 transcription, T4 survey and T3 rows | 6 | 6 | 1 |
| 3 | T6 delivery and T2 crosstalk while T1 is still denoising | 6 | 6 | 1 |
| 4 | T4 survey complete | 5 | 6 | 1 |
| 5 | T3 rows complete | 4 | 6 | 1 |
| 6 | T5 transcription complete | 4 | 6 | 0 |
| 7 | T2 crosstalk complete | 3 | 5 | 0 |
| 8 | T1 crosstalk | 6 | 6 | 0 |
| 13 | Complete | 0 | 0 | 0 |

The test tries another admission at each event and verifies that no further eligible job fits. A separate real-process test makes T1 wait for T2's crosstalk marker and makes T3 fail. Both independent tapes must finish. Another drains and resumes at different worker limits. The stage suite also exercises a real denoise process pool with synthetic PCM.
