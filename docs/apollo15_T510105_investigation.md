# Apollo 15 T510105 timing investigation

**Open · 14 December 2026.** Both CAPCOM channels on the delivered T510105 recording place speech progressively later than the time-coded NARA 649 mix. At GET 247:04:56 the difference is about 64 seconds. Keep the current SG schedule for this interval. Investigate the common tape clock before making any changes to the 30-track delivery.

## Reproduce the clearest example

The technical air-to-ground transcript (TEC) places “Go ahead, Karl” at 247:04:56. In the staged media under `N:/Projects/Apollo/media.apolloinrealtime.org/A15`, listen from a couple of seconds before each of these file offsets.

| File | Approximate file second | Scheduled GET |
|---|---:|---:|
| `SG_audio/A15_SG_649-AAA.mp3` | 12,718 | 247:04:55.611 |
| `MOCR_audio/T510105/A15_T510105_CH15.mp3` | 57,806 | 247:05:59.6 |
| `MOCR_audio/T510105/A15_T510105_CH14.mp3` | 57,806 | 247:05:59.6 |

NARA 649 uses the IRIG clock with the saved 0.683 s voice adjustment. Here its scheduled GET in seconds is file time + 876777.611. The two T510105 ranges start at 831753.567607 with zero file offset. The positive differences below mean the same audio plays **late on T510105**.

## Evidence across the tape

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

## First hypothesis to test

The saved `sg_text_audio_pspline` plan has one placement segment. Its last positive-weight position is a journal anchor at input second 55699.292, GET 246:04:34. The input lasts 63738.464625 seconds. That leaves about 2 h 14 min of **input tape time** after the last position. The last positive-weight NARA text and audio positions are earlier still, at GET seconds 860790.698 and 860782.263.

[Curve.get and Curve.rate](../scripts/30-track/07_retime/sg_curve.py) hold the endpoint rate beyond the last anchor. Check whether that extrapolation follows the actual late tape motion. The plan's 600-second support interval ends at input second 56299.292, which includes a margin around the last anchor. It is not another observation. The archived rate review flag is empty.

## Investigation steps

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
