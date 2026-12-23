# Portable 30-track processing records

Start with the [30-track pipeline and dashboard quickstart](../scripts/30-track/README.md) for a supervised pilot or a complete tape with prepared references.

## What to keep for a Hansen tape

Use `F:/30-track-processing-metadata/<mission>/tapes/<tape>/` as the permanent record. Mission-wide references live in the missionâ€™s `shared/` folder. Back up the whole metadata root while jobs are idle. The sibling `_processing/<mission>/` holds path-dependent job state, catalogs, ASR chunks, evidence, plans, checkpoints and working receipts. Keep it for resume. Only the portable mission folder goes into the mission metadata archive. Keep the source ZIP, mission records and processing code as well.

The audio workspace holds original, denoised, crosstalk-removed, corrected and retimed WAVs as stages complete. Final delivery adds timed TSVs and the channel key. During a run, legacy processors can temporarily see adjacent receipts. Frozen denoise stages partial audio on the output volume for atomic publication. After a hard stop, resume against the same roots to recover these files. Never sweep directories by extension. See [Apollo 7 storage verification](33_apollo7_storage_verification.md) for the exact pilot inventory and recovery limits.

- `irig/original/` holds original survey records, including negative results. Older surveys are imported byte for byte after the WAV identity and frame list pass validation.
- `irig/verified/<review hash>/` holds the corrected decode and verification measurements even if GET is unresolved.
- `flutter/` holds the selected shared map. `timing/` holds the selected GET solution and, when available, the measured head rows. The selected per-channel records live under `channels/`.
- T121â€™s `audits/` holds the completed pilot qualification and audit reports. Keep waveform benchmarks, prototype maps and isolated replay outputs outside both production roots. A test selection must never replace the production selection.

## Space and restart checks

The one-tape commands use the same layout for individual stages and full runs. Supply `--work` and `--metadata-root` together for an independent edition. The default final folder is `<work>/final`. Choose a separate destination for a `--final` override. Keep incoming, metadata, work, development and archive stores separate. The dashboard can read a disconnected job from `--metadata-root` alone.

Preflight groups paths by filesystem. It uses uncompressed ZIP members and known silent gaps or existing originals, budgets float WAVs for missing channels, and adds temporary space for concurrent renders. A WAV with its receipt can reduce the estimate. Stages still verify inputs, receipts and hashes before reuse. The check estimates free space at startup. Simultaneous jobs can consume it later. Genus checks staging space again before uploading originals.

After a hard stop, leave the checkpoint WAV, receipts, marker and lock files in place. Resume the same tape. The operating system releases the writer lock when the process exits. The frozen writer verifies the committed prefix and truncates uncommitted data. The last active tape releases the shared denoise marker. Preserve a conflicting receipt for review. Use `--through flutter` to inspect restoration before continuing through timing and transcription.

The optional `--irig-diagnostics` listening pair and its manifest live in `<development-root>/<mission>/irig_diagnostics_v3/<tape>`. The default is `30-track-development` next to the metadata root. Plans and verification evidence remain in metadata. Keep other research audio and experiments in development as well. See the [fixture recovery and Genus checks](35_storage_recovery_verification.md).

## Migration plan and retention audit

The historical Apollo 15 selection covers 38 deliveries, an image-only tape and a duplicate feed. Use its tape folders as the unit of publication. Leave historical files intact. Keep the incoming ZIP in originals, named WAVs and timed text in final, and selected processing records in metadata. F: or a worker SSD holds reproducible audio generations. F:/30-track-processing-metadata holds the selected records for copying to O:.

| Stage | Scratch and dependencies to replace | Permanent records and consumers |
| --- | --- | --- |
| 01 | concatenated audio, local ZIP path | original names, frame counts, checksums, fragment order and supplied records. Use to verify regenerated inputs |
| 02 | method and source keyed caches | capture measurements and decisions including reuse and holds. Apply offsets to acquisition starts in 04 and 05 |
| 03 | mission inventory, canary, v1 frequency hints, float output, checkpoints | v2 settings, gain, quality, source and output identities. Regenerate hints locally |
| 04 | scans, worker receipts, historical reviews and float WAVs | fixed direction, selected donor windows, measured paths and application receipt. Reuse only with matching clocks and audio |
| 05 through 05b | census, qualification, plans for rejected candidates, renders | one selected plan, evidence, selection, binary map and channel receipts. Validate map and source identities on replay |
| 06 | ASR chunks and sessions | transcript settings and consolidated tape-relative text where available. Final word and segment times belong with delivery |
| 07a, 07i, 09 | candidate fits, detector caches, path-bound references | selected plan, curve, NPZ, anchors and decodes. Keep mission calibration and overlap decisions in shared |
| 07b | retimed float channels | measured row intervals, stagger and application receipts. Reapply to the same tape and flutter map |
| 10 | prompts, model caches and competing assignments | selected map, labels, uncertainty and source names for 08 |
| 08 | render workspace | channel lookup, audio checksums, normalization and transcript checks with final files |

