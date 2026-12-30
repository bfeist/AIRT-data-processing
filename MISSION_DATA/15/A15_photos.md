# Apollo 15 photo timing

## Supporting images

The [supporting catalog](catalog/supporting_photos.tsv) contains one opening
portrait and 70 photographs from launch morning through recovery. Each appears alongside
the flight scans in Photography. Use `display_GET` for its place in playback
and `basis` for the evidence behind that choice. Some times are estimates.

- Open with the crew portrait S71-37963 at −12:07:47, the start of
  [countdown coverage](catalog/historical_delivery.tsv). Keep it on screen
  until 71-H-1180 at −04:59:00, showing Worden and Scott at breakfast
  with Slayton and Schmitt. The PAO recap
  at −02:00:00 anchors breakfast, suit-up, walkout and the ride to the pad.
  The height of the rocket relative to the tower helps order launch views.
- Use photographs of actual operations during the flight. For example, the
  television image behind Joe Allen in [NASA S71-41836](https://images.nasa.gov/details/S71-41836)
  shows the crew sampling near Hadley Rille at 165:57:25. The
  [ALSJ image library](https://apollojournals.org/alsj/a15/images15.html#Support)
  labels that photograph S74-41836. The catalog links both scans.
- The [Apollo 15 timeline in NASA SP-4029](https://www.nasa.gov/wp-content/uploads/2023/04/sp-4029.pdf)
  sets range zero at 13:34:00 UTC on 26 July 1971 (p. 204) and splashdown at
  295:11:53 (p. 209). The crew and spacecraft came aboard USS Okinawa at
  295:51 and 296:46. BBC-DA7436 provides intermediate views. Finish with
  Endeavour below decks at 296:48:00, an estimated placement after the hoist.

Keep training, assembly, rehearsals, diagrams, maps, cartoons, laboratory
images and later events out of Photography, even when they illustrate a
specific call. The [341 reference records](catalog/commentary_image_candidates.tsv)
preserve sources, credits, hashes and previous editorial placements.
Commentary links directly to the original Apollo Flight Journal and
Apollo Lunar Surface Journal websites. For example, `MR-14-52` illustrates
Scott’s broken tether at 122:21:18. The `prior_display_GET` values record
the first review only. The photo exporter ignores these records.

Stage only the 71 originals listed in the supporting catalog in
`N:/Projects/Apollo/media.apolloinrealtime.org/A15/images/supporting/`.
Column four of `photoData.csv` holds the case-sensitive filename and
column three stays empty. All three viewer sizes use the same original.
Keep commentary files, including source TIFFs and display conversions,
out of this folder. In the catalogs, `sha256` covers the display file and
`original_sha256` covers the download.

Run `uv run python scripts/airt15/photos.py --keep-flight` to update the
supporting rows in AiRT2 without changing the existing flight edition.
Add `--check --verify-media` to check the index and the 71 selected files
without writing. A full rebuild with `--include-estimates`
includes the magazine 87 revisions and the later surface timing review.

## Flight exposures

The flight master includes individual exposures only. Exclude stitched panoramas,
mosaics, anaglyphs, crops, video stills and other derived images. Individual
frames taken during a panoramic sweep are eligible. Verify suffixed scans
before publication and skip duplicate scans of the same exposure.

Edit [A15_photos.csv](A15_photos.csv) for all timing decisions. Open as
UTF-8 with a pipe delimiter and import the time columns as text. Save with
LF endings. Keep one row per flight scan in the [inventory](catalog/flight_photos.tsv),
including skipped images and suffixes such as 11217a. The publisher reads
filenames from that inventory and never rewrites the master.

Use elapsed time HHH:MM:SS from 1971-07-26 13:34:00 UTC. Leave unknowns
empty. The first column is the chosen display time. Earliest and latest
are optional working bounds. Keep a shared GET for a sequence until
there is evidence to separate its frames.

| Status | Meaning |
| --- | --- |
| open | Still researching, even if a candidate time is entered |
| estimate | Provisional placement, available in a labeled preview |
| ready | Editor accepts this placement for publication |
| skip | Retain the record and give the reason in notes |

Only description and credit are public text. Avoid pipes and line breaks
in them. Keep evidence links and reasoning in source and notes.
The initial journal_GET values come from a unique photo block placement
in the local AFJ extraction or a leading time link in the
[ALSJ image library](https://apollojournals.org/alsj/a15/images15.html).
An AFJ block can inherit the preceding conversation time and an ALSJ link
can lead to a discussion elsewhere. Neither establishes a shutter time.
Preserve these leads when correcting GET_taken.

## December 14 baseline

The first full pass has 2,221 estimated placements at 293 distinct GETs,
166 open scans and three skipped blanks. All 2,390 rows have draft captions.
Captions draw on the local Apollo Flight Journal and Lunar Surface Journal
snapshots and NASA's [70 mm index](https://apollojournals.org/alsj/a15/a15.photidx.pdf).
Credit identifies the photograph's source. Some captions describe only the
activity or location and need a visual check.

AFJ placements usually inherit the preceding conversation. ALSJ placements
use image library links or activity descriptions. Short gaps within a
magazine generally share the preceding time when nearby references are
within ten minutes. Bounds on these rows describe the surrounding evidence.
Reversed links were grouped for review. A group GET can mark a discussion,
scheduled activity or start of a pass. It does not establish the shutter
time. For example, 13441–13456 use two planned UV sequence starts, while
13137–13174 share the approximate start of revolution 15.

Start the remaining orbital review with magazine 95. The NASA index
places 12870–12979, including three suffixed frames, after rendezvous.
Check scan numbering against landmarks before narrowing that window.
Review near-empty thumbnails against the full scans before promoting them.

Run from the processing repo. The commands validate, write a preview
including estimates, and publish only ready rows, respectively.

```powershell
uv run python scripts/airt15/photos.py --check
uv run python scripts/airt15/photos.py --include-estimates
uv run python scripts/airt15/photos.py
```

Both writes replace the same local AiRT2 file
`../AiRT2/public/15/indexes/photoData.csv`. Use `--indexes` with an
existing directory to keep a preview separate. Empty selections leave
the previous file untouched. No command deploys the site or uploads media.

## LROC surface timing, 15 December 2026

The [LROC traverse](https://lroc.im-ldi.com/featured_sites/apollo-15/temporal-traverse)
provides image events and separate crew activity records. The
[comparison](catalog/surface/photo_times.tsv) keeps all 713 events for 686
different frames, including duplicate entries. Use the EVA **movement** zero
for the images. The EVA 3 dialogue adjustment does not apply to these times.
The [review](catalog/surface/photo_retime.tsv) records the previous GET and
bounds, the chosen GET and bounds, the basis and any exception for each
reviewed frame. It also covers 45 frames outside the image lists. The master
keeps journal links, original notes and journal_GET. Current timing decisions
take precedence over earlier grouping notes.

The export still contains 2,221 estimates, now at 836 different GETs.
Of the 686 frames referenced by LROC, 565 use a matching LROC image time.
Repeated intervals in a sweep suggest interpolation. Keep the estimate
label even where the time is specified to one second.

- **image** uses a published image event. For conflicting entries, check the
  photographer, adjacent frames and crew activity. The 27 frames at Station 9
  (11066–11092) now run from 165:05:05 to 165:06:49 in four-second steps.
- **activity** uses a crew movement or photo annotation, sometimes for a
  whole group. For example, Scott took 11579–11587 at the short seatbelt
  basalt stop. The LROC image times extend into ALSEP work in 711-second
  steps. The EVA 1 Scott activity places the sequence at 123:45:01.
- **interpolated** means an AiRT estimate within a supported interval.
  For 11292–11346 the LROC image cadence runs to 145:05:16, past the
  departure from Station 6. Use the LROC start, the journal vertical strip
  at 144:47:51 and the completion report at 144:50:48 (AiRT 144:50:50).
  For the final VIP panorama, use Scott's announcement at 167:48:59 and
  return to the TV camera at 167:49:38. Round linear steps to seconds.
- **boundary** gives the nearest supported group time for an adjacent
  untimed frame or sequence. **dialogue** uses the crew's spoken cue.
  **prior** keeps the pre-review GET. In particular the EVA 2 image file
  assigns 34 frames of magazine 88 to the wrong EVA. The
  [ALSJ image library](https://apollojournals.org/alsj/a15/images15.html#11878)
  and LROC's EVA 3 crew activities place the trench, jammed pan and later
  VIP photography on EVA 3. Keep the rejected candidates for comparison.

### Magazine 87 review, 17 December 2026

The [heat flow journal](https://apollojournals.org/alsj/a15/a15.heatflow2.html#1472712)
ends the third LM panorama at 11840. The staged 11839 is a wide view and
11841 is a distinct close view under the SEQ bay doors. Keep the second
LROC 11839 record as supplied. The missing 11841 already has the journal
estimate at 147:27:12. The ID of the second LROC record remains uncertain.

Irwin reports the ALSEP panorama complete at
[147:38:40](https://apollojournals.org/alsj/a15/a15.heatflow2.html#1473840).
The journal identifies frames 11843–11858. LROC's 13-second cadence
places the last ten beyond that call. Keep the first three estimates
and interpolate from 11845 at 147:38:00 to 11858 at the completion call.
In the staged D4T2C14A1 clip, Scott reaches down toward the drill around
126–129 seconds into the web file, consistent with the staged 11846
right edge and 11847. Several reaches look similar. These times remain
estimates.

The journal pairs the final two heat-flow frames with Irwin's
[147:41:08 film exhaustion report](https://apollojournals.org/alsj/a15/a15.heatflow2.html#1474108).
Use that upper bound for 11860. He has the replacement by 147:42:50,
72 seconds before the original LROC candidate. The preview still has
2,221 estimates at 836 distinct times. Of the 686 frames in LROC,
551 now use one of its listed times.

After a timing edit, update the reviewed selection, run
`uv run python scripts/airt15/surface_audit.py` to refresh the comparison
and run `uv run python -m pytest scripts/airt15/test_photos.py`. Then
regenerate the estimate preview using the commands above.

## 29 December 2026 surface timing review

The local Photography preview contains 2,219 flight estimates at 959 times and
71 supporting images. Of 2,390 flight records, 168 remain open and three are
marked skip. [Coverage and boundaries](catalog/spatial_media/placements.md)
explain the three orbital corrections and the newly placed partial scan.
[Original boundary times](catalog/spatial_media/revisions.tsv) are preserved.

[Sequence decisions](catalog/spatial_media/sequences.tsv) and
[TV checks](catalog/spatial_media/tv.tsv) cover 157 individual frames with
147 changes to the display estimate. [Per-frame timing](catalog/spatial_media/timing.tsv)
retains the previous estimate and bounds. The [traverse review](catalog/surface/photo_retime.tsv)
and [LROC comparison](catalog/surface/photo_times.tsv) now use the same choices.
[Prior selections](catalog/spatial_media/prior_selections.tsv) preserve the 51
overlapping review rows. Of 686 distinct LROC IDs, 534 now use a listed GET.
Times and crew positions can share a source. Do not count agreement as independent evidence.

## First Station 2 panorama, 30 December 2026

The [Station 2 journal](https://apollojournals.org/alsj/a15/a15.sta2.html#1223847)
identifies Irwin’s first sweep as **AS15-85-11422 through 11438**. The earlier
pan call at 122:36:53 precedes the rover readings. Use the renewed request
at AiRT 122:38:46 and Scott’s reply at 122:38:47 to place the first frame.
The [bearings](catalog/spatial_media/exposures.tsv) turn clockwise through
north. Allow four seconds per frame, putting 11431 at 122:39:23 and 11438
at 122:39:51. This is an estimate in film order. The journal time remains
in every source row.

The four-second spacing places Scott at the boulder in
[11435–37](https://apollojournals.org/alsj/a15/images15.html#11435) after
the uphill remarks at 122:39:21 and 122:39:28. Three seconds per frame
would put 11435 at 122:39:26, during the climb. The [TV review](catalog/spatial_media/tv.tsv)
shows rover hardware during the estimated final frames and Scott by the
boulder at 122:40:22. It cannot establish when Irwin pressed the shutter.
Use his return at 122:41:04 (EVA 1 point 570) as the working upper bound.
The boulder pair beginning at 11439 is separate.

The [timing review](catalog/spatial_media/timing.tsv) now covers 174 frames
with 163 changed estimates. Photography has 2,219 flight estimates at 975
distinct times. No LROC image events cover this sweep.

## Timing passes

1. Work by magazine and activity. Mark blanks, alternate scans, magazine
   changes and scene boundaries first. Flag reversals between anchors.
   Use [NASA's 70 mm index linked by the AFJ](https://www.apollojournals.org/afj/ap15fj/a15images.html)
   to narrow orbital passes by feature, illumination and camera direction.
   Check repeated passes against the spacecraft ground track and crew schedule.
2. For surface sequences, match before/after sampling, footprints, tools,
   the other astronaut and rover position to transcripts and TV. Use
   the LROC review above for the current Station 9 placements.
3. Start video work with 12329–12338. Synchronize each continuous segment
   using multiple common audio events, checking for cuts, drift and ground
   reception delay. Match the growing LM and docking target to the stills
   in frame order, allowing for different lenses and viewpoints.
4. For Earth shots, fit limb, terminator and continent orientation across
   candidate times. Compare cloud systems against [July](https://noaadata.apps.nsidc.org/NOAA/G10022/1971_07/)
   and [August](https://noaadata.apps.nsidc.org/NOAA/G10022/1971_08/)
   ESSA-9 visible composites from [NSIDC G10022](https://nsidc.org/data/g10022/versions/1).
   Check adjacent dates and swath acquisition times. Use Paul White's
   [12345 analysis](https://onebigmonkey.com/apollo/CATM2/A15/02/a15_day02.html)
   as a comparison case. The initial estimate is his, without an independent fit.
