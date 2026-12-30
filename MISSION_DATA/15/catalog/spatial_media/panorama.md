# Station 7 · What moved between the photographs?

29 December 2026 · [Experiment](README.md) · [Solver](../../../../research/spatial_media/panorama.py) · [Measurements](panorama.json) · [Three-view tracks](photo_tracks.tsv)

**Irwin's photographs support a shared distant view and different foreground viewpoints.** A point seen in 12206 and 12207 predicts its ray in 12208 to 0.067° median error on 32 held-out ground matches. Using the original 12206 ray gives 4.127°. Keep the original camera centres separate when aligning the ground. The distance between them remains unknown.

## Six candidate directions

![Two measured ridges. The gradient follows texture below a clipped summit in 12207. The brightness test follows glare above the ridge in 12209.](photo_skyline.svg)

Bearings are clockwise from local north at the trial rover stop. The errors below measure the difference in elevation at the observed bearing. Only the central 10 mm of film was held out for the four directly fitted skylines. The entire contours of 12207 and 12209 were excluded from the orientation fit.

| AS15-90 | Bearing | Pitch | Roll | Source of direction | Check, median / p95 |
| --- | ---: | ---: | ---: | --- | ---: |
| 12204 | 329.65° | −7.85° | −4.93° | Fitted ridge | 0.006° / 0.015° |
| 12205 | 341.50° | −12.12° | −3.99° | Fitted ridge | 0.007° / 0.037° |
| 12206 | 359.13° | −10.99° | −3.24° | Fitted ridge | 0.016° / 0.027° |
| 12207 | 27.22° | −14.01° | −1.82° | 191 matches to 12208 | 0.023° / 0.052° on 341 visible threshold edges |
| 12208 | 34.32° | −11.79° | −3.36° | Fitted ridge | 0.010° / 0.028° |
| 12209 | 50.17° | −8.26° | −2.83° | 65 matches to 12208 | 0.024° / 0.056° on 477 gradient edges |

The 12207 prediction is 0.10° west of the earlier [left-strip estimate](fits.json). Matches for the transfer sat more than 5 mm above centre in the target and at least 2° below the reference skyline in 12208. A robust rotation fit used their directions. The target skyline and the previous direction were unnecessary. Both transferred estimates inherit the calibration and terrain assumptions of 12208.

**The two edge tests fail differently.** The first pixel brighter than 55 after an 11 px median filter tracks glare in 12209. Its p95 error reaches 8.15° across 297 columns. Looking instead for the strongest upward brightness change going down the image recovers the ridge. On 12207 the same gradient search finds mountain texture wherever the summit is out of frame, giving 11.53° p95 on 476 columns. The gradient compares rows 16 px apart after a 13 px horizontal average, requires a change of at least 25 and searches centres at rows 48–1641. Both tests sample every eighth column from 92 through 3900. Detector choice followed inspection. Treat these as diagnostics on known frames.

### Check against the lunar module

