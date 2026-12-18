# Apollo 16 in Real Time without the 30-track tapes

[Work in progress](TODO.md) · [Spacecraft Films review](catalog/video/README.md) · [Flight photo audit](catalog/flight_photos.md)

Assessment and timing trial · 16 December 2026

**Build the mission around the public commentary and space-to-ground recordings.** The archive supports an Apollo 17-style experience with a continuous mission clock, synchronized dialogue, photographs and selected film. Start with the landing and EVA 1. We have speech on both sides of touchdown, a usable way through the apparent EVA 1 reel gap, and a short stretch of independently decoded timecode early in flight.

Listeners would hear the crew, CAPCOM and the Public Affairs Officer (PAO) as carried by the public feed. There is no basis here for a bank of selectable Mission Control loops. The largest uncertainty is how much live speech survives at each point in the flight. Keep the clock moving during gaps. Show text and imagery where available and distinguish missing recordings from documented loss of signal, crew sleep and actual quiet. Do not fill time by stretching a reel or playing a rebroadcast as live.

## What the audio establishes

All file positions below are seconds in the unmodified files. GET here means elapsed time from range zero, without flight-plan clock jumps. The [recording list](catalog/sg_pilot/recordings.tsv) gives exact filenames, channels and durations. The [timing tables](catalog/sg_pilot/README.md) are research evidence. No playback schedule has been approved.

| Passage | What can be found again | What it establishes |
| --- | --- | --- |
| Launch · 657 left | Countdown at 3738 s, spoken liftoff around 3767 s and ascent calls through 3906 s | A launch sequence survives. The spoken announcement follows the event. The prelaunch recording compresses hours of countdown and holds. |
| Outbound TV · 658 | 649 distinct IRIG-B seconds from 003:09:59 to 003:27:48, with gaps | All 12 selected Flight Journal call openings are within 0.92 s of interpolated code. Median absolute difference is 0.38 s. |
| Descent and landing · 679 left | 2811.04 to 4317.26 s brackets 104:16:08 to 104:41:26. The stop call at about 3614.5 s maps to 104:29:38. | Seven other openings check the two-point fit. The call falls between the published landing and engine cutoff times. |
| EVA 1 · 683, 737 right, 686 | Slowing 737 reveals the rover traverse, Plum, Grand Prix and closeout. Speech checks extend from 120:19:04 to 126:22:45. | Matching sound at both ends makes 737 the best candidate to bridge the two commentary reels. Continuity through the middle still needs checking. |
| EVAs 2 and 3 · 690 and 696 | Stations 4–5 and the route through Station 11, House Rock and Station 13 | Distinctive exchanges can date the sound. A single speed over several hours leaves material errors. |
| Return · 710 long filename | Left channel at 2446 s matches 263:33:50. Recovery call at 5954 s, splash calls near 6218–6219 s, stable II report near 6225 s and PAO time report around 6248 s | The right channel carries separate shipboard coverage in the recovery samples. Keep it separate. Earlier stereo samples are very similar. |

### How well does speech alone work?

