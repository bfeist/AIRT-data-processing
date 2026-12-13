# Fresh-session prompt

Continue the Apollo 7 A7_T121 Hansen 30-track pilot in F:\_repos\AIRT-data-processing. Read AGENTS.md, scripts/30-track/README.md, docs/28_2026-12-12_A7_T121_pilot.md and the relevant stage guides first. Inspect the existing uncommitted work and preserve it. Other work in this checkout and the A7_T119 job is unrelated. Preserve Apollo 15, the frozen denoise runtime, selected metadata and approved audio. Use uv run python and LF endings.

Reprocess T121 through the new IRIG-first flow. Verify and reuse compatible completed stages. The source is M:\stephen\Hansen Drive - Delivered Dec 10th 2026\Hansen-Audio-A7_T121.zip and Hansen-Transcripts-A7.zip alongside it. Work on F:\Apollo_7_30-Track, retain permanent metadata in F:\30-track-processing-metadata and archive only verified delivery to O:\30-track-audio. Use D: only for serialized overflow. Keep the independent Rich dashboard visible in Windows Terminal. Check whether it is already running before opening another. Start fresh performance sampling for this session. The old job sampler has a stop-sampling flag and historical logs that must be preserved.

Use this PowerShell setup from the repo root. Run each command individually and validate its result before the next one. Stop a command sequence on any nonzero exit, diagnose, fix and resume autonomously.

```powershell
$tool = 'scripts/30-track/one_tape.py'
$work = 'F:/Apollo_7_30-Track'
$meta = 'F:/30-track-processing-metadata'
$tape = 'A7_T121'
$incoming = 'M:/stephen/Hansen Drive - Delivered Dec 10th 2026'
$zip = "$incoming/Hansen-Audio-$tape.zip"
$records = "$incoming/Hansen-Transcripts-A7.zip"
$job = "$work/jobs/$tape"
$common = @('--tape', $tape, '--work', $work, '--metadata-root', $meta)
# Only if the independent monitor is absent
wt.exe -w new new-tab -d "$PWD" --title A7_T121 uv run python scripts/30-track/dashboard.py --work $work

uv run python $tool ingest --zip $zip --records $records --work $work --metadata-root $meta
uv run python $tool align @common
uv run python $tool irig-scan @common
uv run python $tool denoise @common --workers 6 --backend numba
uv run python $tool crosstalk @common --workers 6
uv run python $tool irig-render @common --workers 6
uv run python $tool irig @common
uv run python $tool transcribe @common
uv run python $tool timing @common --calibration MISSION_DATA/7/catalog/range-zero.json
```

The original hashes, stage-02 reuse and 29 v2 outputs passed verification. Reuse the completed hints and denoise receipts. Check $job/audit03.json and qualification.json. CH02 deserves listening review for residual 1,380 Hz. No stage 04 or later audio has been produced. Use the pilot audit script in the job directory as an extra check for 04 and 05. Verify that its assumptions match the current receipts.

The owner's updated timing rules take priority over the historical Apollo 15 guide. Start with delivered CH30, then CH01, CH02, CH03, CH29 and CH28, skipping absent channels. Probe the first 30 minutes, verify promising tracks in full and reserve blind full-length searches for the fallback pass. Continue through all others only until a valid track is found. Stop on continuous coverage. For partial coverage check available neighbors up to two channels either side for drift. Reuse verified surveys. Do not use the original helper scan_irig.py, which predates the new search policy. CH01 is absent and CH30 carries IRIG-B despite its VOICE filename. CH29 and CH28 have no strict frames. The new CLI search must actually run and select the original CH30 evidence. Investigate inconsistent results.

IRIG tapes have a distinct correction path. Never use blind tone-based deflutter on this tape. Do not schedule a new Genus census. The earlier census and scratch irig_maps and irig_synced trials are superseded. Only use the frame-anchored v2 map under irig_frame_maps_v2. Validate it against the original survey and the current implementation. See ../apollo_audio_processing/processing_scripts/deflutter.py and the new scripts/30-track/irig_motion.py. If a changed solution is needed, preserve the earlier artifacts in place and use a new edition. Check the complete stage-04 donor set, fixed removal directions, true local fractional delays, main-utterance preservation and bypass integrity. Render one common map after crosstalk. Preserve acquisition offsets.

The map must change duration. The 11,150 accepted markers span exactly 12,660 IRIG seconds. Correct the 146.254 uncoded seconds using the nearest measured minute's average rate at each respective end. Expected duration is 12,804.153737 seconds, about 102,433,229 samples per channel. Check each rendered WAV, hash, map binding, finite levels, duration, audio quality, interchannel timing and a new full decode of the restored clock. Evaluate the intervals where the 5% rate bound limited carrier correction. Verify GET against the original clock and NASA range zero. Stage 07 must retain identity speed for the synchronized output, with no second speed correction. Head-row shifts remain necessary.

Run GPU transcription and forced word alignment, verify chunk continuity, receipts, word times and complete coverage. Investigate measured head rows and actual channel identities using the photographed HR2 sheet, speech, IRIG, row transitions and prior Apollo 15 mapping experience. A reversal alone is insufficient. Investigate skips, bleed and mixed tracks including CH06 and CH25. Never invent mission evidence. Proceed through 07b, normalization, final verification and archive only with sufficient evidence. If truly blocked, retain synchronized audio and transcripts, identify exact missing evidence and finish independent work.

Use Genus where compatible, monitor jobs through completion, report meaningful progress, and keep the dashboard accurate. Measure stage wall time, throughput, worker/CPU/GPU utilization, I/O, storage, ETA errors, bottlenecks and opportunities for multi-tape overlap. Update the interim pilot report in docs/ with results, tests, fixes, dependencies and the production recommendation. Do not stop merely because a stage is slow.
