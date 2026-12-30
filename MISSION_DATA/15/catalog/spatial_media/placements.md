# Apollo 15 surface photo locations

[Per-frame catalog](exposures.tsv) · [Camera assignments](assignments.tsv) · [Unplaced and excluded](unplaced.tsv) · [Time changes](timing.tsv) · [TV evidence](tv.tsv) · [Methods and commands](../../../../research/spatial_media/survey.md)

## Coverage

The [flight master](../../A15_photos.csv) and [scan inventory](../flight_photos.tsv) agree on 2,390 flight records. The [journal magazine guide](https://www.apollojournals.org/alsj/a15/images15.html) and individual handovers identify 1,153 surface exposures including partial scans. The [LROC image list](../surface/photo_times.tsv) references 686 of them in 713 records. The other 467 include entire sequences. The survey checked case-sensitive filenames at all three staged sizes and recorded the SHA-256 of each full scan.

| Activity | Group | Scans | Position | Camera view |
| --- | ---: | ---: | ---: | ---: |
| Stand-up EVA | 0 | 78 | 78 | 78 |
| EVA 1 | 1 | 184 | 184 | 104 |
| EVA 2 | 2 | 428 | 428 | 306 |
| EVA 3 | 3 | 391 | 386 | 240 |
| LM windows after stand-up EVA | 4 | 15 | 15 | 15 |
| LM windows after EVA 3 | 5 | 57 | 57 | 55 |
| Total | | 1,153 | 1,148 | 798 |

Only groups 1–3 refer to numbered moonwalks. Groups 0, 4 and 5 locate the camera at Falcon's map origin and use approximate heights of 7 m at the hatch and 5 m at the windows. Window sides come from the [post-SEVA](https://www.apollojournals.org/alsj/a15/a15.postseva.html#1073157) and [post-EVA 3](https://www.apollojournals.org/alsj/a15/a15.eva3post.html#1693747) accounts. The last partial 11217a, blurred 12257–58 and 12266 inherit their sequence assignments. No offsets for individual window geometry have been measured.

### First Station 2 panorama, EVA 1

Use Irwin’s EVA 1 point 569 (122:38:47) for all 17 [individual exposure estimates](../../A15_photos.md#first-station-2-panorama-30-december-2026) from 11422 through 11438. Straight interpolation towards point 570 would move the camera about 6.7 m towards the boulder by 11438. The [first and last rover views](https://apollojournals.org/alsj/a15/images15.html#11438) show a downhill shift during the turn. Its size remains uncertain. Retain the common site and each measured direction.

### Boundaries and unresolved frames

- [NASA's MM index](https://an.rsl.wustl.edu/apollo/data/A15/resources/a15photidx.pdf#page=46) identifies 11350–52 as post-rendezvous Langrenus photographs. [ALSJ 11349](https://www.apollojournals.org/alsj/a15/images15.html#11349) agrees on the boundary. The master retains all three as open pending orbital timing. The simultaneous orbital exposures in magazines 96, 97 and 99 also stay outside Lunar Surface.
- 12405a is the light-struck start of magazine 92. The full scans show different framing of the same cable, heat-flow probe and equipment in [12406](https://www.apollojournals.org/alsj/a15/images15.html#12406). The RTG lies near x=600 and x=820 respectively at width 1024. The scene, scan order and replacement call support a shared 147:47:00 estimate. [Original boundary decisions](revisions.tsv) retain the previous GETs.
### Magazine 88 and the five close-ups

The five exposures **11867–11871** are one consecutive run on Irwin's magazine. [The scan captions](https://www.apollojournals.org/alsj/a15/images15.html#11867) associate them with personal items. The 1972 index favours Station 8, and the journal suggests Falcon or the walk out. A LROC reference to EVA 2 contradicts the rest of the roll. Check the frame order before using any GET or route interpolation.

| Evidence | GET | Constraint |
| --- | --- | --- |
| 11864–11866 | 163:59:21–31 | Scott takes three flag portraits, steps away by 163:59:35 and returns the camera. |
| [Handover](https://www.apollojournals.org/alsj/a15/a15.eva3prelim.html#1635932) | about 163:59:41 | Earliest working time for Irwin to resume shooting. |
| [Lens cleaning and departure](https://www.apollojournals.org/alsj/a15/a15.eva3prelim.html#1640230) | 164:02:30 | Irwin agrees to walk. Rover TV cuts out shortly afterwards. At 164:03:40 the staged programme shows Mission Control. |
| [Rover manoeuvre](https://www.apollojournals.org/alsj/a15/a15.coreextract.html#1640522) | 164:05:22–57 | Scott addresses Irwin as he backs up. Irwin then comments on the wheels bogging down. |
| [Release from drill work](https://www.apollojournals.org/alsj/a15/a15.coreextract.html#1642144) | 164:21:44 | TV shows Irwin helping until about this point. He leaves the frame briefly and is back in view by 164:21:57. |
| 11872–11873 | 164:21:57–164:22:16 | First trench stereo pair. Irwin aims down-Sun and steps between shots. Estimated GETs 164:22:05 and 164:22:13. He moves north around 164:22:17. |

**Working bounds for all five are 163:59:41–164:22:16.** The event order is stronger than the seconds. Use the end of the first trench stance as a conservative upper bound, allowing for uncertainty in 11872. The most promising interval is 164:02:30–164:05:22, between splitting up and the rover manoeuvre. There is little room immediately before the trench pair to lay out the objects, photograph them from three distances, turn the portrait over and take two more pictures. An earlier stop by Station 8 remains possible. The [16 mm camera](https://www.apollojournals.org/alsj/a15/a15.coreextract.html#1643625) was on the rover and the documented camera check for the Grand Prix comes later. No confirmed film of the walk was identified. The [TV samples](tv.tsv) do not show the five exposures. Keep the journal's 164:03:40 as a shared display estimate. [Unplaced records](unplaced.tsv) store both frame IDs and the broad bounds.

Irwin's [track](../surface/crew.json) disappears at 164:02:15 and resumes at 164:06:32. No sight line to distant terrain survives in the five frames. The [ground comparison](ground_matches.tsv) finds at least 96 geometric inliers for every pair within the set, but no geometric fit to any of 344 nearby images exceeded four matches, just enough to define a homography. All five appear in Photography and on Lunar Surface at the shared catalog GET. They carry the label “Location unknown” and have no map pin.

## Position and pointing

Each exposure stores metres east and south from Falcon, plus the photographer and a source category. Decimals preserve the interpolation. The source tracks and catalog seconds are estimates. Use the visible crew position on [that EVA](../surface/crew.json) at the chosen GET for 943 shots, and the [rover](../surface/rover.tsv) for 15 seated or driving shots. The 22 Station 7 panorama frames use one estimated point from the terrain fit. The 18-frame Station 8 retake uses a wheelbase estimate. The 60 shots from 11781 to 11840 use the crew fixes west, north and southeast of Falcon described below, with the sampling time in `fix_get_s`. Default height is 1.4 m above the rendered terrain triangle.

**Station 8, EVA 3.** The [TV](tv.tsv) shows Irwin leave the rover after borrowing Scott's camera, turn away and return to face TV. In [11062](https://www.apollojournals.org/alsj/a15/images15.html#11062) both near-side hubs and the TV lens are visible. The [rover drawing in the Apollo 15 press kit](https://assets.science.nasa.gov/content/dam/science/psd/solar/2023/09/a/Apollo_15-1.pdf#page=84) gives a 90-inch wheelbase and 72-inch width. Intersect the hub rays with a common horizontal plane and scale their separation to the wheelbase. Offset to the centre using half the width as an approximation. Relative to rover point 6, the estimated lens is 2.84 m east and 3.13 m north. Use this shared site for 11047–64. [Fit details](rover_fix.json) include a 0.489° rear hub discrepancy against 11061. The 0.21 m sensitivity at p95 varies pixel picks and assumed width only. Slope, orientation, rover track error and movement during the sweep can dominate it.

**Falcon, EVA 2.** [The heat-flow journal](https://www.apollojournals.org/alsj/a15/a15.heatflow2.html#1472712) puts shots 11781–11804 west at the solar wind collector, 11805–21 north and 11822–40 southeast. The old 147:24:53 estimate for 11785–11804 samples the north point. In 11785 Scott is still on the rover near ALSEP before the brake call at 147:21:30. In 11821 he is at its front aiming the antenna around 147:24:53. Anchor to the three corresponding [Irwin paths](../surface/irwin_eva2.tsv) at 147:20:50, 147:24:53 and 147:27:05. Their paths already use photo evidence.

**Falcon and Station 8, EVA 3.** Anchor the flag portraits to Scott fix 120, then the trench pairs to Irwin fixes 355, 360 and 370 on the east, north and south sides. Use fix 375 for the four exposures north of the trench. The [TV](tv.tsv) shows the stops later than the route animation does. The staged clip ends during the final turn, so the 164:23:36 estimate for 11881 is extrapolated.

**Location sensitivity.** [Alternative observer tests](location_tests.tsv) refit rotation for each site and compare held-out elevation errors. Across four seated frames 11474–77 the median of the per-image medians was 0.026° at rover hold 710–711, 0.038° near Station 4 and 1.561° at Station 6. Across the first Falcon sweep the three candidate sides score 0.0227–0.0231°. The distant skyline cannot choose a side there. At Station 7, different observer points change the apparent height of the near slope west of the photographer. See the comparison below. The earlier [three-frame experiment](panorama.md) shows why this matters for near objects.

The viewer uses [798 estimated directions](directions.json), including 230 on the 500 mm camera. The image plane preserves scan rotation and skew. Its four corners are expressed at unit depth on the optical axis in east/up/south coordinates. Each symbol's length changes with zoom and conveys no range. Camera view keeps the observer at the lens and allows comparison with terrain. A direction estimate does not recover the depth of individual pixels.

**Station 6a, EVA 2.** The skyline in Irwin’s boulder stereo pair runs above the normal search limit of row 40. At brightness cut 95 the upper-edge pass found 127 columns in AS15-90-12199 (145:12:20, bearing 303.97°) and 233 in AS15-90-12200 (145:12:30, 301.12°). Median errors on withheld columns were 0.013° and 0.019°. The other two cuts passed the same checks and agreed within 0.1° of these bearings. See [the trials](trials.jsonl) for competing fits.

Refitting at the exported track point instead of the nearby survey site changed each bearing by less than 0.002°. Both scans still use the same estimated position (1,033.454 m east, 4,730.297 m south, eye height 1.4 m). The caption for 12200 describes a step right and downhill. The distant ridge constrains the camera direction without resolving that step.

### Station 7 panorama, EVA 2

Irwin’s 22 photographs AS15-90-12201–22 complete one clockwise turn, starting at 284.96° and ending at 263.59°. The [original six](panorama.md) retain their calibration. Each other frame has a measured contour. The film order supplies a check on the turn. None of the bearings comes from spacing the photographs evenly.

The [observer comparison](station7_sites.tsv) tests the same contours at nine points. At the rounded track point (916 m east, 4,526 m south) a near slope hides Hill 305. At 916 m east, 4,519 m south the first three held-out median errors are 0.042°, 0.011° and 0.005°. The last two are 0.011° and 0.011°. This is the closest tested northward shift with strong fits across those five views. Use that shared point for the panorama only, 6.8 m north of the original (916.077, 4525.797). The crew track stays unchanged.

This position is an estimate for rendering. An approximate wheel check instead puts the lens near (916, 4523), about 4 m away. At 520 px square, rear and front hubs are near (229, 246) in 12217 and (362, 408) in 12218. Project these rays with a rear to front range ratio of about 1.23 from apparent wheel sizes, scale the hub spacing to the 90-inch wheelbase, and offset the midpoint 0.85 m inward from the visible side. Anchor the centre to rover hold 1260. Camera movement, rover placement and near terrain errors can affect this check. Do not infer a surveyed position or exact registration of nearby equipment.

Bright sky in 12210–14 still has a local edge. The fits put the cameras at 71.31°, 92.42°, 113.25°, 135.29° and 147.60°. Image matches from 12214 constrain the short or ambiguous ridges in 12215 and 12216 (42 and 62 inliers). Another 34 inliers from 12215 constrain 12217. Refitting the measured ridges near those rotations gives 152.23°, 156.94° and 174.26°.

[Adjacent skyline comparisons](station7_seams.tsv) cover 21 of 22 joins. The largest median elevation difference is 0.052°. Across the final join, 12222 back to 12201, 109 samples agree to 0.047° median. There is no shared visible ridge between 12217 and 12218. A [separate 1800 px feature check](station7_clipped.tsv) found 61 pairs above 6° in both views, with 0.072° median separation and 49 within 0.2°. Low matches on the rover are sensitive to parallax.

### Horizon review and overlapping scans

The [visual review](sky_review.tsv) records a decision against each scan hash. The [automatic pass](horizons.tsv) examines every scan, including the five with disputed camera positions. It flagged 831 candidates. Review found 692 visible skylines and 10 possible ones at the border or in glare. The other 129 candidates include equipment, ground shadows, dark crater walls and film edges. Thresholds were adjusted on this collection. These counts do not estimate performance on unseen photos.

All 702 visible or possible cases have a field of view. Another 96 use evidence such as repeated slopes, shared ground and the photographer’s shadow. The exported [directions](directions.json) record the method per frame. [Trials](trials.jsonl) include alternative fits and comparisons. Review an approximate view against the terrain before treating it as a control. Flat ridges, moving subjects and nearly identical hills can admit multiple orientations. Matching the direction does not measure where the photographer stood.

- Both 60 mm hatch panoramas now have continuous coverage. On 11353–55 and 11730–31 the fit excludes the LM. Frame 11731 uses the neighbouring film transforms. The second pass through the same landscape constrains the bright and shadowed parts of the first. Eight overlaps support 11376 at 209.91°. The median of their withheld angular medians is 0.09°.
- A 500 mm frame can show a small part of a wide shot. In the Hill 305 strip the three linked ridges put 11241 near 308.1°. A separate match to 11732 gives 308.07° with 41 inliers. The original captions are preserved even where overlap changes the interpretation. Frames 11242 and 11243 point near 349° and 344° respectively. Frames 12259–61 match the Bennett Hill profile near 259–255° despite the Hill 305 captions. The overlap with 11238 supports this interpretation.
- The 27 helmet-shadow estimates compare the top of the photographer’s shadow with reference photos of the same walk. Camera roll initially comes from the reference group. Five partial horizons also constrain these views (11439, 11502, 11503, 12230 and 12232). A step, a slope or a change of stance can shift the shadow. These views remain approximate.
- The scan grid is borrowed from adjacent exposures for 11047, 11048, 11235, 11289, 11731 and 12249. The original cross counts and scan hashes remain in the catalog. These six orientations carry the approximate flag.

### Remaining coverage

Of 350 position-only frames, 82 use the narrow lens, 209 lack a reliable edge, 55 have inconclusive fits and four have weak film grids. The five contested locations remain separate.

The 11752 caption says rightward from 11751. Shared points support a turn from 195.50° back to 177.01° with higher pitch. Of 42 paired features, 41 agree within 0.2°. These pairs also contribute to the rotation fit. Preserve the original caption pending independent confirmation.

## Check in AiRT2

At 145:09:54 on **Lunar Surface**, step from 12195 to 12196 and back. Both moves should stay low despite the 36-second interval. At 145:12:20 check the projected pair. The right arrow should count down from 00:10 during playback. At 12200 the next shot is AS15-86-11658 in 02:46.

**Lunar Surface** follows all 1,153 scans. At 145:28:12, step through 12201–22. Every shot should retain the opacity control. Compare 12212 with the 3D terrain alone. At 145:15:16, 11658 opens as a large print over the map. Like all 350 shots with a position alone, it has a pin but no direction sector. At 164:03:40 step through the five disputed shots. None should create a marker. The camera icon below **Reset view** toggles photo markers and measured fields on the traverse. A slash means the markers are hidden.

Open **Lunar Surface**. At 123:17:05 try 11460 on EVA 1, at 144:46:48 try 11297 with the 500 mm lens, at 145:28:41 try 12209 at Station 7, and at 164:26:51 try 11062 at Station 8. Use **Terrain**, **Photo** or the slider. Drag to turn, zoom for detail, and recenter with the reset arrow. Use **Make photo smaller** at the top right to see the same frame in a resizable inset connected to the pin. The X on the inset restores the traverse. Escape follows the same two steps. Neither changes GET. At 122:15:00 click the blue dot for 11398 and verify the full scan and a seek to 122:13:41. Seeking before an exposure removes it. The survey estimates separate times for the Station 7 shots. The original six are all available by 145:28:41 and the last measured bearing appears at 145:29:25.
