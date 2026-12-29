# Restoring the Apollo 8 Mission Control 30-track recordings

[Source inventory](catalog/source_inventory.tsv) · [Reel identities](catalog/tape_identities.tsv) · [GET intervals](catalog/get_intervals.tsv) · [Channel review](catalog/channel_review.md) · [Timing review](catalog/timing_review.md) · [Editorial decisions](review/issues.tsv)

**Delivered edition, 23 December 2026.** Restoration and archival verification are
complete for **the nine Apollo 8 reels available then**. The delivery contains 261 mono
WAVs and 261 timed transcripts, one pair for each digitized channel. The WAVs
total **4,413.59 track-hours** at 8 kHz, 16-bit PCM. The channel key identifies
243 files by recorded track. The other 18 retain their original channel numbers.

**To find a recording**, open `D:/Apollo_08_30-Track/final/A8_tape_channel_key.xlsx`.
Follow the path in `final_wav` and open the accompanying `timed_transcript.tsv`.
The [archive layout](#appendix-b-data-layout) lists the working copies, original
transfers, uncompressed ZIPs and processing records.

The [restoration notes by reel](#11-restoration-by-reel) cover all 14 catalogued reels.
**[Current work](../../TODO.md#apollo-8)** covers two additional transfers received
in December, three missing recordings and gaps in mission timing.

---

## Executive summary

The Apollo 8 flight controllers worked on several voice loops at once. Two
30-track historical recorders, HR1 and HR2, captured different combinations of
those loops. A single exchange can turn up on both recorders or on several
channels of the same reel.

**The launch sequence is on T194.** In the Flight Director loop transcript,
“Clock start, Flight” begins 7.46 seconds after range zero. To hear it, open
`A8_T194/CH11/A8_T194_CH21_FLIGHT_DIRECTOR_LOOP_origCH11.wav` under the working
finals and go to **11:22:02.180**. The filename preserves both the digitized
channel (11) and the recorded track (21). The original transfer label was
`DOD_AC_2`.

![Apollo 8 reels on the mission timeline and on each reel's own clock, with time code, speech estimates and gaps distinguished](figures/timing.png)

**Figure 1.** The left panel places each supported interval on ground elapsed
time (GET). The vertical line marks range zero. The right panel shows how much
of each reel could be placed. T201 and T202 start within minutes of one another,
but T201's clock ends much earlier. The grey tail survives in the WAVs.

| Measure | HR1 | HR2 | Total |
| --- | ---: | ---: | ---: |
| Reels in the [identity catalog](catalog/tape_identities.tsv) | 8 | 6 | 14 |
| Reels delivered | 5 | 4 | 9 |
| WAV and transcript pairs | 145 | 116 | 261 |
| Assigned to recorded tracks | 131 | 112 | 243 |
| Retained without an assignment | 14 | 4 | 18 |

Across the nine reels, **120.77 of 152.53 hours** on the corrected tape clocks
have a mission-time placement. The remaining 31.76 hours have local times only.
After applying the rate fits and counting overlapping GET intervals once, the
recordings cover **104.45 distinct hours**, including prelaunch and approximate
speech placements. Track-hours count every channel separately, including quiet
passages and time code.

## Abstract

The restoration uses a common time base for the channels recorded together on
each reel. It measures capture offsets, subtracts mains hum and delayed speech,
then corrects tape motion using the strongest available evidence across the
reel. Seven reels carry usable IRIG-B time code. For T199 and T209, matches to
the Apollo Flight Journal supply approximate times and recorded hum constrains
the playback rate. The final render applies the measured head-row delays to
audio and transcript positions. Channel identification combines recorder
sheets, spoken calls and measured head geometry.

## 1. Source material and coordinate system

The [digitization notes](catalog/digitization.tsv) and [box photographs and
readings](catalog/reel_label_candidates.tsv) connect transfer IDs to the
physical reels. U and L denote the upper and lower head stacks on a recorder.
Each stack has two staggered rows of heads.

[Range zero](catalog/range-zero.json) is **21 December 1968 at 12:51:00 UTC**,
from the range-zero row of the Apollo 8 timeline in NASA SP-4029,
[Apollo by the Numbers](https://www.nasa.gov/wp-content/uploads/2023/04/sp-4029.pdf#page=57).
Negative GET precedes that instant.

| Reel | Head | First GET | Last GET | Timing source | Spans | Tape seconds without GET | Mapped / 29 |
| --- | --- | ---: | ---: | --- | ---: | ---: | ---: |
| T194 | HR2L | −011:18:30 | 005:32:35 | IRIG-B | 22 | 5,214.22 | 28 |
| T196 | HR2U | 005:29:30 | 022:19:55 | IRIG-B | 1 | 520.27 | 28 |
| T199 | HR1U | 035:54:06 | 052:08:48 | Speech and speed | 15 | 35,683.94 | 17 |
| T202 | HR2L | 052:28:15 | 068:13:23 | IRIG-B | 1 | 1,948.42 | 28 |
| T201 | HR1L | 052:34:08 | 060:11:39 | IRIG-B | 1 | 34,350.02 | 29 |
| T204 | HR2U | 068:09:31 | 084:57:48 | IRIG-B | 5 | 1,158.39 | 28 |
| T205 | HR1L | 076:40:44 | 093:14:00 | IRIG-B | 1 | 1,112.35 | 29 |
| T209 | HR1L | 110:16:34 | 125:30:42 | Speech and speed | 14 | 34,337.23 | 28 |
| T211 | HR1U | 125:55:21 | 142:25:35 | IRIG-B | 1 | 0.00 | 28 |

First and last GET are the outer bounds from the delivery workbook. For
playback, consult the [61 individual intervals](catalog/get_intervals.tsv).
These use the earlier head row as the reference. The earliest channel start
can differ by one head-row delay, as on T211.

### 1.1 Restoration by reel

**23 December 2026 delivery.** All nine reels went through the same cleanup
stages. The table records the decisions that differed from reel to reel.
CH numbers refer to the digitized files. The [timing review](catalog/timing_review.md)
and [channel review](catalog/channel_review.md) give the checks behind each decision.

| Reel · head | What made this reel unusual | How it was restored |
| --- | --- | --- |
| **T194** · HR2L | The launch reel had a good clock through liftoff, then repeated breaks in CH30. | Rechecking six suspect ranges in five-minute windows recovered another 2,991 seconds. The final map places 22 spans and leaves the intervening audio on tape time. |
| **T196** · HR2U | The clock locked late and stopped early. Several loop names also conflicted with the measured head rows. | Used the uninterrupted 60,625-second clock span. Kept 276 seconds at the start and 245 at the end without GET. Calls supported the defense and recovery loop families on CH26–27, with both assignments flagged. |
| **T199** · HR1U | No usable time code. CH03 and CH04 carried a recorder 2 readout on a recorder 1 reel. | Matched 310 distinct journal calls and measured speed from CH29–30 to place 15 spans. A [manual review](catalog/maps/A8_T199.json) retained 17 track assignments. The other 12 files keep their channel numbers. |
| **T201** · HR1L | The signal fell about 18 dB around tape hour 7.8. The clock stopped and speech became scarce. | Used CH30 for 27,451 seconds. Kept the quiet tail, about 9 hours 26 minutes, at its local playback time. The overlapping T202 recording supplied no verified extension. |
| **T202** · HR2L | The start label was rotated and the last half-hour lacked a reliable clock. | Checked the 17:18 acquisition start against the transfer card. CH30 places the first supported sample at 17:19:15 UTC on 23 December. Of 294 nearby journal calls, 288 agreed within three seconds. |
| **T204** · HR2U | Four internal clock breaks each lasted about a minute, with longer gaps at the ends. | Timed five separate CH30 spans. The four breaks, 62–68 seconds each, retain their audio and local timing. |
| **T205** · HR1L | The overwritten reel number looked like 206. The recorded clock began about two minutes before the filename time. | Kept T205 as the transfer ID and 206 as a photo alias. Used the CH30 start at 17:31:44 UTC on 24 December, checked against 311 matching journal calls. |
| **T209** · HR1L | There was no usable time code and the supposed companion T208 belonged to another mission. | Combined 520 journal calls with speed measurements to place 14 spans. The overlap with T211 lacked enough independent calls to extend the fit. CH02 and CH03 retain their original timing where the head row was unresolved. |
| **T211** · HR1U | This was the only reel with continuous GET placement. The first and last decoded frames still fell inside the recording. | Fit the clock to 57,664 frames and used estimated rates at the two edges for motion correction. Kept CH02 unassigned because the loop could not be identified. |

#### Additional transfers, 29 December 2026

The [T207](catalog/A8_T207-ingest.json) and [T213](catalog/A8_T213-ingest.json)
reviews bind the ZIP member names, sizes and CRCs. Each reel has 30 numbered
channels and one unlabeled stream in `A8-/`. Stage 01 verifies the extra
fragments and leaves them in the original ZIP. It lists them in `ingest.json`
under `unassigned` and in `source-fragments.tsv` with a blank `archived_wav`.
They contribute no channel assignment or tape endpoint.

| Reel · head | Numbered WAVs | Unassigned WAVs | Delivered start |
| --- | ---: | ---: | --- |
| **T207** · HR1U | 1,050 | 35 | 360-09-59-00 |
| **T213** · HR1L | 690 | 23 | 362-11-22-00 |

T207 has different channel endpoints. The T213 unlabeled stream runs 29 seconds
past the numbered channels. The [T207](catalog/A8_T207-track-sheet.json) and
[T213](catalog/A8_T213-track-sheet.json) recorder sheets list the recorded
positions. Delivered channel assignments require independent audio evidence.

#### Reels still sought

The [transfer request](catalog/transfer_request.md) gives the search dates,
recorder codes and original filenames. These are gaps in the source collection.

| Reel · head | Evidence and restoration requirement |
| --- | --- |
| **T203** · HR1U | A reel photograph identifies the 24 December start. Both audio and transcripts are missing. |
| **T208** · HR2U | The [duplicate investigation](catalog/T208.md) matched every supplied WAV part to Apollo 12 T593. The genuine Apollo 8 reel is needed before its overlap with T209 can be tested. |
| **T212** · HR2U | The photograph and transfer note give 01:46 on 27 December. Neither audio nor a transcript set has surfaced. |

**Future timing revisions.** New National Archives (NARA) space-to-ground
audio can help place gaps when it carries an independent clock and matching
calls. Record verified extensions in the [timing review](catalog/timing_review.md)
and [interval catalog](catalog/get_intervals.tsv) with the revision date.
The table above describes the December delivery.

## 2. Pipeline overview

| Stage | Operation | Evidence retained |
| --- | --- | --- |
| 01–02 | Assemble fragments and measure capture offsets | Fragment inventory, original hashes and channel offsets |
| 03–04 | Subtract hum and delayed copies of speech | Cleanup records, direction and duration of subtraction |
| 05–05b | Select and apply one motion correction per reel | Selected intervals, validation and shared map |
| 06 | Transcribe corrected channels | Segment and word positions on the input audio |
| 07–07b | Fit GET where supported and align both head rows | Timing plan, row measurements and timed transcripts |
| 07c/08 | Apply final cleanup and speech normalization | PCM WAV and normalization record |
| 10 | Identify recorded loops and name the files | Channel map, confidence and delivery key |

## 3. Ingest and capture alignment (stages 01–02)

The nine ZIPs in the 23 December edition contain **9,048 WAV fragments**. Stage 01 orders the
parts by channel and preserves their acquisition filenames. Stage 02 compares
signals at several points on each tape to detect channels whose capture
started late. All 261 channels had zero delayed frames in the selected offset
records. The head-row delays described in §10 arise in the recorder itself.

## 4. Hum subtraction (stage 03)

Two recordings of mains interference can coexist on a transfer. One stays
near the digitizer's line frequency. The other varies with the speed of the
original recording. Stage 03 fits and subtracts tonal components in overlapping
windows, preserving the timing of speech. The original waveforms remain
available for measuring the speed changes, particularly on T199 and T209.

## 5. Crosstalk removal (stage 04)

Several controllers can legitimately monitor the same call. To establish
crosstalk, the processor looks for a second, weaker occurrence within the
channel being cleaned. It measures the delay to the reference channel
separately from the spacing of the two occurrences.

The reel reports record subtraction on **68 channels**. The unwanted copy
came earlier on 38 and later on 30. The direction stays fixed for each channel
on a reel while the measured delay can vary. Subtraction precedes the shared
speed correction so the reference and target can be aligned on the capture clock.

## 6. Flutter detection, qualification and correction (stage 05)

A change in tape speed affects every track passing the heads at that instant.
The processor searches all channels for evidence, selects one correction
curve per interval and joins the curves once. Stage 05b applies the same
inverse map to every channel, preserving the measured capture offsets.

![Sources of motion correction over the original playback time of each Apollo 8 reel](figures/motion.png)

**Figure 2.** IRIG-B supplied 107.66 hours of motion evidence and qualified
tones supplied 23.47 hours. T211 used estimated rates for 93 seconds at its
edges. The remaining 22.73 hours passed through without a flutter correction.
These are selected intervals on the original playback clock, counted once per
reel.

**T199 illustrates the difference between speed and time.** Its tones supported
a motion correction over 11.79 hours of the original transfer. Speech matches
placed only 7.31 hours of the corrected reel on GET. A tone can reveal how fast
the tape was moving without telling us when a controller spoke.

## 7. Results

### 7.1 Independent checks

The T199 tone analysis reserved check beeps to test the correction. Across
465 held-out events in selected intervals, the median frequency error fell
from 31.02 Hz to 11.68 Hz. The error increased on 3.87% of events. These
measurements test the motion estimate on T199. They do not rate speech quality.

The [timing review](catalog/timing_review.md) compares the selected maps with
the rendered audio and transcript positions. On the six reels in that render
check, the largest difference was 0.088 ms. This measures how closely the
render followed its map. The uncertainty of the speech-derived mission times
is several seconds (§10.2).

### 7.2 Archive verification

All nine working directories matched their delivery inventories. Each
uncompressed ZIP contains 147 files, for **1,323 entries** across the edition.
The [delivery checks](review/issues.tsv) covered WAV frame counts, transcript
hashes and channel keys. The workbook and both summary TSVs matched between
the working and archive drives.

## 8. Limitations and open questions

| Register ID | What remains | Evidence needed |
| --- | --- | --- |
| `ZIP` | T203 and T212 are missing. T207 and T213 arrived after the first edition. | Obtain the missing originals and verify the ingest records for the new ZIPs. |
| `T208` | The delivered recording is a [duplicate of Apollo 12 T593](catalog/T208.md). | A distinct HR2U transfer with an Apollo 8 clock and calls. |
| `GAPS` | Eight delivered reels have intervals without GET. T211 has continuous placement. | Independently timed space-to-ground or overlapping recorder audio, checked against withheld calls. |

The T208 investigation matched all 1,015 WAV parts to T593 by channel, part,
size and CRC. Spoken calls identify Apollo 12. The duplicate is filed beside
T593 in the Apollo 12 originals and contributes no Apollo 8 timing evidence.

## 9. Channel identification (stage 10)

The recorder sheets dated 22 November 1968 list physical tracks. Delivered
channel numbers run in the opposite direction, with shifts where positions
are missing. On all seven reels with time code, delivered **CH30** carries
recorded **track 01**. The [channel review](catalog/channel_review.md)
documents how spoken calls and measured head rows constrain the other assignments.

![Recorded track and confidence for each of the 261 delivered channels, with unresolved head rows marked](figures/channels.png)

**Figure 3.** Read down a column to see what a delivered channel contains on
different reels. The number in a cell is the recorded track. Of 243 assignments,
37 have high confidence, 125 medium and 81 low. A dash marks a retained WAV
with no assigned track. A red dot marks unresolved head-row evidence, a separate
question from the loop name.

**T199 accounts for 12 of the 18 unassigned channels.** A brief recorder 2
readout on CH03 and CH04 conflicts with the HR1U sheet and sustained traffic.
On CH13–17, calls to FIDO, RETRO, GNC, EECOM and INCO agree with recorded
tracks 20–16 and all 104 directly measured head-row intervals. The
[reviewed map](catalog/maps/A8_T199.json) retains 17 assignments and leaves
CH02–09, CH21 and CH28–30 unassigned. The other six unassigned files are
CH02 on T194, T196, T202, T204, T209 and T211.

**T205 keeps its transfer ID.** The last handwritten digit on the reel label
was overwritten. The [reel catalog](catalog/tape_identities.tsv) retains 206
as a photograph alias. The clock and 311 of 318 nearby journal timestamps
agree within three seconds. The original filenames remain available for
comparison.

## 10. Retiming (stages 07–07b)

### 10.1 Native time code

IRIG-B supplied 32 intervals across seven reels. On T194, rechecking the
waveform in shorter windows added 2,991 seconds to the initial timing solution.
On T201, signal levels fell sharply near the end of the clock interval.
The very quiet tail remains available at its local playback time.

T211 has a continuous solution based on 57,664 decoded frames. The fit has
a root mean square frame residual of 0.123 ms. The [interval catalog](catalog/get_intervals.tsv)
records the selected plan's SHA-256 hash alongside each span.

### 10.2 Speech and recorded speed

T199 and T209 lack a usable native clock. The [speech analysis](../../research/apollo8_speech_review.py)
matched distinctive five-word phrases against the Apollo Flight Journal.
Moving components near 60 and 120 Hz on CH29 and CH30 constrained the rate
between calls. Repeated copies of one call counted once.

| Reel | Distinct calls | Placed spans | Median absolute error | 95th percentile |
| --- | ---: | ---: | ---: | ---: |
| T199 | 310 | 15 | 0.70 s | 4.12 s |
| T209 | 520 | 14 | 0.48 s | 4.24 s |

The fits stop at supported calls. Comparisons with the next time-coded reels,
T202 and T211, lacked enough independent checks to extend either boundary.
Use the [fitted GET endpoints](catalog/get_intervals.tsv) for these spans.
The changing rate makes a single offset from the input tape clock inaccurate.

### 10.3 Head rows and transcript times

The earlier head row defines real time. Across the nine reels, the measured
row separation ranges from 1.343 to 1.406 seconds. Stage 07b moves later-row
audio earlier through the common map, using the row measured for that channel
and interval. Where the row could not be established, the delivery retains
the timing and flags the uncertainty.

Each `timed_transcript.tsv` contains segment and word rows. Choose the clock
that answers the question at hand.

| Columns | Use |
| --- | --- |
| `start_s`, `end_s` | Seek within this channel's final WAV. |
| `tape_start_s`, `tape_end_s` | Compare channels on the shared retimed reel. |
| `get_start_s`, `get_end_s` | Locate the exchange on the mission clock, where supported. |
| `source_start_s`, `source_end_s` | Trace the words back to the channel before stage 07b. |

A blank GET field leaves the local time intact. The delivery contains
3,652,780 blank endpoints across words and segments. Multiple channels and
overlapping words make that count unsuitable for measuring gap duration.

## Appendix A. Setup and commands

From the repository root, inspect the working delivery and preview the queue.
The preview leaves the completed deliveries in place.

```powershell
uv run python scripts/mission.py 8 inspect --final D:/Apollo_08_30-Track/final
uv run python scripts/30-track/one_tape.py mission 8 --batch all --plain
uv run python scripts/issues.py --require-clear 8 processing
```

The register check reports the three items in §8. The [figure script](../../research/readme_figures/apollo8.py)
rebuilds the three charts and the interval TSV from the saved metadata.
It requires no audio render.

```powershell
uv run --with matplotlib python research/readme_figures/apollo8.py
```

## Appendix B. Data layout

| Location | Contents |
| --- | --- |
| `D:/Apollo_08_30-Track/final/` | Working WAVs, timed transcripts and normalization records under `A8_Tnnn/CHnn/`. |
| `O:/30-track-audio/Apollo_08_30-Track/final/` | One ZIP per reel, stored without compression (`ZIP_STORED`, level 0). |
| Both `final/` directories | `A8_tape_channel_key.xlsx`, `tape_channel_key.tsv` and `tape_summary.tsv`. |
| `O:/30-track-audio/Apollo_08_30-Track/originals/` | Original Hansen ZIPs. |
| `O:/30-track-audio/Apollo_08_30-Track/metadata/Apollo_08/` | Archived processing evidence and receipts. |
| `F:/30-track-processing-metadata/Apollo_08/tapes/` | Per-reel capture offsets, motion maps, timing plans and channel evidence. |
| `F:/30-track-processing-metadata/_processing/Apollo_08/` | Job records, ZIP indexes and timing candidates. |

## Appendix C. Further documentation

| Topic | Guide |
| --- | --- |
| Processing and recovery | [30-track pipeline](../../scripts/30-track/README.md) · [Mission batches](../../docs/rolling_missions.md) |
| Signal restoration | [Crosstalk](../../docs/06_2026-11-13_crosstalk_stage.md) · [Shared tape motion](../../docs/08_2026-11-15_shared_deflutter.md) |
| Timing | [Head rows and real time](../../docs/23_2026-11-26_head_rows_and_real_time.md) · [Apollo 8 timing evidence](catalog/timing_review.md) |
| Channel identity | [Recorder sheets](catalog/) · [Disputed assignments](catalog/channel_review.md) |
