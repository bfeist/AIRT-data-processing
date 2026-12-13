# IRIG head rows and Apollo 7 tape 121

**Initial strict trial, 2026-12-12.** The [dominant-signal follow-up](37_irig_dominant_signal.md) supersedes this qualification policy and pilot status. The normal resume verified the retained clock, reused the transcripts and all 40 waveform blocks and held before 07b. No selected head rows, channel assignments, rendered delivery or archive were created. Delivered CH30 is the verified recorded track 1 and stays at zero shift. CH01 is absent from the delivery. The other 28 channels have no track identity implied by this analysis.

## Operation in the initial trial

```powershell
uv run python scripts/30-track/one_tape.py run A7_T121 --workers 6
uv run python scripts/30-track/one_tape.py irig-rows A7_T121 --workers 6
uv run python scripts/30-track/one_tape.py resume A7_T121 --workers 6
```

Use the second command alone for a measurement retry with completed 05b and aligned transcripts. It verifies GET first. Run and resume reach this stage after ASR. The retime command also tries measurement if no rows were selected. A reviewed --head-rows file or the existing mission catalog override takes precedence before selection. A selected record remains immutable. Timing alone and --through timing still stop before measurement. Do not pass a diagnostic decisions file as an override.

The dashboard shows block progress and ETA followed by speech validation. The working root is `F:/30-track-processing-metadata/_processing/Apollo_07/irig_rows/A7_T121/c94cc6ffc14c2f8afe71`. The pilot decision directory is `d01c554c866838ef67d3` inside it. The command prints the current directory on completion or hold. Run the additional read-only audio checks with

```powershell
$edition = 'F:/30-track-processing-metadata/_processing/Apollo_07/irig_rows/A7_T121/c94cc6ffc14c2f8afe71/d01c554c866838ef67d3'
uv run python research/check_irig_row_copies.py $edition
uv run python research/check_irig_row_timestamps.py $edition
```

The checks write reports in the decision directory. The timestamp check uses a temporary copy of one input WAV at a time. Neither check attaches rows. Back up the working evidence alongside the portable metadata.

## Measurement and decisions

[The Apollo 15 route](23_2026-11-26_head_rows_and_real_time.md) chains shared speech via SG anchors and records a stagger table. The waveform route deliberately skips SG fitting and has no such table. [The new stage](../scripts/30-track/irig_rows.py) reuses the earlier-row convention, approximate half-hour scale, shift interpolation, row format, validator and immutable attachment. It makes no neighbour, parity or track-sheet substitutions.

