# Station 7 return sweep

The joint fit reduces p95 on the nine original pairs from 12.09 to 7.75 display pixels. On **33 additional pairs** the same check falls from 12.84 to 9.41 px. The second result still misses the 8 px target. Keep SPACE-TV open. The experiment measures how well the same TV camera returns to the same terrain. Absolute bearing and lens position need independent control.

## What changed

- In `eva2-genesis`, refine only file seconds 492–542 and 583–624 inclusive, 366 quarter-second samples. Use the two original continuous stretches, with no temporal connection through the intervening glare. The [pose file](tv_return.json) contains each sample number, original unwrapped yaw, pitch, roll and focal length, and revised unwrapped yaw, pitch and roll. The 29 Dec starting index SHA-256 was `042231c794de080b1d03a1aa88a3e41e8480d94bbd05aa845400c85634ee5ea0`.
- At 640 × 480, warp each second view into the first using the prior pinhole rotations. Match distinctive 41 × 41 patches within 20 px in either direction. Exclude bright or dark centres, the fixed white dot, part of the flare and predictions within 20 px of zero displacement. Require a distinct peak and reverse agreement within 2.5 px. Retain [17,060 matches](tv_return.tsv) including high residuals. Each row has actual file seconds, observed pixel centres, correlation and final linearized angular mismatch scaled by 879 px per radian.
- Fit the two sweeps jointly using sparse iteratively reweighted least squares. Connect repeated ground detail and ridge texture within and between sweeps. Penalize deviation from the old poses, measured skyline error on training columns and angular acceleration within each sweep. Loosen the pan penalty at observed starts and stops. Retain the old focal track. No availability changes.
- At the exported 0.001° precision the largest consecutive quarter-second changes are 0.837° pan, 0.127° pitch and 0.237° roll. In the five holds 496.75–500, 509.5–512.5, 521.5–525, 534–537.5 and 616–621.25 s the maximum centre displacement inferred from consecutive angular steps is 0.64 px or less. This checks camera smoothness, including during broadcast disturbance. The recorded pixels can jump farther.
- The existing skyline support gate gives 345 direct samples, up from 331. Fifteen pass for the first time and one at 597.75 s reverts to estimated. The latter lies in a burst of interference visible in [the band check](tv_return_bands.tsv). Several new passes coincide with picture defects, so retain the distinction between column support and independent verification.

## Validation

The review encode runs at 30000/1001 fps. Train on approximately every seventh frame and move any multiple of five to the next frame. Both checks use multiples of five. Select unseen outward times every 1.5 s from 493.25 s and choose a distinct return closest to the original bearing alternately plus or minus 5°, excluding old test frames. The pair selection and patches are separate from this fit. Nearby frames share scenery, and the original track and skyline checks can use the same source. Counts in parentheses give accepted patches. Values are median / p95 Euclidean distance in display pixels.

| Test | Before | Joint |
| --- | ---: | ---: |
| Original nine, original checker | 3.61 / 12.09 (30) | 3.16 / 7.75 (29) |
| New 33, original checker | 6.71 / 12.84 (89) | 3.61 / 9.41 (84) |
| Original nine, fixed points | 3.41 / 10.99 (63) | 3.31 / 8.26 (63) |
| New 33, fixed points | 5.51 / 12.34 (158) | 3.01 / 10.73 (158) |
| Original nine, fixed points with peak ≥0.60 | 3.29 / 11.19 (60) | 3.27 / 7.84 (60) |
| New 33, fixed points with peak ≥0.60 | 5.28 / 11.86 (138) | 2.91 / 7.62 (138) |

The original checker repeats the search after projection, so patch membership changes. For a second test detect corners below row 270 and match once using the old projection. Freeze every accepted correspondence at peak ≥0.54 and also report the subset at the original checker’s 0.60 cutoff. The JSON `checks` section preserves original and revised offsets including empty pairs. Its `fixed` rows give the two actual times, four observed coordinates, peak and two prediction-minus-observation vectors in the return picture. Summary arrays give count, median and p95.

## Remaining error

[Three diagnostic overlays](tv_return.jpg) mark the same observed points in both pictures. White means peak ≥0.60 and purple means weaker. Orange arrows show the old prediction, green the new one. Arrows exaggerate residuals threefold. The [band comparison](tv_return_bands.tsv) tracks the upper and lower picture at the review frame rate for 35 frames on either side of each nominal return. The signed shift describes where the patch was found in the warped return. Boundary peaks and low correlations remain visible.

- **530 / 595 s**. The central upper band shifts (+7, −3) px and the lower (−6, +1) at the requested return. The opposite horizontal offsets persist in adjacent pictures. Moving the whole image sideways would trade one mismatch for another.
- **533.5 / 590.5 s**. The original checker’s (−14, +4) hit becomes (−11, +3). The central upper and lower bands agree much better at (+4, −1) and (+1, +1), and several smaller patches have opposing horizontal errors. Treat the large point error as local until another field or transfer confirms it.
- **527.75 / 596.75 s**. The return has visible interference and strong vertical displacement. At file seconds 596.579 and 596.613 the lower-band shift goes from +2 to −30 px in one review frame. At 597.280 it is back to +3 px. Several intervening searches hit the boundary. The smoother pan leaves larger errors on this burst. Compare another transfer and exclude damaged fields from trail accumulation before considering any change in camera tilt.

The wide-lens trials in the JSON show very similar training error at 879 and 889 px with a slightly weaker ridge penalty (0.20 vs 0.25). A shared residual fit with separate horizontal and vertical scales, one radial term and two tangential terms reduces p95 on the 158 new fixed points from 10.73 to 9.45 px. This diagnostic linearizes the residual directly in image coordinates. It does not establish the lens distortion or the broadcast raster independently. Leave the live image and zoom untouched. A second transfer and a calibration that explains both ridge and ground across the sensor are the next controls.

## Reproduce

Run `uv run python research/spatial_media/tv_return.py` with the retained JSON baseline, the scan cache and the prototype review encode `.local/spatial/station.mp4` (SHA-256 `f60a1e34d22e5f320872d23841c3c1929bbb19e6e1ed44bee9c54e30a6348898`). The encode recipe is in [prototype/build.py](../../../../research/spatial_media/prototype/build.py). The session solver calls `apply_return` on the original pose grid before propagating to other times. It refuses a changed baseline. Run `uv run python research/spatial_media/tv_verify.py` after generating the app index to check the nine original pairs against the actual exported runs.

A separate run from the retained baseline reproduced the JSON, both TSV files and the JPEG byte for byte. Ruff passed on the solver. The station solver’s support test was repeated on the original clip and all 366 revised samples. The number of placed samples and every focal length stayed unchanged.
