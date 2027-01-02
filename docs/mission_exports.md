# Processing another Apollo mission

Start in the processing checkout. Substitute the requested mission number. The first three commands need only this repository.

```powershell
uv run python scripts/issues.py
uv run python scripts/mission.py 7 inspect
uv run python scripts/mission.py 7 --help
```

Read the mission README, source manifests and relevant register rows. The inspection lists recognized files and outstanding issues. A minus sign means the named file is absent. Check for other formats and decide whether that subject applies. The [Apollo 7 inventory](../MISSION_DATA/7/README.md), for example, already has journal matches, speech transcripts and document pages. The two Prime GOSS excerpts have limited coverage. The provisional matches cannot establish a continuous playback clock. Apollo 7 has no lunar traverses or returned lunar samples.

## Website credits

Keep one editable `catalog/credits.md` per mission. Start with the
[Apollo 15 credits](../MISSION_DATA/15/catalog/credits.md) as a format example.
Group entries by what visitors see or hear. For each contribution, record
the person's published name, team at the time, specific work, public source
link where available and the mission record showing how we used it.
Check bylines, file headers and embedded credits as well as the hosting site.
Give corrections their own link and say whether they reached playback.

Use **Draft** for sources represented in the edition, **Research** for work
under evaluation and **Lead** for unconfirmed attribution or use. Change
the entry when its use changes. Keep editorial evidence and private leads
out of public copy. Preserve exact image tags, scan credits, transcript
links and other item-level acknowledgments alongside their material.
Record usage terms separately from authorship.

Track gaps in the mission register under `credits` and update its `CREDITS`
checklist tag. Before building the page, compare the draft with the actual
indexes, media selection, source manifests and existing AiRT2 About credits.
Check names, roles, links and any required wording in context for that edition.

## Phil Stooke’s research and data

