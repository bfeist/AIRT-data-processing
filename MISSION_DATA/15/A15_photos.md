# Apollo 15 flight photo timing

AiRT includes individual flight exposures only. Exclude stitched panoramas,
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

## Timing passes

1. Work by magazine and activity. Mark blanks, alternate scans, magazine
   changes and scene boundaries first. Flag reversals between anchors.
   Use [NASA's 70 mm index linked by the AFJ](https://www.apollojournals.org/afj/ap15fj/a15images.html)
   to narrow orbital passes by feature, illumination and camera direction.
   Check repeated passes against the spacecraft ground track and crew schedule.
2. For surface sequences, match before/after sampling, footprints, tools,
   the other astronaut and rover position to transcripts and TV. For
   11066–11092 the provisional window runs from Scott announcing the pan
   to the next pair's journal reference. Frame 11091 has a conflicting link.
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
