# IRIG dominant-signal placement on A7_T121

## Decision

Keep the dominant recorded signal on the verified clock. Leave secondary copies audible, record uncertainty, and avoid changing the placement to follow a weaker feed. The [initial strict study](36_irig_head_rows.md) remains the evidence for the original hold. It required every withheld pair to clear a 50 ms check. A single mixed loop could therefore block all channels. The new policy keeps that diagnostic and separates it from the tape-wide acceptance check.

Delivered CH30 carries recorded track 1 and is fixed at zero. A clock at one edge of the tape establishes time, but it cannot identify all tracks across the tape width. No other delivered-to-recorded assignments were made.

## What the project evidence supports

[T510075 and T510105](23_2026-11-26_head_rows_and_real_time.md) illustrate both a persistent row change and the danger of calling a simultaneous head slide from one mixed channel. [Stage 10](25_2026-11-29_channel_identification.md) already distinguishes recorded pitch from delivered track spacing. Moving across the boundary between tracks can change the levels of two copies without reversing every channel.

For T121, among 137 pairs with at least five screened stagger matches in each half of the first 12,800 s, none reversed median sign. A second diagnostic moved a boundary from 900 through 11,880 s in 60 s steps. Compare the 900 s on either side using at least five matches and 80% sign agreement on each side per pair. Across 184 boundaries, 47–113 pairs qualified per boundary and none reversed. Both tests use only the training portion of the original candidates, within 12 ms of the measured gap. Neither test can exclude movement on a single track, gradual changes, weak copies or changes obscured by silence. The cause of the mixed signals remains open.

## Algorithm

The [row stage](../scripts/30-track/irig_rows.py) keeps the original independent signed decisions and the 20% verification fold. The [dominance calculation](../scripts/30-track/irig_dominance.py) uses these rules.

1. On channels containing uncertain intervals, compare each screened training window to high-confidence, directly measured peers in that interval. The peer row and signed delay identify the candidate target row. A near-zero match needs a shared phrase and a non-adjacent peer because adjacent leakage can be strong at zero. No inferred row becomes a reference. Delivered parity and the photograph have no vote.
2. Reopen the synchronized 05b audio at the recorded origins, filter 450–2850 Hz and line up the measured lag to the nearest sample for level estimation. The timing fit retains the fractional lag. In each quarter second project the peer onto the target. Count coherent power only above 0.25 absolute normalized correlation. Take RMS over the overlap. A monitor's own gain cancels in the projection. Take the largest matched RMS per target, window and candidate row so more monitoring channels do not directly multiply the vote.
3. Compare sums of squared matched RMS and median matched RMS on the same target. Require at least four windows, two peers, two staggered windows and speech support. Accept either a greater than twofold energy advantage or higher energy with more than 1.5 times the typical amplitude. These are empirical screening parameters. Matched energy is a proxy limited to detectable shared material. Matches at separate times can involve different sources.
4. Retain directly measured runs. A lone opposite decision with less than half the typical amplitude of the dominant feed is marked `held-weaker-opposite` on an uncertain channel. Mixed intervals use the dominant signal. Sustained opposing local dominance in adjacent intervals can change it. Where dominance is unavailable, hold the nearest direct measurement on the same channel. An entirely unresolved channel is marked ? with zero advance. No invented track number or late delay is assigned. The original 600 s transition convention remains for row changes. T121 required no such ramp.
5. For an inferred later placement, use the interval median of signed gaps on that channel if four distinct windows support it. Otherwise use that channel's pooled signed measurements or the nearest direct late gap. Store the basis. Earlier shifts stay zero. The common IRIG rate is unchanged. Each 07b map places its samples once at canonical time minus shift. The file's output origin already includes the initial shift.
6. Keep all strict failures as warnings. Hold for an absent stagger family, at most half the channels resolved, or inadequate independent verification. The last check needs at least two withheld windows with in-family stagger matches and a median of their per-window median absolute residuals no greater than 25 ms. A local pass does not indicate listening approval. Qualification is for local retiming. Preserve the explicit archive step and the separate requirement for a reviewed channel map.

## T121 placement

All 40 waveform checkpoints, original 05b hashes, 638 aligned chunks and selected GET solution were reused. The direct study had 46 unresolved channel intervals. The selected plan contains 149 direct intervals, 7 clock intervals and 47 inferred intervals. These 47 include 29 sparse or anomalous cases, 17 mixed cases and one weak opposing interval on CH06. Every non-clock channel has at least one warning because the original strict test counts every opposing pair against both endpoints.

