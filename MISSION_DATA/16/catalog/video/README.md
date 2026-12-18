# Apollo 16 Spacecraft Films review

16 December 2026 · [Work in progress](../../TODO.md) · [Mission assessment](../../README.md) · [Apollo 15 results](../../../15/catalog/video/PROGRESS.md) · [Processing guide](../../../../scripts/video/README.md)

**Keep the original DVD audio as timing evidence before removing the editorial picture or soundtrack.** Disc 2, Title 6 already gives a test case where recorded timecode disagrees with the same speech on the commentary reel. The opening survey and the test cut are local research. No DVD cut has a production placement or public approval.

## Original sources and navigation

`V:/Documentaries - Movies/! Spaceflight/Spacecraft Films - Apollo 16 - Journey to Descartes/APOLLO_16_DISC_{1..6}.dvdmedia`

The [disc inventory](dvd_discs.tsv) records VIDEO_TS.IFO hashes and VOB sizes including menus and zero-length files. All six VIDEO_TS.BUP copies match their IFO. The [title map](dvd_titles.tsv) reads the title search pointer table from each VIDEO_TS.IFO. Preserve the logical title, angle, chapter and VTS identity. Do not concatenate numbered VOBs. The 136 title entries include **two empty navigation slots**, leaving 134 mapped titles. The 1,320 advertised chapters expand to 1,339 chapter/angle combinations before stills, duplicates and non-flight material are classified.

| Disc | Title entries | Chapters | Title/angle openings | Opening samples and likely use |
| --- | ---: | ---: | ---: | --- |
| 1 | 19 | 63 | 25 | Docking imagery, hardware, training, launch. T13 has five launch angles. T14–18 repeat those openings. |
| 2 | 16 | 99 | 16 | Lunar views, undocking, T06 LM inspection TV, title cards, assembled panoramas and galleries. |
| 3 | 31 | 359 | 31 | Surface TV and rover, panorama sequences, numbered stills. Inspect T01–07 and T14 separately. |
| 4 | 41 | 552 | 39 | Surface TV, astronaut activity, panorama cards and stills. T37 and T39 have zero VTS, angle and chapter fields. |
| 5 | 22 | 232 | 24 | Surface, ascent, orbital film and cabin views. T09 angle 3 shows a composite alongside two separate views. |
| 6 | 7 | 15 | 8 | Trans-Earth EVA and cabin material. T03 angle 2 starts with a still-sequence card. |

[Opening samples](dvd_openings.tsv) use FFmpeg dvdvideo with explicit title, angle, first chapter and final chapter, mapping video and all audio to a local stream copy. For 94 openings, inspect up to 45 seconds at one grayscale picture per second, 128 × 96. For 49 apparent padding titles the first attempt failed. Disabling input trim recovered one progressive picture per opening, without audio. Every sampled opening in that group shows a still. Catalog their frame IDs as evidence before deciding the remaining chapters. On Disc 4, forcing angle 1 with trim disabled on both zero slots also failed. All 39 actual VTS numbers are represented elsewhere in that disc's map. There is no evidence of two missing films.

The 45-picture digests for T13 angles 1–5 on Disc 1 equal T14–18 respectively. All ten opening soundtracks have the same decoded digest. Compare the complete titles before collapsing duplicates. Shared sound cannot independently date five camera views. T01 angle 3 also shows a rotated insert next to the normal view in the other angles.

[Soundtrack probes](dvd_audio_probe.tsv) cover 134 channel observations in 47 AC-3 streams. The SHA-256 is over the interleaved 8 kHz signed 16-bit little-endian stream. Each channel was screened separately, with and without a 795–1205 Hz bandpass, using [the shared IRIG-B decoder](../../../../scripts/sg-audio/01_sg-nara/nara_irig.py). The reported peak is the strongest bin within 965–1035 Hz. Some channels contain digital silence. Only D02T06A1 yielded strict markers in the opening survey. Negative samples do not rule out later code, and timing leads on cards and under narration still matter.

## Disc 2, Title 6, angle 1, chapter 1

The card identifies unscheduled LM skin inspection TV. The full stream copy lasts 1,063.829 s. Both video and AC-3 start at zero. Times in the measurements are from this untrimmed title. To reproduce the local input from the repository root, use the source directory above as `$root`.

```powershell
$disc = (Join-Path $root 'APOLLO_16_DISC_2.dvdmedia').Replace('\','/')
ffmpeg -nostdin -n -f dvdvideo -title 6 -angle 1 -chapter_start 1 -chapter_end 1 -i "$disc" -map 0:v:0 -map '0:a?' -c copy .local/airt16/dvd/title6-full.mka.mkv
```

**Recorded clock.** Here the DVD clock means IRIG-B carried in the soundtrack, not the player counter or the text on the opening card. Its pulses encode a day of year and UTC. Subtract range zero to obtain elapsed mission seconds. The six comparisons use a fitted relation between that signal and playback position, so there need not be a readable pulse at the exact instant of each call. Decode the left channel in 62 s windows every 60 s at 8 kHz. Both channels give the same sequence. Of 74 strict left-channel detections, 53 have the expected day 108 and a coherent progression from 008:48:31 to 009:04:26. The other 21 have implausible days despite passing the marker and seconds-of-day tests. The [53 retained labels](D02T06_irig.tsv) fit GET seconds ≈ 31687.2788 + 1.00003025 × DVD seconds with a maximum residual below 1 ms. That measures clock consistency only. It does not measure the delay between voice, timecode and picture. Do not extrapolate to other titles or bridge unexplained cuts.

