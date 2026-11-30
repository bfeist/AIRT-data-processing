# Faint IRIG-B on Apollo 17 Internet Archive 796-AAA (research, 2026-11-29)

Read-only test. Can the Apollo 15 IRIG techniques decode the faint time code under the speech on
`D:/! Media Files/A17/Internet Archive/796-AAA.mp3` (and `796-AAA_unreversed.mp3`)?

**Yes.** Both files decode to the same continuous time code: **1972-12-12 23:39:17 to 1972-12-13
02:38:30 GMT** (IRIG days 347-348; 1972 is a leap year, so day 348 is 13 December). The decoded
span runs from forward second 659 to 11,312. It is one segment with no recorder stop. The frame
residual against the stage-07i curve is 0.31-0.32 ms rms (p99 0.8-0.9 ms).

## Findings

1. **The time code is real IRIG-B.** The carrier sits at 1007-1012 Hz. The narrowband envelope
   carries a line at exactly carrier/10, which is 100 symbols/s locked to the carrier. Folding at
   1000 carrier cycles shows P markers every 10 symbols.
2. **`796-AAA.mp3` is time-reversed.** The IRIG-B template fits it reversed (correlation 0.50-0.60)
   much better than forward (0.34-0.38). `796-AAA_unreversed.mp3` fits forward. Frame times agree
   to 0.1 s after mapping the reversed file's second t to 11,665 − t.
   - The `_unreversed` header claims 4 h 41 m, but ffmpeg returns no audio past 11,665 s. That is
     a bad VBR length estimate, not extra content.
3. **The stock decoder finds nothing** (`nara_irig.decode_stream`: 0 candidates in 300 s). The
   pulses are below the speech symbol by symbol. Narrowing the envelope filter
   (`weak_decode.py`, 80-400 Hz, magnitude or coherent) still gives 0.
4. **The carrier-clock front end works** (`carrier_clock.py`).
   - The carrier line is narrow: 72 % of its power lies within ±0.25 Hz over a minute. A 2 Hz
     phase track therefore holds through the speech.
   - IRIG-B has exactly 10 carrier cycles per symbol. Each cycle gets one coherent in-phase
     amplitude.
   - Symbol phase is fitted per 1000 symbols. Levels come from cycles 0-1 (always high) and 8-9
     (always low).
   - Symbols are handed unchanged to the project's `nara_irig.frames_from_symbols` (marker-pair
     framing, strict check: 11 markers, no stray marker, SBS equal to h:m:s).
   - All 8 cycle-boundary alignments are tried per 60 s block, keeping the best frame per second.
     This mirrors how `irig_clock.py` tries several filters and polarities.
   - Result: 724 strict frames (reversed file) and 733 (forward file) from about 11,000 frames
     on the tape.
5. **Consistency, using stage 07i's `irig_timing.IrigCurve` unchanged.** It removes the rate
   trend and then applies the NARA chains, segments and 10 s spline.
   - 677 and 682 frames form one segment. 47 and 51 are rejected; these are misread labels, the
     scattered day votes other than 347/348.
   - Coverage is 4,576 / 4,652 s inside spans whose frames are at most 60 s apart.
6. **Speed.** The transfer plays fast, and increasingly so: 1.0069 at the start to 1.0114 at the
   end (clock seconds per file second). These figures are smoothed every 10 minutes. The carrier
   frequency agrees.

Context (not checked here against transcripts): Apollo 17 EVA-2 ended at about 02:05 GMT on
13 December, so this reel spans the last 2.5 h of EVA-2 and about 30 min after it.

## Commands

```
uv run python research/a17_796_irig/spectrum.py FILE 300,3600,9000 60          # carrier lines
uv run python research/a17_796_irig/fold.py FILE 3600 120                       # symbol-rate line
uv run python research/a17_796_irig/try_decode.py FILE 3600 300                 # stock NARA decoder
uv run python research/a17_796_irig/decode.py ".../796-AAA.mp3" --reverse --out research/a17_796_irig/out/796-AAA_reversed.json
uv run python research/a17_796_irig/decode.py ".../796-AAA_unreversed.mp3" --out research/a17_796_irig/out/796-AAA_unreversed.json
uv run python research/a17_796_irig/analyze.py research/a17_796_irig/out/796-AAA_reversed.json
```

A full decode takes about 4 minutes per file. Outputs are in `out/`: frame JSON (file seconds,
fields, quality, strict flag) and the per-block log.

## Open

- **Yield is about 6.5 % of frames.** Soft sequence decoding would raise it substantially. That
  means using the fixed 1000-cycle frame spacing and the +1 s per frame label to pick one clock
  hypothesis per block from the soft bits of every frame, rather than requiring every symbol of
  a frame to be right.
- **This front end could reach other faint time codes.** It might apply to the Apollo 15
  channels where time code only bleeds in (`research/event_check/timecode_bleed.py`). Not tried.