- CH06 remains early. Its 103 earlier windows had about 14.4 dB higher median matched RMS than 109 later windows. The isolated later evidence in bin 4 was substantially quieter. This is the extra inferred interval.
- CH25 advances by approximately 1.380 s. The 222 later windows had 7.7 dB higher median matched RMS than 459 earlier windows. Their summed squared RMS advantage was only 1.34 dB. This is a mixed decision, sensitive to which speech is monitored. Many weaker events will move early.
- CH02 advances by 1.374849 s. Only six training windows supported the later signal, including two with the stagger. Extrapolating it through the long unmeasured section is a low-confidence inference. CH12, CH13 and CH17 also rely on sparse evidence over part of the reel.
- The secondary offsets on CH16 and CH28 remain in the evidence. The local measured row family continues to dominate. No correction for a separate communications delay was attempted.

## Reproduction and storage

```powershell
uv run python scripts/30-track/one_tape.py retime A7_T121 --workers 6
uv run python research/verify_irig_row_render.py A7_T121
```

Normal run and resume also reach this stage. The coordinator owns the tape lock, dispatches independent 07b channel renders and publishes receipts and timed transcripts serially. Repeat with the same roots to reuse selected rows and verify existing renders. A separately reviewed override is available before selection. Preserve this edition when testing a different decision.

- Audio is in `F:/Apollo_7_30-Track/retimed/A7_T121/CHnn/retimed.wav`. Compare using the shared plan output origin in the corresponding receipt. Aligning raw file starts in an editor loses this placement.
- The selected plan and rows are under `F:/30-track-processing-metadata/Apollo_07/tapes/A7_T121/timing`. The portable decision and input identity are under `irig/rows/0781e3daf2007dbb8687` in the same tape folder.
- Working retime receipts, local maps, timed TSVs and timing metadata are in `F:/30-track-processing-metadata/_processing/Apollo_07/receipts/retimed/A7_T121/CHnn`.
- Full measurement evidence is in `F:/30-track-processing-metadata/_processing/Apollo_07/irig_rows/A7_T121/c94cc6ffc14c2f8afe71/0781e3daf2007dbb8687`. The component checkpoint in its parent stores time, target, reference, interval, candidate row, signed delay, phrase support and matched RMS. The original strict decision directory is unchanged.

## Production render and verification

The 29 outputs cover the complete 05b files. Six render workers completed 07b in about 9 min 23 s including the local setup and serial publication. The [read-only verification](../research/verify_irig_row_render.py) checked the selected input identities, decoded input and output hashes, finite samples, frame counts, source and output origins, monotone local maps and the correspondence of the entire grid to the selected row shift. The stage 07 rate remained one. Re-decoding rendered CH30 gave the same 11,614 accepted frames, −0.000116 ppm rate error and 0.071455 ms absolute p99 error. Tape zero remains GET 927826.10005 seconds.

The exporter produced 57,440 segments and 374,605 words. All 864,090 available start and end boundaries matched the actual local maps, tape origins and GET within 0.051 ms, including TSV rounding. CH30 has no words. The working decision directory contains `render-check-89d5eddd02b2.json` with the channel hashes and matched speech. The speech columns give window start, A, B, lag before, lag after, correlation, phrase, matched RMS on A and matched RMS on B.

### Actual speech placement

The audit returned to all 11,481 withheld phrase matches and correlated the rendered waveforms around each mapped transcript location using a ±0.5 second search, fractional peak interpolation and a minimum correlation magnitude of 0.30. It included the measured output origins in each lag. This verifies the same speech occurrences. The validation fold was excluded from fitting but was examined during the initial study, so it is not a new blind test of the policy.

| Starting separation | Pairs | Median absolute lag before | Median after | Over 50 ms after |
|---|---:|---:|---:|---:|
| Over 0.5 s | 5,188 | 1,378.364 ms | 0.888 ms | 414 |
| At most 0.5 s | 6,293 | 1.248 ms | 0.420 ms | 544 |
| All | 11,481 | 3.882 ms | 0.636 ms | 958 |

10,405 pairs landed within 10 ms. Absolute p90 fell to 8.35 ms, but p95 was still 1,378.53 ms. Some originally aligned speech is now displaced. Mixed channels carry competing copies, and a single placement cannot align both. No additional crosstalk suppression was applied.

