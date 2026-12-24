# Apollo 8 interval review, 23 December 2026

All times in the plans refer to the common post-05b tape clock. The range-zero
source is the [Apollo 8 timeline](range-zero.json). Preserve the full recording.
Apply one rate curve to the tape and the measured head shifts through that
curve. Where support ends, retain unity rate and the accumulated displacement.
Leave GET empty there. Outer bounds in the workbook do not imply continuous
coverage.

| Tape | Candidate | Basis | Spans | Supported seconds | Unplaced seconds |
| --- | --- | --- | ---: | ---: | ---: |
| T194 | f9e815a122f71358f50f extended by 856a9742da1e37a48d60 | CH30 | 22 | 56,475 | 5,214.2 |
| T201 | a9f113eefd60d73b5267 | CH30 | 1 | 27,451 | 34,350.0 |
| T202 | 7bab1c7a1dfe58781c0c | CH30 | 1 | 56,708 | 1,948.4 |
| T204 | f8db06727202e44f8173 | CH30 | 5 | 60,245 | 1,158.4 |
| T199 | 72f5c1ed9504581995d9 | Speech and speed | 15 | 26,306.2 | 35,683.9 |
| T209 | 8f5d44567b15b1e7cf0b | Speech and speed | 14 | 27,958.3 | 34,337.2 |

## Final delivery check

The six tapes above account for 3,648,476 blank GET endpoints in the delivered
transcripts. Two earlier deliveries also have audio outside their native clock
spans. The selected `timing/plan.json` files give these tape-relative bounds.

| Tape | Supported tape seconds | Unplaced at start (s) | Unplaced at end (s) | Blank GET endpoints |
| --- | ---: | ---: | ---: | ---: |
| T196 | 275.68158–60,900.68163 | 275.7 | 244.6 | 358 |
| T205 | 108.32778–59,704.32778 | 108.3 | 1,004.0 | 3,946 |

T211 has no blank GET endpoints. Across all 261 delivered transcript TSVs,
3,652,780 start or end fields have no GET. The count includes both segments
and words across all channels. It does not measure elapsed time.

## Native clocks

[Per-span evidence](timing_review.tsv) includes the first and last supported
times and independent checks against the local Apollo Flight Journal. Compare
the beginning of each timestamped call with a distinctive five-word sequence.
Take the median across channels for each timestamp after subtracting the
measured head stagger. Within a 25-second search window 934 of 957 call
timestamps agreed to within three seconds. All 20 initial spans had matches.
Of the expanded set, the 54-second T194 interval starting at GET 17473
has an internal phrase around GET 17518 but no first-word match. Its clock
passes the same tests as the rest. No companion fit was used.

[The T194 review](../../../research/apollo8_interval_review.py) checks six failed
clock ranges in 300-second windows, retaining 11 of 20 under the existing
placement and rate limits. That adds 2,991 seconds. The original review is
unchanged. At T201's tail, 30-second probes across the channels fall from
about -44 dBFS at tape second 27000 to around -62 dBFS after 28000. Speech
also drops sharply. No silence was trimmed or assumed to have a clock.

## Approximate speech placement

[The speech review](../../../research/apollo8_speech_review.py) reads the
numbered HTML files under `N:/Projects/Apollo/Mission Data/Apollo 8/Transcripts/AFJ`.
It binds the source hashes, aligned transcript identities, rate witnesses,
recorded row decisions and validation results. Review files are under
`F:/30-track-processing-metadata/_processing/Apollo_08/interval_candidates/<tape>/<candidate>/`.
The fit uses a single observation per distinct timestamp and a median across
copies of the earliest matching phrase. Five-word phrases must be unique in
the first 18 phrase positions indexed for each journal entry. Four-word
matching yielded a worse T199 median and a worse T209 95th percentile.

The seven reels with IRIG provided calibration. Among 1,724 first-word matches
within 120 seconds, the median measured start was 0.30 seconds after the
journal stamp. The corresponding medians for word indices 1 through 7 were
0.68, 1.01, 1.22, 1.56, 1.79, 2.05 and 2.42 seconds. Use an approximate
0.32 seconds per word with increasing uncertainty. No later phrase can serve
as a position. Channel copies of a call do not provide extra votes.

The moving components near 60 and 120 Hz on raw CH29 and CH30 constrain
speed only. Require both harmonics and agreement between the two channels in
each 30-second window. Exclude the fixed transfer hum. The SG spline uses the
existing default smoothing and leaves out half-hour blocks of speech in three
folds. Rate observations remain available to each fold.

| Tape | Distinct calls | Dual-channel rate windows | Median absolute error | 95th percentile | Largest retained span median |
| --- | ---: | ---: | ---: | ---: | ---: |
| T199 | 310 | 1,801 | 0.70 s | 4.12 s | 1.21 s |
| T209 | 520 | 1,832 | 0.48 s | 4.24 s | 1.90 s |

For this review require at least 20 validation blocks with three calls, a
median under one second and a 95th percentile under five seconds. Restrict
placement to the first and last accepted call in each group of at least three.
Require the 600-second SG support radii to meet, no gap above 180 seconds
between usable observations, and a held-out median of at most two seconds in
each retained span. The estimates have seconds-scale uncertainty and cannot
supply an independent native clock for other tapes. Unresolved channels
T199 CH02/03/04/28 and T209 CH02/03 keep their original timing, with warnings,
and are excluded from the fit.

As a separate diagnostic, correlate boundary phrases with the following
IRIG reel using the measured rows and a rate search in steps of 0.001.
T199 against T202 at 0.958 through 0.972 gave 950 matches, median difference
+0.37 seconds. T209 against archived T211 at 0.970 through 0.985 gave 780,
median +2.26 seconds. Both comparisons include multiple copies of the same
speech. Neither boundary supplies three independent withheld minutes.
Neither extends the selected coverage. Preserve both tails.

## Reproduction

From the repository root, before retiring work audio, run
`uv run python research/apollo8_interval_review.py` and
`uv run python research/apollo8_speech_review.py` to prepare candidates only.
Use the selected plans and [the placement audit](../../../research/apollo8_check_placement.py)
to verify each transcript endpoint against the shared clock and supported spans.

```powershell
uv run python research/apollo8_check_placement.py A8_T194 A8_T199 A8_T201 A8_T202 A8_T204 A8_T209
```

## Render checks

23 December, stage 07b. All 29 channels on each tape passed. Every supported
span contained timed transcript entries. The maximum difference below compares
the rendered tape time with the selected map evaluated at the measured
earlier-row position. This checks application of the map. Speech timing still
has the uncertainty given above.

| Tape | Endpoints with GET | Blank endpoints | Maximum map difference (ms) |
| --- | ---: | ---: | ---: |
| T194 | 2,658,577 | 247,825 | 0.0500 |
| T199 | 1,288,632 | 1,742,088 | 0.0880 |
| T201 | 2,259,136 | 26,730 | 0.0500 |
| T202 | 2,597,916 | 460 | 0.0801 |
| T204 | 2,632,834 | 16,384 | 0.0500 |
| T209 | 1,687,759 | 1,614,989 | 0.0592 |