1. Verify the common IRIG edition, 05b file hashes, corrected origins, transcript audio and map identities and complete alignment. Use the selected clock channel as zero throughout. The earlier side of the widely repeated signed speech separation is the clock row under the established physical model. Speech does not directly correlate with the IRIG bit stream. This model does not independently establish electrical path delay to the recorder.
2. Read all pairs of synchronized channels in nonoverlapping eight-second windows, respecting file origins. At 8 kHz, taper the edges, zero-pad to ten seconds, retain 330–2900 Hz away from mains harmonics and the clock carrier, and limit each Fourier magnitude relative to its channel median. Search both polarities over ±2 seconds. Interpolate the absolute peak parabolically. A positive lag means B follows A. Save peaks from 0.045, a competing peak outside ±10 ms and a capped spectral power difference. The latter screens extreme imbalances and is a whole-window proxy, not the level of an isolated utterance.
3. Reserve windows starting at 16 modulo 40 seconds for verification. In training, require an isolated peak at least 1.8 times its competitor. Use unique aligned three-word sequences within the window and agreement within 250 ms for speech support. With text require correlation magnitude ≥0.12 and level difference ≤18 dB. Without text use 0.20 and 15 dB. Reject low activity below the lower of −42 dBFS and 6 dB above the channel's training 15th percentile. These are conservative pilot screens. A real monitoring path can be much quieter. Every resolved non-clock interval still requires speech.
4. Locate the strongest 10 ms bin of absolute delays between 0.5 and 1.95 seconds. Require five observations and 80% within 15 ms of its center. Take their median. Only delays within 12 ms of this family vote. Near-zero matches alone cannot distinguish a shared feed from leakage. Count each time once per sign per channel, using median delay across peers, then the median across times. Require four windows, two peers and one text-supported window. Use equal intervals near 1,800 s to avoid a short last bin. High training confidence requires ten windows, three text windows and at most 5% opposing support. Other passing intervals are moderate. These labels describe evidence strength, not calibrated probabilities.
5. Flag opposing evidence in at least two windows when it reaches 15% of the dominant count or recurs within 24 s. Flag median absolute deviation above 4 ms and repeated off-family speech seen by at least three peers in at least three windows and 10% of the dominant count. Store disagreement times. Opposite consecutive row decisions predict a 600 s ramp for inspection and require review. Unresolved spans never qualify. Short slides, edits within gaps and shared path changes can escape detection. A mixed channel cannot be separated by a single timing shift.
6. In withheld windows independently locate shared trigrams before examining audio. Choose a central phrase, bandpass at 550–2850 Hz and correlate a one-second template over ±0.5 seconds around its aligned counterpart. Require normalized magnitude ≥0.35, peak ratio above 1.4 outside ±10 ms and agreement within 0.3 seconds of the text lag. Refine below a sample. Keep both signs and zero-lag matches. Compute the predicted residual as lag plus A's shift minus B's shift at corresponding instants. Each resolved non-clock interval needs two distinct validation windows, absolute p95 ≤25 ms and no error above 50 ms. A bad pairing flags both endpoints. This is deliberately conservative and can hold an otherwise reliable channel. No holdout observation sets a knot.
7. Only a complete pass writes a generated head-rows-v1 plan. Later channel knots interpolate the measured interval medians between centers and hold the end values. Earlier shifts are zero. [07b](../scripts/30-track/07_retime/quindar_tape.py) maps canonical time minus that shift once through the retained identity-rate timing curve, including the shifted output origin. The [exporter](../scripts/30-track/07_retime/timed_transcript.py) uses the local audio map and adds GET once. No changes to stage 02, acquisition timestamps, stage 04 treatment, the shared 05b correction or GET rate.

## Evidence format and recovery

The input key covers the tape, scan version, timing map, channel review hashes, audio identities, origins and transcript file hashes. Full identities are checked behind the short directory names. Each 320 s block is atomically written with a checksum and block index. A repeat checks and reuses it. A changed edition gets its own directory. Changed saved evidence raises a hold. Bump the scan version for incompatible waveform or feature changes. The decision hash includes the implementation hash, input key, checkpoint digests, intervals and validation. Qualified decisions and identity are also copied to the portable tape's irig/rows directory. The existing timing plan binds the selected rows by hash.

- Numbered JSON blocks contain window start, A, B, signed lag in seconds, signed correlation, B minus A dB, rival magnitude and rival lag. levels.json stores window RMS. speech-v1.json retains the independent matches.
- candidates.jsonl contains screened training peaks with optional phrase and two aligned times appended. withheld.jsonl contains window start, A, B, lag, predicted residual or null, correlation, rival, phrase and two aligned times.
- decisions.json records confidence, windows, peers, text counts, variation, anomalies, provisional knots and the exact holds by zero-based interval. Never interpolate the diagnostic knots through unresolved gaps. copies-*.json contains time, donor, target, phrase, target lag, direct projection, search direction, alternate projection and alternate/direct dB. Each projection gives magnitude, normalized correlation and integer adjustment in samples. The extra search examines ±10 ms around one measured gap on each side within the window. Alternate correlations of 0.30 or higher are leads. Overlap, periodic signals and a contaminated donor can mimic repeat copies.

## T121 results

The verified single clock segment retained 11,614 accepted frames, −0.000116 ppm residual rate and 0.071455 ms absolute p99 placement error. GET at corrected tape zero remains 927826.10005 s. Original acquisition offsets are unchanged. The survey covered 1,600 complete windows across 406 pairs and all 29 files. The last 4.154 seconds lack a full window. Uncoded ends remain subject to the [original clock extrapolation](30_2026-12-12_irig_waveform.md).

