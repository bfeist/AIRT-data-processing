# Apollo 15 surface television

The AiRT2 Lunar Surface controls share GET with the main video. Choose **Overview** to return directly to the traverse from **Photos** or **TV**. Playback continues in the selected view. The active mode is light blue. The grey **Photos** or **TV** button flashes for one second when playback or a seek reaches a new exposure or a new stretch of TV with a terrain placement. The grey **TV** button keeps a light blue border while a projected view is available. Timeline previews leave these buttons alone.

Try 145:40:34 for the Station 7 summit or 147:25:44 at Station 8. The amber outline marks the current frame. A blue frame previews the navigator time above playback. Only playback contributes to the trail. Previewing another camera hides the playback layers until the pointer leaves. A fresh visit starts empty. The timer runs through source gaps to the last broadcast frame available at this camera position. It does not predict rover departure.

## Current edition

The app projects **7 h 7 min 56 s of 8 h 27 min 13 s** across the three EVAs. Gains come mostly from following fixed objects or motion from measured views. Estimated directions are provisional. These figures describe the approved edits, excluding time between recordings and the held material.

| Measure | Starting index | Session fit | Falcon revision |
| --- | ---: | ---: | ---: |
| Local skyline support | 10,937 | 10,625 | 11,149 |
| Estimated | 50,841 | 91,235 | 91,576 |
| Unplaced | 59,989 | 19,907 | 19,042 |
| GET seconds projected | 15,440.33 | 25,459.41 | 25,675.73 |
| Projected fraction | 50.7% | 83.7% | 84.4% |
| Clips with a projection | 76 | 108 | 110 |
| Continuous runs | 231 | 429 | 428 |
| Fixed camera sessions | 17 | 18 | 18 |

[Per clip](tv_coverage.tsv) · [Both editions by session](tv_sessions.tsv) · [Audit of actual index](tv_audit.json) · [Motion by run](tv_motion.tsv) · [Starting gaps](tv_gaps_baseline.tsv) · [All remaining gaps](tv_gaps_current.tsv)

Current AiRT2/public/15/indexes/surfaceTv.json SHA-256 is `062a586750a197cedc522e81255b3b9a34571cc09fb8d733c47ce3bc58661be9`. The audit compares the app bytes with the [frozen input](tv_baseline.json.gz) and the web grids. It counts a sample in one category only. Of the original-only samples 1,061 gained a local ridge and 39,896 gained estimates. Of the earlier ridge samples 1,061 became estimates, predominantly at Spur where unrelated silhouettes followed the same visible boulder. Another 212 estimates gained ridge support. Ten formerly estimated samples lost placement at inconsistent boundaries. The run checks found no step greater than 1.39° bearing, 1.07° pitch, 0.80° roll or 9.6% focal change per quarter file second. These checks detect discontinuities within runs. They cannot establish the absolute bearing.

### Evidence and limits

Cut and sample numbers start at zero in [trial order](tv_trials.jsonl). Sample k means k/4 file seconds. All ridge and motion pixel errors use a 640 × 480 raster unless otherwise noted. GET uses the source rate. Use the original site ordinals from tv_sites.py for evidence files. The app splits the ladder and includes moving intervals, so its array positions differ.