**Direct waveform check.** The earlier 5.29 s estimate used spectral windows. A [sample-level comparison](../../../../scripts/airt16/verify_dvd_clock.py) gives about **5.26 s** for these sounds. Run it with the untrimmed title above and the original 659-AAA.wav as its two arguments. Search 16 seconds of reel audio in the 270–680 and 1380–2320 Hz bands, allowing for tape speed. Score the geometric mean of the absolute waveform correlations. Locate each local IRIG pulse train separately. These are diagnostic reads only.

| Sound | DVD file s | Reel file s | DVD minus reel s | Evidence |
| --- | ---: | ---: | ---: | --- |
| Mattingly, “Okay” | 188.910 | 8575.334 | 5.258 | DVD binary seconds and reel decimal time survive. Match score 0.837 versus 0.171 near equal time of day. |
| Short vocal sound | 273.440 | 8659.158 | 5.257 | Both time fields agree within each copy. Day fields fail. Score 0.733 versus 0.281 near equal time of day. |
| Mattingly, “No, sir” | 357.620 | 8742.624 | 5.256 | Both decimal fields survive. Speech masks binary seconds. Reel day fails. |
| Short sound | 491.560 | 8875.452 | 5.256 | Both day fields read 108. Decimal and binary seconds agree within each copy. DVD has 10 of 11 marker slots. |

The local readings are partial and do not meet the strict catalog gate. A delay between voice and code anywhere in the recording chain could produce the same result as unsynchronized clocks. No correction has been applied.

**Speech.** The [Flight Journal checks](D02T06_dialogue.tsv) use timed word openings against [Day 1, Part 5](https://apollojournals.org/afj/ap16fj/05_Day1_Pt5.html). Within the code span, 12 of 13 distinct selected calls agree within 0.74 s. Young at 008:54:24 differs by 3.19 s and shifted recognition windows place the opening between 373.52 and 375.0 s. Recheck by ear. An initial false onset for Mattingly at 291.76 s moved to 310.48–310.58 s in five overlapping trials. The retained 310.54 s result agrees with the call at 008:53:18. Two detections of the same Duke call were counted once. Recognition settings follow the [SG pilot](../sg_pilot/README.md).

**Reel 659.** The [waveform comparison](D02T06_matches.tsv) uses the shared spectral matcher at 8 kHz on the original left channels, 8 s windows stepped by 4 s against 659 file seconds 8330–9590. Of 144 returns, 142 follow the main sequence. The first window over the card and the hit at 768 s fall outside it. No fit should cross these or long gaps without checking the edit. For the [six clock comparisons](D02T06_clocks.tsv), fit DVD seconds from in-sequence matches within 50 s of each plausible reel marker. These are diagnostic estimates, with as few as three local matches. The DVD clock consistently reads **5.282–5.298 s later** at corresponding audio. The DVD clock better matches the journal here. This could be a recorder or distribution delay. Check additional live and visible landmarks before shifting any audio. Count the two recordings of the same broadcast as shared speech evidence.

**Picture test.** In zero-based bottom-field-first playback at 60000/1001 Hz the title card is still visible at field 331. Field 332 begins TV. The [local review clip](../../../../.local/airt16/dvd/D02T06A1-review.mp4) takes fields [332, 2732), bwdif send_field, no soundtrack, H.264 yuv420p, 720 × 480, 4:3, fast start, timestamps reset to zero. It decodes to 2,400 pictures in 40.040 s. At 96 × 72 grayscale the first, middle and last pictures differ from the corresponding source fields by 0.33, 0.46 and 0.41 mean levels. Original TV breakup is visible. SHA-256 is `d164eecee4b5a737d0ba03c4ba6843cba0509e06fab0ea1c24c197d21ab8412a`. This verifies the entry trim and conversion. The sample ends at an arbitrary test boundary.

## Applying the Apollo 15 quality standard

[Apollo 15](../../../15/catalog/video/README.md) staged 10 pilot, 153 further DVD and 131 broadcast renditions. Its broadcast edition included a separate choice to omit nine simulations. Use its checks as the comparison standard. Counts are specific to each mission. The [Apollo 15 DVD scripts](../../../../scripts/video/video_dvd.py) contain hard-coded paths and exceptions, including a launch skip. Use Apollo 16 navigation and separate caches under `.local/airt16/`.

1. Cache navigated chapters with all soundtrack streams. Record missing packets, field order, cadence, aspect ratio, duplicates and errors. Keep source hashes and original file coordinates. Separate raw angle views from composites, and preserve title-card wording for identification.
2. Screen entire channels for faint code and match distinctive speech before cleaning. Compare with TEC, PAO, AFJ, ALSJ and the actual SG schedule. Exclude repeats as absolute anchors. For SG matches use the [Apollo 15 thresholds](../../../../scripts/video/README.md) as review flags. Require three markers, no unsupported gap over 20 s, local rate within 5% and residuals at most 125 ms for a continuous sound fit. Treat a jump above 125 ms plus 1% of marker spacing as a possible cut. A fitted sound track alone cannot date dubbed film.
3. Review picture and sound edits separately. Inspect dissolves, repeated shots, black frames, freezes and changes of camera at field rate. Remove menus, titles, slates, stills, pans over photographs, stitched panoramas, montages, mosaics and simulations from the original-camera edition. Retain real camera pans and document ambiguous footage. Use independent picture landmarks and measured cadence for silent film. Preserve simultaneous views as separate files. Record exclusive endpoints, source offsets, speed and a reason for every hold.
4. Check local review movies against SG with visible cues. Inspect first, middle and final fields, and watch transitions on both sides of every cut. Verify complete decodes, frame counts, timestamps, keyframes, display shape, absence of duplicate audio and duration. Keep production clips silent and SG continuous. Bind approved trims and paths to hashes, test the indexes, simultaneous playback, seeks and buffering, then distinguish staging from public verification.