There were 402,460 saved pair peaks and 90,021 screened training matches including near zero. The dominant stagger was **1.378366693 s**. The seven consecutive 1,829.165 s bins had pooled in-family medians of 1.377876, 1.377814, 1.378263, 1.378105, 1.378742, 1.378472 and 1.378919 s. Peer selection and channel skew contribute to this spread. At 2504 s CH16 followed CH09, CH15, CH23 and CH28 by 1.379044, 1.378110, 1.376849 and 1.376071 s. This reproduces the earlier local observation without imposing it elsewhere.

Of 203 channel intervals, 145 had high training support, five moderate, seven clock and 46 unresolved. The latter comprised 27 insufficient, 17 conflicting and two anomalous intervals. Another 102 channel intervals had withheld disagreements and three lacked enough validation windows. Only CH18 and the clock cleared every interval. Holds on a pair do not establish which channel is at fault.

Of 11,481 independent speech pairs, 9,497 had proposals at both ends. For these, median absolute lag went from 3.862 to 0.585 ms and p95 from 1,380.774 to 7.427 ms. Among 4,303 initially separated by more than 0.5 s, median absolute lag went from 1,378.325 to 0.770 ms. **281 residuals exceeded 50 ms** in 64 windows. Of these 273 were within 12 ms of one stagger and 242 involved CH06, CH11, CH24 or CH26. Pair counts include shared monitoring of the same event. These are predictions on withheld 05b audio. There is no post-render claim.

### Per-channel review

Each position in the row string covers one seventh of the tape. E means earlier, L later and ? unresolved. H/M counts high and moderate training intervals. Raw counts show the channel leading by over 0.5 s, within 0.5 s or trailing by over 0.5 s across all withheld speech. N counts only pairs with two proposed rows. Both p95 columns are absolute milliseconds. Large counts predicted errors over 50 ms. Missing values indicate no testable speech. The clock has independent IRIG verification.

| CH | Rows | H/M | Lead/near/trail | N | Before p95 | Proposed p95 | Large |
|---|---|---|---|---:|---:|---:|---:|
| 02 | ??????? | 0/0 | 0/1/1 | 0 | - | - | - |
| 03 | LLLLLLL | 7/0 | 0/592/324 | 834 | 1376.28 | 2.02 | 12 |
| 04 | EEEEEEE | 7/0 | 119/151/0 | 231 | 1382.80 | 6.96 | 6 |
| 05 | LLLLLLL | 7/0 | 0/602/251 | 764 | 1376.67 | 2.16 | 26 |
| 06 | E?E?L?? | 3/0 | 36/88/19 | 57 | 1379.29 | 1377.41 | 23 |
| 07 | ??E??E? | 1/1 | 231/354/5 | 173 | 1382.11 | 3.30 | 7 |
| 08 | LL?LLLL | 6/0 | 2/683/379 | 852 | 1377.92 | 8.72 | 26 |
| 09 | EEEEEEE | 7/0 | 514/527/4 | 960 | 1381.84 | 3.23 | 34 |
| 10 | LLLLL?L | 6/0 | 0/273/207 | 437 | 1378.01 | 2.04 | 4 |
| 11 | EE?E??? | 3/0 | 13/53/18 | 34 | 1380.36 | 1376.48 | 8 |
| 12 | ??????L | 0/1 | 0/3/3 | 3 | 1377.36 | 0.63 | 0 |
| 13 | ??EEEEE | 5/0 | 303/389/2 | 589 | 1381.52 | 8.31 | 10 |
| 14 | LLLLLLL | 7/0 | 0/689/387 | 971 | 1379.24 | 8.01 | 14 |
| 15 | EEEEEEE | 7/0 | 675/616/0 | 1181 | 1380.59 | 7.45 | 13 |
| 16 | LLLLLL? | 6/0 | 0/731/602 | 1172 | 1379.02 | 1.72 | 17 |
| 17 | ??????E | 0/1 | 0/10/6 | 1 | 0.95 | 0.95 | 0 |
| 18 | LLLLLLL | 6/1 | 0/109/99 | 203 | 1378.89 | 0.93 | 0 |
| 19 | EEEEEEE | 7/0 | 711/616/0 | 1216 | 1380.31 | 1.85 | 14 |
| 20 | LLLLLLL | 7/0 | 0/630/517 | 1055 | 1379.83 | 1.80 | 13 |
| 21 | EEEEEEE | 7/0 | 536/556/0 | 980 | 1380.10 | 2.48 | 14 |
| 22 | LLLLLLL | 7/0 | 0/668/517 | 1074 | 1380.36 | 2.68 | 14 |
| 23 | EEEEEEE | 7/0 | 708/667/0 | 1244 | 1379.63 | 2.38 | 15 |
| 24 | LLLLLL? | 5/1 | 27/664/509 | 948 | 1380.56 | 1378.60 | 81 |
| 25 | ??????? | 0/0 | 277/542/184 | 0 | - | - | - |
| 26 | EEEEEEE | 7/0 | 450/528/52 | 935 | 1379.54 | 1379.69 | 149 |
| 27 | LLLLLLL | 7/0 | 4/652/544 | 1087 | 1381.50 | 7.45 | 34 |
| 28 | EEEEEE? | 6/0 | 582/555/0 | 921 | 1378.86 | 3.13 | 12 |
| 29 | LLLLLLL | 7/0 | 0/637/558 | 1072 | 1382.13 | 2.75 | 16 |
| 30 | EEEEEEE | 0/0 | 0/0/0 | 0 | - | - | - |