For each trial, place a straight line between two selected journal utterance openings and compare the intervening calls with it. The rate is elapsed mission seconds per original file second. The two endpoints do not contribute to the error figures. These are selected local tests, with most of the speech references coming from the [Lunar Surface Journal](https://apollojournals.org/alsj/a16/a16.html). Journal agreement tests consistency. Only the 658 comparison above uses an independent recorded clock.

| Reel | GET at the two endpoints | Rate | Interior calls | Median absolute error | Largest error |
| --- | --- | ---: | ---: | ---: | ---: |
| 679 | 104:16:08 – 104:41:26 | 1.00782 | 7 | 0.49 s | 1.69 s |
| 683 | 119:26:09 – 121:48:51 | 1.00741 | 2 | 4.76 s | 5.66 s |
| 737 right | 120:19:04 – 126:22:45 | 2.00552 | 35 | 1.37 s | 4.82 s |
| 690 | 143:15:55 – 145:32:39 | 1.00937 | 9 | 2.68 s | 7.30 s |
| 696 | 166:01:45 – 168:31:05 | 1.01135 | 15 | 3.18 s | 10.44 s |

Use the [individual calls](catalog/sg_pilot/speech_checks.tsv) as listening and alignment leads. Speech recognition sometimes puts an opening at the edge of a sample, and a transcript can stamp a whole sentence before the matched words. Check the onset, speaker and surrounding exchanges before choosing a timing point. Split at cuts, replays and recorder stops. Measure speed within each supported section. Leave unsupported intervals open.

The [variable-rate trial](catalog/sg_pilot/README.md#testing-a-variable-rate) improved the median error on four of five spans. It also exposed a false word start on 737. The table above uses the corrected measurement. Full word transcription, transcript reconciliation, replay review and the production drift fit remain open in the [checklist](TODO.md).

### The EVA 1 gap and the Grand Prix correction

The [Internet Archive item](https://archive.org/details/Apollo16) and [NASA audio catalog](https://www.nasa.gov/wp-content/uploads/static/history/alsj/NASA-Audio-Archive_Digital-Audio-File_Metadata.pdf#page=23) both go from 683 to 686. The catalog also lists a separate historical recording, 737. Its left channel has strong changing tones. Its right channel gives intelligible speech at half speed. At that speed, 60 overlapping eight-second comparisons across six groups match 683 and another 40 across four groups match 686. For example, 737 at 2990.0 s matches 683 at 9822.075 s, and 737 at 9580.0 s matches 686 at 154.350 s. The [matches](catalog/sg_pilot/overlaps.tsv) are in original file coordinates. Half speed is a starting point. The measured rate still varies.

**Editorial correction.** On the [return to the LM](https://apollojournals.org/alsj/a16/a16.trvlm1.html#1245150), two entries go backwards after 124:51:50. The LROC transcript repeats this error. The original [NASA technical transcript](https://www.nasa.gov/history/mission-transcripts-mercury-gemini-and-apollo/) (`AS16_TEC.PDF`, PDF page 768, printed page 798, tape 81/46) gives day 05, hour 04, minute 52. The slowed recording confirms the sequence and the reply. Use **124:52:01 for Duke** (EVA 1 line 3750, printed in the journal as 124:51:00) and **124:52:05 for England** (3751, printed as 124:51:05). At 737 right file seconds 8572.25 and 8574.68 the endpoint fit gives 124:52:00.05 and 124:52:04.92. The next line starts at 124:52:07. Only the fixed times appear in the working data. The correction does not move any photographs or lines on other EVAs.

## Which clock to use

[Range zero](catalog/range-zero.json) is **1972-04-16 17:54:00 UTC**, day 107 of a leap year. This is the origin for timecode, file placements and the website. Physical liftoff followed at 0.59 s. In [Apollo by the Numbers, SP-4029](https://www.nasa.gov/wp-content/uploads/2023/04/sp-4029.pdf#page=242), PDF pages 242–248 pair elapsed time with GMT. Useful checks include descent ignition at 104:17:25, landing at 104:29:35, engine cutoff at 104:29:39, lunar liftoff ignition at 175:31:47.9 and splashdown at 265:51:05. Separate physical events from the later radio call or PAO report.

* The [Flight Journal transcription guide](https://apollojournals.org/afj/ap16fj/transcription.html) says its narrative uses actual elapsed time, while the spoken times retain the clock changes. Its reset arithmetic is inconsistent. Do not subtract the changes again from already normalized journal headings.
* [SP-4029, PDF page 244](https://www.nasa.gov/wp-content/uploads/2023/04/sp-4029.pdf#page=244) gives an advance of **00:11:48 at 118:06:31**. The PAO retrospective (`AS16_PAO.PDF`, commentary 523/1, OCR page 828) instead places it at **118:30:00**, with the LM still on the old clock. TEC pages 573 and 578 in the PDF discuss the CSM update on either side. Check 682 and contemporaneous ground and spacecraft calls separately before imposing any transition.
* [SP-4029, PDF page 247](https://www.nasa.gov/wp-content/uploads/2023/04/sp-4029.pdf#page=247) places **+24:34:12 at 202:18:12**. The PAO plan at displayed 202:30 is consistent after removing 11:48. Verify the actual change in each source. Both increments total **24:46:00**. On 710 PAO reports 290:37:06 for splashdown. Subtracting the total gives 265:51:06, one second after the book and one before Young's [journal call](https://apollojournals.org/afj/ap16fj/30_Day12.html#2655107). This is strong evidence for the total.

### Recorded timecode

The [658 check](catalog/sg_pilot/irig_checks.tsv) uses the day and UTC encoded in the recording. The first and last usable markers are at 707.686 and 1770.676 file seconds. The clock gains roughly six seconds relative to the file between them. The longest interval between retained markers is about 33 s. This tests local interpolation across short holes and does not authorize extrapolation. The two stereo channels often contain the same signal.

Require a plausible date and a sequence of advancing UTC labels in addition to the decoder's marker and seconds-of-day tests. For example, 659 at 8829.24 s decodes day 228 and one second later day 108. Several day 108 readings track one another but are sparse. On 686 the marker at 295.63 s agrees with nearby EVA speech, while later dates contradict the flight. A subsequent [DVD timing trial](catalog/video/README.md) places matched waveforms about 5.26 seconds later than the code on 659. On 683 even a clear peak near 1 kHz yielded unreliable fields. Testing 737 again at half speed produced candidates without a confirmed run in ten short samples. A tone alone cannot place a reel.

## How much material survives

The [audio inventory](catalog/sg_pilot/recordings.tsv) covers 65 WAVs and two MP3s under `N:/Projects/Apollo/Mission Data/Apollo 16/audio`. All 64 WAVs in the [Archive metadata](https://archive.org/metadata/Apollo16) matched local names and byte sizes. The additional WAV is a highlights edit. The numbered 56 stereo WAVs total **169.78 file hours**. Counting one copy of each of 700–702 and setting 737 aside for separate speed treatment leaves **157.41 file hours** across 52 commentary numbers. The [reel locators](catalog/sg_pilot/locators.tsv) identify a corresponding journal passage for each of the 56 files. Every numbered file produced at least one match of nine consecutive tokens or more. Neither total measures live coverage of the 265 h 51 min flight. They include prelaunch, silence, compressed gaps, alternate transfers and repeats.

* Five groups of comparisons per pair confirm shared material in the short and long filenames for 700, 701 and 702. On 700 the long copy moves from about 83 s ahead in file position to 77 s ahead. Keep both until the ends and any unique inserts have been compared.
* On 661 the AFJ matches near file seconds 1564 and 8788 correspond to about 013:13 and 023:05. About two file hours span nearly ten mission hours. On the long 701, PAO announces the end of a replay near 11109 s. These are reasons to trace omissions and rebroadcasts separately.
* The launch-stand recordings, edited highlights, short NARA 255-PAOa-3357 extracts and White House recording have different editorial uses. The NARA sample contains production slates. None establishes a continuous substitute clock.

## Other material and the Apollo 17 model

The [Apollo 17 collection](../17/README.md) combines a master dialogue stream, commentary, photos and a table of contents. Its app also carries AV, crew status, geology, orbit and telemetry indexes. Apollo 16 can use the same browsing approach. Each additional layer needs its own evidence.

| Layer | Holdings and practical use |
| --- | --- |
| Dialogue and commentary | [Document inventory](catalog/sg_pilot/documents.tsv) and [source URLs](catalog/source_additions_2026-12-13.tsv). Thirty Flight Journal day chapters, 73 surface journal HTML files including supporting pages, TEC, PAO, CM and LM scans and OCR. Use TEC for crew and CAPCOM, PAO for the broadcast narrative and the journals for editorial context. Label onboard dialogue and simultaneous CSM/LM conversations separately from what actually aired. |
| Lunar surface | [Surface catalog](catalog/surface/README.md) has 1,695 crew positions, 4,478 rover fixes, 1,096 photo records and 10,884 cached EVA transcript entries. Nine traverse images in the Apollo 16 Project folder, 12 Surface Journal Records PDFs, three sample catalog volumes and geology transcripts support station and sample work. Resolve 69 repeated photo IDs before assigning individual exposures. Horizon checks remain separate. |
| Still images | Staging under `N:/Projects/Apollo/media.apolloinrealtime.org/A16/images` contains 7,680 flight, 6,903 mapping and 3,174 panoramic JPEGs. The 7,680 flight JPEGs are three sizes of 2,554 flight scans and six charts. The folders differ from the current player paths and the public A16 folder is absent. Build a frame inventory and match the photo indexes, scene sequence and spoken camera calls. |
| Spacecraft Films | [Six original DVD folders](catalog/video/dvd_titles.tsv). Opening samples for all 143 navigable title/angle combinations, including five launch views. A full-title test on Disc 2 recovered timecode. See the [review](catalog/video/README.md). |
| Moving images | [39 files probed](catalog/sg_pilot/video.tsv) in the Apollo 16 FR and BBC folders on O:. FR-9112, 9168 and 9268 have no audio streams. The other seven FR files are 16mm film transfers of Mission Control with added room audio, including occasional CAPCOM speech. The BBC folder contains 16 MXFs and 13 MP4s with overlapping names. FR-9342 and 9347 both start at 02:59:53:03. Treat container timecode as a media locator until picture events and speech independently establish GET. |
| Mission context | Twenty flight-plan PDFs, the mission report, launch vehicle evaluation, technical debrief, surface photo indexes and Javier's AOS/LOS worksheet can support navigation. Check planned times against actual events and normalize the mixed worksheet time formats. No validated continuous Apollo 16 telemetry or biomedical series was established here. |

## Recommended first edition

Build a listening and reading trial from **104:16:08 to 104:41:26** on 679. Use the measured speech endpoints, check touchdown against the report and extend across EVA 1 only after testing both 737 handoffs. This exercises the main editorial and timing problems before committing to a mission-wide render.

For the full edition, transcribe both sides where content differs, find the code runs, identify cuts and replays, and fit local sections to verified speech. Publish coverage as the union of scheduled GET intervals. Report speech recovered, known quiet, planned loss of signal and unexplained gaps separately. Then check the actual rendered audio against held-out calls and run the [shared transcript onset audit](../../scripts/sg-audio/README.md). The [mission register](review/issues.tsv) tracks the unresolved checks. No 30-track delivery is needed to begin this work.
