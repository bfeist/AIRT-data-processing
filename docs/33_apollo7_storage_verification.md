# Apollo 7 storage and resume verification

For normal processing use the [one-tape guide](../scripts/30-track/README.md). These checks ran from the repository root on the Windows station on 2026-12-12.

## Inventory and recovery

The pilot started with 638 files under `F:/Apollo_7_30-Track`. It ended with only the 145 original and restored WAVs. All relative names, file sizes, modification times and SHA-256 hashes matched the pre-migration inventory. No audio was moved. The four surviving directories contained the following files.

| Directory | T119 WAVs | T121 WAVs | Bytes | Non-audio files removed |
| --- | ---: | ---: | ---: | ---: |
| orig_concatenated | 29 | 29 | 32,601,961,994 | 4 |
| denoised | 0 | 29 | 12,051,650,292 | 61 |
| crosstalk_removed | 0 | 29 | 12,051,650,988 | 64 |
| defluttered_shared | 0 | 29 | 11,882,256,884 | 29 |
| Total | 29 | 116 | 68,587,520,158 | 158 |

The other top-level folders were removed after verification. Their file counts were catalog 58, census 71, checkpoints 29, deflutter_alignment 2, hints 58, irig_frame_maps_v2 5, irig_waveform_v3 4, irig-survey 29, jobs 73 and retiming 6.

The 493 relocated files totaled 872,801,218 bytes before deduplication.

- 431 working files went under `F:/30-track-processing-metadata/_processing/Apollo_07`. Working receipts use `receipts/<generation>/<tape>`. Jobs use `jobs/<tape>`. Superseded analysis and logs use `history`. The dashboard reads the current status there under jobs. Its two entries were T119 ingest and T121 corrected IRIG verification. Neither tape has a final delivery.
- 29 original surveys matched the copies in `Apollo_07/tapes/A7_T121/irig/original` byte for byte. The portable mission tree holds selected records, shared references and tape indexes. Neither Apollo 7 metadata tree contains WAV files. The 17 historical WAVs in `Apollo_15/shared` were left alone.
- 30 development files went to `F:/30-track-development/Apollo_07/pilot`. Three source photographs went to `MISSION_DATA/7/sources/A7_T121`. No experimental selection was published.
- Under the metadata root, `_migration/Apollo_07-files.json` records source, destination, size and hash at transfer. `Apollo_07-audio-before.json` records WAV identities. The first transfer encountered a Windows path length limit. Working verification directories now use 20-character prefixes with full hashes checked in `identity.json`. The original working seed and waveform plans are retained under `_migration/original_plans`. The active plans bind the portable survey and updated seed hash. Stage 04 resolves the moved catalog by tape and channel and verifies the original hashes. Historical paths in receipts document earlier runs.

Back up the source ZIP, the metadata root and mission source records. Keep the working receipts and audio together for fast resume. When rebuilding from scratch, use a separate workspace and a copy of the portable mission records. Working paths, frame checkpoints and review receipts can be machine-specific. Four-byte PEAK dates preserve file hashes when libsndfile recreates an otherwise identical float WAV. No selected recording is patched. Unverified evidence or a conflicting selection stops the job.

Legacy stage readers temporarily require known adjacent receipts. The runner collects those files on success or a handled failure. Frozen denoise uses temporary `.denoise-staging` on the audio volume for same-volume publication. After a hard stop resume on the same roots before reclaiming anything. A completed local final keeps WAVs, timed TSVs and the channel key. Archive explicitly after review. The archive includes delivery receipts and selected mission records. The pilot did not publish to O: or change the incoming ZIP.

## Checks and limits

Both normal commands below stopped at the requested timing boundary. They verified registration, v2 denoise, crosstalk and corrected audio for all 29 available channels, reusing the existing WAVs and the selected waveform map. Every target had the same complete 29-channel donor inventory. Three channels had selected crosstalk directions. No blind census, tone planning, transcript matching, transcript anchors or space-to-ground fit was needed. Dispatch tests instrument the job calls on both clock routes.

A separate clean temporary metadata store had no source transcripts, existing timing solution or corrected decode. It independently decoded CH30, accepted 11,614 frames and rejected 125 label mismatches. The rate error was −0.000116 ppm and the 99th percentile placement residual was 0.071455 ms. Stage 07 had identity rate and the same GET at tape zero, 927826.10005 seconds. All 29 corrected stage 05b WAVs appeared in the stage 06 inventory, totaling 103.14 channel-hours.

The CH16 common-speech interval from 2500 to 2540 seconds measured a median lag of 1.3775 seconds against four channels. The production exporter placed all four synthetic segment and word boundaries at source time minus that local shift plus GET, within 0.11 ms. This is a local head-row test. It cannot identify an echo or supply whole-tape placement. Full ASR, 07b, channel assignment and delivery were not run on T121. Reviewed head rows and assignments remain outstanding.

The isolated small ZIP test exercised CLI ingest, measured registration reuse, denoise, interrupted crosstalk recovery, a fixture shared map, missing WAV regeneration, repeat resume, clean workspace replay and changed-audio rejection. It deliberately held at ASR. Other tests cover retiming, delivery, archive replay, offline dashboard discovery, no IRIG, partial coverage, clock discontinuities and missing range zero. The remote worker and a physical power failure were not exercised.

The targeted suite passed 152 tests and 87 subtests. After the live resume, 490 of the 493 migration destinations still matched the transfer hashes. The two rebound plans have byte-identical backups. The remaining change was the T121 dashboard heartbeat, which tracks the latest run.

## Audit commands

The migration commands are specific to the original pilot inventory. Do not use them as general cleanup commands. The second apply returned “Already migrated. No changes.”

```powershell
uv run python research/migrate_apollo7_processing.py plan
uv run python research/migrate_apollo7_processing.py apply
uv run python research/migrate_apollo7_processing.py rebind
uv run python scripts/30-track/one_tape.py irig-plan A7_T121
uv run python scripts/30-track/one_tape.py run A7_T121 --workers 6 --through timing
uv run python scripts/30-track/one_tape.py resume A7_T121 --workers 6 --through timing
uv run python research/migrate_apollo7_processing.py apply
uv run python research/migrate_apollo7_processing.py verify
uv run python scripts/30-track/dashboard.py --once
uv run python scripts/30-track/06_transcribe/06_transcribe.py inventory --tape A7_T121 --tape-root F:/Apollo_7_30-Track --review-root F:/30-track-processing-metadata/_processing/Apollo_07/receipts/defluttered_shared
uv run python research/verify_t121_route.py
uv run python research/check_t121_timestamps.py
uv run python -m pytest -q tests/test_one_tape_irig.py tests/test_irig_timing.py tests/test_irig_search.py tests/test_irig_waveform.py tests/test_tape_metadata.py tests/test_30_track_dashboard.py tests/test_pipeline.py tests/test_script_layout.py tests/test_hansen_zip.py tests/test_head_rows.py tests/test_timed_transcript.py tests/test_shared_tape.py tests/test_crosstalk_stage.py tests/test_final_delivery.py tests/test_timing_transcribe.py tests/test_channelid.py --tb=short
```
