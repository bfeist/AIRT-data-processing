# Apollo 15 video progress

Updated 2026-12-14. Maintain this page after each processing batch or review. Record the source range, evidence, decisions, unresolved issues and next action. Keep diagnostic measurements under `.local/video/`. Local evidence and playlist links require that workspace.

**Network staging** — [294 approved renditions](web.tsv) verified by SHA-256 under `N:\Projects\Apollo\video.apolloinrealtime.org\A15`. Both `videoClips.json` and `videoClips-no-simulations.json` sit beside the MP4s and reference them by filename. Local copies are in `F:\tempf\Apollo15-web\A15`. No public upload.

**Review pass** — [153 current clips](../../../../.local/video/review/dvd/Apollo%2015%20DVD.m3u8) · [source and GET ranges](dvd_review.tsv) · [three picture timing trials](../../../../.local/video/review/dvd/Apollo%2015%20picture%20trials.m3u8) · [original 156](../../../../.local/video/review/dvd/Apollo%2015%20DVD%20first%20pass.m3u8)

**Next task** — Compare the trials with an independent timed transfer. Look for a second visible landmark and check cadence before extending either liftoff view or splashdown. Check the descent jolts against an independent camera record and compare Master 5 candidates. Keep all ten pilot drafts unchanged.

**Broadcast exception, 14 December** — Scanned all 14 masters and included [131 BBC cuts](BBC.md) from 13 masters in local delivery. Nine files are flagged as simulations. Use videoClips-no-simulations.json for the 285-file selection without them. Other picture holds remain in force.

**Picture rule, 14 December** — Only original moving camera footage. Exclude stills, animated photographs, assembled panoramas, simulations, leaders, cards, montages, composites and other editorial material even when their sound matches. Keep genuine live camera movement. Hold uncertain material outside the edit.

[Edit and preview guide](README.md) · [Clips](clips.tsv) · [Local VLC playlist](../../../../.local/video/review/Apollo%2015%20review.m3u8) · [Processing commands](../../../../scripts/video/README.md)

## Sources and destinations

