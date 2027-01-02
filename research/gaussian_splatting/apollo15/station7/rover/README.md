# Station 7 · Move around the rover

[Open the 3D viewer](../../../../../.local/gaussian_splatting/spur/Spur.html) · [Watch the ten-second pass](../../../../../.local/gaussian_splatting/spur/Spur.mp4) · [Download the Gaussian PLY](../../../../../.local/gaussian_splatting/spur/Spur.ply) · [Station survey](../survey/README.md)

![Rover from a virtual camera displaced from Irwin’s position](start.jpg)

Drag to orbit, Shift-drag to pan and scroll to move closer. **Above** shows the shape of the patch and **Front wheel** approaches the rover. **Evidence** separates cyan stereo measurements from amber depth estimates. **Stereo only** removes the estimates. Selecting a camera centre preserves the common target rather than restoring the original framing. W and S move toward and away from the target, A and D strafe, Q and E change height. The camera pass runs once unless reduced motion is enabled.

## What the film supports

The viewer projects 1,579,431 individual 3D Gaussians at each camera position. There is no panorama under the points. [Irwin’s photos](../scans.tsv) 12212 through 12222 span estimated GET 145:28:52–145:29:29. The rover and nearby ground share a local frame. The astronaut moved during the sequence. Treat the figure as a composite. Moving past the observed side exposes holes, duplicate edges and stretched details. No TV or later crew activity is baked into the cloud. See [NASA SP-4029, Apollo 15 timeline, pp. 204–209](https://www.nasa.gov/wp-content/uploads/2023/04/sp-4029.pdf) for mission chronology.

[Camera estimates](poses.json) use the existing [film rotations](../survey/directions.json) and translation directions from the original [pair database](../pairs.tsv). 532 of 690 matches survived the two-view checks across 12217–18. Just four common tracks relate that step to 12216–17. No tracks carry scale into 12218–19. The two chains use the 0.78 m tire model from [wheel controls](../../../../../MISSION_DATA/15/catalog/spatial_media/object_controls.md) and apparent heights on 512-square normalized film. Their hub spacing is 2.392 m compared with 2.286 m in the vehicle model. This 0.106 m discrepancy and shared wheel assumptions limit scale accuracy. The frame has no verified station-wide position.

[Direct stereo](matches.jpg) supplies 755,984 points. [The cloud](cloud.json) also includes 823,447 inferred positions near depth samples. In the [fusion code](../../../spur_cloud.py), hand-marked bounds separate equipment from soil. Local plane residuals carry ground depth across small gaps. The middle of the chassis relies on interpolation between the measured ends. The original film supplies the colour even at inferred points. We kept the trial with a second tire edge in the archive, traced it to the right side of 12215 and narrowed the soil mask there. Compare [left](left.jpg) and [right](right.jpg) renders. Colour was fitted for six FastGS passes. The 3D positions stay fixed during that fit.

For a 40 cm lateral translation with fixed orientation and focal length 682 px, the projected median shifts are 91.7 px at depths 1–3.5 m and 50.1 px beyond 5 m for paired points within 1.8 m of the camera axis in east displacement. This checks parallax in the model. The held-out geometric accuracy of this assembled patch remains open.

## Build and evidence

Start with the [station preparation](../README.md#reproduce) including features.db, and the [CUDA library](../fastgs.md). Run from the repository root. The final command embeds the 3D scene in the existing station viewer and requires the other [survey outputs](../survey/README.md#reproduce).

```powershell
uv run --with pycolmap==4.2.1 python research/gaussian_splatting/spur.py
uv run --with pycolmap==4.2.1 python research/gaussian_splatting/spur_cloud.py
uv run --with pycolmap==4.2.1 python research/gaussian_splatting/spur_preview.py
uv run python research/gaussian_splatting/spur_pack.py
uv run python research/gaussian_splatting/station_visit.py
uv run python -m pytest -q tests/test_spur.py
```

The [archived files](archive.sha256) are in `N:/Projects/Apollo/Mission Data/Apollo 15/Processing records/Gaussian splatting/Spur rover 01/`. The PLY axes are east, north, up at camera 12217 with estimated metre units. The cloud.npz observations contain XYZ, input RGB, sigma, depth class (1 paired, 2 inferred), subject mask, frame, pixel x/y on the 720 grid and candidate partner. The RGB array stores fitted colour. depth.npz keeps the individual depth, correlation and partner maps. The offline viewer uses a depth-sorted Gaussian point renderer and provides a CPU fallback. We decoded all 300 frames of the native FastGS preview, checked the packed coordinates, colours, PLY and script syntax. Chrome automation blocked local URLs, so browser behaviour is unverified.
