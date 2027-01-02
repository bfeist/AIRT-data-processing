# Apollo 15 · Surface operations in 3D over mission time

**[Move around the rover in 3D](../../.local/gaussian_splatting/spur/Spur.html)** · [Camera pass](../../.local/gaussian_splatting/spur/Spur.mp4) · [Evidence and scale check](apollo15/station7/rover/README.md). The opening scene uses a single Gaussian cloud from 11 overlapping frames.

**[Explore Station 7](../../.local/gaussian_splatting/station-wide/Station7.html)** · [Whole-station results and reproduction](apollo15/station7/survey/README.md) · [Preview all 12 sites](apollo15/station7/survey/sites.jpg). The offline viewer includes the full panorama, local camera motion and the positioned TV timeline.

[Open the local viewer](apollo15/Genesis.html) · [Close-range measurements](apollo15/genesis.md) · [Research tracker](TRACKER.md) · [Camera and timing research](../spatial_media/README.md)

**Can you step beside Scott and look down at the Genesis Rock before collection?** Our main experiment is the few metres of ground at the crew’s feet. The original cameras moved between frames. That motion lets us measure relief in the film itself. LRO provides wider geographic context. Local stereo supplies the rock, bootprints and sampling hardware.

![The Genesis Rock and gnomon from a point between Scott’s two cameras](apollo15/preview.jpg)

Open **Genesis.html** offline. Drag sideways and up or down, scroll closer, then Shift-drag to aim. Select **11671** and **11670** to compare positions with the same target. Switch on **Stereo only** to see what depends on estimates. The dark blue gaps grow as the view moves beyond the original pair. Compare the four historical scans using their time buttons. The model represents the site before collection.

## Moving between nearby observations

[Compare the five-view FastGS model with the original pair](apollo15/station7/FastGS.html) · [Local CUDA build, API and measurements](apollo15/station7/fastgs.md). Select **Evidence** for the 6,835 additional green points. The five-view reconstruction mixes times. Use **Original** for the before-collection scene.

**[LichtFeld and the 69-photo Station 7 survey](apollo15/station7/README.md)** · Five Scott positions now share a masked COLMAP training dataset. The widest camera separation is about 71 cm. The survey found 12 candidate groups for separate review. Irwin’s two wider Genesis views remain tentative. The interactive viewer above still uses the original pair.

Use the three-dimensional patch around each documented sampling stop as the unit of reconstruction. Test the opposite side of the Genesis site in Irwin’s 12227–28 pair against the same gnomon and stable ground. Keep the two crews’ camera solutions separate until their projections agree on unused detail. Build a separate after-sampling patch only where the photographs support it. Use TV for events and moving subjects when its camera actually sees the site. At the time of the Genesis discovery it was aimed elsewhere.

For a mission-time viewer, enter from the tracked rover or crew location with the local registration uncertainty shown. Move freely inside supported views. Display a coverage boundary at the edge. Let users open the contributing picture or move back to its original camera. Keep sampling events and moving people out of the persistent terrain. Only expose an earlier time state with data available at that time. This prototype has one stereo state and four individual photographs.

## Earlier distance experiment

![Mons Hadley from the trial camera and a displaced camera, before and after historical observations](apollo15/comparison.jpg)

The first experiment follows a ridge visible in two of Irwin’s photographs and two rover TV frames. At the camera the simple panorama predicts almost the same picture. The case for splats is what happens when the viewer moves. The right column shows the far slope remaining blue where the historical cameras never saw it. A seam, a partial cross and a circular gap reveal where the source or the mask changes. The virtual views are diagnostics.

### Distant reference sequence

At Station 7, scrub back to GET 145:28:37. Show the relief available to the experiment. Step through 145:28:38 and 145:28:41 as Irwin turns. Select the slope to open the contributing scan with the original pixel marked. Advance to the rover pan at 145:40:34.503, then its return at 145:41:39.606. Blink the incoming TV against the earlier photograph. Pause, move off the optical axis and see the limit of observed ground. Rewind before the pan and its colour disappears. These four times are the pilot sample set. Continuous playback, selection and navigation are proposed viewer behaviour.

Closer to the crew, a visitor should be able to follow the rover’s **actual camera framing** while seeing the surrounding landscape. As a person crosses the view, keep them in the live picture. Where independent evidence supports a position, add a time-limited marker and uncertainty region that links back to the frame. A turn of the camera must never leave a second astronaut on the hillside.