### Decisions needing review

- CH06 has 103 earlier and 100 later training windows. It leads CH05 by 1.377009 s at 624 s and follows CH04 by 1.377699 s at 2952 s. The earlier support often comes from CH05 and CH14, the later support from CH04 and CH13. At 8456 and 11016 s a CH07 template also found the same CH06 utterance one stagger earlier than the selected phrase match. The earlier component was 13.1 dB weaker in the first case and 8.5 dB stronger in the second. A sustained single switch is unproven.
- CH25 has opposing evidence in every bin, with 435 earlier and 173 later training windows. At 1504 s it leads CH10 by 1.375281 s. At 1672 s it follows CH28 by 1.37806 s. The independent projection check found both positions in 45 CH25 windows. At 5336 s the later copy was about 6.6 dB stronger using CH29 or CH16. CH24 and CH26 also have two-copy candidates in 55 and 33 windows respectively. CH26 and CH27 account for 20 large residuals together. These are mixed-copy leads. A choice between playback straddling, recorded bleed and intentional monitoring requires additional source evidence. Do not infer a subtraction direction from them.
- CH02 lacks useful shared speech throughout. CH11, CH12, CH13 and CH17 have activity gaps. CH17 has substantial weak matches to later-row signals early on, often over 20 dB down, then strong earlier evidence in the last two bins. CH07 has recurring minority votes. CH08 and CH24 have localized conflicts. CH10 lacks required text corroboration in bin five. Examine matched levels and independent overlap material before extending a decision across these spans.
- CH16 has eight anomalous final-bin training windows from 11144 to 11424 s and CH28 has 32 from 11824 to 12200 s. Secondary offsets near 20 ms occur across many peers, including near-zero and staggered pairs. They may reflect a delayed feed. The main separation persists across other pairs and IRIG remains continuous. No tape-wide splice was established. These observations cannot exclude a local edit.
- The timing controls exercised the real 07b map slicer and TSV writer in temporary storage on 57,440 segments and 374,605 words. The zero and constant-late controls each checked 864,090 boundaries, with CH30 only tested at zero. Eight complete later proposals added 283,984 variable-shift boundary checks. Maximum discrepancy was below 0.101 ms including four-place rounding. Controls validate the placement path only.

Keep the hold pending review of conflicting copies, sparse tracks and delayed paths. Recheck any reviewed plan against the actual rendered WAVs before delivery. Stage 10 also needs independently reviewed delivered-to-recorded identities or assessments, including skips and possible straddles. The photograph alone cannot supply those. The pilot has no selected delivery map or listening approval.

### Regression

Run the [storage regression command](35_storage_recovery_verification.md) with tests/test_irig_rows.py added. The local run passed 166 tests and 87 subtests. The opt-in live Genus check was skipped. The new tests exercise signed sub-sample matches, competing copies, activity imbalance, missing and mixed evidence, changes, nonzero origins, checkpoint reuse and tampering, dispatch, selection and holds. The existing interleaved-row test checks both word and segment placement.