* [Vehicle and flag controls](object_controls.md) survey 1,153 frames, with 113 rover and 131 Falcon candidates. Model points, observations, alternative fits, omitted controls and projected outlines are retained. Many fragments have no measurable hubs. The shared GCTA proxy comes from four photo rays. Its precise moving entrance pupil and axis separation remain unknown. [Pivot tests](tv_pivots.tsv) compare the entire DEM profile after displacement. At Stations 6 and 8 (EVA 3) use wheel attitudes with the fitted bracket and correct height for the terrain difference to the displaced lens. The other wheel trials remain alternatives. Station 7 changes the ridge by up to 2.24° and has conflicting wheel heights. Keep the existing station centre. The two tripod solutions below remain provisional.
* [Timing join](tv_exposures.tsv) checks all 229 distinct vehicle candidates against TV at the approximate exposure GET. Seven of 18 head sightings are outside a recorded session or shot. Eleven overlap a projected picture. For [11062](tv_reciprocal.jpg) the yellow cross is the projected photo centre from hub geometry at six times ([pixels](tv_reciprocal.tsv)). The crew member turns through this direction, with camera hardware clearest before sample 658. At 658 the prediction lies near the shoulder. No shutter instant is visible. The [earlier timing evidence](tv.tsv) used the same TV sequence, so the timing match cannot validate the reconstruction independently. At the nominal times of 11618 and 11120 the view is elsewhere. Leave the photo times and positions unchanged.
* [Falcon controls](tv_gear.json) and [overlay](tv_gear.jpg) fit ladder rails, landing gear and terrain to the photo-adjusted lander. Two estimated ladder holds cover 2,754 samples. The MESA adjustment, signal losses and move are excluded. The two other Falcon returns use flag estimates. The closeout uses the strut solution near (−2.03, −11.92) m for the plan position, retaining nominal lens height. At cut 121 sample 915 the held strut errors still approach 36 px. The [rack test](tv_rack.json) transfers a corner through the outbound and reverse sweeps at cuts 86, 87 and 92. The [cylinder check](tv_rack.jpg) misses by up to 37 px, especially near the edge. Treat the nearby structure as approximate. The closeout position differs from the later final park.
* Station 2 [stacked ground patches](tv_ground.json) and [three transfers](tv_stack.json) put cut 29 sample 1015 at about 166.1°, elevation 11.3°, with focal estimates 2,867–3,079 px. The transfers share the earlier trajectory. Station 6 stack comparisons failed. Instead the [gnomon and dark rock](tv_gnomon.jpg) constrain the zoom in cut 56. [Observations](tv_gnomon.json) include independent local reacquisition on either side of signal loss. At sample 1900, withheld from seeding, the propagated bearing is 347.89° versus 348.11° from the three picks. Both depend on sample 1502. At Station 7 [the Spur boulder](tv_spur.jpg) and nearby chips connect cuts 69–71 ([rays](tv_spur.json)). This replaces incompatible solutions near 347°, 262°, 298° and 92° after the prototype. [Terrain intersections](tv_landmarks.tsv) give east, local up and south metres. Vary bearing and elevation independently by ±1° and eye height by ±0.3 m including zero in each dimension. The gnomon range varies from 10.6 to 37.1 m. The terrain can sit below a visible rock. These single-centre ranges do not independently validate TV.
* Each rover session has its own graph. Match reciprocal pyramidal tracks at 320 × 240, retry weak links at 640 × 480 using intermediate fields and seek repeated SIFT features across shots. [Links](tv_links.tsv) retain accepted and rejected geometric candidates. Movement between temporally adjacent frames requires a measured link or consecutive independently supported controls. A cut only transfers via image evidence. Shortest paths initialize a sparse robust joint fit of rays and zoom with the pan-axis roll model. Most existing poses are fixed anchors. [Paths](tv_paths.tsv) record new graph estimates before smoothing, with parent and originating sample. Cost is a propagation limit, not a probability. Retain separate low-light and bright [contrast](tv_contrast.json) and [highlight](tv_highlight.json) trials. [Wide sweeps](tv_sweeps.json) use nearby measured bearings and recheck the ridge on each retained frame. Synthetic motion through lost fields is excluded. Cut 106 has additional coherent left and right ridge controls at Station 9A. In 27 and 77, discard competing bearings or zooms contradicted by unchanged crater and instrument scale.
* [Withheld blocks](tv_withheld.tsv) remove anchor samples in the first 20 of each 80 file seconds, then predict only those reachable below cost 0.95. Flag 1 denotes ridge anchors and 2 estimates. Counts exclude unreachable blocks. Repeated textures and shared inputs mean this tests propagation, not absolute accuracy. Station 7 p95 is 1.07° and 1.71° on the revised anchor set. Station 6 is 12.21° and 14.40°. In cut 62 hiding the bright ridge makes the tracker follow raster noise, predicting 221.6° at sample 360 instead of 246.1°. Restrict new coverage in 62 and 97 to measured ridges. Early Falcon, Station 1 and Station 10 also have multi-degree errors.
* [Station 7 return measurements](tv_return.md) replace the baseline comparison below. The original checker gives 3.16 / 7.75 px on nine pairs, including the revised 530 / 595 and 533.5 / 590.5 pairs. The 33 unused pairs give 3.61 / 9.41 px. The high-correlation common subset reaches 2.91 / 7.62 px. The larger set still needs work on raster deformation and interference. The [DVD and final park report](tv_dvd.md) retains all publication holds.

