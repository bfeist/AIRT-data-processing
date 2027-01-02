# Apollo 15 · Station 7 Gaussian splatting pilot

**Current focus** · [Genesis Rock close-range reconstruction](genesis.md) · [Open the movable camera](Genesis.html). The earlier ridge experiment follows.

30 December 2026 · [Research project](../README.md) · [Renderer](../hadley_scene.py) · [Results and camera records](result.json) · [Issues](../TRACKER.md)

**The historical ridge can be viewed on a curved 3D surface. Absolute foreground depth remains unresolved.** This experiment fixes the geometry to measured lunar terrain and changes splat colours at four observation times. No model was trained. The return sweep tests a view from essentially the same position. There is no independent photograph from the elevated virtual camera.

![Station 7 time sequence and displaced render](comparison.jpg)

## Source record

Use the Apollo 15 [SP-4029 timeline, printed pp. 204–209](https://www.nasa.gov/wp-content/uploads/2023/04/sp-4029.pdf) and [mission index notes](../../../MISSION_DATA/15/indexes/README.md) for mission chronology. Individual observations use the [exposure register](../../../MISSION_DATA/15/catalog/spatial_media/exposures.tsv), [calibration](../../../MISSION_DATA/15/catalog/spatial_media/panorama.json), [approved edit](../../../MISSION_DATA/15/catalog/video/web.tsv), [clip clock](../../../MISSION_DATA/15/catalog/spatial_media/tv_trials.jsonl) and [audited TV poses](../../../MISSION_DATA/15/catalog/spatial_media/tv_audit.json).

| Observation | GET | Source and limitations |
| --- | --- | --- |
| 1 | ~145:28:38 | AS15-90-12208, Irwin. Fitted skyline. |
| 2 | ~145:28:41 | AS15-90-12209, Irwin. Orientation transferred from 12208. Shares its assumptions. |
| 3 | 145:40:34.503 | eva2-genesis, first PTS at or after file second 530. Both surrounding poses have skyline support. |
| 4 | 145:41:39.606 | Same clip, first PTS at or after 595. One surrounding pose is estimated. |

The TV times locate decoded pictures on the edit clock. They do not establish absolute transmission accuracy. Use GET = 523903.641833 + file seconds / 0.998401429. Interpolate only inside an indexed run. The camera solution already used the [return sweep](../../../MISSION_DATA/15/catalog/spatial_media/tv_return.md). Testing the colour against a frame before inserting it withholds its texture only. It cannot independently verify its pose.

The renderer checks the staged hashes of both scans and TV, plus the AiRT2 index hash. It first looks for `.local/spatial/scans/AS15-90-12208.jpg`, its 12209 neighbour and `.local/spatial/eva2-genesis.mp4`. Fallbacks are `A15/images/flight/4175/` and `A15/video/` under the staged media root. The [source inventory](../../../MISSION_DATA/15/catalog/surface/sources.json), [Hadley inputs](../../../MISSION_DATA/15/catalog/spatial_media/terrain_sources.tsv) and [regional tile manifest](../../../scripts/horizon_sources.json) bind the elevation files.

## The distant tile

Use the [Station 7 reference](../../../MISSION_DATA/15/catalog/spatial_media/terrain.md) at 3.666879° E, 25.983093° N, with the lens 1.6 m above the 5 m valley grid. Adopt a common origin for this distant test only. Film and TV positions differ by metres. One valley post at the origin has confidence 3. The trial keeps it to reproduce the reference height. The independent origin and height checks remain open.

* Trace bearings 22–48° every 0.025° and ranges 12–27 km every 12 m on a 1,737,400 m sphere. Use [LROC MONSHADLEY1](https://data.lroc.im-ldi.com/lroc/view_rdr/NAC_DTM_MONSHADLEY1) where all four surrounding confidence codes are 10–14. Else use [LOLA and Kaguya SLDEM2015, Barker et al.](https://doi.org/10.1016/j.icarus.2015.07.039) with the existing valley bias. Sampling a coarse grid more often does not improve its resolution.
* Keep centres above 2.5° elevation. Check the nearer 12 km against the valley and regional grids, with the original first-kilometre override. That foreground reaches 3.49° and excludes 80 additional centres. Along each bearing only a new maximum above the obstruction may receive historical pixels. Occlusion is sampled and the rendered tile excludes the intervening ground.
* Place 908,556 anisotropic Gaussians, 487,806 on NAC heights. Set tangent standard deviations to 0.8 times the local sampling intervals and normal thickness to 0.35 m. Project covariance with the pinhole Jacobian and a 0.4 px filter. Composite front to back at peak opacity 0.96. The 95th percentile absolute difference from the [denser radial profile](../../../MISSION_DATA/15/catalog/spatial_media/ridge.tsv) in the `mons_deg` column is 0.00180°. This is a sampling check with shared sources.
* Project calibrated scan pixels or 640 × 480 display pixels. Drop borders, réseau crosses, the TV spot and mean RGB outside (42, 224). These specific masks leave seams and some dark gaps. They do not detect people. Blue is synthetic relief under illustrative light. Each centre takes the latest accepted observation up to the requested GET. Snapshot counts in [result.json](result.json) are ordered relief, 12208, 12209, outward and return. They count centres, not square metres.

## What the two TV views test

| TV frame | Columns | Rendered edge median / p95 | Unsplatted profile median / p95 | Gradient edge median / p95 | Earlier texture correlation, panorama / splats |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Outward](edge3.tsv) | 388 | 3 / 8 px | 2.39 / 7.50 px | 2 / 7 px | 0.782 / 0.785 |
| [Return](edge4.tsv) | 376 | 2 / 14 px | 2.34 / 13.32 px | 2 / 4 px | 0.957 / 0.957 |

Take the first row above luma 53 after a 7 px median filter. Compare to half-opacity and the direct profile in the inner sector. All 640 columns and their inclusion flags survive. Using cutoffs 43 and 63 changes p95 to 3 and 22 px outward, 4 and 42 px returning. A separate rising-step detector across eight rows gives the gradient column. Dark flanks delay threshold crossings. None of these detectors supplies truth. Keep the failures.

Before inserting each TV picture, compare the earlier colours to its luminance after a two-pixel Gaussian blur. Use the same interior mask for rotation-only reprojection and the rendered splats, with 21,682 and 22,176 pixels respectively. The pixels share texture and the camera fits share inputs. These correlations provide little reason to replace a panorama at the original pivot. Test a genuinely translated camera before claiming an advantage.

## Why the ground needs a different test

The [ground trial](../foreground.py) reuses [54 tracks](../../../MISSION_DATA/15/catalog/spatial_media/photo_tracks.tsv) from 12206–08. Keep the existing 17 scale matches and 32 lower checks separate. Five other rows retain their original classifications, including a mismatch. Retain the measured camera displacement directions and ratio. For each trial intersect the 12206 rays with the local grid and estimate one baseline as the median ratio of ground range to relative depth on the 17 matches. Predict the 12208 rays from the other 32 intersections.

[All 12 trials](foreground.tsv) use east 916 m, south 4519 or 4526 m, heights 1.2, 1.4 and 1.6 m, and both original NAC grids. These are unscreened hypotheses. The [2 m confidence encoding](../../../MISSION_DATA/15/catalog/spatial_media/terrain.md#data-quality-and-other-inputs) remains unresolved. Inferred first baselines span 0.074–0.213 m. Median prediction errors span 1.656–2.472°. Level ground gives 2.376°. Keeping the relative triangulated depth along the first ray gives 0.061° median and 0.083° p95, consistent with the [midpoint trial](../../../MISSION_DATA/15/catalog/spatial_media/panorama.md#ground-prediction). The lower points cluster and may sit on a rock. Large errors can reflect relief above the grid, scale, orientation or the origin. No absolute camera correction follows.

## Reproducibility

[Run both commands](../README.md#run-locally). Repeated runs matched the numerical records, eight rendered PNGs and the GET 524435 export byte for byte. The contact sheet uses local fonts. The generated 61,782,224-byte PLY has SHA-256 `2ea71c2ccccf9d1f0b94f968069702b5b272ae4de9d7769ce6d2283ca45e5704`. Its local axes are east, north, up in metres. Use origin (0, 0, 0), bearing 35°, pitch +6.1°, focal length 1920 px at 960 × 320 for the left view.

The matching NPZ stores observation ID, pixel coordinates and NAC flag in PLY vertex order. Zero means relief and has no source pixel. All 908,556 vertex records were finite with unit quaternions. The ID counts were 498,580 / 3,225 / 5,290 / 401,461 / 0. The return picture had not yet been seen. PLY colours are display RGB encoded as degree-zero spherical harmonics. Only the comparison and measurements are retained here. Large derived files can be regenerated.
