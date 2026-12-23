# IA 597 timing and CAPCOM joins, 19 December 2026

The staged IA 597 recording runs about 9.7 seconds early against NARA 653 at
the outgoing join. It also follows a different programme during part of the
press conference. At that interval's opening and closing, direct matches to
653 track 3 move by approximately −4.29 and +4.29 seconds. Applying the
continuous clock correction alone would leave the programme mismatch.

Run `uv run python research/sg_597_review.py` to reproduce the measurements.
The script verifies the recovered clock map against the Processing records
inventory and checks the SHA-256 and decoded sample count of the NARA 653,
IA 597 and T510109 CH15 MP3s against the previous review. The staged manifest
places IA 597 file zero at GET 966422.126 and switches to CAPCOM at 977949.126.

## Drift and programme transitions

Four-second waveform queries are spaced six seconds apart. Strong matches
have spectral correlation of at least 0.50 and beat the next peak outside
one second by at least 0.08. Add 0.00844 s to the 653 clock for track 3, using
the independent 652 calibration. The measured IA correction is the resulting
NARA GET minus scheduled IA GET. Fit a cubic correction and two programme
steps using 829 accepted matches and reserve one full minute out of every
five for validation. The median absolute error on 194 held-out matches was
15 ms, the 95th percentile was 32 ms, and the maximum was 55 ms. A quadratic
gave 96 ms at the 95th percentile. These errors measure agreement with
the recovered NARA clock and its voice placement.

Two-second queries spaced one second apart bracket the changes. Query
centres at IA seconds 6930 and 6937 place the first change between them.
Centres at 9940 and 9943 bracket the second. The centres have two-second
support, so they cannot qualify a sample-level cut. The first change makes
the IA-to-GET mapping overlap and the second makes it skip forward. Track 3
and other feeds need checking for words in the affected spans. The high
score at 9960 disagrees with the surrounding sequence and is retained in the
boundary table. The coefficients describe the measured matches and are
unsuitable as a single inverse render map across the changes.

## CAPCOM joins

- Incoming. Forty-four CH15 matches with IA centres between seconds 6 and
  176 give the same direction of offset as 653. The first match falls at
  GET 966427.782, about 0.34 s earlier than the current IA schedule. The
  comparison has no strong match within the first six seconds. Listen across
  this join to establish whether any word crosses the switch.
- Outgoing. IA seconds 11518, 11520 and 11522 match CH15 at GET 977949.832,
  977951.832 and 977953.832. These calls play on both sides of the scheduled
  977949.126 join. The 4 s windows overlap in source content, confirming a
  repeated passage. The accepted match at IA 11598 is beyond the played
  segment and differs from the local trend. It does not extend the fit.

The next review should use track 3 across the programme changes, audition
both CAPCOM joins and verify that the chosen edit preserves each call once.
The fit and tables are review evidence. See SG-597 and SG-653 in the
[mission register](../../review/issues.tsv).