### First Falcon sweeps

[Measurements and trials](tv_falcon.json) · [Pan stops, mount calibration and checks](../../../../research/spatial_media/tv_falcon.py) · [Superseded four shots](tv_falcon_previous.json.gz)

Between 121:05:40 and 121:10:17 the projection increases from 36.26 to 220.70 GET seconds. Of the other 56.30 seconds, 52.05 fall between staged edits (121:08:23.55–47.58 and 121:09:27.58–55.60). Cut 13 lacks a sustained usable picture at samples [271,279), [299,305) and [328,331). These 4.25 seconds stay unplaced, including isolated glimpses. No pose is carried across an edit. With the later control pan in cut 16 the four affected clips gain 865 samples and 216.31 seconds. Replacing the four shots by ID with the archived versions reproduces the prior compact JSON with its terminal LF and SHA-256 `6a7aad119a846cb1b62c9df9fcf8cecc3f04b3600accd251c62cc59fd0b56925`. The graph trials and withholding table describe the earlier method at these cuts.

* The featureless opening admits a false western match near 278°. Scott describes the view as southwest and mentions the LM shadow at 121:05:36. The same shadow returns at 13/325, and the sloping southern ridge at 13/120 reappears at 296. The wide pan between stops moves about 0.75° per quarter file second. Fit roll as a sine and cosine of bearing from 23 ridge slopes, then fit discrete tilt changes above the corresponding elevation curve. Use 879 px throughout. These are interpreted pan stops from the film, with small pitch corrections from the individual contours. The old graph gave 218° at 13/200. The replacement gives 165.7°, compared with a plan bearing of 161° to the lander centre from the nominal pivot. The lander occupies much of the frame. Neither its centre nor the lens position has a precise independent fix here.
* Training excludes every fourth contour column and every fifth frame from the pitch correction. The latter frames give median / p95 of frame median errors of 1.39 / 7.53 px in 13, 0.71 / 0.87 in 15 and 1.20 / 5.52 in 16. They share the mount and manual pan model. Flag 1 requires more than 57 training points, mean absolute error clipped at 12 px below 3 px and median below 3 px on at least 16 reserved columns. Thirty-four old ridge labels in 16 become estimates under this check or the occlusion mask. The initial 15 return comparisons give 3.13 / 6.27 px median / p95 ray separation. Five further patches in the lander pass give 2.22 / 2.58 px. The 141/274 check is retained separately as a rejected signal fragment. Opposing passes test relative motion only.
* The equipment bars at the right edge move left in small steps at the end of 13. The wide template from 13/630 recurs at zero median horizontal and vertical offset in 33 matches above 0.70 in cut 14 and 16 matches in the first 80 frames of 16. The left edge of the horizon stays near row 102 at width 320. Treat the obscured close-ups as estimates, with uncertainty in the small movement times. The 15/40 terrain patch matches 16/437 at correlation 0.962 with 3.35 px ray error. In 16 the stationary rack contradicts the old excursion to 335° near 370, and the moving ridge contradicts the abrupt switch from 342° to 307° near 413. This revision keeps the continuous sweep. Later shots starting with 17 still use the original graph and need separate review.

### Unplaced footage and playback

