# Restoring the Apollo 7 Mission Control 30-track recordings

[Source inventory](catalog/source_inventory.tsv) · [Tape identities](catalog/tape_identities.tsv) · [GET intervals](catalog/get_intervals.tsv) · [Channel catalogs](catalog/) · [Editorial decisions](review/) · [Current work](../../TODO.md#apollo-7)

**Archived edition, 18 December 2026.** The Apollo 7 archive holds **348 mono WAVs and
348 timed transcripts from 12 reels**. Each reel has 29 delivered channels, CH02 through
CH30. The WAVs contain 5,456.62 track-hours at 8 kHz, 16-bit PCM. The channel key
assigns 326 files to recorded tracks. The other 22 remain available under their
original channel numbers.

Open `O:/30-track-audio/Apollo_07_30-Track/final/A7_tape_channel_key.xlsx` to find a loop.
For a given reel and channel, open the WAV and `timed_transcript.tsv` together.
A blank ground elapsed time (GET) means the recording has a local time but lacks a
verified position on the mission clock. [Reading the archive](#8-reading-the-archive)
explains the filenames, time columns and supporting records.

## Executive summary

The Apollo 7 recordings preserve exchanges between flight controllers on two
30-track recorders, HR1 and HR2. The most useful clock is on the tapes themselves.
On all 12 archived reels, delivered CH30 carries IRIG-B time code. Its waveform
reveals changes in tape speed. Its decoded frames can also tell us when an exchange
happened. These two uses of the signal have different requirements.

**T89 illustrates the difference.** A usable IRIG waveform supplied motion correction
for 93.3% of the original tape. After correction, independent clock checks supported
only six intervals, together just under eight hours of a 16.7-hour reel. One of those
intervals straddles launch. The archive retains the entire recording so that an
independent source can place more of it later.

![Apollo 7 recordings on the mission clock and on each tape's own clock](figures/timing.png)

**Figure 1.** Left, the selected intervals on the mission clock. Right, those same
intervals on each reel after speed correction. Grey shows retained audio outside
the timing solution. A few gaps are too short to see at this scale. The two panels
use the earlier head row as their reference.

| Measure | Result | What it counts |
| --- | ---: | --- |
| Catalogued reels | 16 | Reel IDs with Hansen transcripts |
| Original audio ZIPs | 13 | Includes the parked T120 transfer |
| Archived reels | 12 | Four HR1 and eight HR2 |
| Original playback | 190.66 h | Each input tape clock counted once |
| Corrected playback | 188.21 h | Each tape after the shared speed correction |
| Corrected playback with GET | 157.05 h | Sum of placed intervals across reels |
| Corrected playback without GET | 31.16 h | Unplaced ends and internal gaps |
| Distinct GET covered | 129.41 h | Union of placed intervals, including prelaunch |

The last figure counts a second only once even when both recorders cover it.
Track-hours count simultaneous files separately and include quiet passages, the
clock channel and a documented source gap. None of these totals measures how much
intelligible speech survives.

## 1. Source material and reel inventory

The [tape identities](catalog/tape_identities.tsv) connect digital IDs to reel and
photograph records. The [box readings](catalog/reel_label_candidates.tsv) give
candidate dates and companion reels. HR1 and HR2 identify the recorder, and U and L
identify the upper and lower head stacks. Each stack itself has two staggered rows.
The [digitization notes](catalog/digitization.tsv) identify the transfers to seek
when a source is missing.

[Range zero](catalog/range-zero.json) is **11 October 1968 at 15:02:45 UTC**.
GET counts from that instant. Negative times precede launch. The table uses the
archived `tape_summary.tsv` for the outer bounds and each `timing/plan.json` for
the number of intervals and seconds without GET. The bounds alone cannot be used
to schedule playback.

| Reel | Head | First GET | Last GET | Intervals | Seconds without GET | Mapped / 29 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| T89 | HR2U | −005:45:27 | 003:56:47 | 6 | 31,414.27 | 28 |
| T98 | HR1L | 076:11:25 | 091:48:54 | 2 | 10,362.99 | 29 |
| T100 | HR1U | 092:42:35 | 104:05:34 | 1 | 19,578.42 | 28 |
| T101 | HR2U | 092:55:23 | 109:41:31 | 1 | 964.34 | 19 |
| T104 | HR1U | 125:49:41 | 142:27:39 | 1 | 441.47 | 27 |
| T106 | HR1L | 142:23:23 | 159:02:44 | 1 | 546.38 | 28 |
| T107 | HR2L | 142:42:33 | 159:32:43 | 1 | 905.19 | 27 |
| T109 | HR2U | 159:29:07 | 176:10:40 | 1 | 1,257.12 | 28 |
| T115 | HR2L | 208:35:33 | 225:23:56 | 1 | 502.42 | 27 |
| T117 | HR2U | 230:14:56 | 236:14:51 | 7 | 41,626.84 | 28 |
| T119 | HR2L | 242:08:43 | 256:36:09 | 1 | 4,564.43 | 29 |
| T121 | HR2U | 257:43:45 | 261:17:10 | 1 | 0.00 | 28 |

The [24 selected intervals](catalog/get_intervals.tsv) give the precise tape
bounds, GET offsets and source plan hashes for Figure 1. T121 illustrates a
small difference between the two records. Its earlier-row clock starts at
257:43:46.100 GET. The summary starts about 1.38 seconds earlier because it
includes the earliest sample of a channel advanced for head stagger.

**T94, T102 and T116** have transcript records but no located audio ZIP.
**T120** has an HR1U transfer. Its box gives the same times as T121. Listening,
time-code searches and comparison with T121 have yet to establish speech or a clock.
The originals and processed audio remain at `D:/30-track-parking/A7_T120/`.
The [signal review](review/T120_signal.md) records the tests and the evidence needed
from Hansen. No T120 time was inferred from T121.

## 2. From the Hansen ZIP to a listening copy

| Stage | Operation | Evidence to inspect |
| --- | --- | --- |
| 01–02 | Join fragments, preserve acquisition times and measure capture offsets | `source-fragments.tsv`, `originals.tsv`, `capture-offsets.json` |
| 03–04 | Subtract mains hum, then test for repeated speech | Channel receipts and `crosstalk.tsv` |
| 05–05b | Estimate motion once per tape and resample every channel through the shared map | `flutter/plan.json`, `selection.json`, `evidence.json`, `tape_map.npy` |
| 06 | Transcribe the full corrected WAVs, including material outside clock support | Local transcription store and exported segment and word rows |
| 07–07b | Verify the corrected clock, select GET intervals and apply head-row shifts | `timing/plan.json`, `timing/head_rows.json`, `delivery/CHnn/source_retime.json` |
| 10 | Identify recorded tracks from speech, the track sheet, clock and row evidence | `channel-map.json`, `channels.tsv` |
| 07c/08 | Apply final cleanup and speech gain, then write PCM audio | `delivery/CHnn/normalization.json` |
| Archive | Check the source ZIP, final files and delivery records | `archive.json` and the local `cleanup.json` |

The processing order matters. Stage 04 needs the original relative timing of the
denoised voices. Stage 05b takes its input from stage 04. Stage 10 needs synchronized
speech and supplies the names for the final WAVs. The [30-track runner](../../scripts/30-track/README.md)
describes the current commands and the checks at each handoff.

### Ingest and capture alignment

The 12 archived reels account for 11,251 received WAV fragments. Stage 01 joins
each delivered channel in fragment order. The acquisition timestamps establish
its initial position. Stage 02 measures how far that position differs from the
other channels on the tape. The source records retain the acquisition values.

Thirty files needed a capture offset. T104 had eight, T106 had sixteen and T107
had six. The signed `delayed_frames` values range from −102,108 to +801,366 samples
at 8 kHz. On T106 alone, fourteen channels share a 1,466-sample offset, while CH14
and CH16 have offsets of 218,664 and 801,366 samples. Without accounting for
these differences, a search for the same utterance on another channel could miss
by more than a minute.

**One source fragment is missing within an archived reel.** On T119, delivered
CH23 jumps from part 29 to part 31. The adjoining source clocks delimit 30 minutes,
from day 296 at 08:10 to 08:40. Stage 01 wrote 14,400,000 zero samples at source
frames [432000000, 446400000) to keep part 31 in place. `hansen-replacements.tsv`
records the expected filename. The original label says `FD`, but the channel
key assigns this WAV to recorded track 09, BSE No. 2. The Flight Director
recording on track 23 comes from delivered CH09. The gap belongs to CH23 alone.

## 3. Hum and crosstalk

### Hum subtraction

Stage 03 models the 60 Hz mains component and its harmonics separately on each
channel. It fits the interference on quiet audio, tests the fit on separate
frames and fades the subtraction where the evidence weakens. This leaves
nearby frequencies available for speech and for measuring the motion of tones
recorded on the original tape.

T120 gives a useful check on what hum removal can establish. In twelve 30-second
samples per channel, the median hum level relative to the comparison band fell
from +20 to +26 dB before treatment to −35 to −28 dB afterward. The processed
band level still varied very little. The median spread was 2.4 dB on T120 and
36.6 dB on T119. The [measurements](review/T120_signal.tsv) and
[listening notes](review/T120_signal.md) explain why T120 remains parked.

### Repeated speech

Two controllers can monitor the same circuit intentionally. Stage 04 looks for
an additional copy in the target itself. It measures donor-to-main alignment
separately from the delay between the two occurrences. The stronger occurrence
usually identifies the voice to preserve. Once the earlier or later copy has
been selected for removal on a channel, that direction stays fixed for the reel.
The delay and fractional-sample alignment can vary locally.

Across the archived `crosstalk.tsv` files, 62 channels received some subtraction.
The earlier copy was treated on 33 and the later copy on 29. Those edits total
2,172.45 channel-seconds. The other 286 channels passed through without subtraction.
On T121 only CH07, CH24 and CH26 were treated, for 0.50, 0.25 and 0.75 seconds
respectively. These figures describe the [edits applied](../../docs/06_2026-11-13_crosstalk_stage.md).
Weak repeats can remain.

## 4. One speed correction for each tape

A change in tape speed moves every track together. Once the stage 02 offsets
place the files on a common tape clock, a measurement from one channel can
correct all of them. Stage 05 selects one curve at each instant, joins the
curves once and builds one inverse map. Stage 05b reads that map at each file's
own origin. A silent channel receives the same correction as a channel carrying
the reference tone.

![IRIG waveform, tone evidence, estimated edge rates and bypass intervals on each reel](figures/motion.png)

**Figure 2.** Stage 05 selections in original playback hours. T100 and T117 show
the largest stretches of tone-based correction and bypass. Compare T89 with
Figure 1. The waveform can track speed even where decoded seconds fail the
placement checks.

### The T121 pilot

On T121 the original CH30 waveform supplied nearly continuous timing evidence.
The solver fitted the modulated IRIG-B signal to the expected waveform and used
the nearest measured minute of rate for each short uncoded end. The common
clock shortened from 12,986.69 to 12,804.15 seconds.

An independent decode of the corrected channel accepted 11,614 frames.
The verification measured a 99th-percentile absolute placement error of
**0.07145 ms** against the original clock. That number describes the time-code
fit. Voice timing also depends on the head row and the mix of signals on a loop.
The [waveform study](../../docs/30_2026-12-12_irig_waveform.md) gives the diagnostics,
and the [routing checks](../../docs/31_irig_first_verification.md) trace the plan
through the production runner.

### The other eleven reels

Where the code broke up, the solver used the waveform inside the supported
spans and searched all channels for steady carriers elsewhere. Tones that vary
together at zero lag supply evidence of common tape motion. The solver excludes
coded spans from the tone selection. Where neither source qualifies, it returns
smoothly to unity rate while preserving the displacement accumulated so far.

| Source of motion correction | Input tape-hours | Share of the eleven reels |
| --- | ---: | ---: |
| IRIG-B waveform | 169.91 | 90.83% |
| Qualified tones outside IRIG | 7.47 | 3.99% |
| Bypass | 9.68 | 5.17% |

The denominator is 187.05 input tape-hours. The percentages come from the
unrounded durations in the eleven `flutter/plan.json` maps. Each interval
contributes once regardless of how many channels supplied evidence. See the
[shared-map guide](../../docs/08_2026-11-15_shared_deflutter.md) and
[qualification method](../../docs/13_2026-11-17_deflutter_qualification.md).

### Held-out tone checks

The tone survey reserves check events that did not select the correction.
Five reels have a separate validation partition in `flutter-validation.json`.
The table shows the medians for events in the survey's applied windows.

| Reel | Held-out events | Original wobble (Hz) | Corrected wobble (Hz) | Events worse |
| --- | ---: | ---: | ---: | ---: |
| T104 | 1,754 | 59.44 | 12.81 | 1.82% |
| T106 | 1,859 | 61.68 | 12.68 | 1.40% |
| T109 | 1,835 | 60.61 | 13.47 | 2.40% |
| T117 | 1,200 | 47.89 | 11.72 | 1.08% |
| T119 | 1,126 | 40.96 | 9.45 | 4.53% |

These checks evaluate the candidate tone curves before the final selection
between waveform and tone evidence. T89, T98, T100, T101, T107 and T115 have
development-only reports. The validation table excludes those six. The
[owner's listening acceptance](catalog/A7_T121-listening-review.json) applies
specifically to the Flight Director loops on the T121 pilot.

## 5. From tape seconds to mission time

Stage 06 transcribes the full corrected files. Stage 07 independently decodes
the corrected clock channel and compares the recovered seconds with the
original survey. It checks the sequence of seconds, the span, the rate and the
placement residuals. If a long span fails, shorter windows can still qualify.
Only accepted windows supply absolute time on the eleven interval-timed tapes.
T121 has a single placement across its full corrected length, including the
short ends at the estimated rates described above.

For a corrected tape time `t` inside a selected segment, the conversion is

    GET in seconds = t + get_equals_output_plus_s

The offset belongs to the segment. On **T98**, for example, the first interval
ends at tape second 48,234.60325 and the next begins at 54,702.10403. The gap
contains 4,695 frame detections, but no accepted continuous chain. The two
offsets are +274,113.39675 and +274,094.89598 seconds. Extending the first
offset through the gap would put the second interval **18.50 seconds late**.

The [interval review](review/restart.md) documents the discontinuities on T89,
T98 and T117 and the long untimed ends on T100, T109 and T119. Its speech counts
refer to the earlier stage 06 coordinates. The table in §1 includes the shorter
uncoded ends on the other interval-timed reels as well.

### Why one voice can arrive late

The earlier row of the recorder head carries the time code. A simultaneous
voice recorded by the other row can play back later. The measured stagger
ranges from **1.3422 to 1.3796 seconds** across the archived tapes. Capture
offsets, a second copy of a voice within one channel and head-row stagger are
three distinct effects. Applying the same delay to every odd or even channel
would confuse them.

Stage 07b uses matched speech and waveform delays to identify the dominant
signal for each channel and interval. It moves a later-row signal earlier
through the common tape map. The measured shifts are in `timing/head_rows.json`.
The timed transcripts already include this correction. Applying it again
when exporting to the web would advance those voices twice.

On 25 files the row evidence was insufficient. Their records contain `?` and
a zero advance. A voice on one of these files may still be late by about one
row spacing. Four of the 25 also lack an assigned track. See the
[head-row measurements](../../docs/36_irig_head_rows.md) and
[dominant-signal study](../../docs/37_irig_dominant_signal.md) for mixed loops
and the limits of speech matching.

## 6. Identifying the recorded loops

A **delivered channel** identifies a WAV in the digitization. A **recorded track**
identifies a position on the original track sheet. On Apollo 7 the sequence
usually runs in reverse, with some positions skipped. Which positions are
missing varies by reel. The original filename label is preserved as evidence.

![Recorded track number and confidence for every delivered Apollo 7 channel](figures/channels.png)

**Figure 3.** Read down a column to see how one delivered channel changes between
reels. The number inside each cell is the recorded track. A dash means the WAV
has no assigned track. A red dot marks an unresolved head row, independently
of the track assignment. For example, all 29 files on T98 have labels, but
three have no measured row.

Stage 10 compares synchronized speech with the recorder's track sheet, the
clock, voice annotations and measured rows. Speech assessment excludes
delivered numbers and filename labels. The solver tests possible gaps in the
reverse order. Of the 326 assignments, **48 have high confidence, 204 medium
and 74 low**. A low-confidence assignment remains available
for review. An unmapped file has no selected assignment.

Three examples show why the evidence is kept alongside the result.

* **T89.** No photograph of its own sheet was found. CH03 reads the HR2
  positions at tape seconds 290–400, after a separate HR1 readout. The
  [T89 catalog](catalog/A7_T89-track-sheet.json) identifies the photograph
  of T117 used to check the order and spelling.
* **T101.** The automatic fit conflicted with nine measured rows.
  The [reviewed map](catalog/maps/A7_T101.json) retains 19 assignments and
  withholds ten. CH08 and CH09 have competing positions. The measured rows
  on CH17 and CH25 disagree with their proposed identities.
* **T106.** CH02 and CH03 have 80 and 81 voice-annotation hits. Nine waveform
  comparisons found a common signal displaced by 1,466–1,467 samples. The two
  counts therefore carry overlapping evidence. CH03 is assigned to track 30
  with medium confidence. CH02 remains unassigned.

On T104, T107 and T115 the clock solver used CH30 while the delivered channel
key leaves CH30 unmapped. A reader looking for clock evidence should consult
the timing plan. A reader selecting a named loop should use the delivered key.
The [T121 identification report](../../docs/38_hansen_channel_identification.md)
describes the pilot's evidence and confidence decisions.

## 7. Delivery and verification

The combined 07c/08 stage treats residual hum, adjusts speech presence and
measures a constant gain for each file. It writes the [final PCM recording](../../docs/05_2026-11-13_speech_normalization.md)
and retains the normalization receipt separately in the archive metadata.

On 18 December the archive check found 29 WAVs and 29 transcript files on each
of the 12 reels. Each archive receipt agreed with the corresponding cleanup
journal. The WAV headers account for 157,150,515,152 mono samples. The SHA-256
of each locally retained timed transcript matched its archive receipt.

| Segment start in the timed transcripts | Count |
| --- | ---: |
| GET present and consistent with the selected segment and offset | 1,972,876 |
| GET blank | 395,158 |
| GET present outside the selected segment or off by more than 0.2 ms | 0 |

The tolerance allows for decimal rounding in the TSVs. This checks the export
against the selected plan. It does not establish the accuracy of the speech
recognizer or the absolute time of an individual word. Several loops can carry
the same exchange. A count of segment starts therefore cannot measure the
number of unique utterances.

T119 completed locally after a distributed render failed on CH26. The successful
render used the same input, settings, implementation and shared plan. All 29
outputs and transcripts reached the archive. The cause of the distributed
failure remains open. The [mission register](review/issues.tsv) records the
remaining source, timing, identification and processing questions.

## 8. Reading the archive

The archive root is `O:/30-track-audio/Apollo_07_30-Track/`. The large audio
files and processing stores live outside this repository.

| Path under the archive root | Contents |
| --- | --- |
| `originals/` | Original Hansen ZIPs, including T120 |
| `final/tape_summary.tsv` | Outer time bounds, recorder, channel counts and timing method |
| `final/tape_channel_key.tsv` and `final/A7_tape_channel_key.xlsx` | One row per WAV with both numbering systems, confidence and path |
| `final/A7_Tnnn.zip` | One uncompressed ZIP64 per reel with the tape folder at the root, 60 delivery files and 87 channel records |
| `final/A7_Tnnn/` | `summary.md`, `channels.tsv` and the delivered channel folders |
| `final/A7_Tnnn/CHnn/` | Mono WAV and `timed_transcript.tsv` |
| `metadata/Apollo_07/tapes/A7_Tnnn/` | Source records, captures, flutter map, IRIG evidence, timing plan, identification, delivery receipts and `archive.json` |

The ZIPs added on 23 December 2026 sit beside the original loose folders.
Each channel folder inside a ZIP also includes `normalization.json`,
`source_retime.json` and `timed_transcript.json`. The SHA-256 values for
all 147 members come from the tape's `archive.json`. The verified sizes
and CRCs are in `_processing/Apollo_07/jobs/<tape>/final_zip.json` under
the working metadata root on F:.

**Finding a Flight Director recording.** In `tape_channel_key.tsv` select
`A7_T121` and recorded track `CH23`. The original filename calls the channel
`BSE_NO2`. Its delivered folder is `CH09`. The two files to open are

```text
final/A7_T121/CH09/A7_T121_CH23_FLT_DIRECTOR_origCH09.wav
final/A7_T121/CH09/timed_transcript.tsv
```

Use `start_s` and `end_s` to seek within the WAV. Use `tape_start_s` and
`tape_end_s` to compare channels on the common tape clock. Use `get_start_s`
and `get_end_s` for mission playback, checking each endpoint for a blank.
When a file starts away from the tape origin, local and tape seconds differ.
For the exact placement intervals read `get_placement.segments` in the reel's
`timing/plan.json`.

The working metadata root is `F:/30-track-processing-metadata/`. Its
`Apollo_07/` directory holds portable tape records and shared catalogs.
`_processing/Apollo_07/` retains job logs, receipts, checkpoints and transcription
stores. The [storage verification](../../docs/33_apollo7_storage_verification.md)
and [portable metadata guide](../../docs/27_portable_tape_metadata.md) describe
what survives finalization.

## Appendix A. Reproducing the figures and archive checks

From the repository root, inspect the delivered key and rebuild the figures
from the portable records. The [figure script](../../research/readme_figures/apollo7.py)
prints the reel table and totals. The optional audit reads the archived WAV
headers, compares local TSV hashes to the archive receipts and checks every
placed segment start. It leaves the audio and processing records unchanged.

```powershell
$archive = 'O:/30-track-audio/Apollo_07_30-Track'
uv run python scripts/issues.py
uv run python scripts/mission.py 7 inspect --final "$archive/final"
uv run --with matplotlib python research/readme_figures/apollo7.py --intervals MISSION_DATA/7/catalog/get_intervals.tsv --audit "$archive"
uv run python scripts/issues.py --require-clear 7 processing
```

Omit `--audit "$archive"` to work from F: alone. Omit `--intervals` and its path
to leave the interval catalog untouched. Use `--out` for a separate figure
directory. The last command reports unresolved
issues and returns a nonzero status while they remain open. The audit reads
headers and receipts. A fresh byte-for-byte verification of every WAV requires
checking the WAV hashes in each `archive.json`.

For processing or recovery, see the [runner guide](../../scripts/30-track/README.md).
The normal production commands archive and reclaim verified working files.
Keep the archived edition intact when testing replacement audio or new timing.
For a downstream MOCR preview, see the [mission export guide](../../docs/mission_exports.md).

## Appendix B. Space-to-ground audio and mission documents

[Raw file checksums](raw_manifest.tsv) · [Audio inventory](sg_reels.tsv) · [Machine transcript](indexes/sg_transcript.tsv) · [Flight Journal matches](catalog/sg_afj_matches.tsv)

The separate space-to-ground (SG) sources below provide context and possible
speech matches. The archived 30-track timing comes from the reels' own clocks.

### Space-to-ground audio

The two Prime GOSS recordings total 3 h 13 min of reel time, including silence.
The table gives the first and last supported Flight Journal matches on each reel.
The times do not imply uninterrupted coverage.

| NARA recording | First GET | Last GET | Matches |
| --- | --- | --- | ---: |
| [255-AVTa-07-03001](https://catalog.archives.gov/id/157685097) | 000:03:15 | 001:29:33 | 63 |
| [255-PAOa-718-AAJ](https://catalog.archives.gov/id/78075671) | 242:45:31 | 243:38:19 | 11 |

All three NARA MP3s matched NARA's SHA-256 object metadata. The Glenn Lunney
interview, highlights and AFJ liftoff clip have separate roles. They are excluded
from matching. No continuous SG collection was found in the Apollo 7 holdings.

Audio paths in the inventory are relative to `F:/Apollo_7_data/processing/sg`.
The `wav` directory contains PCM16 decodes. The first pass in `timing_transcripts`
used these five WAVs. The selected Prime GOSS pass in `speech_transcripts`
uses mono 16 kHz derivatives in `speech`. For 03001 the right channel carries
a strong 1.27 kHz tone. The left channel yielded substantially more speech alone.
The mono 718-AAJ has a strong 16.9 kHz component. FFmpeg filters used before
resampling were `pan=mono|c0=c0,highpass=f=180` and
`highpass=f=180,lowpass=f=3800:p=2,volume=10dB`, respectively.

The machine transcript uses elapsed seconds from each WAV's first sample.
It is unreviewed timing evidence. Segments flagged `word_spans_vad_gap` may
include long gaps. Each AFJ match pairs an aligned phrase onset with the
printed time of its utterance. At least five consecutive words match uniquely
among timed ground entries, with similar offsets in two other exchanges.
The offset is GET minus source seconds. These provisional matches are unsuitable
as a calibrated stage 07 timing map.

### Internet Archive follow-up

The [supplemental inventory](catalog/ia_supplement.tsv) and [machine transcript](indexes/ia_supplement.tsv)
cover nine MP3s from seven items, including overlapping versions of the same
excerpts. The recording key names a file under `F:/Apollo_7_data/processing/ia_review/mp3`.
Times are in seconds from the start of the corresponding 16 kHz mono review WAV.
These tables are separate from the SG timing sources and the rebuild below.

On 2026-12-13 the Internet Archive API returned 10,033 distinct John Stoll
uploads. Screening titles and identifiers, searching mission and reel aliases,
and checking the Apollo file lists found no full Apollo 7 SG reels. The
[mission item](https://archive.org/details/Apollo7) lists the transcripts and
metadata. The [highlights WAV](https://archive.org/details/Apollo7Highlights)
and three original transcript PDFs matched the local files by MD5.
Search responses are under `.local/mission_data/7/ia_search`.

The [WKZO recording](https://archive.org/details/apollo-7-broadcasts-wkzo-tv-audio-only)
contains CBS launch, in-flight TV and recovery coverage. The
[VOA recording](https://archive.org/details/sraa-launch-of-apollo-7-11-october-1968)
covers launch. Short clips from other collections overlap the highlights.
Samples from both parts of the [Schirra recording](https://archive.org/details/Apollo_Mission_Willy_Schirra_Blast_Off_Orbit_Landing)
identify Mercury Sigma 7 coverage, so it is excluded.

### Journal and documents

Raw paths in the manifest are relative to `F:/Apollo_7_data/raw`. Audio and
transcript snapshots came from `N:/Projects/Apollo/Mission Data/Apollo 7`,
supplemented by the [Flight Journal](https://apollojournals.org/afj/ap07fj/index.html)
launch clip and [mission documents](https://apollojournals.org/afj/ap07fj/a07-documents.html).
Apollo 7 flew in Earth orbit and has no lunar surface journal.

Rebuild the tables from the staged files and verified transcription stores with
`uv run python scripts/sg-audio/02_sg-transcript/apollo7.py`.
The working tables are in `.local/mission_data/7/scraped_data/`.

* `journal_afj.tsv` and `journal_spans_afj.tsv` cover 14 chapters, preserving
  commentary, editorial insertions and media links. `afj_ground.tsv` contains
  16,909 explicitly timed utterances without onboard labels.
* `transcript_pages.tsv` indexes the embedded text of all 2,693 NASA transcript
  pages. `transcript_tec.tsv` and `transcript_cm.tsv` are partial row extractions.
  OCR errors leave some stamps unreadable and 209 technical transcript pages
  without parsed rows. `transcript_pao.tsv` keeps OCR lines with header times
  where readable. Those times apply to the section, not individual words.
* `document_pages.tsv` covers the final flight plan, mission report, press kit
  and photography screening report. Pages without embedded text retain their
  page number. Consult the PDF for images and scanned tables.