The [Apollo Lunar Surface Journal](https://www.apollojournals.org/alsj/a15/images15.html#12204) identifies the LM in 12204 and 12205. Compare its [published detail](https://www.apollojournals.org/alsj/a15/a15det12204.jpg). At the three proposed dark marks the fitted rays give the following results. The great-circle bearing from [rover point 1260](../surface/rover.tsv) to the [map origin](../surface/map.json) is 348.584°. No mark contributed to the skyline fit.

| Frame | Scan pixel, right and down | Bearing | Difference |
| --- | --- | ---: | ---: |
| 12204 | 3551, 1461 | 348.564° | −0.020° |
| 12205 | 2534, 1185 | 348.560° | −0.024° |
| 12206 | 1090, 1376 | 348.608° | +0.023° |

The mark in 12206 is a proposed continuation. An initial pick at (3479, 1358) in 12204 missed by 0.77°. Reinspection found the dot below and right of the cross on the same bright strip as the other two. These are manual identifications in the expected region, with one common landmark and an assumed observer. They support the northern solution over the competing 162.79° fit for 12205. They cannot establish a surveyed position.

## Ground prediction

Match contrast-enhanced 1600 px scans with RootSIFT descriptors. Exclude borders and predicted cross centres, use a mutual 0.8 nearest-neighbour ratio test, and deduplicate repeated coordinate pairs. Work in calibrated film millimetres. For each pair fit the direction of the camera displacement using the first scan's middle band (−12 ≤ y < 0 mm, up positive). The displacement and two viewing rays to a static point should lie in a common plane. Minimize the angle out of that plane with a robust loss from four starts. These one-dimensional errors alone cannot establish a correct depth.

For 12206 → 12207 → 12208, join matches by identical 12207 feature coordinates. Intersect the first two rays at closest approach, using their camera separation as one unit. Use 17 middle-band triples to choose the sign and estimate the second displacement relative to the first (0.345 units). Predict the third ray for every match below −12 mm in **both** first views. Measure the full angular separation from the observed 12208 ray. No direct 12206 → 12208 match is required.

| Third-view check | Count | Median | p95 |
| --- | ---: | ---: | ---: |
| Fixed centre, same ray as 12206 | 32 | 4.127° | 4.496° |
| Two displacements and triangulation | 32 | 0.067° | 0.082° |
| Same model, subset also matching directly | 21 | 0.069° | 0.081° |

All 32 test points have positive depths in the first two views. They cluster in the lower left of 12208 (x −24.3 to −15.9 mm, y −23.5 to −16.7 mm). Matches were examined during model development. They share texture and may include several points on a single rock. This is a local consistency test. A fresh region with independently marked features and a metric baseline are still needed.

Of 54 tracks, 39 also match directly. Five fall outside both the calibration and test groups. Four cross the band boundary and one gross mismatch gives a negative depth and a 160° miss. The direct 12206 → 12208 pair by itself gives 10.40° p95 out-of-plane error on 35 lower matches. Keep that failure even though tracks through 12207 work better.

## Coverage and reproducibility

- All 22 staged `4175` JPEGs are 4000 × 4000. The [réseau description](https://www.apollojournals.org/alsj/alsj-reseau.html) specifies a 5 × 5 grid at 10 mm spacing with a larger centre cross. Fit a separate affine transform per scan from dark intersecting lines. Of 550 locations, 474 met the strength and geometric tests. Their in-fit residuals were 0.59 px median and 1.37 px p95. Horizontal pitch ranged from 749 to 768 px. This measures scan scale, rotation and shear. Lens distortion, deviations from the affine grid and principal point offset remain unmodelled.
- Reuse the [baseline terrain](README.md#fixed-position-experiment). Seed each bearing at 1° spacing with a 61 mm trial lens, refine six separated starts, then jointly fit the four orientations and one effective focal length (61.471 mm). This is an empirical pinhole parameter for the nominal 60 mm series. The second, gradient-only search on all 22 frames is diagnostic. Central strips look promising on 12210 and 12218–21. The 12222 candidate near 300° conflicts with the sequence despite a small central error. 12211 has too little central support. No directions are assigned to 12201–03 or 12210–22.
- Of 22 adjacent pairs including the wrap, 20 pass a preliminary essential-matrix screen (RANSAC threshold 0.0005 in normalized coordinates, ≥12 inliers and 10th–90th percentile spread ≥4 mm on each axis in both scans). It includes possible rover and crew matches. **The loop remains open.** Only five mutual matches link 12201 to 12202. All 26 on 12222 → 12201 pass the geometric fit but the middle 80% span only 2.77 × 1.25 mm in 12222. Additional 600, 1000, 2000 and 3200 px contrast-enhanced trials yielded only 8, 2, 2 and 2 mutual matches respectively on 12201 → 12202. The [journal](https://www.apollojournals.org/alsj/a15/images15.html#12201) identifies the boulder across the wrap and Hill 305 in 12202–03.
- Run `uv run python research/spatial_media/panorama.py` with the same staged root as [station7.py](../../../../research/spatial_media/station7.py). Results go to `.local/spatial/panorama/`. Two runs with OpenCV 5.1.0 reproduced the JSON and TSV byte for byte. No timing, position, player or source media changes.

In [panorama.json](panorama.json) error summaries are [count, median absolute, p95 absolute]. Poses are [bearing, pitch, roll, focal mm]. Each trial gives robust cost then three angles in degrees. Grid peaks are [column, row, strength, accepted] in row-major order. Multiply [grid column, grid row, 1] with indices −2…2 by the 3 × 2 affine matrix to get scan pixels. Motion axes are east, up, north with arbitrary sign. In [photo_tracks.tsv](photo_tracks.tsv), x and y are film millimetres right and up. Depths are distances along the first two rays in units of the first baseline. The cycle flag records a direct outer-pair match.
