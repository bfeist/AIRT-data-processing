# Rebuild Apollo 15 space-to-ground MP3s

The entry point is [scripts/airt15/sg_media.py](../scripts/airt15/sg_media.py). Run it from the data-processing repository root. It stages whole recordings and a separate GET playback schedule. The browser follows the schedule to restore pauses, place delayed calls and select CAPCOM fallback. The MP3s themselves still contain the original broadcast sequence.

## Build and verify

To refresh only the website index from the current catalog, run
`uv run python scripts/airt15/sg_media.py --index-only`. This writes
`../AiRT2/public/15/indexes/sgAudio.json` without accessing media. Use
`--public` to override the mission directory or add `--check` to verify the copy.
The full build also exports this index.

```powershell
uv run python scripts/airt15/sg_media.py
uv run python scripts/airt15/sg_media.py --check
uv run python -m pytest scripts/airt15/test_sg_media.py -q
```

To verify an existing delivery without rewriting it, run only the last two commands. For an editorial change, update the reviewed catalog, run all three commands and inspect the manifest diff. Unchanged encodes can be reused. The normal build requires no replay search, GPU or language model.

The staging destination is `N:/Projects/Apollo/media.apolloinrealtime.org/A15/SG_audio`. The 14 December 2026 delivery has 60 MP3s and 430 scheduled segments, including 113 replay segments. These counts describe that edit and may change. The exporter also writes [encodes.json](../MISSION_DATA/15/catalog/sg_web/encodes.json) and [manifest.json](../MISSION_DATA/15/catalog/sg_web/manifest.json) in the repository. Media upload and website deployment are separate.

## Inputs

