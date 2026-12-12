# Portable 30-track processing records

## Migration plan and retention audit

The historical Apollo 15 selection covers 38 deliveries, an image-only tape and a duplicate feed. Use its tape folders as the unit of publication. Leave historical files intact. Keep the incoming ZIP in originals, named WAVs and timed text in final, and selected processing records in metadata. F: or a worker SSD holds reproducible audio generations. D: stages metadata for copying to O:.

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

## Local production commands

Run from the checkout. Use a separate work root per mission. The local runner does not dispatch to Genus, start a server, invoke a channel-identification model or remove files after delivery. Use the existing cluster tools only for their documented historical workflows.

```powershell
$tool = 'scripts/30-track/one_tape.py'
$work = 'F:/Apollo_7_30-Track'
$incoming = 'M:/stephen/Hansen Drive - Delivered Dec 10th 2026'
$zip = "$incoming/Hansen-Audio-A7_T121.zip"
$meta = 'D:/30-track-processing-metadata'
uv run python $tool ingest --zip $zip --records "$incoming/Hansen-Transcripts-A7.zip" --work $work
uv run python $tool align --tape A7_T121 --work $work
```

These two commands can reuse a pre-existing Hansen ingest and stage-02 report. The original ingest and alignment CLIs also accept --metadata-root. Supply --records repeatedly for source ZIPs containing exact tape folders or tape-prefixed names. Reuse the same set when resuming. Do not infer an assignment for ambiguous images. The ZIP parser supports indexed mono 8 kHz PCM16 Hansen-Audio-<tape>.zip recordings, e.g. A7_T121, GT8_T42 or G8_T42. The 2026 delivery's indexed layout is required. The historical HANSEN G8.zip contains multiple reels and a different fragment convention. Separate source preparation is required for that collection.

After checking storage and qualifying the recording setup, a complete job with prepared references can use the following form. These are example paths, not existing Apollo 7 timing or assignment decisions.

```powershell
$refs = 'MISSION_DATA/7/catalog'
uv run python $tool run --zip $zip --work $work --metadata-root $meta `
    --records "$incoming/Hansen-Transcripts-A7.zip" --maps "$refs/maps" `
    --calibration "$refs/range-zero.json" --sg-reference "$refs/sg" --prior "$refs/A7_T121-prior.json"
```

The runner uses a local tape lock. Repeat the command to resume. Alternatively use denoise, crosstalk, flutter, transcribe, timing, retime, mapping or deliver with --tape and --work for the desired step. A hold exits with code 2. Resolve the missing inputs and rerun just the affected step and its dependents. Earlier completed records stay available. Do not reuse a work root across different editions of the same tape.

* Ingest verifies WAV hashes. Restore the same original ZIP to regenerate lost working WAVs. Alignment can then reapply saved offsets to these originals independently of original file paths or mtimes. A review or duplicate-feed decision stops processing.
* Denoise creates local frequency hints with the original cleanup blocks and runs the frozen normalized v2 writer with all numbered channels. The delivered residual thresholds are diagnostic. There is no old canary or cluster inventory requirement. Never point the runner at historical work roots.
* Crosstalk requires the denoised donor set for the tape. It measures repeat windows in the target and tracks both donor paths. Reuse the selected direction and windows only with the recorded audio hashes and measured shifts. Refit subtraction against the actual WAVs.
* Flutter starts a one-tape local census and follow-up when there is no selected map. --qualification may supply a completed matching analysis directory. The single-tape job records the archive partition statistics, requires complete decisions, rejects leakage and failed sufficiently sampled partitions, and permits sparse held-out events. Only qualified support enters the shared map. Stage 05b always uses completed 04 outputs.
* Transcribe requires the stage-06 model environment. Only a continuous, checksum-verified and aligned set of chunks is consolidated. The transcript JSON stores local frames, the canonical origin, model settings and segment/word records. Retime uses this file directly. Journal comparisons specific to Apollo 15 are omitted on other missions.
* Timing accepts a selected --solution directory (plan.json, curve.json and timing_map.npz), optionally with --anchors and --timecode directories. Otherwise provide either or both of the timing references below. A tape without reliable anchors retains tape-relative results. A time solution without measured stagger stays held until timing is repeated with --head-rows pointing to the measured head_rows.json from stage 07. Never invent a universal stagger. Retime checks the map and channel origins, applies the saved row knots and places text on the same clock.
* Mapping accepts --maps pointing to a folder of <tape>.json shared-v2 per-tape maps, plus an optional --label Markdown file. A missing track is represented explicitly by a null true_channel. Alternatively --assessments accepts an evidence bundle for a recorder confirmed to use the same layout as the v2 solver. It has tape, layout (reverse-30-irig01-annotation30-odd-early), model, tracks (the 30 track-sheet rows keyed by number, with label, sheet and position), evidence (stage-10 evidence including transcript and content hashes), assessments (parsed channel answers keyed by delivered number) and optional irig. The solver combines the answers with measured rows and carrier evidence, fits one tape and stores confidence. Do not apply that layout to an unqualified recorder.
* Deliver defaults to the work root's final directory. --final overrides it. Check the per-tape key, PCM checksums and transcript receipts before archiving. A changed finishing method can use a new final directory and a fresh copy of the upstream metadata, excluding the previous delivery's channels.tsv and normalization receipts. Never modify a delivered edition in place.

### Mission references

Use --calibration with a JSON record containing mission (e.g. Apollo_07), source and range_zero_s (seconds from Jan 1 UTC of the mission year). This starts IRIG decoding across the delivered channels. An independently verified launch epoch is required. A ZIP timestamp is unusable.

--sg-reference points to a prepared 07a reference.npz and its manifest.json with status complete, mission, source, reference_sha256, edition and segments including any offset priors. --prior points to a JSON record with tape, source, get_at_zero_s and rate for the text search window only. The fit uses actual matched SG content. The runner loads the preserved SG fitter in a private module with the selected transcripts and mission priors. It retains the selected anchors and uses the hybrid fit when supported. A prepared joint solution can be supplied explicitly with --solution. A change to a selected reference requires a separate staging edition. No reference from Apollo 15 is selected implicitly.

### Verification and archival

For a completed tape only, use the following explicit transfer. It verifies the original ZIP, final PCM, timed text and ZIP member hashes. A different pre-existing file is a conflict. No source or scratch files are deleted.

```powershell
uv run python $tool archive --zip $zip --work $work --metadata-root $meta --archive-root O:/30-track-audio
```

This writes <mission>_30-Track/originals/<source ZIP>, final/<tape>.zip and metadata/<mission>/{README.md,tapes.tsv,shared,tapes}. Copying or independently moving the mission metadata folder is sufficient for inspection. Writes to the historical Apollo 15 staging and archive locations are refused. Recheck the durable copy before reclaiming scratch. Keep any held tape's audio until delivery is verified.

For offline reading, import tape_metadata after the usual scripts bootstrap. Tape(root, id).flutter() returns the plan path, plan and validated memory-mapped shared array. timing() returns the plan and input seconds, output seconds and recorded speed arrays. direction(channel) reads the selected direction. final_channel_key.load_tape_map(id, mission_folder/'tapes') reads the saved mapping. These also read the rescue where the respective records exist. Historical outputs without the required source hashes and measured rows are for inspection. They do not establish a new production source binding.
