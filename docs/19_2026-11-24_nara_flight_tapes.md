# NARA flight tapes: IRIG-B respeed and transcription

## Adding a delivery

Follow [SG-NARA-RETIME in the project to-do list](../TODO.md#apollo-15).
Ingest, verify and process each new NARA delivery when it arrives. Update the
[SG playback edit and transcript](apollo15_sg_export.md#timecoded-flight-tapes)
with verified passages from each batch. Leave 30-track timing unchanged. After the
owner confirms the last delivery, combine all batches for **one** 30-track refit.
Use verified IRIG-B as the clock. Use speech to identify the correct copy and
head row, and transcript anchors to bridge gaps.

Archive the original ZIPs under `Audio/NARA/deliveries/YYYY-MM-DD` and verify SHA-256
for each ZIP and member. Preserve member filenames under the matching local ID,
for example `NARA/255-PAOa-615-AAA/255-pao-615-aaa-tr1.mp3`. Set
`A15_NARA_AUDIO_ROOT` to the verified working copy and `A15_PROCESSING_ROOT` to a
fresh processing directory. Scope the commands below to the new tapes. Only use
`all` for an isolated batch. Check the survey even on mono reels.

Before sharing a timing map, inspect the pairwise matches in `align/*.json`.
Compare the delays of common strict labels over time and use the audio edges
(timecode band suppressed) for weak or absent labels. A static cut offset is
expected. A switch between head rows can move speech by about 0.68 s. Investigate
variable speed, disconnected tracks, assumed starts and conflicting rows before
using the result as a reference. Check each map segment separately.

Use the existing SG transcript anchors on **both** kinds of recording. For a
time-coded mix, run the five stages below, then run the following in PowerShell
on the verified ASR edition. Each identity directory contains `source.json`.

```powershell
$store = "$env:A15_PROCESSING_ROOT/sg_nara/retimed_transcripts"
uv run python scripts/run.py nara_retimed_transcribe.py verify --tape all
$ids = (Get-ChildItem "$store/asr-*/sources/sg_nara/*/*/source.json").DirectoryName
uv run python scripts/run.py nara_anchors.py $ids --out "$env:A15_PROCESSING_ROOT/anchors"
```

For uncoded mono audio, decode the original once and use the same SG recognizer.
Example for GOSS 03190, with catalog GET bounds as a search hint.

```powershell
$raw = "$env:A15_PROCESSING_ROOT/uncoded"
New-Item -ItemType Directory -Force $raw
ffmpeg -v error -xerror -n -i "$env:A15_NARA_AUDIO_ROOT/255-AVTa-15-03190/255-avt-15-03190.mp3" -c:a pcm_s24le "$raw/03190.wav"
uv run python scripts/run.py sg_transcribe.py run --sg-root $raw --reel 03190 --batch-size 8 --prep-workers 4
uv run python scripts/run.py sg_transcribe.py verify --sg-root $raw --reel 03190
$id = (Get-ChildItem "$env:A15_PROCESSING_ROOT/sg/timing_transcripts/asr-*/sources/sg/03190/*/source.json").DirectoryName
uv run python scripts/run.py nara_anchors.py $id --get 294:41:45 295:53:09 --out "$env:A15_PROCESSING_ROOT/anchors"
```

`nara_anchors.py` reads the reconciled TEC and journal events and corrected PAO
rows from stage 02. It reuses `md_sg` for PAO separation, offset voting, word
matches and rejection flags, then `sg_drift_fit` for an independent candidate.
Keep all anchor rows. For mixes, `map_minus_transcript_s` uses the segment's
timecode clock before any voice-row correction. Check support gaps, replays,
anchor distribution and held-out audio before adopting a fit. For GOSS see
[waveform checks](apollo15_sg_export.md#goss-reels). A clock transferred from a
30-track tape cannot independently date that same tape.

For a weak mix, transcribe individual retimed tracks with `sg_transcribe.py`
using a folder of hard links to the WAVs. Run `nara_anchors.py` on those identities
with `--renders "$env:A15_PROCESSING_ROOT/sg_nara/respeed"`. The sparse call
check in `timed_matches.tsv` uses the correct segment for each word. PAO headers
can cover several reports. Keep them separate from verified call times.

Append each delivery to the [overlap catalog](../MISSION_DATA/15/catalog/nara_overlap.tsv).
Intersect each mapped segment with `historical_delivery.tsv`. Record full extent
and actual IRIG support separately. Count only intervals between accepted frames
less than 30 seconds apart. Keep catalog-only overlaps separate. The final pass
uses distinct `combined_refit` tapes across all deliveries, including overlaps still
awaiting a voice match. Reuse existing IRIG tapes as checks. Review the prior
`timing/anchors/events.tsv` and any competing clocks before fitting.

Store the batch manifest and processing evidence under
`Audio/nara_retimed/review/YYYY-MM-DD/`. Add reviewed passages to the SG edit
without changing the original first-pass manifests. For 16 December the [waveform matches](../MISSION_DATA/15/catalog/nara_matches_2026-12-16.tsv)
are eight-second CH15 comparisons using `sg_replay.match`. Each center is bracketed
by supported IRIG and has another match within 60 s agreeing within 0.35 s.
Positive differences mean the current 30-track copy plays later than the NARA
map. These readings precede voice-row correction. They are evidence for the
combined fit, not correction values to apply directly.

## 19 December 2026 delivery

The four 052754Z ZIPs contain 19 mono MP3s. The owner confirmed that three
tracks constitute a complete delivery on 616 and 639. The
[track inventory](../MISSION_DATA/15/catalog/nara_tracks_2026-12-19.tsv)
gives examples in rendered file seconds. A track can carry several feeds.
In particular 627 track 3 and 634 track 4 include production coordination,
cue lights and countdowns. Comtech checks occur on several reels. On 616 the
news at 13606 s is Allen reading to the crew. The owner also identified
[unused ground coordination on Apollo 13](../MISSION_DATA/13/README.md#seven-track-audio-and-ground-coordination).

Under the mission Audio folder see NARA/deliveries/2026-12-19 for originals
and nara_retimed/review/2026-12-19 for the ZIP and member hashes, render hashes,
segments, processing.zip and matched 24-bit listening excerpts. The excerpts
use identical bounds, no gain changes and no additional filtering. Compare
627 tracks 1 and 3 at 10367 s and 634 tracks 1 and 4 at 7808 s. The five mixes
and all 19 individual tracks have verified ASR identities and anchor tables.
Use the WAVs and metadata in nara_retimed for playback builds. Leave the
first edition's manifest and segments unchanged.

### Clock review

All tracks have measured programme placements. The accepted audio edges
have absolute drift below 0.2 ppm. On 627 the link to track 4 is via 1,
on 634 via 2. The unsuccessful pairwise searches are in the alignment JSON.
623, 627 and 634 use the standard strict maps. Their supported GET spans
sum to 22605, 14169 and 7086 seconds respectively, counting each tape once.
The gaps include interpolated playback. Keep them out of the independent fit.

612 had no strict frames and 616 had 14 scattered reads. Their initial survey
and strict results remain in the archive. For these two reels the recorded
map uses the carrier method of research/sg_653_clock.py. See weak.py,
scaled.py and blocks.py in processing.zip. Use a sequential 8 kHz decode,
track the 1 kHz carrier phase and search the BCD and binary fields independently
over a full day for each of 128 blocks. Scale 612 track 4 by 1/7 before
envelope clipping. Require the expected day, positive marker separation,
positive margins and agreement on the second. Sample the measured phase
grid at whole seconds inside accepted blocks and apply the usual chain,
segment and spline checks to those samples. The map records block_seconds.
These are carrier-derived seconds within decoded blocks, not individual
strict frames. The overlap catalog labels the basis separately. Do not
replace these maps by rerunning the strict survey alone.

* 612 track 4 supplies 21914 accepted carrier seconds. Independent track 1
  block starts agree within 2.3 ms except for one 42 ms difference. The
  speech comparison with T510078 is centred on zero.
* 616 track 1 supplies 12163 accepted seconds through GET 049:04:47.
  Three valid track 2 starts around the briefing differ by at most 91 ms.
  An isolated 1009 Hz peak in source second 21766 does not continue.
  Beyond the clock loss, 1445 additional CH15 comparisons are in 616_tail.tsv.
  T510080 minus extrapolated GET grows to a median +17.225 s in file
  seconds 22000 to 23000. The same late error is visible against IA 549
  and the timed transcript. Keep IA 549 there. See SG-616-CLOCK.
* Retain rejected day labels in the block tables. Secondary checks on
  627 and 634 help test interpolation but do not extend strict coverage.

The [6208 comparisons](../MISSION_DATA/15/catalog/nara_matches_2026-12-19.tsv)
use CH15 except T510095, where the delivered programme is on CH14. Each
eight-second window has another consistent match within 60 seconds.
These can include common background noise. Inspect the words, main copy
and voice row before fitting. T510078 and T510085 have zero median
difference on the 25 ms grid. The 5th to 95th percentiles are -8.750 to
-0.445 s on T510080, +1.875 to +6.850 s on T510088 and +0.675 to +5.275 s
on T510095. Keep the [combined hold](../TODO.md#apollo-15).

## 19 December 2026 order 172559Z

The David Woods order is separate from 052754Z above. Four ZIPs contain
20 mono 44.1 kHz 128 kbps MP3s, four each on reels 609, 622, 626, 630 and 638.
The ZIPs are in Audio/NARA/deliveries/2026-12-19. Use
Audio/nara_retimed/review/2026-12-19-172559Z for the second manifest,
segments, evidence and checksums.

The owner requested smaller WAVs on this order. MP3 has no fixed PCM
bit depth. New renders use 16-bit mono PCM at the original 44.1 kHz.
All five files on each tape have the same frame count. The render version
and subtype distinguish them from the earlier 24-bit edition. The
`decoded_int24_sha256` field uses the existing sg_refit convention for
both editions. Decode as int32 and shift right by eight before hashing.
The earlier masters retain their original bytes.

### Clock evidence

The strict survey and original alignment and map results are retained.
For weak intervals, use the dual-field carrier method described above.
The raw and scaled searches track the same carrier. Scaling by 1/7 only
changes the input to the envelope detector. Reject incorrect days,
including blocks straddling midnight with the wrong day at the first
second. The saved input arrays give the actual observations for the
final maps. Use the same chain, spline and coverage rules as the strict
survey. Do not count extrapolation or gaps of 30 seconds or more.

* On 609 add the first three decoded blocks on track 3. On 622 use early
  blocks on track 2 before the first sustained strict run. The 622 track
  1 timecode and programme placements differ by 680 ms. Keep them separate.
* On 626 track 3 the measured programme start is 0.506891 s and the clock
  start is 1.1899 s. Track 4 could not be placed by the sparse search.
  A 60-second grid finds a 39 ms difference from track 3 and a 546 ms
  difference from track 1. Shared timecode seconds support the 546 ms
  start. Track 4 also carries a copy another 683 ms away, especially
  in the last third. Keep the alternate peaks in track626.tsv. The map
  supplements strict timecode with early track 3 and middle tracks 3 and 4.
* On 630 no strict chain qualified. Track 2 supplies the first five
  accepted blocks, then track 4 supplies the remaining clock. Independent
  track 2 and 4 carrier seconds in their overlap have a median difference
  under 1 ms. The clock spans GET 129:43:39 to 135:39:44 with gaps.
* On 638 independent programme measurements show that tracks 1 and 2
  move together relative to 3 and 4. The change reaches 84.4 ms between
  source seconds 12147 and 12472. Use track 4 as reference. The knots
  in `slip_s` give tape seconds and extra file placement in seconds.
  Apply this placement before pooling strict frames and invert it when
  sampling each file on the one shared map. Each of nine independent
  common labels within the transition agrees to within 0.7 ms. Map
  residual RMS falls from 1.099 to 0.378 ms. See clock638.py and
  track638.tsv in the processing archive.

All 25 renders have zero clipped samples and total 50,413,953,240 bytes.
On 638, 102 rendered waveform comparisons with peak prominence above 1.7
agree within 0.753 ms. The 20 individual tracks and five mixes passed
transcription verification. All five mixes have transcript fits. Track 4
on 609 and 638 lacks enough independent text for a fit. Keep the recognizer
output, rejected anchors and these tracks on their common tape clock.

The [track survey](../MISSION_DATA/15/catalog/nara_tracks_2026-12-19_172559Z.tsv)
identifies the other feeds. The [6,938 matched windows](../MISSION_DATA/15/catalog/nara_matches_2026-12-19_172559Z.tsv)
compare CH15 to the tape map before voice placement. They include correlated
windows and repeated material. Review the bounding timecode readings and
the speech before using any as anchors. Zero matches on an overlapping
tape does not rule out a simultaneous feed on another channel.

In processing.zip, opening_clocks.tsv distinguishes 75 openings bracketed
by labels under 30 seconds apart, 49 interpolated across wider gaps and
one extrapolated (630 track 1, 676.56 s). The first label on 630 is at
1068.7 s. The spoken 129:37 agrees to the minute. The separate 183:51
opening is measured on the already scheduled reel 639. Keep raw map GET
in segments.tsv. For playback subtract the measured voice delay of 683 ms
on 609 and 680 ms on 622. Against T510075 and T510085, respectively, the
637 and 148 strong track 1 comparisons both give a median of −675 ms
on a 25 ms grid. No fixed row correction is established for the other
three reels. Review them again at the combined retiming pass.

## Original flight tape edition

`scripts/sg-audio/01_sg-nara/` respeeds the digitized NARA "Historical Apollo 15 Flight Tape" recordings
(`255-PAOa-608-AAA` and `640-AAA`..`655-AAA`, GET -002:22 to 285:49) to mission rate from the
IRIG-B timecode recorded on them, and transcribes the result with the same recognizer as
`sg_retimed_transcribe.py`. The decoder is a vectorized reimplementation of the logic of
`Apollo_Audio_Processing/processing_scripts/irig_b.py` (SBS check of option `-m`), fast enough to
search every file of every tape in full.

```
uv run python scripts/run.py nara_irig_survey.py --tape all --workers 14   # 1: decode IRIG-B, all files
uv run python scripts/run.py nara_align.py --tape all --workers 8          # 2: file start offsets
uv run python scripts/run.py nara_tape_map.py --tape all                   # 3: one timing map per tape
uv run python scripts/run.py nara_respeed.py --tape all --workers 4        # 4: render (genus can share)
uv run python scripts/run.py nara_retimed_transcribe.py run --tape all --batch-size 8 --prep-workers 4
```

Products are under `F:/Apollo_15_data/processing/sg_nara/` (`irig/`, `align/`, `maps/`, `respeed/`,
`retimed_transcripts/`). Each step binds its output to the checksums of its inputs and of its own
source, reuses a matching output, and moves a stale one aside.

## What the recordings are

- Four mono MP3 files per tape (`-tr1`..`-tr4`, 44.1 kHz, 128 kb/s), about 6 h 25 min each.
- The playback head did not sit on the tape's track pitch. Each file is a mix of neighbouring recorded
  tracks, and the timecode track moves between files from tape to tape and drifts within a tape.
  Usually one file carries it for 70-87 % of the tape, and it bleeds onto a neighbour some of the time
  (640 and 642 carry it on three files).
- All four files of a tape come from one simultaneous capture through one transport. They were cut at
  different start points: 0-6 s apart on most tapes, 44 s on 655 and 80 s on 650. Where two files
  both carry timecode, their offset is constant to a fraction of a millisecond for the whole tape
  (640 tr1/tr4: 0.0002 s at every hour, 0.00 ppm drift). One start offset per file is therefore
  enough, and one timing map serves all four files.
- The CSM Vox tapes (602-605, stereo) and the DSE dumps (AVT 15-03413/03414) carry no timecode on
  either channel. They are surveyed but not respeeded.
- **653-AAA** gave only three strict frames in this pass. The [18 December
  review](../MISSION_DATA/15/catalog/nara_653/README.md) recovered a weak clock on
  track 4 and found a temporary programme delay on track 1. The original render is unchanged.

## 1. Survey (`nara_irig_survey.py`, `nara_irig.py`)

The decoder demodulates the 1 kHz carrier and tracks the 10 ms symbol clock (acquisition over 12
symbols and ±1.2 % in speed, then a phase/period loop). Each symbol is classified by the
envelope level in its 2-5 ms and 5-8 ms windows. A **strict** frame has all 11 position markers in
place, its fields in range, and straight binary seconds equal to its hours, minutes and seconds.
Other frame candidates (at least 9 markers) carry timing only. A frame's time is the leading edge of
Pr, in original-file seconds of the sequential ffmpeg decode. On a synthetic signal played 0.3 % fast,
times are within 0.5 ms (`tests/test_sg_nara.py`). The SBS check does not cover the day field. Misread
days and hours do occur on weak files; step 3 removes them.

## 2. Alignment (`nara_align.py`)

Evidence for each pair of files:

- `irig`: the same strict second on both files (median offset; MAD ≤ 2 ms);
- `irig_candidates`: strict frames on one file against frame candidates (timecode bleed) on the other,
  paired by decoded label. Misread labels scatter, so the dominant offset cluster is taken;
- `audio`: GCC-PHAT of the programme (8 kHz, IRIG band 550-1600 Hz removed, 16 windows of 20 s,
  ±150 s search, Tukey tapers). At least 5 windows must agree within 25 ms, and a drift above 10 ppm
  (a separate pass) is rejected. Where both kinds of evidence exist, audio reproduces the timecode
  offsets to 0.02 ms (640, 642).

**Timecode and programme sit 0.683 s apart on several tapes.** On 608, 644, 646, 650 and 652, the file
offsets measured on the timecode differ from those measured on the voice by a constant 680-684 ms
(for example, 650 tr1-tr3 is -80.405 s on timecode and -79.721 s on voice, both constant over the
tape). The same value on independent tapes points at fixed head geometry: the timecode track and the
voice tracks do not sit at the same along-tape position. Two placements are therefore kept:

- `start_s` (programme): audio first, timecode only where there is no audio link. Rendered files keep
  their speech mutually aligned, with no echo between files in the mix or in Audition.
- `clock_start_s` (timecode): timecode evidence only. The map pools frames with it.

The rate correction does not depend on this: the speed curve changes by a few ppm per minute. GET is
that of the timecode. Whether voice on a given tape is 0 or 0.683 s from it is **open**; it can be
calibrated where the respeeded tapes overlap the GET-placed IA SG reels (640, 641).

651-AAA: tr1, tr2 and tr4 share no programme or timecode with the timecode file tr3. They are rendered
at the reference file's start (`start_assumed`). Their rate correction holds, but their GET placement
is provisional by the unknown cut offset (usually under 6 s).

## 3. Timing map (`nara_tape_map.py`)

Strict frames from all files are pooled on the tape axis. Duplicates of the same second are merged.
Frames are chained when their offsets o = GMT - t agree within 10 ms + 0.5 % of the elapsed time, and
every frame joins whichever open chain it continues, so a misread frame forms a short orphan chain
instead of breaking the run. Chains under 8 frames are dropped. Chains join one segment when the line
fits on either side agree at the gap centre (50 ms + 0.4 % of the gap); otherwise the clock stepped (a
recorder stop) and a new segment starts. Every tape turned out to be one segment.

Per segment, frames are binned at 10 s and a cubic smoothing spline (λ = 1000) is fitted. λ was chosen
on 608 and 640: there, the spline's rate matches independent 60 s line fits to 10-14 ppm rms, while
GCV's choice follows the noise (up to 7,000 ppm at a segment end). If the rate leaves −0.5..+1 %, λ is
raised tenfold, which happens on sparse tapes such as 654. Beyond the frames, the rate is held at a
60 s line fit of the segment end. Across gaps between segments it ramps linearly.

D(τ) = ∫ o'(τ) dτ gives output seconds u = τ + D(τ), and GET = u + c for each segment.

| tape | strict frames | timecode coverage | rate ppm (min..max) | added s | residual rms ms | GET first..last |
|---|---|---|---|---|---|---|
| 608-AAA | 11,123 | 77 % | 1441..6198 | 88.0 | 0.505 | -002:21:5..003:56:33 |
| 640-AAA | 9,974 | 80 % | 392..2960 | 44.2 | 0.347 | 189:26:29..195:49:45 |
| 641-AAA | 9,424 | 94 % | 1746..4372 | 71.4 | 0.328 | 195:28:35..201:53:17 |
| 642-AAA | 13,266 | 92 % | 378..3356 | 45.2 | 0.374 | 201:35:58..207:56:42 |
| 643-AAA | 11,954 | 98 % | 1362..4675 | 72.8 | 0.328 | 207:26:18..213:50:14 |
| 644-AAA | 15,847 | 98 % | 161..3049 | 37.6 | 0.286 | 213:32:52..219:53:29 |
| 645-AAA | 10,326 | 91 % | 916..4357 | 61.5 | 0.776 | 219:46:15..226:07:55 |
| 646-AAA | 9,908 | 94 % | 416..2976 | 39.0 | 0.343 | 225:26:39..231:50:38 |
| 647-AAA | 10,047 | 77 % | 1181..4422 | 65.8 | 0.281 | 231:26:01..237:48:13 |
| 648-AAA | 12,165 | 99 % | -141..2596 | 34.5 | 0.284 | 237:26:19..243:47:57 |
| 649-AAA | 10,891 | 96 % | 1428..4278 | 63.1 | 0.311 | 243:33:25..249:52:48 |
| 650-AAA | 13,834 | 96 % | -374..2681 | 32.2 | 0.296 | 249:27:33..255:50:45 |
| 651-AAA | 7,477 | 45 % | 1744..4359 | 67.8 | 0.279 | 255:29:02..261:49:37 |
| 652-AAA | 12,728 | 99 % | 200..2927 | 33.2 | 0.309 | 261:26:24..267:48:49 |
| 653-AAA | 3 | none in strict pass | not respeeded | | | see 18 December review |
| 654-AAA | 1,274 | 29 % | 624..2274 | 39.7 | 0.433 | 273:32:36..279:30:39 |
| 655-AAA | 16,883 | 99 % | 832..4348 | 64.8 | 0.329 | 279:26:05..285:48:42 |

Coverage is the union of tape time supported by frames less than 30 s apart, from all files
together. Outside it, the rate is held or interpolated; nothing is forced into the gaps.

## 4. Render (`nara_respeed.py`)

Every file is resampled through one inverse map at its `start_s`, using `sg_respeed.sinc_at` (64-tap
Kaiser sinc). All outputs of a tape have the same length and timeline: `<tape>_tr1..4.wav` (mono,
24-bit in the original edition, 16-bit from order 172559Z) and `<tape>_mix.wav`. The mix is the equal-weight mean of the files with each file gated out,
with 1 s ramps, within 3 s of its own timecode frame candidates, so IRIG-B does not reach the
recognizer. Where every file carries timecode the plain mean is used.

**Transcription.** `nara_retimed_transcribe.py` is `sg_retimed_transcribe.py` with the 16 tape
mixes as sources (102.4 h), its own store and lock, and the same recognizer defaults. A test window on
640 (output 9,360-9,960 s) transcribed cleanly: the press briefing with Jack Schmitt on the
Hadley-Apennine geology, with no timecode artefacts.

**Check.** Decoding the timecode in the respeeded 640 tr4 gives labels equal to u + c to 0.02 ms
median (0.52 ms rms). The rate error left in each hour is ≤ 0.25 ppm, against 400-3,000 ppm before. On 655
(rendered on genus): -0.03 ms median, 0.33 ms rms, 0.00 ppm in every hour.

**Genus.** A tape being rendered holds `respeed/<tape>.lock`, so render processes on this machine and on
genus (`bfeist@192.168.0.3`, Ubuntu; `/mnt/f` and `/mnt/d` are this machine's shares) share one list.
Genus uses its own venv, `~/.local/share/apollo15-nara-venv`, with this repo's locked numpy, scipy,
numba and soundfile; the denoise cluster's venv is left alone. Its ffmpeg 8.0.1 decodes the MP3s
bit-identically to this machine's 9.0.1 (same SHA-256 for 300 s of 640 tr4 and all of AVT 03413).
The command is in `nara_respeed.py`'s docstring.

## Voice placement

Stage 07a v3 applies the [voice offsets](../MISSION_DATA/15/catalog/nara_voice/nara_voice_offsets.json)
measured on 26 November ([method](23_2026-11-26_head_rows_and_real_time.md)).
The [project to-do list](../TODO.md#apollo-15) tracks the remaining work on 651, 653 and 655.
