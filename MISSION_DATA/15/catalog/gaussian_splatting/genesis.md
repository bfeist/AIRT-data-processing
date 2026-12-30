# Step beside Scott at the Genesis Rock

[Open the standalone viewer](Genesis.html) · [Camera and scale measurements](genesis.json) · [Reproduction commands](../../../../research/gaussian_splatting/README.md#run-locally) · [Research tracker](../../../../research/gaussian_splatting/TRACKER.md)

![Virtual camera between the two positions looking down at the sampling area](preview.jpg)

The viewer moves a perspective camera around 339,688 Gaussian splats. It starts between Scott’s two positions looking down at the sample, the shadow beside it and the gnomon. Select **Depth** to distinguish near ground from the slope behind it. Select **Evidence** to see the estimates. Drag beyond either original position to reveal what neither camera could see. A dark blue hole inside a shadow means the stereo test could not establish that surface.

## Which instant does this show?

The scene represents the short period before collection. GETs are estimates from the [mission photo master](../../A15_photos.csv). See [SP-4029, Apollo 15 timeline, pp. 204–209](https://www.nasa.gov/wp-content/uploads/2023/04/sp-4029.pdf) for mission chronology. The [Station 7 TV review](../spatial_media/reverse.md) places the discovery during a pan away from the crew. The local frame has no approved transform to TV, the traverse or LRO.

| AS15-86 | GET | Use |
| --- | --- | --- |
| [11670](https://apollojournals.org/alsj/a15/images15.html#11670) | 145:42:01 | First cross-Sun picture before collection. Right camera. |
| 11671 | 145:42:07 | Scott stepped left. The stereo scene becomes possible at this point. |
| [11672](https://apollojournals.org/alsj/a15/images15.html#11672) | 145:43:41 | After collection. The large shadow and changed material restrict comparisons. |
| [11673](https://apollojournals.org/alsj/a15/images15.html#11673) | 145:44:28 | After the pedestal was disturbed. Use surviving detail elsewhere. |

The four scan buttons display full-frame previews. No later photograph supplies geometry or colour to the earlier scene. The two later images constrain their own check cameras. The model does not recover a moving crew member or the reverse of the rock.

## How well does a change of viewpoint work?

Use the stereo depth at matched pixels in 11671 to predict their locations in each later exposure. Divide the first image into alternating 160 px blocks. Fit each later camera on one set and test all matches with depth in the other set, including outliers. Compare to a planar projective fit on the same training set. Errors below are at 1440 × 1440. All rows, the split and a rotation-only diagnostic are in the linked tables.

| Later scan | Matches with depth / mutual matches | Camera inliers / fit | Reserved | Stereo median / p95 | Plane median / p95 | Within 5 px, stereo / plane |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [11672](check11672.tsv) | 256 / 286 | 119 / 121 | 135 | 0.92 / 2.13 px | 2.80 / 21.83 px | 134 / 101 |
| [11673](check11673.tsv) | 604 / 619 | 252 / 281 | 323 | 1.09 / 5.75 px | 3.69 / 22.01 px | 301 / 201 |

These tests favour local stereo over one plane on detail that could be matched. They measure 3D point prediction before display sampling. They cannot establish how a concealed area should look, certify a whole photograph or isolate the benefit of Gaussian rendering. The original [survey](../spatial_media/exposures.tsv) reports zero usable crosses on 11672. Retrying the existing robust grid fit after ordinary calibration failed gave seven marks here. Retain the weak-grid warning. The 11-mark 11673 offers a separate comparison. Neither catalog pose was changed.

## Scale and evidence

The [Lunar Sample Compendium, figure 3 for sample 15245](https://www.lpi.usra.edu/lunar/samples/atlas/compendium/15245.pdf#page=2) describes a 50 cm gnomon leg on Apollo 15. Use this nominal length from the hub to the chart foot as a trial scale. The five manually identified points per photograph are in 1100 px square coordinates. This gives a **37.5 cm camera separation**. The two other hub-to-foot lengths recover 43.9 and 50.6 cm. The first disagreement is substantial. Endpoint selection, lens assumptions and the leg attachment geometry all matter. No centimetre precision is claimed. Scaling the whole model changes no reprojection score.

The [solver](../../../../research/gaussian_splatting/genesis.py) normalizes each hash-checked scan using its own réseau grid, a 10 mm pitch and a trial 61 mm lens. Of 2,814 mutual feature matches, 2,811 supported the relative camera fit. After refinement the median epipolar error was 0.18 px. Rectify the pair and require left/right agreement of less than 1.5 px, local texture correlation above 0.44 and consistency with neighbouring disparities. The checks use the resulting 1,279,431 supported pixels before any display estimates.

The [viewer builder](../../../../research/gaussian_splatting/visit.py) samples every second row and column. It projects isotropic Gaussian footprints from fixed stereo geometry, sorts by camera depth and composites measured colour. There is no learned view synthesis. Local axes run right, down and forward from the rectified 11671 camera. Estimated depth spans 1.32–4.45 m along that axis. The camera controls deliberately allow exploration outside the baseline. Gaps and stretched edges there are informative.

| Class | Display splats | Source |
| --- | ---: | --- |
| 1 | 317,603 | Direct stereo depth and 11671 colour |
| 2 | 12,511 | Small gap, neighbouring depth and 11671 colour |
| 3 | 6,014 | Small gap, neighbouring depth and reprojected 11670 colour |
| 4 | 3,560 | Selected tripod outlines, depth from triangulated endpoints |

The original nonmatching areas remain unsupported in **Stereo only**. The display estimates require a local disparity range under 13 px in a 17 px window with over 26% support, or an explicit hardware outline. No terrain grid was used as a substitute. The generated PLY is a single local snapshot. Its NPZ sidecar preserves the rectified pixel and evidence class in vertex order.

Two builds matched byte for byte for the stereo arrays, check tables, viewer, PLY and sidecar. The JavaScript passed syntax checking. Chrome automation did not permit opening a local file, so control interaction remains unverified. The silent six-second preview is a separate CPU render of the same samples, with camera motion beyond the baseline. All 144 frames decoded.
