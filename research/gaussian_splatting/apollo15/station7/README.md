# Station 7 · Can more photographs widen the scene?

**[Explore the rover cloud](../../../../.local/gaussian_splatting/spur/Spur.html)** · [Eleven-view reconstruction](rover/README.md).

**[Whole-station survey](survey/README.md)** · 69 photographs, 22 panorama exposures, 12 local 3D models and 1,013 positioned television frames. [Open the offline viewer](../../../../.local/gaussian_splatting/station-wide/Station7.html).

[Research plan](../../README.md) · [Two-camera experiment](../genesis.md) · [Review register](../../TRACKER.md)

**Five Scott exposures support a common local solution around the Genesis Rock.** The greatest distance between estimated camera centres grows from 0.38 to 0.71 m. The extra distance includes forward and vertical movement. It is not a radius within which every view is supported. The two Irwin pictures could extend that baseline by metres, but we cannot yet tie them to the terrain reliably.

## First LichtFeld trial

[Open the five-view FastGS comparison](FastGS.html) · [Build, measurements and limitations](fastgs.md). The source-built CUDA rasterizer produced a 346,523-splat comparison with the original pair.

Open the generated folder `.local/gaussian_splatting/station7/datasets/Genesis-static` as a COLMAP dataset. The portable copy is `.local/gaussian_splatting/station7/Genesis-static.zip`. It contains the five normalized photographs, matching masks and a binary sparse model. Use **Ignore** for masks, with black excluded. Confirm the excluded area in the overlay against the sheet below before training. Preserve the original two-camera viewer for comparison.

![Scott photographs 11670 through 11674 in order. Dark blue hides rejected pixels.](genesis_masks.jpg)

The first two pictures show the site before collection. The three later ones add detail away from the changed pedestal. The dark regions exclude cross marks, margins, intensity extremes and conservative areas around activity in the later frames. The masks are a first pass. Check shadows and tracks at their edges. They were applied to observations and training images after solving the cameras. The underlying calibration can still reflect changes in the site. This is a retrospective test of static surroundings. No later pixels belong in a live before-collection view.

* 4,791 sparse points before the activity masks, 4,327 after. Of those retained, 2,841 have both original views, 1,083 have one and 403 have neither. Three or more views support 1,063. Mean in-fit reprojection error is 0.330 px at 1440 square. This measures calibration. See the [reserved appearance test](fastgs.md#what-the-extra-photographs-buy) for the trained comparison.
* The local frame adopts the [existing gnomon scale](../genesis.md#scale-and-evidence) and the rectified 11671 axes. The original leg-length discrepancy remains. [Centres and controls](controls.json) use estimated metres. The other models use arbitrary units, each with its own origin.
* The [v0.5.5 documentation](https://github.com/MrNeRF/LichtFeld-Studio/blob/v0.5.5/README.md) describes importing COLMAP and editing existing PLY files. The [release notes](https://github.com/MrNeRF/LichtFeld-Studio/releases/tag/v0.5.5) describe SLAM for captures and animated reconstruction for synchronized views. These film exposures are asynchronous. The fixed local model is the appropriate first test. The local experiment uses the v0.3.0 rasterizer through a Python interface. COLMAP reloaded the binary exports and the ZIP contents were verified.

## What connects

The [scan inventory](scans.tsv) joins the [exposure register](../../../../MISSION_DATA/15/catalog/spatial_media/exposures.tsv) for GET 145:25 to 146:10 to hash-checked 4175 scans. This includes Scott 11662–94 and Irwin 12201–36. Reuse each scan’s measured réseau transform, including the seven-mark retry for 11672. Use a trial 61 mm lens on a shared normalized film plane. Use the [photo master](../../../../MISSION_DATA/15/A15_photos.csv) for captions and timing estimates and [SP-4029, Apollo 15 timeline, pp. 204–209](https://www.nasa.gov/wp-content/uploads/2023/04/sp-4029.pdf) for chronology.

The [all-pairs survey](pairs.tsv) covers 2,346 pairs. COLMAP retained nonzero geometric inlier counts on 124, of which 94 reached 30. No Scott–Irwin pair survived out of 1,188 tested. Zero here means no retained geometry under this configuration. It does not rule out common subject matter.

[Thirteen solutions](models.tsv) contain 52 distinct photographs. One frame, 12206, occurs twice. The three-view 12204–06 solution has only eight points, so we kept its [poses](poses.tsv) for review and skipped its training export. The [12 export folders](datasets.tsv) include 50 distinct images. Only Genesis has activity masks. Folders named `review-*` still contain uncontrolled shadows, people, moved equipment, exposure defects or weak baselines. The six views 12212–17 form the largest group. Their panorama geometry needs an independent scale check.

**Unregistered** · 11685, 11694, 12201–03, 12210–11 and 12223–32. A second run enhanced local contrast on 12223–32 for matching only. None of its [45 comparisons](contrast.tsv) produced a registered group. The original scans are intact.

## A possible bridge between photographers

In 12227 and 12228, the gnomon gives a strong visual clue. The [16 automatic correspondences](irwin.tsv) include repeated locations, the suit, moving shadows and the gnomon shaft. An independent pose trial uses five manually identified instrument points from the original reconstruction. A pick on the bright rock was held out. The four-centre solution is tentative.

| Irwin frame | Fitted hardware RMS | Bright sample error | Estimated centre in 11671 coordinates |
| --- | ---: | ---: | --- |
| 12227 | 5.17 px | 8.14 px | −3.40, −0.02, −0.09 m |
| 12228 | 2.22 px | 0.72 px | −4.44, 1.16, −1.47 m |

A single check on a small bright patch is insufficient to accept the new poses. Seek separate ground features at different ranges and test the three feet under more than one assignment. The [24 matches between 11670 and 11676](tripod.tsv) also cluster around the gnomon. The crew moved it between sampling sites. A forced join there would put different pieces of ground on top of each other.

## Reproduce

Run from the repository root with the staged scans and the existing [survey cache](../../../spatial_media/scan_survey.py). The optional dependency is isolated to the commands. Use a fresh output path for a new reconstruction. Model numbers can change with matching order.

```powershell
uv run --with pycolmap==4.2.1 python research/gaussian_splatting/station7_colmap.py --out .local/station7-new prepare match solve contrast
uv run --with pycolmap==4.2.1 python research/gaussian_splatting/overlap.py --out .local/station7-new --export
uv run --with pycolmap==4.2.1 python research/gaussian_splatting/overlap.py --out .local/station7-new/contrast
```

The last command reports the negative control. Its `pairs.tsv` is archived here as `contrast.tsv`. The [solver](../../station7_colmap.py) uses CPU SIFT and exhaustive matching. The [exporter](../../overlap.py) checks model integrity, dimensions and retained Genesis point projections. 11674 was reserved for an appearance check before the final fit. Independent pose validation still needs a separate camera.
