# Pipeline overview

For new Hansen ZIPs, [start the 30-track pipeline and dashboard](../scripts/30-track/README.md). See [portable records](27_portable_tape_metadata.md) for reference formats. The [Apollo 7 storage report](33_apollo7_storage_verification.md) covers migration, tested commands and holds. One-tape jobs and dashboard state live under `F:/30-track-processing-metadata/_processing/<mission>`. Back up that working state with the portable mission records. The audio workspace holds WAV generations and final deliverables. The stage defaults below describe the historical Apollo 15 archive.

`D:` means `D:/Apollo_15_30-Track`, `F:` means `F:/Apollo_15_30-Track`, and `P:`
means `F:/Apollo_15_data/processing`. Run any script with
`uv run python scripts/run.py <script> ...`. Per-stage storage, including the
path-bound evidence kept in the checkout, is in [data locations](21_2026-11-26_data_locations.md).

## Apollo 11 and 13 after Hansen

Both missions already have restored 30-track audio. Finish the new Hansen tapes first. Then consider a separate pilot for each mission. Keep these legacy editions out of the Hansen backlog and preserve them as listening references.

The [Apollo 11 archive](../MISSION_DATA/11/README.md#30-track-audio) and [Apollo 13 archive](../MISSION_DATA/13/README.md#30-track-audio) have different source ZIP layouts. Before building an importer, check whether the existing original WAVs can be traced to the delivery and preserve the channel start times needed for stage 02. The Hansen ZIP reader assumes a different delivery format.

Start with **denoising**. Compare the manual denoise with stage 03 on matched excerpts from the same original recording, before flutter correction or other downstream processing. Include quiet speech, overlapping voices and noise-only intervals. Match duration and playback gain. Listen for lost words and processing artifacts as well as residual noise. If the new denoise clearly improves speech, check the full restoration against that mission’s legacy result before deciding on a mission-wide rerun.

## Hansen one-tape run order

`run` and `resume` check the original WAVs for IRIG immediately after registration. A verified waveform tape follows 02 → 03 → 04 → shared 05 waveform correction → independent IRIG verification and identity-rate GET → 06 transcription → 07b measured row placement and timestamp export → delivery. No SG or transcript timing inputs are needed. See [routing, evidence and holds](../scripts/30-track/README.md#irig-first-routing).

## Historical Apollo 15 run order

```
audio_inventory (catalogs, NARA downloads)
      │
      ▼
SG:   01_sg-internetarchive ──► 02_sg-transcript ──► 03_sg-internetarchive-respeed ──┐
      01_sg-nara (independent of IA) ───────────────────────────────────────────────┤ retimed SG set
                                  │                                                  │
                                  └──► flight_plan (documents)                       │
                                                                                     ▼
30-track: 01 ► 02 ► 03 ► 04 ► 05 ► 05a ► 05b ► 06 ──────────────────────────────► 07a ► 07b ► 08
                                                │                                  fit   apply  deliver
                                                └──► 07i (time-code tapes) ─────────────────┘
Independent: video/dvds (dvd_transcribe.py); 09_irig (standalone search); 10_channelid
```

**07a is the link between the pipelines.** It uses the retimed SG set as its
timing basis: the IA reels placed on GET by `MISSION_DATA/15/catalog/sg_drift`, the NARA tapes
respeeded from IRIG-B, and the transcripts of both. 07a checks that set first
and stops, naming the missing inputs, if it is absent.

## 30-track (`scripts/30-track/`)

| Stage | Input → output | Stored in | Audio format |
| ----- | -------------- | --------- | ------------ |
| 01 ingest | delivered fragments → one WAV per track | `D:orig_concatenated` | 8 kHz, 16-bit PCM |
| 02 alignment | originals → capture offsets per WAV | `F:deflutter_alignment` | (reports) |
| 03 denoise ([guide](07_2026-11-15_denoise_cluster.md)) | originals → hum-subtracted tracks | `D:denoised` | 8 kHz, 32-bit float |
| 04 crosstalk ([guide](06_2026-11-13_crosstalk_stage.md)) | 03 tracks → weaker repeats removed | `D:crosstalk_removed` | 8 kHz, 32-bit float |
| 05, 05a ([census](10_2026-11-15_deflutter_detection.md), [qualification](13_2026-11-17_deflutter_qualification.md)) | originals → one tape map per tape | `F:deflutter_detection_census`, `D:deflutter_maps` | (maps) |
| 05b ([guide](08_2026-11-15_shared_deflutter.md)) | 04 tracks + map → defluttered tracks | `D:defluttered_shared` | 8 kHz, 32-bit float |
| 06 transcribe ([runbook](15_2026-11-22_transcription_runbook.md)) | 05b tracks → timing transcript | `D:timing_transcripts` | reads 05b; ASR at 16 kHz internally |
| 07a SG retime fit ([guide](20_2026-11-25_sg_retime_30track.md)) | 06 transcript + retimed SG set → one plan per tape | `D:stage_evidence/retiming` | (plans) |
| 07i time-code retime ([guide](22_2026-11-26_irig_timecode_retime.md)) | 05b time-code track (+ 07a anchors for the hybrid) → one plan per time-code tape | `D:stage_evidence/retiming/irig` | (plans) |
| 07b retime | 05b tracks + 06 transcript + 07i plan, else 07a plan → `retimed.wav`, `timed_transcript.tsv`, `transcript_times.tsv` ([transcript GET check](24_2026-11-27_transcript_times.md)) | `D:retimed` | 8 kHz, 32-bit float |
| 07c/08 final delivery ([guide](05_2026-11-13_speech_normalization.md)) | 07b tracks → residual hum reduction, speech presence EQ and constant speech gain → named delivery WAVs and timed transcripts | `F:final` | **8 kHz, 16-bit PCM, TPDF dither** |
| 09 IRIG | originals CH01–CH04 → IRIG decodes | `D:irig_search` | (reports) |
| 10 channel ID ([guide](25_2026-11-29_channel_identification.md)) | 06 transcripts + GLM + time code + 07a head rows → per-tape channel maps and final WAV lookup | `D:channel_id/shared-v2`, `F:final/tape_channel_key.tsv` | (maps, labels) |

The conversion to the delivery format happens only in **08**. It resamples any
input that isn't at 8 kHz, applies one constant gain with a -1 dBFS peak
ceiling, and dithers to 16 bits.

## Space-to-ground (`scripts/sg-audio/`)

Use the [shared SG workflow](../scripts/sg-audio/README.md) for every mission. Stage 05 runs after the playback schedule is assembled and before the website transcript is published. Repeat it whenever the schedule, speech evidence or transcript changes.

| Stage | Input → output | Stored in | Audio format |
| ----- | -------------- | --------- | ------------ |
| 01_sg-internetarchive | IA reels → reel inventory, timing transcript | `P:sg/timing_transcripts` | input 48 kHz, 24-bit stereo |
| 01_sg-nara ([guide](19_2026-11-24_nara_flight_tapes.md)) | NARA MP3s → IRIG maps, respeed to GET, transcript | `P:sg_nara/{irig,maps,align,respeed,retimed_transcripts}` | MP3 44.1 kHz → 44.1 kHz, 24-bit |
| 02_sg-transcript ([guide](16_2026-11-23_mission_data_ingestion.md)) | journals, 1971 transcripts, IA transcript → mission transcripts, SG anchors | `MISSION_DATA/15/`, `.local/mission_data/` | (text) |
| 03_sg-internetarchive-respeed | 02 anchors → first-pass drift maps → [live-only refit with 30-track matches](apollo15_sg_export.md#refitting-the-source-wavs) → WAVs | `MISSION_DATA/15/catalog/{sg_drift,sg_refit}/`, `P:sg/respeed`, `.local/airt15/sg-refit/` | IA 48 kHz stereo, NARA 44.1 kHz mix, 24-bit |
| 04_sg-retimed-delivery | Retimed recordings → reel and segment manifests | Mission audio delivery folders | TSV, Markdown |
| 05_sg-transcript-alignment | Editorial events, playback schedule and matched speech → aligned transcript and timing audit | Mission export and local audit directory | TSV or website index |

## Documents, video and inventory

| Pipeline | Input → output | Stored in | Audio format |
| -------- | -------------- | --------- | ------------ |
| flight_plan ([guide](17_2026-11-23_flight_plan_ingestion.md)) | 02_sg-transcript snapshots, flight-plan PDFs → flight plan, TOC, indexes | `MISSION_DATA/15/{flight_plan,indexes}`, `MISSION_DATA/15/A15_TOC.*` | (documents) |
| video/dvds | Spacecraft Films MP4s → timing transcript | `P:dvd` | MP4 audio streams; ASR at 16 kHz |
| audio_inventory ([guide](18_2026-11-24_audio_inventory.md)) | JSC index, IA and NARA catalogs → which audio is held where; NARA downloads | `.local/mission_data/audio_inventory/` | (catalogs) |

All transcription entry points (`06_transcribe.py`, `sg_transcribe.py`,
`nara_retimed_transcribe.py`, `dvd_transcribe.py`) run the shared engine in
`scripts/00_common/` (`transcribe_cli`, `transcribe_run`, `mission_asr`,
`mission_align`). Each keeps its own store.

**Code layout rules.**
- Every script is registered in `scripts/layout.json`. `run.py` and `_bootstrap.py` put every
  registered folder on `sys.path`, so modules import by name.
- `scripts/30-track/_bootstrap.py` and `scripts/sg-audio/_bootstrap.py` forward direct runs.
- Many sources are hash-bound: the frozen denoise runtime (`03_denoise/runtime/`, see
  `source_manifest.json`), the `sg_*.py` edition code and modules that hash themselves.
  Move them byte-identically, and adapt saved paths in `script_relocation.py`,
  `stage_storage.py` or `archive_storage.py` instead of editing them.

Stage numbers changed on 2026-11-26: 06a became 06, 06c became 07a, 06b became
07b, 07 became 08 and 08_irig became 09_irig. `scripts/script_relocation.py`
(`RENAMED`) records every old → new script path.