The current gap table ranks all 379 intervals by duration. Stop samples are exclusive. The screen column describes the old edge and flow evidence. Decision gives the limiting gate in this edition. The 19,042 missing samples include 155 one-sample gaps. Total unprojected time is 4,756.79 s, including about 0.07 s outside sampled intervals at boundaries. During a break the fixed-site eye and the visited panorama remain. “No terrain fix” indicates that the current TV frame cannot be projected. It stays on the main monitor. “No recording” marks a gap in the source. Neither paints new trail pixels. A committed rewind trims later frames. Chrome verified the Falcon ridge, a loss at 121:06:48, the return at 121:10:17 and the Station 7 trail before, during and after a backward hover.

Largest losses include Station 6 cut 53 under glare, interference and intervening terrain (272 s), the downward view of hardware and disturbed soil in EVA 3 Station 8 cut 93 (240 s), the disputed traverse (167 s), circular glare in cut 84 (158 s), flare and near hardware in 63 and 64, fast sweep and crew occlusion in 87, plus two washed-out or downward stretches in 119. They need another anchored view of the same detail, a calibrated near-field model or independent timing. Neither a stationary screen defect nor the rover's parked position establishes a bearing.

Chrome checks included the ladder at 119:54:00, Station 2 at 123:12:20, the outward and return at 145:40:34–39 and 145:41:39, the zoom at 145:43:40, the next TV position, the Station 9 pan from 165:04:12 and Falcon at 167:22:26. The live media test also checks navigator hover and reversal. Large cross-clip seeks sometimes took tens of seconds on the staged source. The trail compares displaced overlapping views, rejects bright, changed and color-shifted pixels and leaves the live picture intact. The first view supplies a reference. Some dark suit detail, small holes and traces of raster lines can remain. Bright terrain can leave little trail.

## Starting edition

The following describes the archived input and its original checks.

[Coverage by clip](tv_coverage.tsv) partitions the 122 approved non-BBC cuts during the surface period in staged A15/video/videoClips.json. The start and end fields use GET seconds with the end excluded. The [web catalog](../video/web.tsv) supplies the source selections and hashes. All 122 MP4 hashes agreed. Total playback is 30,432.514 s. The decoder read through each cut, retaining the first available presentation at or after each quarter file second. The 121,767 samples cover 17 fixed sessions and four change or disputed intervals. This includes a ladder camera with no exported direction.

| Display | Samples | Meaning |
| --- | ---: | --- |
| Skyline match | 10,937 | Local terrain agreement after smoothing |
| Estimated view | 50,841 | Camera motion, repeated views, tripod estimates or the reviewed Station 7 track |
| Original | 59,989 | No accepted direction. Show the full picture over the traverse |
| Total | 121,767 | Includes cuts split at a camera change |

The index places 231 continuous stretches in 76 clips for 15,440.33 GET seconds (50.7%). Timing uses each clip's rate and clips the final sample to the source end. Four samples per second means that fractions at a cut may differ from the GET duration. The app reads AiRT2/public/15/indexes/surfaceTv.json, SHA-256 `042231c794de080b1d03a1aa88a3e41e8480d94bbd05aa845400c85634ee5ea0`. The positions are estimates, especially for close subjects. Many views remain unsolved. The largest wholly unplaced cuts include D3 T2 C5 at ALSEP, D2 T3 C26 at Station 2 and D5 T2 C37 at Falcon.

## Positions and picture holds

