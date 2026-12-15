# Apollo 15 space-to-ground web edit and PAO replay audit

14 December 2026

**Follow-up.** This audit describes the first web edit. The [subsequent source refit](apollo15_sg_export.md#refitting-the-source-wavs) uses the playback cuts and wider replay intervals to exclude repeated material from the timing evidence. Use that procedure for new deliveries.

**The evidence supports keeping the existing speed corrections for this web edit. It does not establish that every 30-track position is accurate.** A PAO replay can be a valid match to a release-line copy on a controller recording, while the original crew call took place minutes earlier. The web timeline selects the original transmission time. The audit found no evidence of the 30-track mission clock shifting by the full news-conference delays. It found local differences of seconds.

The original retimed masters, 30-track deliveries, timing maps and editorial transcripts are unchanged. The new schedule is [manifest.json](../MISSION_DATA/15/catalog/sg_web/manifest.json). The [website prompt](apollo15_sg_website_prompt.md) describes playback.

**15 December follow-up.** The [T510105 correction](apollo15_T510105_investigation.md) cleared 27 flags from the first scan. The refreshed report has 30. The remaining NARA 649 CH15 flag at file second 20458 is outside T510105. TEC p1377 r02 at 249:01:09 records the instruction to skip the fifth mass spectrometer retraction. The original 649 exchange includes the crew reply and tones. A later, partial copy cuts off mid-sentence with a pitch change. Three two-second windows centered at 20458, 20460 and 20462 correlate against 649 itself 759.46 s earlier at 0.85–0.88. The evidence supports a replay. There is no confirmed explanation for the repeat. Keep the original for timing and preserve the replay in the source.

## Which evidence was tested

I searched the corrected PAO transcript and the reel ASR for references to recordings, briefings and returns to live coverage. I checked the surrounding air-to-ground text against the technical transcript, journals, saved IA anchors and the timed CAPCOM waveforms. PAO segment 204 explicitly says there were no air-ground conversations during that conference. Video-only replays do not establish an audio repeat.

The 14 search windows cover IA 542, 546, 551, 553, 558, three passages of 561, 566, two of 574, 579, 582 and 586. The corresponding PAO segments are 47, 95, 160, 190, 254, 300, 306, 307, 382, 452, 453, 503, 554 and 609. This is a targeted check of the located sequences. Unannounced edits or additional repeats can remain. A printed PAO header, a speed-only reel, or a fitted recorder break alone cannot place a transmission.

The initial waveform check compares 8-second windows every 4 seconds against both CAPCOM headsets over the surrounding GET interval. It correlates changes in log spectral power, with a 25 ms hop. The [reviewed clips](../MISSION_DATA/15/catalog/sg_web/replays.tsv) use those matches and transcript checks. The window count and peak correlation summarize support, not timing precision. Clip edges include context and can cut through archival noise. The 1971 transcript gives whole seconds and some statements give only minutes.

## Removed pauses and duplicate audio

The follow-up scan searched all 60 staged sources using two-second windows every half second. It compared both available CAPCOM channels on a 25 ms grid over roughly the preceding 90 minutes and at least 15 minutes ahead. The scanner requires correlation of 0.45 and a lead of 0.07 over other matches more than a second away. The report groups at least three matches with peak correlation of 0.60 or higher and splits at offset steps over 101 ms or evidence gaps over 1.51 seconds. It found 24,886 runs, including simultaneous matches on both channels. The reviewed cuts for 553 and 582 count short windows on the best-supported channel. Earlier rows use eight-second windows.

PAO 190 on 553 contains calls from 070:53:17 through the OMNI Delta exchange at 071:13:45. PAO 554 on 582 starts with calls from 192:45. Its first 16 accepted anchors precede the first large pause cut. The CAPCOM offset increases by 20.125 seconds near MP3 second 5618 and by another 177.15 seconds near second 5885. The latter separates TEC 192:53:27 from 192:56:34. The edit restores spacing by seeking separately to the calls. NARA 640 has both direct traffic and delayed PAO audio during this broadcast. The schedule excludes that mix from GET 695100 to 696886 seconds and uses labeled CAPCOM between the earlier matched calls. Timing and noise at clip edges remain approximate.

The same scan identified recorder breaks on 548, 556, 557 and 582. These have separate web placement edits. Reel 652 supplies the wake-up exchange at TEC 261:31:34 because the corresponding 651 copy is about 169 seconds late. Repeated wake-up music alone is ambiguous.

After editing, 57 per-channel comparisons lasting at least four seconds differ by more than ten seconds from the web schedule. These include repeats, music, PAO minute estimates and differences near 30-track tape ends. At 247:04:56 I heard “Go ahead, Karl” at NARA 649 second 12718, consistent with TEC. Both T510105 CAPCOM channels match about 64 seconds later. The offset grows to about 125 seconds near file second 14675. Other discrepancies involve T510103, T510107 and T510109. Keep the time-coded SG source here. Investigate 30-track end coverage and timing separately before treating the controller tracks as absolute references. No PAO cause has been established for these differences.

## SG rate sensitivity

I reproduced the saved polynomial coefficients and segments for all eleven IA reels before excluding the search windows. The historical fit only accepts `ok` and `flagged` anchors and also rejects short backward jumps. In particular, three nominally eligible matches on 561 had already been dropped. The expanded check found 22 retained anchors on four reels, superseding the initial six-anchor count.

| Reel | Anchors removed | Max change in elapsed file time, original polynomial degree | Max change with degree selected again |
|---|---:|---:|---:|
| 551 | 2 | 0.00175 s | 0.00175 s |
| 558 | 3 | 0.04432 s | 0.04432 s |
| 579 | 1 | 0.00326 s | 5.9756 s |
| 582 | 16 | 0.16415 s | 0.1642 s |
| 542, 546, 553, 561, 566, 574, 586 | 0 | 0 s | 0 s |

These are maxima over 1,001 evenly spaced samples of each drift function. They exclude segment placement constants. A single anchor can determine a whole segment’s placement without materially determining its rate.

On 579, the lone accepted match at original source second 3735.96 had its own segment intercept. Removing it shifted the cross-validation split. With that point, the linear and quadratic scores were 1.838 and 1.621 seconds. Without it, the scores were 1.817 and 1.641. The latter improvement narrowly misses the 10% selection threshold, which changes the chosen model to linear. The quadratic still has the smaller error. The six-second difference describes that model choice. There is no measurement showing a six-second error in the delivered recording.

NARA’s respeed uses recorded IRIG-B time code, so PAO speech cannot set its playback rate. A time code dates the broadcast copy. On NARA 644, 52 matched windows against reel 586 locate the delayed sequence at about 218:59–219:04. I removed that repeat from playback and used the earlier matched calls. The same source audio remains intact in the files.

## 30-track checks

Five hybrid tapes have recorded IRIG. The delivered plan reports frame residual RMS of 0.67–2.51 ms across these tapes. This measures agreement with the time code, not absolute speech accuracy. In the replay search windows, the median of the candidate SG text positions minus interpolated time code was about +1.55 s on T510075/76, −0.34 s on T510077/78 and −0.28 s on T510085. The latter has a tenth percentile of −3.77 s. The time code constrains the curve even when the same words occur at two times.

For the other tapes the revised audit estimates the effect of deleting the masked SG positions around the delivered fit. This supersedes the earlier two-fit estimates. The earlier calculation supplied offsets in place of GET. Re-solving in absolute seconds also produced unstable differences in distant unsupported gaps. The revised calculation solves directly for a change in seconds using the saved residuals. It holds the delivered robust weights, reference offsets, smoothing strength and gap boundaries fixed. It uses the saved spline knots and smooth level steps. The right-hand side is the negative contribution of the removed rows to the residual gradient. The matrix uses the retained text, audio and journal positions plus the smoothing penalty. Original Quindar rate rows were unavailable. This is a conditional sensitivity estimate. It cannot reproduce the full joint fit or establish absolute accuracy. In particular, masking the entire 640 broadcast also removes valid direct traffic.

| Tape | Masked positions | Median absolute delivered residual there | Max estimated GET change | Max estimated rate change, ppm |
|---|---:|---:|---:|---:|
| T510081 | 51 | 1.011 s | 0.136 s | 104 |
| T510082 | 148 | 2.642 s | 0.130 s | 99 |
| T510089 | 333 | 0.062 s | 0.059 s | 47 |
| T510090 | 22 | 0.847 s | 0.029 s | 11 |
| T510092 | 25 | 0.156 s | 0.012 s | 3 |
| T510094 | 92 | 0.032 s | 0.001 s | 1 |
| T510097 | 131 | 1.973 s | 0.146 s | 92 |
| T510098 | 2355 | 0.046 s | 0.364 s | 437 |
| T510099 | 1647 | 0.026 s | 0.073 s | 316 |
| T510103 | 8 | 0.392 s | 0.011 s | 13 |

These counts include the edges of search windows. A positive weight does not establish whether the match came from live speech or the broadcast copy. No other non-hybrid tape in the retained set had a position in these masks.

**Local checks.** Journal residuals are a separate text comparison, though those rows also informed the production fit. Near 71.1 hours the T510083/84 medians were −1.11 and −0.87 seconds. Around 193 hours T510098/99 gave +0.10 and +0.15 seconds. Within 700 seconds of 55.8 hours, the median signed residuals were −0.29 s and −0.47 s on T510081/82. Around 169.95 hours, the median was −0.02 s on T510097. Near 112.12 hours the four journal points on each of T510088/89 gave medians of −2.76 s and −2.85 s. The 112:06–112:10 call is edited against the TEC times, including the distinctive “Reacq, Narrow” exchange. Around 130 hours the T510090/92 medians were −1.31 s and −1.19 s. These warrant local review before any new archival retime. The checks cannot attribute all discrepancies to PAO.

At GET 109:58, CH14 matches the original goodnight exchange. CH15 carries the same audio about 184 seconds later. The background schedule avoids CH15 during that rebroadcast. Matched headsets can also contain unrelated conversations, so a CAPCOM fallback is explicitly identified. Neither a headset match nor a low in-fit residual independently certifies UTC.

## Reproduce

See the [SG export guide](apollo15_sg_export.md) for the MP3 workflow and the
[T510105 investigation](apollo15_T510105_investigation.md) for the growing CAPCOM delay.

From the processing checkout with the archived evidence available, run

```powershell
uv run python scripts/airt15/sg_replay_audit.py
uv run python scripts/airt15/sg_media.py
uv run python scripts/airt15/sg_media.py --check
uv run python -m pytest scripts/airt15/test_sg_media.py -q
```

The audit reads `.local/mission_data/sg/sg_anchors.tsv`, the saved extended drift maps under `.local/mission_data/sg/ia_584_601` and `F:/30-track-processing-metadata/Apollo_15`. The original timing methods are documented in [IA drift](16_2026-11-23_mission_data_ingestion.md), [NARA](19_2026-11-24_nara_flight_tapes.md), [the 30-track fit](20_2026-11-25_sg_retime_30track.md) and [head-row placement](23_2026-11-26_head_rows_and_real_time.md).

With the local PCM cache and CUDA available, run `uv run python scripts/airt15/sg_scan.py` and then `uv run python scripts/airt15/sg_scan_report.py`. The latter writes runs.csv and review.csv under .local/airt15/sg/pause-scan. The scan reuses completed files. Use a fresh cache if timing or source files change.

After generating the audio, `uv run python scripts/airt15/sg_replay.py` writes candidate cuts under `.local/airt15/sg/`. It uses the local stage-08 WAVs and AiRT2 tape ranges. The candidate list is for review. The exporter reads the reviewed TSV, so candidate generation cannot overwrite the web edit.