The rescue lacks explicit unadjusted capture results, complete original hashes, and a uniform per-tape applied head-row record. Retain these for new jobs. Historical listening bundles, frozen executables and unrelated DVD/PAO ASR trees are unnecessary for routine tape publication. Keep mission editorial sources under MISSION_DATA and copy only selected reference records into shared. Missing absolute timing is a hold. Never infer GET from filenames or another mission's calibration.

## Hansen intake and monitoring

Use 01_hansen_zip.py for Hansen ZIPs. The other two stage 01 tools serve older workflows. 01a_concatenate.py joins already extracted fragments and 01b_zip_originals.py archives assembled tapes. The original command names remain available through scripts/run.py.

For a directory-only inspection, choose a new report filename for each scan.

```powershell
$incoming = 'M:/stephen/Hansen Drive - Delivered Dec 10th 2026'
uv run python scripts/30-track/01_ingest/01_hansen_zip.py $incoming --report reports/hansen-scan.tsv
```

The scan lists replacement requests before extraction. The ingest command below streams the WAVs into one channel file per track. A positive clock gap receives exactly 8,000 zero samples per missing second. A missing prefix needs a matching clock from a peer channel. Different channel endpoints alone do not establish a missing final fragment. Unknown durations, duplicate indices, overlapping clocks and corrupt members require review. The ZIP and received fragments retain their original identities. The working ingest.json and portable tapes/<tape>/hansen-replacements.tsv record each gap and its half-open frame interval. Send the expected member name or the bounding member names and clock range to Hansen. Ingest a replacement into a separate edition to preserve prior results.

Double-click 30-track-dashboard.cmd in the checkout or run the following in another terminal.

```powershell
uv run python scripts/30-track/dashboard.py
```

The monitor discovers `_processing/<mission>/jobs` on each refresh using the same metadata root as the runner. Override with `--metadata-root`. Repeat `--work` to filter for specific audio roots or inspect legacy worker directories. Repeat --cluster with the path to each independent stage 03 or 05 coordinator status.json to show busy workers and limits by host. Avoid adding the same census twice. Use --once for a snapshot. Ctrl+C exits the display without interrupting processing.

The latest one_tape.py stage for each tape writes a heartbeat in jobs/<tape>/status.json every five seconds. The monitor marks silent jobs stale after 45 seconds. Rates use channels, census blocks or ASR channel-hours per wall hour. ETA covers the displayed stage and appears after measurable progress. An external cluster starts measuring when attached. Local jobs count as one runner each. The dashboard does not schedule jobs. The stage summary counts jobs. Delivery comes from O:/30-track-audio/<mission>_30-Track/final/<tape>/ (override with --archive-root). The monitor checks channel keys and WAVs every 30 seconds and also recognizes historical ZIPs. It shows unknown when storage is offline. Full payload verification remains part of archiving. The tracked counts refer to monitored tapes and archived totals cover all missions. Replacement counts include published records only.

## Local production commands

Run one of these commands from the checkout. The second resumes the first.

```powershell
uv run python scripts/30-track/one_tape.py run A7_T121
uv run python scripts/30-track/one_tape.py resume A7_T121
uv run python scripts/30-track/one_tape.py mapping A7_T121 --workers 6
uv run python scripts/30-track/one_tape.py deliver A7_T121 --workers 6
uv run python scripts/30-track/one_tape.py catalog A7_T121
```

