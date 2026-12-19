# Apollo 15 T510105 timing investigation

**Corrected delivery · 15 December 2026.** The T510105 controller recordings ran up to 154.6 seconds late. The correction is applied to the audio, waveforms and transcript clocks. Keep the NARA 649 schedule and the T510107 clock unchanged. The old trial and measurements below refer to the original stage-08 masters.

## Delivery and verification

- The [shared table](../MISSION_DATA/15/catalog/T510105_tail.tsv) carries the original canonical time, its equivalent old output time and the delay. The two time axes are linear here. The last CH19 anchor uses the two seconds centered on T510107 file second 839. CH18 independently corroborates the change through the end. In the last 18 seconds of the overlap, CH19 delay grows from 153.72 to 154.59 s. This confirms the local rate change on another recorder.
- [tail105.py](../scripts/airt15/tail105.py) reads the frozen plan receipts. On all 30 channels it leaves samples through GET 246:06:54.969 unchanged, respects the existing 07b origins and uses one inverse map with a 96-tap sinc interpolator. The final two seconds ease back to normal speed. The remaining quiet tail is copied intact, translated by 1,237,128 samples. Median level drops on all 27 mapped tracks after the programme. Keep the original stage-08 WAVs under `D:/Apollo_15_30-Track/final`. Their corrected counterparts live under `D:/Apollo_15_30-Track/corrected/A15_T510105`.
- Switch the 26 common tracks at 247:47:15. CH14 retains the last programme through 247:47:48 because T510107 lacks that channel. CH18 decodes of both staged MP3s agree to 0.113 s at the switch and within 0.14 s at four probes from 5 s before to 28 s after. Four later T510107 CH15 matches to 649 at 16050–16066 s are within 0.013 s. The 2 s FD outlier at GET 891029.046 resolves with longer context. At 10 s the corrected near-zero match scores 0.593 at +0.54 s versus 0.171 at −18.74 s.
- Run `uv run python research/check_105_delivery.py` with the trial tables below. Sequential FFmpeg decodes of the staged T510105 MP3s gave worst absolute residuals of **0.1875 s** for the 26 withheld 649 windows, **0.200 s** for 167 other-loop tests against 107 and **0.150 s** for 20 final CH18 windows. See `.local/airt15/sg-105-tail/delivered.tsv`. These measure agreement with the references, including their uncertainty.
- Regenerate using `uv run python scripts/airt15/tail105.py` then `uv run python scripts/airt15/archive105.py` for transcript companions, followed by the [web export](../scripts/airt15/README.md#mission-control-export). The final ZIP contains each WAV and the six companion files with their historical names. The stage-07b receipt describes the input to normalization. The normalization receipt records the corrected output hash, frame count and table. Word and segment clocks use the same correction, with original source seconds retained. Transcript matches are recomputed because the old errors exceeded the 90 s search window.
- N: staging changed 27 MP3s, 27 waveforms, 27 channel transcripts, the transcript ZIP and seven activity chunks. All 89 files were read back against SHA-256 and the 27 range changes checked in AiRT2. The previous media are under `N:/Projects/Apollo/.T510105-20261215/before`. The [Apollo 15 processing records](mission_exports.md#processing-records) include `T510105 delivery records.zip` for the checksums and index snapshots and `SG timing and review.zip` for the trial tables. The fresh 649 and 650 scan removed all 27 T510105 discrepancies over 10 s. The original evidence is in `SG pause scans.zip` under `sg/pause-scan/original-105/`. [Restore the scans](apollo15_sg_export.md#restoring-the-timing-evidence) before running the local checks below.

## Archive on O:

The revised [A15_T510105.zip](O:/30-track-audio/Apollo_15_30-Track/final/A15_T510105.zip) is 22,481,048,795 bytes. All 210 original member names are retained. Each WAV was checked against its decoded PCM SHA-256, all companion hashes were checked, and the final directory was read back after replacement. The previous 22,437,192,074-byte archive is under `revisions/T510105-20261215/A15_T510105.before.zip` beside the final folder. Use `archive105.py --zip <new-path>` to package another copy without overwriting a delivery.

Two channels needed extra peak headroom after interpolation. The affected portion of physical CH21 and CH23 (mapped CH12 and CH10) received gains of 0.997779 and 0.993874 with 50 ms transitions. This keeps all tracks within the stage-08 ceiling tolerance. The time map is identical. Both web pairs were re-encoded and verified. The archive and web audio use the same PCM. In the corrected portion each CAPCOM headset now matches eight timed TEC calls, with median signed differences of +0.031 s on CH15 and +0.051 s on CH14.

## T510107 competing copies

Physical CH18 supplies mapped CH15. Stage 04 recorded zero applied seconds and the initial 07b shift is zero. Comparing 250 ms windows within the delivered channel, band-passed 380–3200 Hz, with later versions 1.175–1.5 s away produced 149 correlations above 0.65 from file seconds 405 to 808. Median delay was +1.338625 s and the later signal was 3.98 dB quieter. Near seconds 446, 466, 516, 531, 568 and 776 the strongest pairs had a quieter second occurrence by 4.4–7.0 dB. Keep the earlier voice. The repeat continues after the switch and needs a separate crosstalk review (SG-107-ECHO).

## Shared timing trial, 15 December

Run `uv run python research/sg_105_tail.py` from the repository root with the original pause scan, local 649 PCM, AiRT2 tape ranges, delivery WAVs and F: timing archive. It writes diagnostic tables to `.local/airt15/sg-105-tail/`. This is a timing calculation only. No media was rendered or replaced.

The archived plan digests match the per-channel delivery receipts and the timing map and curve hashes match each plan. The output start offsets agree with the published ranges. Delivered CH18 and CH19 supply mapped CH15 and CH14 respectively on T510105. Their final audio already includes stage 07b, with late-tape shifts of 0 and 1.381625 input seconds respectively. Invert the shared timing map directly on the real-time row. Do not shift the delivered waveforms twice.

T510105's text events contain only NARA 647 and 648. The last position on the combined curve is the journal anchor at canonical 55699.292 s. After it, output advances at a constant 0.941025 s per input second. Direct CH15 measurements against 649 go from −0.53 s at GET 246:04:35.611 to +0.79 s at 246:09:40.611, +2.34 s at 246:13:20.111 and +10.72 s at 246:25:32.611. At 247:04:57.111 the match maps back to canonical 59617.298 s and plays 63.64 s late. This progression crosses many calls and continues across multiple loops in the tape overlap.

The trial subtracts a single piecewise cubic (PCHIP) delay from the published map in canonical tape time. It holds the map unchanged for the first 150 s after the anchor, then uses 30 s bin medians from CH15 against 649 and mapped CH19 against T510107. The trial ends at canonical 62409.534 s, about corrected GET 247:47:15.351, where the offset is 152.97 s. Its minimum rate of 0.884 needs a physical check. The last 1,329 s of input beyond that point remain untested. Never extrapolate this trial to the end or feed it back as independent timing evidence.

| NARA 649 file seconds withheld from CH15 fit | Test windows on both headsets | Delivered delay (s) | Largest absolute trial residual (s) |
| --- | ---: | ---: | ---: |
| 11075–11096 | 6 | 26.62–26.84 | 0.18 |
| 12716–12754 | 8 | 63.64–64.27 | 0.14 |
| 14673–14704 | 4 | 124.04–124.44 | 0.11 |
| 15013–15026 | 8 | 141.12–141.49 | 0.19 |

These are correlated two-second windows, selected using the earlier scan. Adjacent calls can contribute to the fit. The 26 windows represent four groups, not 26 independent checks. See `649.tsv` for every probe, including weak matches. The timing experiment uses the IRIG interval in the current SG manifest. It does not establish the absolute accuracy of any individual word.

- **T510107 overlap.** In `overlap.tsv`, 167 in-range checks on mapped CH18, 20, 21 and 22 are within 0.21 s of the next tape. Five of 23 CH15 checks disagree by 1.33–1.49 s. The direct T510107 match for 649 second 15017.5 is +1.18 s while 15015.5 and 15022 are −0.15 s. Competing peaks about 1.33 s apart require copy identification. The early 107 audio does not support switching at its nominal start. New cross-tape matches cluster from about 420 s into 107. Do not infer silence from rejected matches.
- **T510106 flight director.** The separate HR2 recording (web CH50) against HR1 CH7 gives 302 qualifying test windows in `fd.tsv`. Median absolute difference falls from 98.92 to 0.41 s, with 95th percentile 1.18 s. There are 115 checks inside the longest 925 s gap between knots. The two tapes share SG timing evidence. This measures relative agreement. Retain the −18.73 s outlier at GET 891029.046. A denser check found the best lag at 86.77 s there, bracketed by 106.65 and 106.72 s at GET 891027 and 891030. A weaker 106.70 s match at the outlier suggests an ambiguous window.

## Reproduce the clearest example

The technical air-to-ground transcript (TEC) places “Go ahead, Karl” at 247:04:56. In the staged media under `N:/Projects/Apollo/media.apolloinrealtime.org/A15`, listen from a couple of seconds before each of these file offsets.

| File | Approximate file second | Scheduled GET |
|---|---:|---:|
| `SG_audio/A15_SG_649-AAA.mp3` | 12,718 | 247:04:55.611 |
| `MOCR_audio/T510105/A15_T510105_CH15.mp3` | 57,742 | 247:04:55.6 |
| `MOCR_audio/T510105/A15_T510105_CH14.mp3` | 57,742 | 247:04:55.6 |

NARA 649 uses the IRIG clock with the saved 0.683 s voice adjustment. Here its scheduled GET in seconds is file time + 876777.611. The two T510105 ranges start at 831753.567607 with zero file offset. The positive differences below mean the same audio plays **late on T510105**.

## Original evidence across the tape

These are samples from the short-window scan of SG against the delivered controller WAVs. The scan groups nearby matches and reports a median offset per run. The decimals identify the measurements. They do not establish millisecond accuracy.

| NARA 649 file second | SG GET | CH14 late (s) | CH15 late (s) |
|---:|---:|---:|---:|
| 11077 | 246:37:34.611 | 26.639 | 26.614 |
| 11900 | 246:51:17.611 | — | 45.964 |
| 12718 | 247:04:55.611 | 64.064 | 64.001 |
| 14675 | 247:37:32.611 | 124.689 | 124.589 |
| 14720.5 | 247:38:18.111 | 126.427 | 126.327 |

The CH14 run near 12718 starts half a second later than CH15. A dash means no qualifying run at that point. I separately decoded the staged MP3s and matched spectral changes at 11077, 12718 and 14675. Both channels reproduce the approximate 27, 64 and 124 second delays. The discrepancy is present before browser playback and before MP3 encoding. Both channels share a tape clock, so their agreement alone cannot establish absolute time.

The delay grows by roughly 100 seconds over 3,644 seconds of SG. A fixed shift would leave substantial error. The growing difference is consistent with a rate problem. No PAO replay has been established as its cause.

## Original hypothesis

The saved `sg_text_audio_pspline` plan has one placement segment. Its last positive-weight position is a journal anchor at input second 55699.292, GET 246:04:34. The input lasts 63738.464625 seconds. That leaves about 2 h 14 min of **input tape time** after the last position. The last positive-weight NARA text and audio positions are earlier still, at GET seconds 860790.698 and 860782.263.

[Curve.get and Curve.rate](../scripts/30-track/07_retime/sg_curve.py) hold the endpoint rate beyond the last anchor. Check whether that extrapolation follows the actual late tape motion. The plan's 600-second support interval ends at input second 56299.292, which includes a margin around the last anchor. It is not another observation. The archived rate review flag is empty.

## Original investigation steps

1. Inspect `plan.json`, `curve.json`, `timing_map.npz` and `anchors/events.tsv` under `F:/30-track-processing-metadata/Apollo_15/tapes/A15_T510105/timing`. Compare the last accepted positions with rejected or absent NARA 649 matches. Check the map actually applied to the final WAVs, stage 07b head-row placement and the exported tape ranges.
2. Reproduce the matches below. Compare directly with T510105 in the overlap. The scanner combines ranges and CH15 on T510107 begins at GET 247:33:46.851. Check that tape separately where usable. Do not attribute every late 649 match to T510105. In particular, the 649 match at file second 20458.5 falls beyond its coverage.
3. Trace the calls back through the saved map to canonical tape time. Gather independent checks before and after 246:04:34 from other channels, continuous NARA speech, TEC or journal times and any retained rate evidence. Screen out PAO copies, repeated music and cuts. Locate the first divergence and distinguish a smoothly changing rate from a splice or range error.
4. If a rate correction is supported, test a single shared tape curve in a separate working area. Preserve stage 02 offsets, measured head rows and all existing masters. Hold out several calls and report signed residuals before and after across the supported region, the tail and the handoff. Check other channels for regressions before proposing replacement media.

## Recreate the scan evidence

With the [SG build inputs and PCM cache](apollo15_sg_export.md), CUDA, the default AiRT2 tape ranges and `D:/Apollo_15_30-Track/final` available, run from the repository root.

```powershell
uv run python scripts/airt15/sg_scan.py --reel 649
uv run python scripts/airt15/sg_scan_report.py
Import-Csv .local/airt15/sg/pause-scan/review.csv | Where-Object source -eq '255-PAOa-649-AAA'
```

The scan reuses completed results. The report covers every cached reel. Inspect `runs.csv` for smaller differences and `255-PAOa-649-AAA.tsv` for individual windows. The review filter requires at least four seconds of scheduled overlap and an absolute difference above ten seconds, so its first row cannot date the onset.

See the [30-track fit](20_2026-11-25_sg_retime_30track.md), [head-row placement](23_2026-11-26_head_rows_and_real_time.md) and [PAO replay audit](apollo15_sg_replay_audit.md).