| Purpose | Location and decision |
| --- | --- |
| Spacecraft Films originals | `V:\Documentaries - Movies\! Spaceflight\Spacecraft Films - Apollo 15 - Man Must Explore` contains six `APOLLO 15 D1.dvdmedia` through `D6.dvdmedia` directories. Prefer these originals for processing and final encodes. |
| BBC broadcasts | `O:\BBC Apollo Coverage\Apollo 15` holds seven ProRes MOV and seven MPEG-2 MXF masters. See [survey and SD review](BBC.md). |
| Additional footage | `O:\Master 5\Apollo 15` contains 13 silent ProRes MOVs and 15 MP4s. Keep unidentified and pre/post-flight material off the mission timeline until supported by evidence. |
| Pilot | Reuse the existing [MP4 inventory](sources.tsv), measurements and `.local/video/input` picture cache. D: reported bad blocks on 14 December. No further bulk reads there are needed for DVD work. |
| Final web MP4s | Stage under **`N:\Projects\Apollo\video.apolloinrealtime.org`**. The current staging tool puts mission files under `A15\`, with matching case in URLs. Keep review overlays and mosaics local. |

## Collection status

The [DVD title map](dvd_titles.tsv) comes from the six VIDEO_TS.IFO title tables. The six discs contain 21 logical titles and 79 VOB files including menus and empty files. Sample counts below refer to [visual observations](observations.tsv) from interim files. A sample can be a slate. It does not establish complete coverage.

| Disc | DVD titles | Interim files sampled | Progress and remaining work |
| --- | ---: | ---: | --- |
| 1 | 5 | 22/22 | 6 docking reviews. Retain pilot launch 1–8. Omit mosaics. Hold training, assembly and preparation film. |
| 2 | 3 | 13/13 | 48 cabin, window, separation and EVA 1 reviews. Hold descent. Exclude terrain simulation and stand-up EVA photo sequence. |
| 3 | 3 | 8/8 | 37 EVA 1 and 2 TV reviews. Hold traverse cards, photos and uncertain transitions. |
| 4 | 3 | 2/12 | 23 EVA 2 and 3 reviews including the Genesis continuation. |
| 5 | 3 | 0/11 | 29 EVA 3 reviews. Hold silent title 3 and mixed photo sequences. |
| 6 | 4 | 0/16 | 10 orbital, trans-Earth EVA and entry reviews. Ascent and recovery trials are separate. Keep distinct cameras separate. |
| Master 5 | — | 28/28 | Samples recorded. AS15-9 launch mix matched. Review its camera cuts. Check alternate transfers, slates and dates before placing silent film. |

## Milestones

- [x] Inventory 82 interim DVD files and 28 Master 5 files. Sample 73 of the 110.
- [x] Reuse two archived transcripts for [390 phrase leads](../../../../.local/video/phrases.tsv). Save [690 pilot audio matches](anchors.tsv), [46 possible timing breaks](../../../../.local/video/breaks.tsv) and [nine full picture scans](../../../../.local/video/events.tsv). These include repeated soundtracks and unverified candidates.
- [x] Build and review ten pilot clips across three local movies. Test overlapping cameras, separate rates, same-file cuts, gaps and manual placement.
- [x] Read all six original disc title tables. Confirm direct picture and sound access on Disc 1.
- [x] Map the ten pilot edits to original picture frames and resolve timing differences. Preserve the reviewed pilot until replacements are checked.
- [x] First batch pass through all remaining DVD titles. Search speech, fit continuous spans, screen moving footage, record exceptions and render local reviews.
- [x] Check first-pass cuts, separate picture timing trials and holds, and recover supported raw shots. No full-coverage or production approval implied.
- [ ] Compare Master 5 candidates to timed footage. Use documented visual events and film cadence for silent shots. Hold uncertain placements.
- [x] Verify production encodes, assign web filenames and offsets, approve individual rows and stage locally with SHA-256 verification.
- [x] Export the approved local index.
- [ ] Implement AiRT2 playback and test overlaps, seeking, stalls and gaps with uninterrupted SG audio. Publication is separate.

## Decisions and evidence

**14 December — Full BBC pass.** [Coverage](bbc_coverage.tsv) and [decisions](bbc_decisions.tsv) account for the full transfers. Keep I-09 on hold. All 81 DVD exclusions stand. The recovery broadcast follows SG with a documented difference from the physical splashdown cue. See [BBC timing and holds](BBC.md).

**14 December — Temporary web staging.** Encoded the ten DVD pilot selections and the 153 current chapter cuts from the cached original MPEG-2 streams. Preserved the pilot drafts and DVD review inputs. Kept the three trials, held descent, composites and Master 5 material outside this batch. Each silent fast-start H.264 yuv420p MP4 starts at zero. Deinterlacing gives 720 × 480 progressive pictures at 60000/1001 fps with 4:3 display. The index retains each GET fit and rate. File duration rounds up to cover the trim. Stop playback at the exclusive GET end.

Decoded 2,141,243 output frames across 21,652,756,769 bytes. Checked timestamps, keyframe spacing, dimensions, format and duration. Compared the first, middle and last pictures of each encode to nearby DVD fields and reviewed the sample sheets. The largest minimum mean absolute difference was 3.308 gray levels on an 8-bit scale. FFmpeg logged MPEG errors on source reads. A separate source scan found no corrupt-frame flags or timestamp gaps above 2 ms from nominal in the selections. Original interference and possible decoder concealment remain. The samples do not establish frame-by-frame editorial quality or independent picture timing.

The [local staging decisions](web.tsv) bind the source trims, GET endpoints, filenames and offsets to SHA-256 digests. Keep publication separate pending rights review, timing follow-up and player testing.

**14 December — Cut review.** The [first-pass measurements](../../../../.local/video/chapters/dvd_first_pass.tsv) retain the original filenames and audio placements. The revised [edge measurements](../../../../.local/video/chapters/dvd_edges.tsv) cover 153 renders from 100 chapter/angle selections, 34,015.736 clip seconds including overlaps. All passed stream, duration and sampled card checks. Compare the first and last frame to the nearest visual match among 80 × 60 gray DVD fields within about ±0.25 s. The largest minimum mean absolute error was 2.04 gray levels. Duration error was at most 16.67 ms. The maximum step column measures adjacent field differences within each search window. These checks establish local correspondence only. Interior screening remains selective.

- **Disc 4.** Withdraw both T2 C1 reviews. At 14–29 s the astronaut gives way to tripod views with overlapping images near 21.1 s and 23–24 s. The 345.03 s change leads into a pan with stepped black margins moving across the frame through 350–395 s. Neither qualifies as uninterrupted raw TV. Keep C6 10–159 s on its own fit. Both crew move in the opening and closing fields. No independent absolute cue or bridge over either pilot exit.
- **TV cut changes.** End D2 T2 C2 at 786 before picture loss and D2 T3 C4 at 390 before tearing. End D3 T3 C5 at 877 before static. Enter D5 T2 C25 at 211 after the roll. D5 T2 C8's large field step at 227.81 precedes the 228.005 entry. Keep that entry.
- **Recovered 140 source seconds.** D3 T2 C13 after the signal-loss card shows a moving horizon, foreground hardware and crew. Use 852.081–872.081, 876.081–888.081 and 949–964 separately. The short fits run at 0.982–0.988 source seconds per GET second. Leave the breaks open. D5 T2 C11 8–58 shows the camera turning past equipment to a crew member. C12 25–40 shows a moving shadow and surface before dropout. Extend C35 from 1140 to 1168 with crew at the LM, before the worsening breakup. These are audio-supported review placements.
- **Picture timing.** [NASA's Apollo 15 timeline](https://www.nasa.gov/wp-content/uploads/static/history/SP-4029/Apollo_15i_Timeline.htm) supplies physical event times. The [short trials](dvd_picture_trials.tsv) use visible proxies and retain local audio-fit rates as hypotheses. Each has one anchor. No constant shift across an edit or verified film speed is implied.
  - D6 T2 C2 A1 shows debris around 18.25–18.35 s. A2 jolts at 18.201 s and shows debris by 18.619. Use 18.25 on both for comparison with ignition at GET 617843.2. The audio fit places that field at 617849.125, 5.925 s late. Test 10–30 s only. Hold the later window footage including the fit change between 176 and 192.
  - D6 T4 C4 shows the spray ring emerging around 56.84–56.92 s. At 56.87 the audio fit gives GET 1062712.068, about 0.93 s before splashdown at 1062713. Test 45–65 s including the falling parachutes. Withhold 94–108 and the edited rescue views without another landmark.
  - D2 T2 C5 148–357 remains held. Dust obscures footpad contact. Large field changes at 317.317 and 318.318–318.401 map to roughly GET 376952–376953, after recorded contact at 376949.3 and settling at 376951.1. Neither jolt uniquely identifies contact. Remaining orbital, entry and docking reviews still depend on sound for timing.

**14 December — Original DVD batches (historical, superseded by cut review above).** All 21 titles accounted for including the pilot. Interim sample counts above have not changed. The [chapter inventory](../../../../.local/video/chapters/dvd_chapters.tsv) records 244 additional navigation selections, including repeated angles. Of 213 with pictures, 103 contribute to the playlist. The 156 reviews span 34,720.154 clip seconds (9 h 38 min 40 s counting simultaneous cameras separately). Local 480 × 360 MP4s have clean picture and retimed SG audio. No new public placements or uploads.

The [stream digests and searches](../../../../.local/video/chapters/dvd_streams.tsv), [17,296 matches](../../../../.local/video/chapters/dvd_hits.tsv), [981 break flags](../../../../.local/video/chapters/dvd_breaks.tsv) and [518 sound fits](../../../../.local/video/chapters/dvd_fits.tsv) include discarded material and repeated audio. Only intersections with the then-selected picture ranges entered the first review. See [batch commands](../../../../scripts/video/README.md#original-dvd-batches). Times restart at each chapter. A match dates the soundtrack. Film may have been dubbed or edited. One-second samples, closer checks at flagged changes and an insignia check screened the selections. This was not a frame-by-frame inspection. Original TV interference, exposure changes and momentary signal loss remain visible.

- **Disc 4 first.** T2 C1 retains 14–29 s before the card and 350–395 s after the two sound jumps and picture change near 345 s. Reject the ensuing panorama, card and photo material. C6 uses its own audio origin +0.053 s. The first post-jump hit is 8.053 s at GET 524880.150. Keep 10–159 s with both astronauts visible near the start. The 39-point fit has a 13.2 ms maximum residual. Leave gaps around both pilot exits. C11, C18 and C23 contain cards, assembled views or stills. T3 begins EVA 3.
- **Discs 5 and 6.** Split D5 T2 C17 around the intervening card. Omit the mixed panorama and still sequences around C21–34 except selected C25 TV. D5 T3 has no audio. D6 T2 identical one-second sample hashes across angles in C1, C3 and C7–9. C2 and C4–6 have different pictures. Omit composite A3 and C4 A2's card. C7–8 decode no sound and C9 has no accepted hit in the search region. Hold long static LM views. T4 C1 lacks a stable fit. Hold the edited rescue sequence after the capsule shots.
- **Discs 3, 2 and 1.** D3 T2 C13 has a card inside an otherwise plausible audio sequence. Stop at 640 s. D2 T2 C5 stream 1 gives 112 anchors from 4 to 448 s and 31.4 ms maximum residual. Stream 0 agrees closely, stream 2 diverges. Use stream 1 for the 148–357 s descent review. Omit bars in cabin TV. D1 T3 yielded one isolated match. Keep it off the timeline. D1 T5 A2 starts with a long card. Only use later footage. Omit A3.
- **Navigation exceptions.** The 15 empty and 16 failed selections are title tails. The VTS part-of-title and program-chain tables show zero cells for 29 selections. D1 T2 C7 and T3 C5 contain 109 sectors each (VTS 03 sectors 1564437–1564545 and VTS 02 sectors 203030–203138). Each decoded to 26 entirely black 96 × 72 gray frames. Some survey decodes logged MPEG damage. All selected reviews rendered with FFmpeg error exit enabled and passed stream, duration and card checks. Recheck original fields for final encoding.

**14 December — Pilot review.** The project owner reported that the launch angles looked perfectly synchronized and saw no Spacecraft Films leaders. The rover and Genesis Rock clips looked generally right, with limited visual cues. Keep those as audio-supported placements. The Genesis Rock pickup is off camera. No change requested to pilot timing. All ten rows remain drafts for web delivery.

**14 December — Direct DVD check.** Select the logical title, chapter and angle through DVD navigation. Title numbers and VOB title sets differ on several discs. For example, Disc 4 title 2 uses VTS 03. Do not concatenate interleaved angles or assume an interim part number equals a chapter. The existing MP4 converter has not been located. The repository's DVD transcription command consumes converted files.

Disc 1 title 4 chapter 1 returned distinct camera 1 and 2 images at 40 s. FFprobe reported 720 × 480 MPEG-2, 4:3, bottom field first, six-channel AC-3 and a nominal duration of 120.700 s. The interim file reports 120.821 s. Decoded original audio spans 120.800 s. These duration differences alone do not establish drift.

The [original angle 1 audio check](../../../../.local/video/dvd_launch_check.tsv) used the same 8 kHz mono SG 540 search from GET −100 to +200 s at four-second steps. All 20 shared marker centres from file seconds 16–104 agree on the 25 ms grid. A lone hit at 116 s points to GET 184.175, far outside the fitted sequence.

Working probe from PowerShell with `$root` set to the original collection above. Explicit chapter selection avoided an end-time error on this title.

```powershell
$disc = (Join-Path $root 'APOLLO 15 D1.dvdmedia').Replace('\','/')
ffprobe -v error -f dvdvideo -title 4 -angle 1 -chapter_end 1 -show_streams -show_format "$disc"
```

**14 December — Original DVD verification.** Keep the existing trims and rates. The [DVD map](dvd_pilot.tsv) gives each logical title, angle, chapter range, field interval and independent SG fit. Seconds start at the first chapter in each row. The [DVD audio measurements](../../../../.local/video/direct/dvd_audio.tsv) include rejected and out-of-edit hits. See the [reproduction commands](../../../../scripts/video/README.md#verify-the-original-dvd-pilot).

Compared all 102,124 selected DVD fields to the progressive pilot at 60000/1001 Hz. The largest per-field mean absolute difference was 1.7098 on an 8-bit 96 × 72 grayscale image. Comparing whole interlaced frames exaggerated differences during EVA TV breakup. The field check establishes transfer correspondence at review resolution. It cannot independently date dubbed film or qualify a production encode.

- **Launch.** The opening, GET 0 and +12 s neighborhoods and last pictures match in all eight pairs. Camera 5 opens on spectators and shows smoke at tower clearance. Cameras 1 and 2 finish on the tower, 3–8 on ascent. No leader entered the edits. A camera 2 MPEG decode warning near 98.865 s follows its 98.6 s exit. Recheck if extending it.
- **Sound.** All eight DVD downmixes have the same digest and reproduce all 20 pilot markers. Reject the extra 116 s centre on all eight. The 112–120 s window scores 0.3473 at GET 184.175, falling to 0.1521 without the last second and 0.0671 without the last two. The last second falls to −54.6 dBFS before silence. Searching at one-second steps gives the expected sequence through centre 107 s and no intervening support for a 104.6 s jump. Treat this as a fade coincidence. Late ascent timing still relies on the preceding fit.
- **Rover.** Chapter 1, 156–324 s. The original fit changes the start and end by +0.216 and +2.262 ms. One-second steps place the change of dominant eight-second audio match between centres 327 and 329 s (+6.25 s), then 338 and 339 s (about +1.45 s). The astronaut remains in view across the first change.
- **Genesis.** Start navigation at chapter 2. Matching each chapter’s first MPEG video packet by MD5 in the continuous copy places chapters 2–6 at 0, 400.367, 660.627, 856.689 and 976.843 s. Keep 15–980 s. The fitted endpoints differ by −0.059 and +0.900 ms. The dominant match shifts +5.175 s between centres 980 and 982 s, after the chapter boundary. Both astronauts remain visible across the change. These window centres do not establish exact splice frames.

**14 December — Master 5 AS15-9.** Both streams decode to the same mono digest and give the same [186 matches](../../../../.local/video/master5_launch.tsv) against GET −750 to +500 s. Saved stream 0 once. Fitting file seconds 680–830 gives 38 markers, maximum residual 23.9 ms and GET zero near 712.145 s. This is a switched programme with distinct views. Near zero it shows monochrome pad hardware, then a washed-out view around 716 s, colour smoke around 720 s and a rising vehicle by 729 s. Keep it off the timeline pending cut and camera review. Do not bridge marker gaps at 144–352 or 416–504 s.