### Channel results

E means no advance and L means an advance through the selected map. Direct counts independently measured bins out of seven. CH30 has seven clock bins. Remaining bins are inferred. Lag columns are median absolute milliseconds. Large counts residuals over 50 ms. Energy compares the sum of squared matched speech levels within 50 ms against the displaced matches, in dB. Positive values favor the aligned component. For each channel and class, use the largest absolute correlation times target RMS per eight-second window. This is a comparison within the held-out sample, subject to overlapping voices, duplicated monitors and sparse coverage. A pair contributes to each endpoint.

| CH | Row | Direct | Pairs | Before | After | Large | Energy dB |
|---|---|---:|---:|---:|---:|---:|---:|
| 02 | L | 0 | 2 | 689.336 | 2.139 | 0 | - |
| 03 | L | 7 | 916 | 4.406 | 0.325 | 39 | 13.09 |
| 04 | E | 7 | 270 | 3.707 | 2.398 | 19 | 6.55 |
| 05 | L | 7 | 853 | 3.141 | 0.299 | 68 | 7.98 |
| 06 | E | 2 | 143 | 0.276 | 2.108 | 49 | 8.91 |
| 07 | E | 2 | 590 | 2.676 | 1.862 | 54 | 6.00 |
| 08 | L | 6 | 1064 | 3.266 | 0.493 | 64 | 9.03 |
| 09 | E | 7 | 1045 | 3.219 | 1.806 | 66 | 5.21 |
| 10 | L | 6 | 480 | 3.593 | 0.374 | 34 | 3.64 |
| 11 | E | 3 | 84 | 2.361 | 1375.925 | 48 | 18.02 |
| 12 | L | 1 | 6 | 689.280 | 0.556 | 1 | 2.88 |
| 13 | E | 5 | 694 | 2.205 | 1.146 | 51 | 6.80 |
| 14 | L | 7 | 1076 | 2.350 | 0.326 | 40 | 12.72 |
| 15 | E | 7 | 1291 | 1372.621 | 0.918 | 50 | 7.70 |
| 16 | L | 6 | 1333 | 2.645 | 0.320 | 48 | 8.37 |
| 17 | E | 1 | 16 | 1.118 | 1377.805 | 14 | 31.02 |
| 18 | L | 7 | 208 | 1.221 | 0.151 | 2 | 11.40 |
| 19 | E | 7 | 1327 | 1375.319 | 0.572 | 51 | 8.55 |
| 20 | L | 7 | 1147 | 3.080 | 0.293 | 39 | 10.97 |
| 21 | E | 7 | 1092 | 7.357 | 0.470 | 49 | 9.29 |
| 22 | L | 7 | 1185 | 3.510 | 0.319 | 45 | 9.45 |
| 23 | E | 7 | 1375 | 1374.320 | 0.653 | 54 | 6.18 |
| 24 | L | 6 | 1200 | 3.936 | 0.296 | 111 | 7.24 |
| 25 | L | 0 | 1003 | 4.130 | 1377.610 | 549 | 2.13 |
| 26 | E | 7 | 1030 | 4.640 | 1.131 | 193 | 6.26 |
| 27 | L | 7 | 1200 | 4.818 | 0.301 | 68 | 5.43 |
| 28 | E | 6 | 1137 | 1356.806 | 1.434 | 52 | 8.40 |
| 29 | L | 7 | 1195 | 5.234 | 0.519 | 58 | 8.33 |
| 30 | E | clock | 0 | - | - | - | - |

CH25 merits the closest listening review. It had 549 large residuals in 1,003 pairs, but its aligned component carried 2.13 dB more measured energy. CH06 had 49 large residuals in 143 pairs and an 8.91 dB aligned advantage. On CH11 and CH17 many displaced matches were much quieter. CH17 had only one aligned window in the withheld sample. CH02 had only one withheld window with two pairs. None of these figures establishes the true identity of a loop or proves physical tape movement.

A second invocation of retime verified and reused all 29 WAVs and their timed transcripts. The local regression suite from document 35 plus tests/test_irig_rows.py passed 169 tests and 87 subtests. The live Genus test was skipped. The focused row, dispatch and dashboard tests also passed after the parallel dashboard update.

**Next delivery dependency.** The pilot still lacks reviewed recorded-track identification and a delivery map. Stage 08 and archive publication have not run. Review the mixed and low-support channels before accepting the delivery.
