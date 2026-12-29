# Apollo 12 Hansen inventory

Checked 23 December 2026. The [fragment counts](hansen_transcripts.tsv)
join the 35 photographed reels to the delivered tape ID, channel number and
fragment index. Columns count files, except for distinct transcript heads
and channels and the inclusive first and last part indices. A zero count
describes these holdings only.

## Transcripts

Read and CRC-checked 252,984 TRS files in all nine ZIPs under
`O:/30-track-audio/hansen_transcripts/`. Each tape ID was already represented
in its mission source inventory. SHA-256 of `Hansen-Transcripts-A12.zip` was
`1925a7c08f5eabf4e914ff2fe11b74e72afa7477b47bd99202398cdfbb2bfd0b`.
The 25,260 Apollo 12 files cover 29 reels.

- T591, T596, T601, T606, T615, T618 and T620 account for 6,725 transcripts
  with no corresponding audio ZIP. Each has at least one file for each of
  29 channels. Request the original transfers.
- T602, T603, T604, T609, T611 and T612 have reel photographs only in this
  comparison. [Digitization notes](digitization.tsv) indicate pending work
  on T602 and T603 and scheduled finishes on T604, T609 and T612. A scheduled
  finish does not establish delivery.
- Across the 22 available originals, 18,535 of 19,314 WAV members have
  matching transcript keys. Preserve all audio for stage 06. The 779
  unmatched WAVs include every fragment on T616 CH02 and CH05 and T617 CH02.
- Comparing SHA-256 of the bytes after `<Episode>` for bodies longer than
  2,048 bytes found 971 distinct matches between T593 and [Apollo 8
  T208](../../8/catalog/T208.md). No other tape pair involving Apollo 12
  matched this test. It cannot detect every mislabeled or re-transcribed copy.

## Working filenames and clock checks

Each reviewed ingest record binds the sorted WAV member names, byte sizes
and ZIP CRCs. Its nominal start is the reel label. The working end adds the
recorded fragment span at capture speed. Preserve all delivered paths in
`source-fragments.tsv`. Obtain GET from independently verified audio timing
and [range zero](range-zero.json).

The following CH30 checks used the first 180 seconds of the indicated
original WAV fragment with `nara_irig.decode_stream` at 8 kHz. The time
column gives the first strict frame, with seconds measured from the start
of that fragment. These observations are provisional.

| Reel | Part | Strict frames | Day and GMT | File seconds |
| --- | ---: | ---: | --- | ---: |
| T590 | 1 | 154 | 317 21:29:26 | 1.315 |
| T590 | 17 | 36 | 318 05:25:26 | 3.657 |
| T593 | 0 | 57 | 318 13:48:17 | 68.383 |
| T594 | 0 | 75 | 318 17:35:37 | 49.061 |
| T599 | 1 | 81 | 320 16:01:23 | 3.401 |
| T599 | 17 | 40 | 320 23:55:16 | 3.566 |
| T614 | 0 | 92 | 325 11:03:54 | 45.782 |

T590's four-digit hours preserve elapsed differences across all 35 parts
per channel. Its part 34 sample produced only two strict frames and an
inconsistent day 310. Check the tail independently. T599 names repeat
T594's HR2L and start, but the reel reads HR1L on 16 November. The
photographed recorder 1 assignments agree with the prominence of FIDO and
RETRO on delivered CH13 and EECOM on CH15 in Hansen transcripts. Those
calls support the recorder choice only. Stage 10 still has to establish
each position.

T594 CH21–24 and CH29–30 end about 13 s later than the other channels.
T598 CH11–14 and CH16 end about 30 s earlier. The last member sizes agree
with those differences. Keep the individual endpoints for alignment.
