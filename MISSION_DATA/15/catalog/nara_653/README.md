# Apollo 15 reel 653 clock review, 18 December 2026

The original survey found three strict frames. Track 4 also carries a weak
IRIG-B signal throughout the reel. The recovered clock supports a review of
GET 267:26:03 through 273:49:26. Track 3 follows the controller speech during
the press conference. Track 1 carries a copy delayed by about 4.29 seconds
for roughly 50 minutes. A single voice offset for track 1 would misplace
those calls.

## Reproduction

Run `uv run python research/sg_653_clock.py` with the original NARA MP3s, the
staged A15 audio, the AiRT2 checkout and the local IA anchor tables available.
[Sources](sources.tsv) records compressed SHA-256 hashes and decoded byte
counts. The script writes only to `.local/airt15/sg-653`. The full comparisons,
including weak and competing matches, are in `comparisons.tsv` and `direct.tsv`
there. The candidate map uses seconds from the sequential 8 kHz track 4
decode. No playback, 30-track timing or archive changes were made.

## Clock evidence

Track the phase of the approximately 1003 Hz carrier, then sample the
demodulated amplitude once per carrier cycle. Locate the marker pair in each
block and read the day from its averaged symbols. Search all 86,400 UTC
starts twice using separate symbols for BCD hours, minutes and seconds and
straight binary seconds. Neither search takes a time hint from another reel,
the transcript or a preceding block. Shifting only the binary symbols in the
first block by seven frames changed that answer from 61203 to 61210 while
BCD stayed at 61203.

All 128 [blocks](blocks.tsv) have positive separation between the eleven
markers and the other symbols. Both fields agree on every start, on day 218.
The blocks span 23,004 seconds. This measures block timing, with carrier
phase for interpolation within each block. Individual seconds have not passed
the production decoder. The first and last second labels are 17:00:03 and
23:23:26 UTC. GET uses day 207 at 13:34 UTC as zero. The inferred GET origin
on the carrier grid varies by 1 ms. This spread does not measure absolute
voice accuracy. The candidate map stops at the observed limits.

## Voice evidence

The [summary](summary.tsv) uses four-second spectral comparisons at 25 ms
spacing within each search. A strong match scores at least 0.50 and beats the
next peak outside one second by at least 0.08. For external references, delta
is scheduled GET minus the track 4 clock evaluated at the query file second.
CH15 means scheduled CAPCOM inserts. Alternate CH15 uses T510109 at its own
range under IA 597. These are comparisons against existing fits.

- Estimate voice placement from staged 652 alone. Add 0.48382 s for track 1
  and 0.00844 s for track 3. At the other end, all 15 strong track 1 matches
  against 654 fall within 10 ms of that estimate and all six track 3 matches
  within 21 ms. The grid limits precision.
- For direct track 3 to track 1 matches, delta is the difference between the
  clock readings at the matching file positions. The median moves from
  −0.4763 s to +3.8118 s and back to −0.4766 s. All 735 strong middle
  matches agree within 2 ms of the middle median. The [boundary samples](boundaries.tsv)
  bracket the changes at track 3 seconds 10566–10570 and 13566–13578.
  Preserve the isolated +11.0935 s result at 578. Longer 8, 12 and 16 s
  queries there favor the usual offset weakly. No cut is established there.
- Transfer all 77 [IA 597 transcript anchors](anchors.tsv), including flagged
  rows, by matching the waveform to each track. No TEC time enters the search.
  Track 3 is within two seconds of 76 stamps. AS15_TEC-p1429-r03 is 2.608 s
  late. Of the 36 anchors in the delayed interval, track 1 is a median
  4.801 s late and track 3 is 0.514 s late. In that interval the alternate
  controller channel agrees within 0.47 s at 251 strong track 3 matches.
- Staged IA 597 follows the delayed programme. Across 880 strong matches its
  scheduled time relative to track 1 after the 652 calibration goes from
  +0.308 s to −9.715 s. The last match is at IA GET 977931.701 versus
  977941.416 on 653. Both end measurements fall outside the temporary delay.
  The drift and the programme switch need separate treatment.

See SG-653 and SG-597 in the [register](../../review/issues.tsv). The
existing production fit and the owner hold on combined retiming remain in place.