| Scene layer | Evidence and clock | Behaviour at an uncertain location or time |
| --- | --- | --- |
| Modern relief | LROC stereo, LOLA/Kaguya regional heights and source masks, in lunar coordinates | Retain a distinct relief colour and expose the grid used. Modern orbital shadows and tracks cannot establish when a 1971 change occurred. |
| Historical terrain appearance | Static pixels, camera, source time and visibility at each splat | Select the latest qualifying observation at or before GET. Allow source comparison. A separately labelled retrospective view could use later observations from the same site. |
| Activity | Timed photos, original TV, crew and rover fixes, transcript and sample events | Show the original frame at its own pose. Clip moving subjects, shadows, glare and damaged fields out of persistent terrain. Keep estimated walks and pauses labelled. |
| Persistent changes | Repeated observations of tracks, moved equipment, digging or deployment | Store before and after evidence separately. Bound changes between last absence and first presence. Leave the interval uncertain unless an event fixes it. |

Use mission GET as the common query. Keep raw presentation timestamps and estimated exposure times. The latest observation can remain in a dated history layer through a gap. The live layer must drop out immediately when unsupported. Upstream camera estimates can use later observations for calibration. The time restriction applies to the displayed historical pixels.

## What to compare

1. **Camera pivot.** Use the existing [spatial TV](../../MISSION_DATA/15/catalog/spatial_media/tv.md) and a rotation-only panorama as controls. A stationary pan can establish direction and a colour history. It supplies no useful stereo baseline by itself.
2. **Measured relief.** Compare a depth-tested textured mesh and fixed Gaussians on identical terrain, poses and masks. The [LROC Mons Hadley stereo product](https://data.lroc.im-ldi.com/lroc/view_rdr/NAC_DTM_MONSHADLEY1) and [SLDEM2015](https://pgda.gsfc.nasa.gov/products/54) supply the first tile. Preserve lunar curvature and the existing horizon outside it. Test exposure matching on overlap separately so it cannot conceal geometric errors.
3. **Local stereo.** Fit static foreground features across translated Hasselblad centres. Anchor the scale to independently identified vehicle, equipment or surveyed features. The [three-photo trial](../../MISSION_DATA/15/catalog/spatial_media/panorama.md) establishes relative motion. The [ground test](apollo15/foreground.tsv) shows how strongly the metric result depends on the chosen surface.
4. **Learned splats.** Start with appearance-only fitting on frozen geometry. Compare oriented surface elements from [Huang et al.](https://surfsplatting.github.io/) and optimised anisotropic volumes from [Kerbl et al.](https://repo-sam.inria.fr/fungraph/3d-gaussian-splatting/). Only relax centres and scales where separate viewpoints constrain them. [Sparse-view depth regularisation](https://ieeexplore.ieee.org/abstract/document/10655559) motivates a controlled comparison. Learned depth cannot serve as independent lunar survey evidence. Keep a source list and fitting time range with any learned model. A model trained on later imagery belongs in retrospective mode unless earlier checkpoints have been isolated.

## Decision for an AiRT2 trial

Use a translated, unused view to decide. Hold out a complete camera centre, a later sweep and a second station before fitting. Station 6 has [gnomon and rock controls](../../MISSION_DATA/15/catalog/spatial_media/tv_landmarks.tsv). Compare the same visible pixels and report excluded area, angular errors, landmark median and p95, contrast agreement, ghost pixels and failure cases by distance. Include a repeated-seek test, original-source lookup and an unsupported interval. Measure tile bytes, peak memory and frame time on the intended desktop and mobile devices.

Advance a local patch only if translation improves over the panorama on unused landmarks, the mesh comparison shows a benefit at a measured cost, and occlusion and time checks pass. Keep the existing camera view for unsupported ground. The [research tracker](TRACKER.md) owns scope and acceptance. This is an offline research project. No app, timing or media publication is included.

## Run locally

Build the [close-range scene](genesis.py) and [offline viewer](visit.py) from the four staged 4175 scans. Output goes to `.local/gaussian_splatting/genesis/`. The optional silent movie follows a virtual camera around the before-sampling state.

```powershell
uv run python research/gaussian_splatting/genesis.py
uv run python research/gaussian_splatting/visit.py --movie
uv run python -m pytest -q tests/test_genesis.py
```

### Distant tile

Use the repository environment. Restore the [terrain cache](../../MISSION_DATA/15/catalog/spatial_media/terrain.md#reproduce), the two 4175 scans and approved `eva2-genesis.mp4` as described in the [pilot record](apollo15/README.md). Read the audited TV index in the sibling AiRT2 checkout or pass `--index PATH`.

```powershell
uv run python research/gaussian_splatting/hadley_scene.py --export 524435
uv run python research/gaussian_splatting/foreground.py
uv run python -m pytest -q tests/test_hadley_splats.py tests/test_issues.py tests/test_surface_tv.py
```

The CPU renderer writes to `.local/gaussian_splatting/` by default. The optional export is a static degree-zero Gaussian PLY at the requested GET in seconds. Its matching NPZ maps each vertex to a source pixel and terrain product. Run again with a different GET to examine a different state. Each PLY contains just one instant.