For every mission, start with [Stooke’s Moon Chronicle](https://publish.uwo.ca/~pjstooke/moon-chronicle.htm).
Read the relevant text, maps and captions. Follow the sources to his papers, annotated images,
later corrections and any available coordinate or route data. Record the edition, page or figure,
links and findings in the mission catalog. If nothing applies, record which sources you checked.

For landings, compare the mapped walks, equipment, stations and any rover tracks with the
LROC files and the timed export. Identify which evidence LROC already used. Check proposed
changes against independent photographs, film or crew calls. Keep planned routes separate
from actual travel and estimated times separate from observed events. For other flights,
check relevant maps against the mission record and photographs.

Use `DATA-STOOKE` for the source review. Link discrepancies to detailed issues and keep any
delivery holds in place. The [Apollo 15 review](../MISSION_DATA/15/catalog/surface/stooke.md)
shows how a mapped path can disappear in playback.

## Where the code and data go

Use [Mission](../scripts/airt/__init__.py) from a script under `scripts/` to resolve paths. For example, `from airt import Mission` followed by `m = Mission(7)` gives these locations.

| Property | Apollo 7 example | Purpose |
| --- | --- | --- |
| `m.data`, `m.catalog` | `MISSION_DATA/7/`, its `catalog/` | Source records, decisions, evidence and reviewed inputs |
| `m.local` | `.local/airt7/` | Disposable previews and per-edition caches |
| `m.public` | `../AiRT2/public/7/` | App indexes after review |
| `m.media`, `m.video` | `N:/Projects/Apollo/{media,video}.apolloinrealtime.org/A7/` | Separate staging trees, preserving URL case |

Check the actual AiRT2 configuration and archive names before staging. Tape storage uses padded `Apollo_07` while this key uses `A7_T121`. Preserve original source identifiers such as `AS07` and full NARA reel IDs.

For a new mission, verify [range-zero.json](../MISSION_DATA/7/catalog/range-zero.json) against the timing evidence. The same calibration can feed the 30-track processor. Its `mission`, cited `source`, UTC timestamp ending in Z and seconds since January 1 UTC must agree. The SG and video commands use this clock. The historical [Apollo 15 adapter](../scripts/airt15/_mission.py) retains its established epoch. Set playback limits from supported recordings and the photo cutoff from flight evidence. These can differ.

Keep reusable logic in [scripts/airt](../scripts/airt/). Write a small mission reader when a holding has a different layout. Pass explicit paths, times and selections to the shared functions. Keep reviewed cuts, aliases, source hashes and overrides in the mission catalog. The [Apollo 15 commands](../scripts/airt15/README.md) still implement their own source selection, tape handovers and T510105 correction. Several older modules, including `00_common/md_common.py`, still set Apollo 15 paths at import time. Avoid changing those globals to switch missions.

### Processing records

Use `.local/` for disposable work. Keep decisions and source references in
`MISSION_DATA/<mission>/`. File larger evidence under
`N:/Projects/Apollo/Mission Data/Apollo <number>/Processing records/`, using
the unpadded number and a descriptive filename within each mission.

For the December 18, 2026 cleanup, each mission's `Contents.tsv` lists the archive,
original path relative to `.local/`, size and SHA-256 of each retained file.
`SHA256SUMS` covers the archives and index. Extract the needed files into an
empty workspace before using a historical command. Most archives are rooted at
`.local/`. Extract Apollo 15's `SG pause scans.zip` under `.local/airt15/`.
Rebuild generated media and caches from the source material when needed.

## Audio and transcripts

1. Inspect the [30-track workflow](../scripts/30-track/README.md) and the mission holds before scheduling. Standard processing can archive and remove local work. For a delivered edition, inspect the key without opening any WAVs.

   ```powershell
   $final = 'O:/30-track-audio/Apollo_07_30-Track/final'
   uv run python scripts/mission.py 7 inspect --final "$final"
   ```

2. Confirm the selected tape's archive receipts, channel map, timing support and voice rows. For a local MP3 and waveform pilot, choose a mapped track from that key. The number is the mapped track within its bank. Use a fresh output directory for each edition. The encoder needs FFmpeg and ffprobe.

   ```powershell
   $out = '.local/airt7/pilot/MOCR_audio'
   uv run python scripts/mission.py 7 mocr --final "$final" --media "$out" --tape T104 --channel 30
   uv run python scripts/mission.py 7 mocr --final "$final" --media "$out" --tape T104 --channel 30 --check
   ```

   The check reads source headers, timestamps, MP3 sizes and waveform geometry. Verify content and listen to handoffs separately. [transcripts.py](../scripts/airt/transcripts.py) accepts placed `Recording` intervals sorted by GET, with the logical channel, file offset and timed TSV. Supply the actual activity origin, selected channels and any measured clock adjustment. Never infer continuous coverage from a tape summary. The Apollo 15 historical placement reader expects a different receipt layout.

3. Follow [SG processing](../scripts/sg-audio/README.md) for transcription, replay exclusions and speed fits. [matching.py](../scripts/airt/matching.py) compares 8 kHz mono audio. [sg_audio.py](../scripts/airt/sg_audio.py) prepares PCM, sets gain, encodes and verifies MP3s. Use a separate cache per source edition. Retain source hashes and render receipts. Establish whether a call is live before using it for timing.

4. For a simple reviewed edit, save `catalog/sg_web/clips.json` under the mission. This **synthetic example** shows the units and a gap on each side of one call.

   ```json
   {
     "start": -2,
     "end": 20,
     "durations": {"SG_audio/A7_SG_example.mp3": 30},
     "clips": [
       {"file": "SG_audio/A7_SG_example.mp3", "start": 1, "end": 9, "offset": 12, "timing": "waveform", "priority": 1}
     ]
   }
   ```

   Use signed GET seconds with exclusive ends. Offset is the retimed file second at the clip start. Supply measured durations for all selected files. Lower priority numbers win, then earlier starts. For reviewed headset fallback use `kind` of `capcom`, the logical `channel` and a path like `MOCR_audio/T104/A7_T104_CH4.mp3`. Keep unsupported gaps. Complex edits can feed [timeline.build_manifest](../scripts/airt/timeline.py) directly.

   ```powershell
   uv run python scripts/mission.py 7 sg --check
   uv run python scripts/mission.py 7 sg
   ```

   Inspect `.local/airt7/indexes/sgAudio.json` against the actual files. Verify the first and last calls, interrupted clips and overlaps. Keep the reviewed manifest in `catalog/sg_web/manifest.json`. Run SG stage 05 against that edition before exporting dialogue.

### Commentary transcript

Every mission needs a separate, time-ordered commentary transcript. Track it
as `TXT-COMMENTARY` in `MISSION_DATA/<mission>/review/issues.tsv` with the
`commentary` area. Check these items before marking it verified.

- [ ] Inventory the Apollo Flight Journal (AFJ), the Apollo Lunar Surface
  Journal (ALSJ) where available, and the original mission debriefs. Record
  editions, URLs, hashes and coverage. Distinguish a source that does not
  apply from one still missing.
- [ ] Read the saved journal pages or their full block tables before speech
  cleanup. Retain the commentary, review quotes and editorial notes removed
  from dialogue. Give each entry a link back to its own journal chapter and
  actual passage anchor, or the nearest documented location when it has no
  anchor. Keep its block ID. Preserve inline link labels, targets, query
  strings and fragments, resolving relative URLs against the source page.
- [ ] Read the historical crew and systems debriefs independently. Select
  passages that illuminate particular events, including material absent from
  the journals. Cite the document, page or section and speaker. Link to the
  scan where possible. Match the event discussed to GET and record the timing
  evidence. Check quotations against the original pages and retain both
  citations when the journal already quotes a passage. Publish it once.
- [ ] Export `indexes/commentaryData.csv` in Apollo 17's four-column format
  `timeId|source|speaker|text`. Keep signed GET, attribution, source links and
  inline links. Preserve document order for ties within a source. Keep live
  PAO calls in the spoken transcript. Record unresolved placements and gaps
  in the register.
- [ ] Reconcile source and output counts by chapter and document. Check for
  dropped comments, duplicate passages, blank times and broken links. Test
  mission-time seeks, search, source links and inline links in the rendered
  commentary panel. Run `uv run python scripts/issues.py --require-clear 15 commentary`
  with the mission number in question.

Apollo 17 keeps [flight](../MISSION_DATA/17/commentaryAFJ.csv) and
[surface](../MISSION_DATA/17/commentaryALSJ.csv) comments alongside the
[crew debrief](../MISSION_DATA/17/A17%20technical%20crew%20debriefing.csv)
and [timed selections](../MISSION_DATA/17/commentaryOtherSources.csv).
Compare the source files as well as the published index when checking coverage.

## Orbital data and space photography

Use `DATA-EPHEMERIS` for trajectory inputs and `DATA-PATH` for the reconstructed flight.
Start with the mission column in [SP-4029, Earth Orbit Data](https://www.nasa.gov/wp-content/uploads/static/history/SP-4029/Apollo_18-21_Earth_Orbit_Data.htm).
Check insertion GET, position, velocity, heading and inclination against the postflight report.
Keep geocentric and geodetic latitude distinct. Use the mission timeline's range zero for GET.
Record each vehicle separately after separation, including the lunar module where flown.

1. Inventory postflight state vectors, tracking solutions and orbital elements by vehicle and phase.
   For each [NAIF SPK](https://naif.jpl.nasa.gov/pub/naif/APOLLO/kernels/spk/) or other SPICE
   trajectory file, check the target, center, frame, time scale, units and segment intervals.
   Preserve source epochs alongside converted GET. Mark gaps, burns and overlaps before interpolation.
2. For Apollo 15–17, match [mapping and panoramic scans](https://data.lroc.im-ldi.com/apollo/browse)
   to the [archival vectors, scans and kernels](https://apollo.im-ldi.com/EPHEMERIS/) by full camera
   and frame ID. Check questionable CSV values against the scanned pages. Camera kernels and tables
   derived from the same records count as one source. The image center locates terrain.
   It does not give the spacecraft position.
3. Where SPICE lacks coverage, check the frame vectors first. For timed images without usable
   vectors, fit camera position and pointing from calibrated geometry and known lunar landmarks.
   Account for motion during panoramic scans. Check unused landmarks and adjacent timed frames,
   record residuals and time uncertainty, and label inferred positions. Leave ambiguous gaps open.
   See the [Apollo 15](../MISSION_DATA/15/catalog/trajectory.md),
   [16](../MISSION_DATA/16/catalog/trajectory.md) and [17](../MISSION_DATA/17/catalog/trajectory.md)
   source notes for test frames.

Use `DATA-SPACEPHOTO` for crew photographs taken in space. Match magazine and full exposure ID
to the scan inventory and photo master. Record vehicle, flight phase, lens, subject, source,
credits and exposure time or bounds. A single magazine can span surface work, orbit and return.
Check the [Apollo 15 Flight Journal index](https://apollojournals.org/afj/ap15fj/a15-photoindex.html)
frame by frame. Retain unknowns and suffixes. A journal mention alone gives no exact shutter time.
Keep automatic camera frames under `DATA-CAMERA`. Use `DATA-ORBITPHOTO` to locate lunar views
on the Moon, including flyby photographs. Avoid validating a trajectory with the same images used to fit it.

## Photos, film and video

- Inventory the scans. [flight_photos.py](../scripts/flight_photos.py) targets uncropped JPEGs and an empty destination. Review exposure adjustments on a sample first. Use [the photo guide](../MISSION_DATA/15/A15_photos.md) for the pipe-delimited master schema and `catalog/flight_photos.tsv` for the scan IDs and original filenames. Keep one row per flight scan, including open and skipped exposures. Legacy masters may need a reader.
- With `A7_photos.csv` and its inventory in place, set `$flightEnd` to the verified whole-second `HHH:MM:SS`. Run `uv run python scripts/mission.py 7 photos --flight-end "$flightEnd" --check`. Drop `--check` to write `.local/airt7/indexes/photoData.csv`. Only ready rows are selected by default. Add `--include-estimates` for a labeled preview.
- For film and video, prepare `catalog/video/` using the headers of [sources.tsv](../MISSION_DATA/15/catalog/video/sources.tsv), [clips.tsv](../MISSION_DATA/15/catalog/video/clips.tsv) and [anchors.tsv](../MISSION_DATA/15/catalog/video/anchors.tsv). A silent take uses explicit GET endpoints and a blank stream. A synchronized take uses an audio stream and measured markers. Split at discontinuities. A header-only anchors file suffices for manual timing.
- Run `uv run python scripts/mission.py 7 video --check`, then omit `--check` for `.local/airt7/video/preview.json`. Test seeks with [video.active](../scripts/airt/video.py), including simultaneous angles and backward seeks. The preview includes drafts. Use `video.build(..., web=True)` with approved paths and offsets after checking the rendered files. The [DVD and broadcast workflows](../scripts/video/README.md) have Apollo 15 source conventions and additional rendition checks.

## Flight plans, samples and surface material

- Inventory the actual document editions and printed page labels. Keep the planned timeline, manuscript notes and as-flown events distinct. For identified image scans, [flight_plan.render](../scripts/airt/flight_plan.py) returns PNG bytes, width and height for each entry in `SIZES`. Record source and output hashes. The [Apollo 15 ingestion guide](17_2026-11-23_flight_plan_ingestion.md) explains the page matching and OCR decisions. Its PDF names, journal witnesses and page geometry need a mission reader.
- For landing missions use the [sample refresh guide](../scripts/samples/README.md#starting-another-mission). Stage the catalog and bibliography first. Supply that mission's station guide, collection events and transcript evidence before timing them. [surface_catalog.py](../scripts/surface_catalog.py) has layer selections for 11 and 17. Apollo 15 has its own projection and tracks.

## Verification and handoff

The photo, SG and video `--check` modes validate inputs in memory. Preview writes stay under `.local/airt<number>/`. The MOCR command uses the explicit destination. None of these commands deploys media or the app.

```powershell
uv run python -m pytest -q tests/test_mission_exports.py scripts/airt15 scripts/video tests/test_flight_plan.py tests/test_sg_onsets.py
uv run python scripts/issues.py
```

Review output counts, omissions, source provenance, GET boundaries and the actual staged files before publishing. Record suspect data and pending decisions in the mission register. Run `uv run python scripts/issues.py --require-clear <mission> <area>` for the relevant area. Keep open IDs visible in the handoff.