- Install the project environment with `uv`. Put FFmpeg with `libmp3lame` and ffprobe on PATH. Allow about 20 GB of local scratch space for the PCM cache and temporary WAV during a fresh build. Replay scans require additional space.
- The default `--audio` directory is `N:/Projects/Apollo/Mission Data/Apollo 15/Audio`. The exporter reads `internet_archive_retimed/manifest.tsv` and `nara_retimed/manifest.tsv`, selecting rows with a GET start. It reads the retimed IA WAVs and NARA mixed WAVs under their tape folders. IA 583 is superseded by time-coded NARA. The schedule also needs `nara_retimed/segments.tsv`.
- Three additional original WAVs for IA 586, 597 and 600 come from `Internet Archive` under the audio directory. [sg_late.py](../scripts/airt15/sg_late.py) checks their source hashes on preparation and applies the saved [late drift maps](../MISSION_DATA/15/catalog/sg_web/late_maps.json). The exporter calls this helper automatically.
- The default `--ranges` file is `../AiRT2/public/15/MOCRviz/data/tape_ranges.csv`. Stage [Mission Control media](../scripts/airt15/README.md#mission-control-export) first. The schedule references CH15 and CH14 files in the sibling `MOCR_audio` directory without copying them into SG.
- `--media` points to the **SG_audio directory itself**. Supply the same overrides to build and check. An alternate media directory still uses the repository catalog and local cache. Use a separate checkout for an isolated trial.

## What the scripts do

1. [sg_media.py](../scripts/airt15/sg_media.py) prepares 8 kHz mono signed 16-bit PCM under `.local/airt15/sg`. It measures power in quarter-second blocks and sets one gain per reel, targeting −17 dBFS at the 99th percentile with gain limited to −12 through +18 dB. FFmpeg applies a latency-compensated limiter at 0.84 and encodes 16 kbps constant-bitrate MP3 with LAME.
2. The exporter decodes each new encode, checks its format and length, then copies it through a temporary file and verifies SHA-256 before replacement. Local `.receipt` files record filename, duration, gain and hash. The catalog combines them in `encodes.json`.
3. [sg_timeline.py](../scripts/airt15/sg_timeline.py) resolves the [reviewed web catalog](../MISSION_DATA/15/catalog/sg_web/), [IA timing maps](../MISSION_DATA/15/catalog/sg_drift/sg_drift_maps.json), [NARA voice offsets](../MISSION_DATA/15/catalog/nara_voice/nara_voice_offsets.json) and MOCR ranges into one non-overlapping schedule. The exporter writes the catalog manifest and website index.
4. `--check` hashes and fully decodes the cataloged MP3s, rebuilds the schedule in memory, checks source bounds including referenced MOCR file lengths, and compares both manifests byte for byte. It verifies the staged delivery against the catalog. It does not compare every original WAV with its cached PCM or establish transcript accuracy.

## Aligning the website transcript

The Apollo 15 exporter runs [shared SG stage 05](../scripts/sg-audio/README.md) automatically. After changing the soundtrack schedule, regenerate the transcript from the data-processing root.

```powershell
uv run python scripts/run.py export_sg.py D:/Apollo_15_30-Track/final ../AiRT2/public/15/indexes/utteranceData.csv --timing-audit .local/airt15/programme.tsv
uv run python -m pytest tests/test_sg_onsets.py scripts/airt15/test_sg_media.py tests/test_sg_match.py -q
```

The historical transcript and journal supply the words and source times. The earlier exporter used the median of accepted channel and NARA checks, retaining source times for unmatched lines. Its four-word matcher missed short calls. A reel's correct speed or IRIG time code also cannot tell us when a delayed voice entered the public feed.

[export_sg.py](../scripts/sg-audio/02_sg-transcript/export_sg.py) converts the existing `.local/mission_data/sg/{sg_anchors,nara_transcript_check}.tsv` to reel observations. [sg_onsets.py](../scripts/sg-audio/05_sg-transcript-alignment/sg_onsets.py) checks the baseline against the scheduled programme using these observations, the final tape key and aligned HR1 segment tables, and `.local/airt15/sg/pause-scan/runs.csv` from [sg_scan_report.py](../scripts/airt15/sg_scan_report.py). Reuse the scan for schedule-only changes. Regenerate the spectral matches and report when the underlying reels or CAPCOM recordings change.

- Direct evidence uses the original IA onset after the reel's speed correction and the scheduled cut, or a voice-corrected NARA onset in an active IRIG interval.
- For a Mission Control onset, at least three channels on the same tape must agree within half a second. A local CAPCOM waveform match supplies the offset to the SG file. Only portions actually played contribute. This measures when the listener hears the voice and can differ from transmission GET.
- One- and two-word calls need at least four channels and a nearby different line with a consistent shift. Ambiguous matches and unsupported changes that would cross a stationary neighbor are withheld. Two corroborated long lines with the same minute error can establish a short bracket for intervening lines.
- The optional audit records the source stamp, earlier export baseline, candidate time, reel, channel count, direct evidence flag and selected whole second. A blank selection retains the baseline. A candidate with zero channels and no direct match is a bracket estimate. The opening countdown remains separately keyed. Audio, clock maps, printed records and editorial wording are unchanged.

## Editing and cache behavior

| File in `MISSION_DATA/15/catalog/sg_web` | Time basis and purpose |
|---|---|
| `edits.tsv` | Original IA seconds. Omit a passage, use a numbered timing segment such as `s2`, or place its beginning at a stated GET. |
| `edges.tsv` | Usable boundaries in retimed file seconds. |
| `replays.tsv` | Retimed MP3 start and end seconds plus the original transmission GET in seconds. Split at removed pauses when the offset changes. |
| `manifest.json` | Generated playback rows. At GET t, seek to `offset + t - start` while `start <= t < end`. |

PCM reuse depends on file timestamps. Encode reuse depends on a current receipt and a matching staged hash. A changed encoder setting alone does not invalidate receipts. For a clean rebuild after code changes, a source swap with preserved timestamps or a change of input roots, use a fresh checkout or set aside the existing cache before building. Keep the original masters and reviewed catalog intact. A source hash failure on a late reel calls for checking the source and map pairing.

## Optional replay research

[sg_replay.py](../scripts/airt15/sg_replay.py) searches known passages with eight-second windows. [sg_scan.py](../scripts/airt15/sg_scan.py) searches with two-second windows every half second on CUDA. [sg_scan_report.py](../scripts/airt15/sg_scan_report.py) groups matches and flags differences against the current manifest. [sg_replay_audit.py](../scripts/airt15/sg_replay_audit.py) estimates timing sensitivity from archived evidence. These scripts use their own default data paths. The exporter's command-line overrides do not propagate to them.

Review candidates against speech, TEC and PAO before editing the TSVs. A controller recording can contain the same delayed broadcast. Generated proposals do not automatically replace the reviewed cuts. See the [replay audit](apollo15_sg_replay_audit.md), [T510105 investigation](apollo15_T510105_investigation.md) and [website handoff](apollo15_sg_website_prompt.md).