- [Rover fixes](../surface/rover.tsv) give equal-position holds in east and south metres from Falcon. Use the final EVA 2 point for its return. At each stop sample the same valley and regional terrain as the photo survey, with a nominal 1.6 m TV lens. A repeated horizon constrains pointing much better than the mount offset.
- For EVA 1 compare the [deployment journal](https://apollojournals.org/alsj/a15/a15.lrvdep.html#1200903), the timed crew fixes and [rover loading](https://apollojournals.org/alsj/a15/a15.lrvload.html#1203956). Scott moves the camera independently of the rover. The first tripod view is stable by GET 432678. D2 T3 C10 still shows the original view at 434417, shifts at 434418–23 and settles by 434426. Use the picture boundaries for this edition. At file 16 s in C11, the left mountain and saddle fit an approximate 67.68° bearing, 4.45° elevation, 7.05° roll at 879 px focal length. Matching the shared Falcon hardware in C7 and C11 at file 16 s gave 28 candidate SIFT pairs separated by over 300 horizontal pixels. A robust rotation fit gave 95.24°, 6.51°, 5.25° with median component mismatch 0.28°. Both tripod views remain estimates.
- The mixed D4 T2 C1 pilot eva2-rover shows equipment fixed against passing terrain and an astronaut at the end. The journal records TV shutdown at 144:56:46, a drive and a TV bypass at 145:02:51. Do not assign the whole cut to a parked rover. Preserve original playback. D5 T2 C12 runs 4.292 s beyond the Station 9 hold. The trailing interval also stays original. No movement is inferred from the renderer.
- The staged edition ends at 167:28:04. The journal describes later TV at the final parking site from 167:47:43. D3 T2 C2 and D6 T2 including liftoff and later rover shots require picture and timing review. See [duration comparison](../../../../docs/jsc_dvd_durations.md), [picture trials](../video/dvd_picture_trials.tsv) and SPACE-TV-SOURCE / VID-JSC. No BBC simulations, studio material or unapproved DVD pictures were projected.

## Starting reconstruction and checks

[Trials](tv_trials.jsonl) retains the bound source row and candidate arrays even for rejected clips. Each fit or constrained row is sample number, site ordinal in tv_sites.py, clockwise bearing, pitch up, roll raising the right ray, focal length at 640 × 480, training cost, test median and p80, and margin to an alternative bearing. Ties and second-pass ties give target sample, reference clip and sample, inlier count, median residual in pixels and the four fitted camera values. Empty arrays preserve failures. The cached frames and motion are reproducible from the source clips.

Search all bearings at three luma thresholds and an adaptive black level. Remove locally broken edges, detrend, then refine promising sectors with pinhole rays. Learn each inclined mount's roll as a sinusoid of pan from consistent wide views. Use this constraint for a second search and require neighboring pictures to agree. Transfer direction within a hold using distributed ground features and local optical flow. Limit propagation by elapsed time, missing tracks, accumulated pan, tilt and zoom. Split conflicting solutions and drop fragments under five samples. Reuse the prototype pauses, occlusion and zoom for file seconds 465–750 in eva2-genesis. Correct the two wide sweeps separately using new skyline anchors. No assumptions carry across source cuts without a new match.

The separate [stationary picture check](tv_static.json) compared each unplaced sample to the nearest projected views on either side within 120 file seconds in the same cut. Rows give target and reference sample numbers, number of matching tiles and their median correlation. Eight or more matching tiles across the image returned 1,129 pairs for 1,068 samples. In D4 T2 C21 alone 476 match sample 3862 through circular glare without any usable ground control. This check did not authorize additional placements.

The 361,487 check columns on accepted skylines gave 1.15 / 4.66 px median / p95 in the 640-wide picture. Every fourth column was withheld from fitting. The support gate uses those columns, so the statistic only describes accepted views. Screen-fixed interference, glare, moving people and incorrect zoom can still produce false matches. The [Station 7 check](../../../../research/spatial_media/tv_verify.py) on the prototype's nine opposite-sweep pairs gave 30 ground patch matches at 3.61 / 12.09 px versus the earlier 31 at 4.24 / 10.93 px. The tail remains above the 8 px goal. The 533.5 / 590.5 pair includes a −14, +4 px displacement. Neither statistic verifies absolute bearing. Moving people can also remain in the visited trail.

## Additional downlinks outside the app

The extra review covers 7,729 one-second samples from 11 DVD chapters including non-surface checks. It uses the source in [video progress](../video/PROGRESS.md) and the chapter map in [DVD titles](../video/dvd_titles.tsv). Navigation selects angle 1. Samples are 160 × 120 greyscale pictures at one per file second. [Picture changes](tv_held.json) gives the sample count, decoded byte hash and mean absolute change between successive pictures. [Terrain trials](tv_held_trials.jsonl) gives file sample index, bearing, elevation, roll, focal length, cost, test median, test p80 and ambiguity margin. A candidate alone does not establish a camera or even a live image. These are separate from the 122 cuts.

- D3 T2 C2 shows equipment from about 33 s, a moving horizon by 56 s, then interference around 68 s and a return to a card by 83 s. The archived Video edit and review.zip under Apollo 15 Processing records contains video/chapters/D3T2.hits.tsv. SG 564 places file seconds 56, 60 and 64 at GET 446757.65, 446761.70 and 446765.70. These fall inside rover fix 1325–26 at (4.393, −9.167). At 62–64 s the best candidates pan from 193.82° to 190.84° to 187.87° with elevation near 9.2°. File seconds 59–61 have conflicting fits. Check the picture clock and edit boundaries before use.
- D5 T2 C38 contains wheel and antenna shadows, glare, then hardware and a ridge. C39 zooms towards Falcon. Compare file seconds 21, 42, 63, 420, 441 and 462 before treating it as a fixed zoom. The first D5T2.hits.tsv match for C38 is 4.115 s at GET 604076.4, after the staged edition ends. C39 changes offset relative to SG 578. Check edits and picture timing. C40 lasts two seconds. The D5 T3 card identifies CSM onboard film.
- D6 T2 C1 holds a pre-ascent view. D6 T2 C2 shows liftoff near 18 s. C3 continues the descent stage view, including breakup near 168 s. The [picture cue](../video/dvd_picture_trials.tsv) and DVD audio differ by 5.925 s. Treat the recorded sound and the picture as separate evidence.
- D6 T2 C7–8 show the subsatellite. C9 is the last rover panorama. It has no accepted time anchor. A decoder reported a skipped MPEG block at 19,24 on C9. Compare another transfer before promotion. The pan from file seconds 64 to 66 gives candidate bearings 231.45°, 228.79° and 226.01°. The fit jumps by more than 120° at second 68. The ridge at 373–378 s repeats within 54.43–54.55°. D5 T3 also gives spurious contour fits on spacecraft film. These failures rule out using a single picture score to infer surface coverage.
- The [final park test](tv_liftoff.json) sites the camera at the last rover fix (127.349, 21.344), looking towards Falcon 129.13 m away at 279.51°. It uses AiRT2's falcon.glb height of 7.33 m and approximate pixel positions at x = 64, y = 54 to 103 in the small picture. With 1.6 m eye height, the fitted optical axis is 280.52°, elevation 2.13°, roll 0.49°, focal length 3451 px at 640-wide. Ridge median residuals of 0.47 px before and after ascent reflect a very flat skyline. The base and top both miss by about 23 px vertically. Moving up to four metres along either axis gives base errors of 22.88–26.14 px. The valley and detail models give Falcon 0.73 and 1.80 m respectively above the park point, so using detail would worsen the disagreement. The absolute placement remains uncertain. See SPACE-TV-SOURCE, SPACE-POS and VID-JSC.

## Station 2 return at 122:47:30

Cut 25 (d2t3c24a1-6000) pans through glare. Screen noise fooled the tracker into stopping at sample 25 while the ridge kept moving until about 44. The return pan also lost speed through the zoom. The [revised estimates](tv_station2.json) replace only samples 0–140 and 399–458 of the [previous shot](tv_station2_previous.json.gz) from 57016fe7. Samples 141–398 remain unplaced from 122:46:17.54 to 122:47:22.03.

Track ground detail backwards from skyline sample 462 using optical flow and a tilted pan axis. The opening scale comes from repeated rocks in frame 0 and even return samples 434–452. The ridge height and reversed zoom profile constrain the close-up. Its horizontal centre and absolute pointing remain estimates. Check these on an independent transfer before extending across the flare.

Run tv_station2.py --verify after export to reproduce the controls and compare SIFT matches in the app index. Errors below are angular offsets scaled to pixels at the second frame’s focal length on a 640-wide picture. These are relative alignment tests. They do not measure the absolute terrain location.

| Samples | Matches | Previous median / p95 | Revised median / p95 |
| --- | ---: | ---: | ---: |
| 11 (122:45:45.05) to odd samples 429–441 | 145 | 52.57 / 100.94 | 5.15 / 15.43 |
| Four-sample steps in 399–436 around 122:47:30 | 292 | 4.18 / 126.21 | 2.17 / 5.91 |

## Rebuilding the current edition

Use the saved trial catalog and tv_baseline.json.gz with the same staged sources. Regenerate the scan cache with tv_scan.py if missing. Use the [object control procedure](object_controls.md#reproduction) before tv_gear.py and [return procedure](tv_return.md#reproduce) for the two reviewed sweeps. Follow [the disc procedure](tv_dvd.md#reproduce) separately. All commands run from the processing repository. For repeatable numerical work use one BLAS thread. On Windows run without creating child consoles. Use a fresh .local/tv26 for a changed source set. Retain the catalog evidence. The solver requires the graph and high-rate measurements from the current scan. Only the final solve with --write replaces the app index.

```powershell
uv run python research/spatial_media/tv_network.py
uv run python research/spatial_media/tv_fast.py
uv run python research/spatial_media/tv_graph.py
uv run python research/spatial_media/tv_contrast.py
uv run python research/spatial_media/tv_highlight.py
uv run python research/spatial_media/tv_sweeps.py
uv run python research/spatial_media/tv_gear.py
uv run python research/spatial_media/tv_pivots.py
uv run python research/spatial_media/tv_rack.py
uv run python research/spatial_media/tv_ground.py
uv run python research/spatial_media/tv_stack.py
uv run python research/spatial_media/tv_gnomon.py
uv run python research/spatial_media/tv_spur.py
uv run python research/spatial_media/tv_falcon.py
uv run python research/spatial_media/tv_station2.py
uv run python research/spatial_media/tv_solve.py --write
uv run python research/spatial_media/tv_station2.py --verify
uv run python research/spatial_media/tv_gaps.py --final
uv run python research/spatial_media/tv_audit.py
uv run python research/spatial_media/tv_landmarks.py
uv run python research/spatial_media/tv_verify.py
```

Gap sheets are regenerated as .local/tv26/baseline0.jpg and current0.jpg, then numbered in groups of 14 ranks. Seven samples per row include both ends. The images are for review and the TSV files carry the decisions. The baseline recipe below predates the current export. Its export commands overwrite the app index and coverage, so use a separate checkout when reproducing that historical stage.

## Rebuilding the starting edition

Run from the processing repository with staged media mounted, the source valley DEM available and AiRT2 adjacent. Start with a fresh .local/spatial/tv_scan directory when the edition or measurement code changes. Keep the reviewed Station 7 track and source material intact. Use two passes of feature transfer to limit the spread of mistakes. The second pass requires at least 18 inliers and a median below 1.6 px. The verification command needs the existing prototype review encode .local/spatial/station.mp4.

```powershell
uv run python research/spatial_media/tv_scan.py
uv run python research/spatial_media/tv_sites.py
uv run python research/spatial_media/tv_fit.py
uv run python research/spatial_media/tv_mount.py
uv run python research/spatial_media/tv_export.py
uv run python research/spatial_media/tv_ties.py
uv run python research/spatial_media/tv_export.py --with-ties
uv run python research/spatial_media/tv_ties.py --second
uv run python research/spatial_media/tv_export.py --second
uv run python research/spatial_media/tv_verify.py
uv run python research/spatial_media/tv_static.py
# Original disc folders on V: and FFmpeg with DVD navigation
uv run python research/spatial_media/tv_held.py
uv run python research/spatial_media/tv_held_fit.py
uv run python research/spatial_media/tv_liftoff.py
```
