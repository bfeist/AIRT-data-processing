# Restoring the Apollo 12 Mission Control 30-track recordings

[Restoration by reel](#11-restoration-by-reel) · [Missing transfers](#12-reels-still-sought) · [GET intervals](catalog/get_intervals.tsv) · [Channel identification](#9-channel-identification-stage-10) · [Archive locations](#appendix-b-data-layout) · [Current work](../../TODO.md#apollo-12)

**29 December 2026 edition.** All **22 available reels** have verified archives.
The delivery contains **638 mono WAVs and 638 timed transcripts**, totaling
**9,338.18 track-hours** at 8 kHz, 16-bit PCM. The recordings cover **216.42
distinct hours** on the mission clock, including the countdown. Thirteen of the
35 catalogued reels still lack an audio transfer.

**To find a loop**, open `D:/Apollo_12_30-Track/final/A12_tape_channel_key.xlsx`.
Find the GET range on the `Tapes` sheet. On `tape_channel_key`, filter by
`tape` and `mapped_channel_name`, follow `final_wav` from that `final/`
directory and open the adjacent `timed_transcript.tsv`. On the archive
drive, open the corresponding reel ZIP and use the same relative path.

## Executive summary

**The “SCE to AUX” exchange is on T593.** The Flight Director and EECOM
recordings both carry it. The table gives the start of each transcript
segment containing the first suggestion. The EECOM segment begins a little
earlier in the conversation. For context, start either WAV at 02:35:50.

| Loop | Path under `final/` or inside `A12_T593.zip` | Seek in WAV | Ground elapsed time (GET) |
| --- | --- | ---: | ---: |
| Flight Director | `A12_T593/CH24/A12_T593_CH08_FLIGHT_DIRECTOR_R_origCH24.wav` | 02:36:17.945 | 000:01:25.221 |
| EECOM | `A12_T593/CH15/A12_T593_CH17_EECOM_origCH15.wav` | 02:36:15.756 | 000:01:24.373 |

The original transfer labeled those channels `RTC` and `CAPCOM_RT`.
The final filenames preserve the digitized channel after `origCH` and give
the recorded track first. Use the transcript to locate a passage and check
the audio for exact wording and speaker changes.

![Apollo 12 recorder coverage on GET alongside the minutes retained before and after each reel’s supported clock](figures/timing.png)

**Figure 1.** Both recorders cover launch. The vertical line marks range zero.
At right, the lengths of the two unplaced ends add up to the audio left on
local time for each reel. T599 has the longest such stretch. T613, T617 and
T619 have a placement across the entire reel.

| Inventory | HR1 | HR2 | Total |
| --- | ---: | ---: | ---: |
| [Reels identified](catalog/tape_identities.tsv) | 17 | 18 | 35 |
| Reels with audio | 11 | 11 | 22 |
| WAV and transcript pairs | 319 | 319 | 638 |
| Assigned to recorded tracks | 309 | 309 | 618 |
| Retained without a track assignment | 10 | 10 | 20 |

**Where coverage breaks.** Counting simultaneous recordings once gives four
continuous stretches of GET. A missing reel can leave one recorder silent in
the archive while the other still covers the same hours. Only three gaps
remain between the earliest and latest supported times across both recorders.

| Last recording before gap | Next recording | Uncovered GET, rounded to seconds | Duration |
| --- | --- | --- | ---: |
| T600 | T605 | 067:37:40 – 096:21:53 | 28:44:13 |
| T605 | T607 | 109:12:21 – 113:04:37 | 03:52:16 |
| T610 | T613 | 146:03:56 – 162:13:50 | 16:09:54 |

These gaps use the earlier head row as the common reference. They describe
this Mission Control edition only. The [surface records](catalog/surface/README.md)
have their own timing evidence.

## Abstract

Two historical recorders captured different combinations of Mission Control
voice loops. Each surviving transfer contains 29 channels. Recorded time code
on digitized CH30 supplied a clock on all 22 reels. Where the decoder lost
the clock, the restoration used measured tape speed and additional readings
of the time-code waveform. The final plans use no speech-derived GET anchors.

The processor aligned the individual captures, removed mains hum and delayed
speech copies, and applied one speed correction to all channels on each reel.
After transcription it placed the recordings on GET and compensated for the
physical separation of the recorder heads. The archive preserves audio beyond
the verified clock limits, including speech that can still be heard on
overlapping reels.

## 1. Source material and coordinate system

The [reel photographs and label readings](catalog/reel_label_candidates.tsv),
[digitization notes](catalog/digitization.tsv) and [Hansen inventory](catalog/hansen.md)
connect the physical reels to the digital transfers. The [source inventory](catalog/source_inventory.tsv)
covers the 29 reels with Hansen transcripts. The [identity catalog](catalog/tape_identities.tsv)
also includes six reels known from photographs alone. U and L identify the
upper and lower head stacks of each recorder.

[Range zero](catalog/range-zero.json) is **14 November 1969 at 16:22:00 UTC**,
from the range-zero row of the [Apollo 12 timeline in NASA SP-4029, *Apollo by the Numbers*](https://www.nasa.gov/wp-content/uploads/static/history/SP-4029/Apollo_12i_Timeline.htm).
Negative GET is time before that instant. The working filenames preserve
acquisition information. A label time can differ appreciably from the clock
recorded on the tape.

### 1.1 Restoration by reel

The table follows the delivery workbook in order of first GET. **Segments**
counts pieces of the timing fit. Adjacent pieces meet, so T590's 24 pieces
give continuous placement between its two endpoints. **Unplaced** counts
seconds on the corrected reel before the final retime, once per reel.
**Row unknown** lists digitized channels where the head-row measurement was
inconclusive. Those files remain in the delivery.

| Reel | Head | First GET | Last GET | Segments | Unplaced (s) | Mapped / 29 | Row unknown (CH) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| T590 | HR2L | −019:18:39 | −002:30:52 | 24 | 756.33 | 28 | 14, 16, 25 |
| T592 | HR2U | −002:36:47 | 001:14:51 | 1 | 567.81 | 29 | — |
| T593 | HR1U | −002:33:41 | 014:12:07 | 3 | 1,224.76 | 28 | 02 |
| T594 | HR2L | 001:13:37 | 018:06:49 | 1 | 873.08 | 28 | 02 |
| T595 | HR1L | 014:04:26 | 030:49:28 | 1 | 574.81 | 28 | — |
| T597 | HR1U | 030:40:34 | 047:21:04 | 10 | 159.40 | 28 | 02, 27 |
| T598 | HR2L | 034:11:29 | 051:02:48 | 5 | 1,308.10 | 28 | 10, 25 |
| T599 | HR1L | 047:13:06 | 063:51:39 | 3 | 2,574.43 | 28 | — |
| T600 | HR2U | 050:56:51 | 067:37:40 | 1 | 258.46 | 28 | 14, 24, 25 |
| T605 | HR2L | 096:21:53 | 109:12:21 | 1 | 282.53 | 28 | 02, 10, 12–16 |
| T607 | HR2U | 113:04:37 | 129:33:38 | 1 | 947.91 | 28 | — |
| T608 | HR1L | 113:16:43 | 129:33:37 | 1 | 1,301.66 | 28 | — |
| T610 | HR1U | 129:28:16 | 146:03:56 | 1 | 259.98 | 28 | 02 |
| T613 | HR1U | 162:13:49 | 178:53:13 | 1 | 0.00 | 28 | 02 |
| T614 | HR2L | 162:41:54 | 178:58:09 | 3 | 112.72 | 28 | 02 |
| T616 | HR2U | 178:53:10 | 195:30:01 | 1 | 486.48 | 28 | 02, 05, 25 |
| T617 | HR1U | 195:08:49 | 211:50:41 | 1 | 0.00 | 28 | 02 |
| T619 | HR1L | 211:41:25 | 228:38:52 | 1 | 0.00 | 28 | — |
| T622 | HR2L | 228:24:38 | 242:06:40 | 1 | 383.94 | 28 | 05, 25 |
| T621 | HR1U | 228:30:11 | 243:57:03 | 1 | 609.43 | 28 | 02 |
| T623 | HR2U | 242:00:59 | 245:53:03 | 1 | 319.70 | 28 | 22 |
| T624 | HR1L | 243:55:37 | 245:53:05 | 1 | 424.95 | 29 | — |

The workbook gives the outer bounds across channels. On T613, T617 and T619
a shifted channel starts about one head-row separation before the reference
in the [64 timing segments](catalog/get_intervals.tsv). The [restoration table](catalog/restoration.tsv)
breaks out each end separately and gives the fragment counts, crosstalk
directions, motion sources, row separation and unassigned tracks per reel.

#### T590–T600 · Countdown, launch and outbound flight

| Reel and recorder sheet | Evidence and restoration decision |
| --- | --- |
| [**T590** · HR2L](catalog/A12_T590-track-sheet.json) | All 1,015 names use extended hours beginning `318-2079-00-00`. The [ingest record](catalog/A12_T590-ingest.json) uses the label for the nominal start. Tracking the CH30 carrier recovered 1,426 readings across ten difficult intervals and closed the internal clock gaps. The 5,011 withheld checks had a maximum error of 24.79 ms. |
| [**T592** · HR2U](catalog/A12_T592-track-sheet.json) | The automatic assignment initially put voice annotation on CH03. At 392–420 seconds CH02 was 19.51 dB stronger and read six successive track and position pairs. The key puts annotation on CH02 and leaves recorded track 05 out. All 29 files have assignments. |
| [**T593** · HR1U](catalog/A12_T593-track-sheet.json) | This launch reel also arrived [labeled Apollo 8 T208](../8/catalog/T208.md). All 1,015 parts match. We counted it once. Forty-two time-code readings bridged an internal gap, with 3.61 ms maximum error on 20 withheld readings. The last 1,154.38 seconds remain unplaced. A call also heard on T594 drifts after the boundary. |
| [**T594** · HR2L](catalog/A12_T594-track-sheet.json) | CH21–24 and CH29–30 had longer transfers. Independent passages put their starts 104,853 samples before the other files. The final alignment preserves the six early starts and the original endpoints. CH30 yielded 57,225 accepted clock readings. |
| [**T595** · HR1L](catalog/A12_T595-track-sheet.json) | A single 60,302-second interval with 57,683 accepted readings supplied the clock while T594 was still processing. A file lock interrupted cleanup. The resumed job rechecked all 29 original and corrected files before removing the remaining intermediates. |
| [**T597** · HR1U](catalog/A12_T597-track-sheet.json) | No separate sheet was photographed. The HR1U label and controller calls supported the T593 layout. The [slow-tail review](catalog/timing/T597/review_tail.py) added 2,148 GET seconds through 047:21:04. Two decodes agreed within 0.090 ms on 2,044 labels. Section 6 explains the separate check-tone review. |
| [**T598** · HR2L](catalog/A12_T598-track-sheet.json) | Five channels start 29.6565 seconds late and finish with the others. The [sparse clock review](catalog/timing/T598/review_sparse.py) added evidence in eight intervals. A 10,340-second render test gave 6,810 matching seconds and 10.94 ms maximum error. The end overlaps a tape-uplink call on T599. |
| [**T599** · HR1L](catalog/A12_T599-track-sheet.json) | All 1,044 fragment names repeat T594's HR2L start. The [reel and clock](catalog/A12_T599-ingest.json) identify recorder 1 on day 320. The [reviewed clock](catalog/timing/A12_T599/intervals.json) bridges a long internal break. The last 2,366.55 seconds retain local time. This reel had the most crosstalk work, ten earlier and ten later copies removed across 20 channels. |
| [**T600** · HR2U](catalog/A12_T600-track-sheet.json) | CH30 supplied 51,978 accepted readings over 60,049 seconds. CH14, CH24 and CH25 have track assignments but insufficient evidence for a head-row shift. Its clock ends at the start of the longest gap in the collection. |

#### T605–T616 · Lunar operations and the return flight

| Reel and recorder sheet | Evidence and restoration decision |
| --- | --- |
| [**T605** · HR2L](catalog/A12_T605-track-sheet.json) | Three independent 1,920-second comparisons confirmed that CH15 starts with the other channels. Recorder 2 was scheduled to change track 19 at GET 100 hours. CH13 has no transcript segments to date the change, so it retains the combined Booster and ALSEP title. |
| [**T607** · HR2U](catalog/A12_T607-track-sheet.json) | CH16–30 end 83 samples short. Independent checks confirmed a common start. We kept the short ends. CH13 now carries the ALSEP title. A second check of overlapping tone detections confirmed 1,179 held-out events. |
| [**T608** · HR1L](catalog/A12_T608-track-sheet.json) | The [boundary review](catalog/timing/A12_T608/intervals.json) found 171 matching seconds in test renders. The clock failed near 58,702 seconds. One extra reading and the comparison with T607 were insufficient to extend it. T609 is missing. |
| [**T610** · HR1U](catalog/A12_T610-track-sheet.json) | A 1.314-microsecond step between competing grid points caused a spurious speed-limit failure. Choosing the exact measured marker within half a sample preserved 56,098 anchors. The corrected waveform yielded 56,502 accepted readings for GET. |
| [**T613** · HR1U](catalog/A12_T613-track-sheet.json) | A rejected reading fell just 3.385 ms from a valid second. Replaying the measured clock kept the original 41,947 anchors. The final fit used 56,458 readings. A second channel review confirmed nine assignments including voice annotation on CH03. |
| [**T614** · HR2L](catalog/A12_T614-track-sheet.json) | An 86.85-second stretch of corrected tape lay between two good clock intervals. The [weak-signal review](catalog/timing/T614/review_gap.py) found 50 common labels with shorter level windows. Half were reserved for checking. The resulting middle segment covers 86 GET seconds. Section 7 gives the final WAV check. |
| [**T616** · HR2U](catalog/A12_T616-track-sheet.json) | Five slow intervals had independent support from the carrier and 160 interior readings. All 189 blocks of the interrupted head-row survey were recovered. CH02, CH05 and CH25 remain unresolved. A short timing excursion near GET 195:28:32 remains under review. |

#### T617–T624 · Return and recovery

| Reel and recorder sheet | Evidence and restoration decision |
| --- | --- |
| [**T617** · HR1U](catalog/A12_T617-track-sheet.json) | A sparse phase sample failed the coherence check. Denser independent samples agreed. The [marker review](catalog/timing/A12_T617/markers.json) matched 39,872 original and corrected seconds with no label disagreements. Stage 07 placed the already corrected audio at its existing rate. |
| [**T619** · HR1L](catalog/A12_T619-track-sheet.json) | The [box filename](catalog/tape_identities.tsv) says 614. The reel label identifies T619. A fit to 58,518 readings places the whole reel, including about 92 seconds of estimated edge rate. All head rows were measured. CH02 remains unnamed. |
| [**T621** · HR1U](catalog/A12_T621-track-sheet.json) | The clock begins 484.67 seconds into the corrected recording, the longest unplaced lead in the edition. The fit spans 55,612 seconds. The archive keeps the lead-in and the 124.77-second tail. |
| [**T622** · HR2L](catalog/A12_T622-track-sheet.json) | The stop on the label is unclear. The clock places this reel ahead of T621 by 5 minutes 33 seconds at the start. Its 37,860 accepted readings establish coverage through 242:06:40. CH05 and CH25 retain uncertain head rows. |
| [**T623** · HR2U](catalog/A12_T623-track-sheet.json) | The start on the label is unclear. CH30 places the first supported second at 242:00:59, overlapping T622 by 5 minutes 41 seconds. The 261 fragments give 29 channels. Only the head row of CH22 remains uncertain. |
| [**T624** · HR1L](catalog/A12_T624-track-sheet.json) | The shortest reel has five parts per channel. The key assigns all 29 files, with annotation on CH02 and no assignment to recorded track 12. Its 7,048 seconds on GET end two seconds after T623. The final 329.28 seconds remain on local time. |

### 1.2 Reels still sought

The [transfer request](catalog/transfer_request.md) gives the original IDs
and label times for a search. The seven reels with transcripts account for
6,725 [Hansen transcript files](catalog/hansen_transcripts.tsv). A transcript
can help identify a transfer but cannot supply the missing audio or establish
its playback speed.

| Reel | Head | Transcript files | Evidence on hand |
| --- | --- | ---: | --- |
| T591 | HR1L | 1,015 | A pending digitization note and a label starting 11 minutes after T590. The missing HR1 recording could help check its ends. |
| T596 | HR2U | 930 | The note records pending work. The label places it between T594 and T598. |
| T601 | HR1U | 970 | A 7 May 2021 setup note and an 8 May digitization annotation. Search for the transfer following T599. |
| T602 | HR2L | 0 | A pending May note and later October photographs. |
| T603 | HR1L | 0 | A pending note. The label reads 18 November, consistent with the T601 and T606 handovers. |
| T604 | HR2U | 0 | A scheduled finish near 2 November 2021. |
| T606 | HR1U | 1,014 | The scheduled finish and label put it alongside T605. |
| T609 | HR2L | 0 | A scheduled finish near 4 November 2021. The label starts near the end of T608. |
| T611 | HR1L | 0 | Reel, box and recorder-sheet photographs. The label begins near the end of T610. |
| T612 | HR2U | 0 | A scheduled finish near 9 November 2021. The label starts 11 minutes after T611. |
| T615 | HR1L | 962 | The reel reads 615 although a box image is named 613. |
| T618 | HR2L | 900 | The label starts about six minutes after the end of T616, while T617 was running. |
| T620 | HR2U | 934 | An April 2023 photo session and a label near the beginning of T619. |

## 2. Pipeline overview

| Stage | What the processor does | Where to check a reel |
| --- | --- | --- |
| 01–02 | Join WAV fragments and measure where each capture starts | `source-fragments.tsv`, `originals.tsv`, `capture-offsets.json` |
| 03–04 | Subtract hum, then delayed copies of speech | `channels/CHnn/denoised.json`, `crosstalk.tsv` |
| 05–05b | Measure tape motion, select a common curve and apply it | `flutter/selection.json`, `flutter/evidence.json`, `flutter/plan.json` |
| 06 | Transcribe each corrected channel | `channels/CHnn/transcript.json` |
| 07–07b | Place verified intervals on GET and shift later-row recordings | `timing/plan.json`, `timing/head_rows.json`, `channels/CHnn/retime.json` |
| 07c/08 | Apply final cleanup and normalization while preserving timing | `normalization.json` beside the delivered WAV |
| 10 | Identify recorded tracks, name files and export the key | `channel-map.json`, `channels.tsv`, `summary.md` |

## 3. Ingest and capture alignment (stages 01–02)

The 22 original ZIPs contain **19,314 WAV fragments**. Of these, 779 lacked
a corresponding Hansen transcript key. Stage 06 processed the audio directly,
including T616 CH02 and CH05 and T617 CH02, which lacked matching transcripts
for every part. Stage 01 kept each delivered path, size and CRC in the
fragment inventory, including the anomalous names on T590 and T599.

Two reels show why channel length alone cannot establish start time.
On **T594**, the six long captures start **13.106625 seconds earlier** than
the other files. On **T598**, CH11–14 and CH16 start **29.6565 seconds later**.
Each of those five contains 500,149,530 frames against 500,386,782 elsewhere.
The 237,252-frame difference puts their ends at precisely the same point
on the capture clock. No silence was added to make the files equal.

The [capture checks](review/capture_checks.tsv) also document the zero-shift
decisions on T605 and T607. All 22 selected capture records have zero unresolved
channels. The head-row measurements in §10 address a separate delay introduced
when the tape was recorded.

## 4. Hum subtraction (stage 03)

A transfer can contain mains interference from both recording and playback.
One family of tones stays near the digitizer's mains frequency. The other
moves with the speed of the original tape. Stage 03 estimates tonal components
in overlapping windows and subtracts them before speech comparisons. The
original recordings remain available for measuring speed. A moving tone can
show how the tape accelerated even where the recorded clock is unreadable.

## 5. Crosstalk removal (stage 04)

Controllers intentionally monitored other loops. The T593 launch exchange
is one example of the same traffic appearing on several channels. The
processor first establishes that a weaker copy also occurs within the target.
It measures the reference-to-main delay separately from the spacing between
the main utterance and its repeat, then aligns the reference to a fraction
of a sample before subtraction.

The [per-reel counts](catalog/restoration.tsv) show subtraction on **81
channels**. The unwanted copy came earlier on 48 and later on 33. The direction
stays fixed for a channel throughout the reel. The delay can vary locally.
Both target and reference use denoised audio on the measured capture clock,
before any change of tape speed.

## 6. Flutter detection, qualification and correction (stage 05)

The tape moves past all the heads together. The processor searches across
channels and selects one motion curve for each supported stretch of the
physical tape. It joins the curves once. All 29 channels receive the same
inverse timing map at their measured offsets. A quiet channel benefits from
a reading on another channel. Where the reel supplies no usable evidence,
the map passes the recording through.

![Motion evidence along the original playback clock for the 22 Apollo 12 reels](figures/motion.png)

**Figure 2.** Of **326.87 hours** of original playback, the selected intervals
use the IRIG-B waveform for **318.68 hours**, qualified tones for **3.20 hours**
and estimated edge rates for **349.24 seconds**. Another **4.89 hours** pass
through without a correction. Each interval counts once per tape. T590 alone
supplies 6,194.49 seconds of the tone-based correction.

**T597 check tones.** The first test found increased frequency error on
46 of 750 held-out events. An independent check used burst duration in the
original audio and two tone families to confirm 591 of the events. On those,
the median ratio of corrected to original error was 0.2793 and eight events
worsened (1.35%). The 159 unconfirmed events include the other 38 that
worsened. Both reports survive in the [processing records](#appendix-b-data-layout).
These measurements assess the speed correction. Speech intelligibility requires a separate listening test.

On T607, T608 and T610 a burst sometimes crossed analysis windows. Rechecking
all overlapping copies while retaining the original scores confirmed 1,179,
1,218 and 1,658 held-out events respectively. The fractions with increased
error were 1.27%, 1.81% and 2.11%.

## 7. Results and verification

### 7.1 Reading the totals

| Measure | Hours | What counts |
| --- | ---: | --- |
| Original playback | 326.87 | The physical span of each transfer, including bypasses |
| Corrected tape | 322.09 | Each reel once after stage 05b |
| Corrected tape with GET support | 318.36 | The supported parts of those same reels |
| Placed time after stage 07 | 318.28 | Fitted GET durations, still counting both recorders |
| Distinct GET | 216.42 | The union of all fitted GET intervals |
| Final track-hours | 9,338.18 | Every WAV frame, including quiet passages, time code and unplaced ends |

The difference between 318.36 and 318.28 hours comes from the rate changes
inside the timing fits. The much larger difference between 318.28 and 216.42
comes from recording the same mission hours on both machines. Neither sum
measures how much distinct speech survives.

### 7.2 Checks on the delivery

The read-only mission plan found **22 verified archives** and 13 missing
originals. Each ZIP stores 147 files without compression, for **3,234
entries**. Each contains a summary and channel key plus five files per
channel. The archive check compared member names, sizes and CRCs in the ZIP
directories to the saved inventories and read back all 22 channel keys.

On the working drive, all 638 WAV headers agreed with the frame counts in
the normalization and retime records. The timed transcript hashes matched
the archive receipts. Every channel's motion-map hash agreed with its reel
and every recorded head shift matched the selected row measurements. Both
delivery drives had byte-identical copies of the workbook and two summary
TSVs. These checks used the archived inventories and working WAV headers.
They did not rehash the full audio payload of every ZIP.

**T614 provides a direct check on the final audio.** The two original clock
spans ended and resumed at 41,041.78172 and 41,128.62810 seconds on the
corrected tape. The independent check on 25 withheld labels had a maximum
error of 2.91 ms. Decoding the final CH30 WAV with 20 ms level windows
recovered 59 strict labels inside the repaired interval, GET 626,711–626,795
seconds. The largest difference from the fitted clock was 8.644 ms.

**T616 has a local exception.** The overall placement check accepted 54,807
readings with a 99th percentile error of 0.713 ms. Near the end, the recorded
second at GET 195:28:32 arrives about 62 ms late. The discrepancy is present
in both the corrected decode and the final CH30 WAV. It falls back below
0.1 ms by 195:28:43. Keep this interval in mind for precise comparisons.

## 8. Limitations and open questions

The [mission register](review/issues.tsv) preserves the measurements,
rejected readings and checks for closure. The [project list](../../TODO.md#apollo-12)
tracks current work. The main limits on using this edition are as follows.

- **Missing transfers.** The [13 missing reels](#12-reels-still-sought) limit
  overall coverage and remove independent checks on nearby tapes. The copy
  labeled Apollo 8 T208 adds no new audio.
- **Recorded ends.** Nineteen reels have audio outside the supported clock
  at both ends, totaling 3.73 corrected tape-hours. On T593 and T598 the
  corresponding calls on T594 and T599 agree closely before the boundary
  and then diverge. A fixed extension would misplace them. T616 also retains
  a discussion of recovery ship positioning beyond its last supported second.
- **Channel identity and timing.** Twenty files have no recorded track
  assignment. Thirty files have at least one unresolved head-row interval.
  The two groups overlap. A confident track name alone cannot establish
  the row on which the sound was recorded.
- **Separate video review.** The [JSC and DVD comparison](catalog/video/jsc_durations.tsv)
  measures elapsed program lengths. The overlap of the two camera-failure
  masters remains unresolved.

## 9. Channel identification (stage 10)

The AS-507 recorder sheets list physical tracks. The delivered files run
from CH02 through CH30, generally in reverse track order with shifts where
positions are absent. Identification combines the sheets, spoken position
readouts, traffic on each loop and the head rows measured from the sound.

![Recorded track and assignment confidence for all 638 Apollo 12 channels, with unresolved head rows marked](figures/channels.png)

**Figure 3.** Read across a reel to find a recorded track or down a column to
compare a digitized channel between reels. Of 618 assignments, **130** have
high confidence, **352** medium and **136** low. A dash marks an unassigned
file. A red dot marks uncertainty in the measured head row.

**CH30 carries recorded track 01, IRIG-B time code, on all 22 reels.**
Recorded track 30 is voice annotation. It appears on CH03 on 20 reels and
on CH02 on T592 and T624. Those two reels have all 29 delivered files
assigned. On the other 20, CH02 retains the `unmapped` filename. The
[restoration data](catalog/restoration.tsv) list the recorded track numbers
left without a file on each reel. An unassigned track can reflect uncertainty
in the mapping.

**T599 illustrates the limits of the annotation.** CH03 reads recorder 1
positions including track 09, Flight Plans Officer, and track 28, Track
Left. The readout describes the intended layout. It does not establish which
of those signals, if either, is present on CH02. Both positions remain
unassigned in the key.

**Recorder 2 changed duties during the flight.** The [T605 sheet](catalog/A12_T605-track-sheet.json)
specifies Booster Right on recorded track 19 before GET 100 hours and ALSEP
Senior Engineer thereafter. T605 spans the scheduled change. Its CH13 has
neither usable transcript segments nor a measured row. The key gives both
titles. [T607](catalog/A12_T607-track-sheet.json) and subsequent recorder 2
reels use the ALSEP title.

## 10. Retiming (stages 07–07b)

### 10.1 Establishing mission time

Nineteen reels use interval fits to the recorded IRIG-B clock. Additional
readings of the carrier and time-code symbols bridge internal breaks on
T590, T593, T597, T598, T599 and T614. On T597 the tape slowed enough that a
speech-based fit would have exceeded the usual rate limit. The recorded
seconds directly supported the slowdown. Isolated readings with the wrong
day remain in the evidence.

T613, T617 and T619 use a single placement across the reel. The speed
correction had already aligned the measured seconds. The final fit sets the
origin and retains that rate through the short edges beyond the first and
last markers. On T617, 39,872 common markers gave a 99th percentile residual
of 0.070 ms in the final plan. A separate set of 16,179 intervening readings
gave 4.63 ms. The [marker record](catalog/timing/A12_T617/markers.json)
keeps both populations.

The [interval catalog](catalog/get_intervals.tsv) pairs each segment's
**input** coordinates on the corrected tape with its fitted GET endpoints
and the SHA-256 of the portable `timing/plan.json`. A segment may change
rate internally. To seek in the finished audio, use the timed transcript
or the actual map instead of adding a constant to these input coordinates.

### 10.2 Head rows and transcript times

The earlier row carries the time code and provides the real-time reference.
Across the reels the measured row separation ranges from **1.3405 to
1.3799 seconds**. Stage 07b moves later-row audio earlier through the
common timing map using the measured row for that channel and interval.
It retains existing offsets where speech cannot establish the row.
The same transformation places segment and word boundaries.

| Fields in `timed_transcript.tsv` | Use |
| --- | --- |
| `start_s`, `end_s` | Seek in this channel's final WAV. |
| `tape_start_s`, `tape_end_s` | Compare channels on the common retimed reel. |
| `get_start_s`, `get_end_s` | Find the same exchange on another reel or recorder. |
| `source_start_s`, `source_end_s` | Trace the passage to the audio before stage 07b. |

The delivery has **3,619,016 segment starts with GET** and **1,128 without**.
A blank GET preserves the local seek time. Segment counts include repeated
traffic on different channels and exclude word rows.

## Appendix A. Setup and commands

From the repository root, inspect the channel key, preview the mission queue
and review remaining processing issues. The preview runs without scheduling
a render. The last command returns nonzero while issues remain.

```powershell
uv run python scripts/mission.py 12 inspect --final D:/Apollo_12_30-Track/final
uv run python scripts/30-track/one_tape.py mission 12 --batch all --plain
uv run python scripts/issues.py --require-clear 12 processing
```

The [figure script](../../research/readme_figures/apollo12.py) rebuilds the
three figures and both TSVs from saved metadata. Use `--metadata` to select
another copy of the `Apollo_12` metadata directory. Use `--out` to compare
a rebuild in a separate directory.

```powershell
uv run --with matplotlib python research/readme_figures/apollo12.py
```

## Appendix B. Data layout

| Location | Contents |
| --- | --- |
| `D:/Apollo_12_30-Track/final/` | Working WAVs, timed transcripts and delivery records under `A12_Tnnn/CHnn/`. |
| `O:/30-track-audio/Apollo_12_30-Track/final/` | One stored ZIP per reel. Each ZIP includes the reel directory. |
| Both `final/` directories | `A12_tape_channel_key.xlsx`, `tape_channel_key.tsv` and `tape_summary.tsv`. |
| `O:/30-track-audio/Apollo_12_30-Track/originals/` | Original Hansen audio ZIPs. |
| `O:/30-track-audio/hansen_transcripts/` | Original Hansen transcripts, separate from the new timed transcripts. |
| `O:/30-track-audio/Apollo_12_30-Track/metadata/Apollo_12/` | Archived evidence, archive receipts and ZIP inventories. |
| `F:/30-track-processing-metadata/Apollo_12/tapes/` | Portable per-reel plans, offsets, clock evidence and channel reports. |
| `F:/30-track-processing-metadata/_processing/Apollo_12/` | Job records, checkpoints, timing candidates, selected plans and render receipts. |
| `N:/Projects/Apollo/Mission Data/Apollo 12/Processing records/` | Review ZIPs for the 25 December T597 tests, 26 December T599 timing, 26 and 28 December queue recoveries and 28 December late timing checks. |

## Appendix C. Further documentation

| Topic | Guide or catalog |
| --- | --- |
| Running the processor | [30-track workflow](../../scripts/30-track/README.md) · [Rolling missions](../../docs/rolling_missions.md) |
| Restoration | [Crosstalk](../../docs/06_2026-11-13_crosstalk_stage.md) · [Shared tape motion](../../docs/08_2026-11-15_shared_deflutter.md) · [Head rows and real time](../../docs/23_2026-11-26_head_rows_and_real_time.md) |
| Source review | [Hansen audit](catalog/hansen.md) · [Reel labels](catalog/reel_label_candidates.tsv) · [Editorial and verification records](review/issues.tsv) |
| Lunar surface | [Both EVAs](catalog/surface/README.md) · [838 timed crew positions](catalog/surface/crew.json) · [525 photo records](catalog/surface/photo_times.tsv) |
| Television | [JSC and DVD durations](catalog/video/jsc_durations.tsv) · [Comparison method](../../docs/jsc_dvd_durations.md) |