Delivery automatically refreshes the [mission workbook, tape summaries and channel key](../scripts/30-track/README.md#mission-catalog). The catalog command rebuilds them from portable delivery records without audio processing.

Use a separate pair of work and metadata roots for a new edition. A hold exits with code 2 and identifies missing or inconsistent evidence. Restore the needed inputs and resume. For a clean replay, supply the same Hansen ZIP, portable selection and mission references. Keep old working receipts with their original audio workspace if switching machines. The indexed Hansen layout is required. Supply additional source documents with `--records` when needed. A source transcript is optional on the verified IRIG route.

* Ingest verifies WAV hashes. Restore the same original ZIP to regenerate lost working WAVs. Alignment can then reapply saved offsets to these originals independently of original file paths or mtimes. A review or duplicate-feed decision stops processing.
* Denoise creates local frequency hints with the original cleanup blocks and runs the frozen normalized v2 writer with all numbered channels. The delivered residual thresholds are diagnostic. There is no old canary or cluster inventory requirement. Never point the runner at historical work roots.
* Crosstalk requires the denoised donor set for the tape. It measures repeat windows in the target and tracks both donor paths. Reuse the selected direction and windows only with the recorded audio hashes and measured shifts. Refit subtraction against the actual WAVs.
* When neither usable IRIG nor a selected map is available, flutter starts a local census and follow-up. --qualification may supply a completed matching analysis directory. The single-tape job records the archive partition statistics, requires complete decisions, rejects leakage and failed sufficiently sampled partitions, and permits sparse held-out events. Only qualified support enters the shared map. Stage 05b always uses completed 04 outputs.
* Transcribe requires the stage-06 model environment. Only a continuous, checksum-verified and aligned set of chunks is consolidated. The transcript JSON stores local frames, the canonical origin, model settings and segment/word records. Retime uses this file directly. Journal comparisons specific to Apollo 15 are omitted on other missions.
* Timing accepts a selected --solution directory (plan.json, curve.json and timing_map.npz), optionally with --anchors and --timecode directories. Otherwise provide either or both of the timing references below. A tape without reliable anchors retains tape-relative results. A time solution without measured stagger stays held until timing is repeated with --head-rows pointing to the measured head_rows.json from stage 07. Never invent a universal stagger. Retime checks the map and channel origins, applies the saved row knots and places text on the same clock.
* Automatic mapping follows 07b. The mapping command runs it separately. It verifies existing selections or uses a reviewed catalog map first. Otherwise supply a qualified catalog track sheet and the project HGX configuration. See [stage 10 inputs and reuse](38_hansen_channel_identification.md).
* Mapping accepts --maps pointing to a folder of <tape>.json shared-v2 per-tape maps, plus an optional --label Markdown file. A missing track is represented explicitly by a null true_channel. Alternatively --assessments accepts an evidence bundle for a recorder confirmed to use the same layout as the v2 solver. It has tape, layout (reverse-30-irig01-annotation30-odd-early), model, tracks (the 30 track-sheet rows keyed by number, with label, sheet and position), evidence (stage-10 evidence including transcript and content hashes), assessments (parsed channel answers keyed by delivered number) and optional irig. The solver combines the answers with measured rows and carrier evidence, fits one tape and stores confidence. Do not apply that layout to an unqualified recorder.
* Deliver defaults to the work root's final directory. --final overrides it. Check the per-tape key, PCM checksums and transcript receipts before archiving. A changed finishing method can use a new final directory and a fresh copy of the upstream metadata, excluding the previous delivery's channels.tsv and normalization receipts. Never modify a delivered edition in place.

### Mission references

Use --calibration with a JSON record containing mission (e.g. Apollo_07), source and range_zero_s (seconds from Jan 1 UTC of the mission year). This starts IRIG decoding across the delivered channels. An independently verified launch epoch is required. A ZIP timestamp is unusable.

--sg-reference points to a prepared 07a reference.npz and its manifest.json with status complete, mission, source, reference_sha256, edition and segments including any offset priors. --prior points to a JSON record with tape, source, get_at_zero_s and rate for the text search window only. The fit uses actual matched SG content. The runner loads the preserved SG fitter in a private module with the selected transcripts and mission priors. It retains the selected anchors and uses the hybrid fit when supported. A prepared joint solution can be supplied explicitly with --solution. A change to a selected reference requires a separate staging edition. No reference from Apollo 15 is selected implicitly.

### Verification and archival

Standard production runs finish with archival and cleanup. Use `--local-only` on each run, resume or delivery to retain local audio for review. For a completed local tape, the following command performs only the remaining publication, verification and cleanup steps.

```powershell
uv run python scripts/30-track/one_tape.py finalize A7_T121
```

Use `archive` for a copy that leaves the local files in place. Both commands verify the source ZIP, final PCM and timed text. A different file at a selected destination is a conflict. The owner transfers originals from M: to O: separately in bulk. The receipt fields `original` and `original_sha256` identify the incoming source. They do not indicate that a copy exists on O:. For new Apollo deliveries, production keeps the working tape directory at `D:/<mission>_30-Track/final/<tape>/` and writes an uncompressed ZIP at `O:/30-track-audio/<mission>_30-Track/final/<tape>.zip`. Each ZIP contains the tape directory, channel WAVs, timed transcripts, delivery receipts, channel key and summary. Keep the D: finals separate from disposable RAID scratch. Portable metadata stays under `metadata/<mission>/{README.md,tapes.tsv,shared,tapes}` on O:. Each tape's `archive.json` binds content by SHA-256 and `final_zip.json` records the stored member inventory for resume checks. Receipts also remain under the tape metadata folder in delivery/. Existing loose archives without a ZIP marker are still readable. The mission workbook and both TSVs are regenerated from tapes with archive receipts. Historical Apollo 15 remains protected.

Before cleanup, the runner rereads each published delivery file and the portable records, verifies the published catalog and saves the archive hashes and storage roots in `_processing/<mission>/jobs/<tape>/cleanup.json`. It checks all candidate files before deleting any. Only matching concatenated working WAVs, denoised, crosstalk, corrected and retimed WAVs and delivered WAVs, TSVs and summary are reclaimed. The incoming ZIP, local metadata, mission indexes and unrecognized files stay in place. If cleanup stops partway through, repeat the same command. The journal lets the runner verify the same archive and finish cleanup without rendering missing audio.

For offline reading, import tape_metadata after the usual scripts bootstrap. Tape(root, id).flutter() returns the plan path, plan and validated memory-mapped shared array. timing() returns the plan and input seconds, output seconds and recorded speed arrays. direction(channel) reads the selected direction. final_channel_key.load_tape_map(id, mission_folder/'tapes') reads the saved mapping. These also read the rescue where the respective records exist. Historical outputs without the required source hashes and measured rows are for inspection. They do not establish a new production source binding.
