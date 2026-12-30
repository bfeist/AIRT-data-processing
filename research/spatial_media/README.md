# Apollo spatial media

[Gaussian splatting research](../gaussian_splatting/README.md) reconstructs the ground around the Genesis Rock from Scott’s stereo pair and tests camera movement against later photographs.

[Research tracker](TRACKER.md) · [Station 7 experiment](../../MISSION_DATA/15/catalog/spatial_media/README.md) · [Reproduce the measurements](station7.py)

**[Individual photo indicators in AiRT2](../../MISSION_DATA/15/catalog/spatial_media/placements.md)** · Camera points appear in the Lunar Surface scene at the catalog GET. A field of view adds direction and angular extent when supported. The [Apollo 15 survey](survey.md) covers 1,153 surface frames, with 1,148 estimated photo positions and 798 fields of view. At GET 145:28:41 select **Camera view** to descend to Irwin’s estimated position and compare an individual scan with the 3D terrain. [Generate the index](surface_photos.py).

**[Standalone Station 7 TV prototype](prototype/README.md)** · A parked camera pans across a fixed lunar landscape, leaving a selectable trail from a 4 min 45 s excerpt. [Return-sweep measurements](../../MISSION_DATA/15/catalog/spatial_media/README.md#long-tv-excerpt) show where the picture still slips. Precise camera locations and a convincing view from several metres away need additional evidence. The current [AiRT2 spatial TV edition](../../MISSION_DATA/15/catalog/spatial_media/tv.md) covers 108 of 122 staged cuts in part or in full. It includes the [vehicle and flag measurements](../../MISSION_DATA/15/catalog/spatial_media/object_controls.md), [ranked gaps](../../MISSION_DATA/15/catalog/spatial_media/tv_gaps_current.tsv), [return sweep](../../MISSION_DATA/15/catalog/spatial_media/tv_return.md) and [held DVD tests](../../MISSION_DATA/15/catalog/spatial_media/tv_dvd.md). Run [the session solver](tv_solve.py) only after preparing the inputs listed in the edition guide.

**[Station 7 panorama measurements](../../MISSION_DATA/15/catalog/spatial_media/panorama.md)** · We measured the calibration marks on all 22 scans and recovered six candidate directions. Using separate camera centres reduced median prediction error from 4.13° to 0.067° on 32 ground matches. The camera separations still lack absolute scale. [Reproduce the photo trial](panorama.py)

## What the viewer would see

Start in the existing 3D view above the rover. A cone shows where the TV camera is looking. Descend to its pivot. In a wide view of the valley, a sharp rectangle of TV moves across the ridges. As Houston pans away, a dimmer, time-stamped strip of the last clear landscape remains. Zooming in narrows the rectangle and adds detail within it. Unseen ground stays visibly modern LRO terrain.

At the return sweep, the live picture crosses its earlier trace. Pause and point at a patch to see when it was last observed. Click to replay that instant. Toggle Irwin’s earlier photograph of the same ridge and blink between the scan, TV and model. Show the photographer’s separate viewpoint and estimated time. A **follow camera** mode fills the viewport with the historical framing. A **look around** mode lets the viewer explore the accumulated panorama while the broadcast continues.

The distinguishing feature is the connection between a place and its observation history. A visitor could ask “when did we last see this slope?” and get the source frame. A panorama assembled later from the best views would be a separate, explicitly retrospective mode.

![Angular comparison of the same ridge in a photograph, two TV frames and the terrain model](../../MISSION_DATA/15/catalog/spatial_media/skyline.svg)

*First measurement, 29 December 2026. The grey profile comes from terrain. Coloured points are independently fitted image edges. The purple dip near 22° shows why the raw TV estimate still needs review. These are directions from an assumed station, not surveyed camera coordinates.*

## Feasibility by result

| Result | Assessment | Evidence or condition |
| --- | --- | --- |
| Place individual photos against distant terrain | Available in the local viewer | 568 wide and 230 telephoto views. The [catalog](../../MISSION_DATA/15/catalog/spatial_media/exposures.tsv) records the support for each view. |
| Recover the moving TV field of view | Promising for continuous, parked shots | A sampled sweep and return show the same ridge. Edge threshold, video crop, roll and zoom can trade off. A small error in one frame can still give a false direction. |
| Preserve a trail from the original pivot | Feasible with a reviewed track | A direction and time identify a pixel without knowing its distance. Mask moving subjects and split the history at camera relocations. |
| Locate each camera in metres | Conditional | Shifting the assumed position 20 m east barely changed the still fits. Nearby mapped features, stereo or another baseline must constrain translation. |
| Fly through a textured historical scene | Selective | Terrain can receive visible, static pixels at validated depths. A 2–5 m elevation grid cannot describe suits, a rover, small rocks or all crater lips. |
| Register every exposure or transmission automatically | Unsupported | Close-ups, black sky, blown highlights, edited inserts, orbital scenes and lost signal need other evidence or an explicit unplaced state. |

There is relevant prior work. [Scholten et al. on Apollo 17](https://doi.org/10.1029/2011JE003908) combine surface photography, orbital images and elevation models. [Apollo 11 photogrammetry](https://www.nasa.gov/wp-content/uploads/static/history/alsj/a11/a11Photogrammetry.html) shows the value of nearby landmarks. The [LPI panorama library](https://www.lpi.usra.edu/resources/apollopanoramas/) provides annotated comparisons. [Panoramic Video Textures](https://www.microsoft.com/en-us/research/publication/panoramic-video-textures/) demonstrates mosaicing from a panning camera. For AiRT, enforce historical causality and retain a source pointer for every patch. No motion synthesis or invented fill is needed.

## Which terrain to use

Run the camera solver against source-resolution elevations offline. The Three.js mesh is a separate display target. Start with the [Hadley terrain comparison and download guide](../../MISSION_DATA/15/catalog/spatial_media/terrain.md). It covers the 2024 Mons Hadley stereo model, original Apollo 15 heights and imagery, regional alternatives and confidence checks. [Source URLs and hashes](../../MISSION_DATA/15/catalog/spatial_media/terrain_sources.tsv) and the [sector experiment](hadley.py) are reusable starting points.

## Research sequence

### 1. Place individual photographs

Place each exposure independently in the existing Lunar Surface environment. Use overlap to test direction and estimate relative motion where helpful. A complete panorama is unnecessary. Start from the [photo master](../../MISSION_DATA/15/A15_photos.csv), join the scan inventory and retain the individual evidence behind any time or station. Photos with a common estimate appear together unless independent exposure times become available.

- Measure the [réseau crosses](https://www.apollojournals.org/alsj/alsj-reseau.html) on 4175 px scans. Estimate scan rotation, image centre, scale and distortion before matching. Treat the 60 mm and 500 mm series separately. Mask crosses, borders and scratches from feature matching.
- Predict a full azimuth skyline for each candidate station with the curved foreground and regional heights. Search bearing globally, then refine pitch, roll and focal length robustly. Save competing minima. Test different heights, nearby positions and wrong stations.
- Link overlapping photos using static image features, then jointly refine the camera orientations and shared lens parameters by bundle adjustment. Allow small changes of camera centre as the astronaut turned. For a clipped summit, use the visible flank and overlap. For a ground-only close-up, try a chain to a wider documented view. Leave disconnected images searchable by station.
- Reserve distinct landmark clusters and whole images before fitting. A withheld strip within a fitted image measures contour agreement only. Compare predicted and measured positions of an unused ridge notch and at least two separated landmarks. Check order against the [NASA 70 mm index](https://www.nasa.gov/wp-content/uploads/static/history/alsj/a15/a15.photidx.pdf#page=315).

### 2. Solve a short broadcast shot

Use `eva2-genesis` at **file seconds 520–540** (about GET 145:40:24–145:40:45). Review the return at 590–605 and deliberately include the poor pictures at 550–580. These intervals exercise motion, a near-hold, loss of evidence and reacquisition. Reserve other frames for validation. Find a separately confirmed zoom if this sweep is constant-focal-length.

- Identify active picture bounds, pixel aspect, field cadence, transfers, colour fringes and edits. Work in presentation time. Model different camera installations separately. The [RCA manual, p. 22 of the PDF](https://apollojournals.org/alsj/GCTA-Manual.pdf#page=22) gives a **diagonal** field of view of 54° to 9°. Use it as a prior. Measure effective crop and lens scale in the actual transfer.
- Anchor sharp keyframes to terrain and the calibrated photo network. Track static points forward and backward. Mask astronauts, cables, glare, titles and signal faults. For a parked camera test the rotation model `H = K₂ R₂ R₁ᵀ K₁⁻¹` with world-to-camera rotations. Compare a fixed lens with piecewise zoom and a tilted pan axis. Check residual parallax before assuming a fixed optical centre.
- Fit keyframes together with smooth motion inside continuous segments. Use independent absolute anchors to correct drift. Preserve pauses and reversals. Fail closed at cuts, camera moves or ambiguous tracking. Run the scan again without the return anchors and test whether the model predicts them. A moving platform needs a new position trajectory and near-field control.
- Exclude simulations, inserted stills and repeats from the primary trail. Keep those source records and classify them. Use the [approved clip mapping](../../MISSION_DATA/15/catalog/video/README.md#player-contract) for playback. Sound matches alone cannot validate exposure time.

### 3. Measure position separately

Use rover stops, crew tracks, journal calls, camera hardware and station sketches as uncertain priors. Fit an offset from the parked rover to the TV pivot. Solve the photographer’s position independently. The estimated Irwin path already uses the panorama. Reusing it as proof would count the same evidence twice.

Measure bearings to near crater rims and boulders visible in controlled orbital imagery or in stereo pairs with a known scale. Use surveyed 3D points for camera resection where available. Otherwise triangulate a local network from translated views and tie it to independent map control. Pure rotation cannot recover scale. Test held-out points at several depths and report the range of positions that fit after reoptimizing lens and pointing. Keep station-level placement if alternatives remain plausible.

### 4. Render and test the trail

Reuse the sibling AiRT2 checkout under `src/components/surface/`. The current `viewer.ts` already draws distant and foreground scenes with separate depth passes. `horizon.ts` bends the terrain and `valley.ts` manages local layers. The orbit camera adjusts terrain clearance, has a 20 m minimum distance and shifts its view. Add an independent historical projection and a pivot mode. Verify the rendered skyline against the offline calculation before diagnosing pose errors.

1. **At the pivot**, project each undistorted image ray into a spherical texture or cubemap attached to that camera centre. Keep the current video sharp on top. Save only reviewed static areas from sparse keyframes. Prefer high-resolution, clear samples with a recorded observation time. Keep moving people in the live picture. Suppress the trail where masking fails.
2. **Above the site**, show the camera, frustum and approximate footprint. For validated terrain, project each visible terrain point into the source camera with its own depth test across both terrain passes. Reject back faces, hidden surfaces, sky, uncertain foreground and unsupported pixels. Fade the directional layer when leaving its pivot. Never paste a person onto a hillside.
3. **On seek**, key the history to mission time. Restore a per-shot checkpoint at or before the target, then replay eligible keyframes up to it. Store colour, validity, source frame and observation time separately. A recent-trail mode can decay with elapsed GET. A persistent mode lasts for that parked shot. Clear on relocation. A gap may retain clearly aged history but must remove the live rectangle.
4. **During playback**, the mission clock selects the clip. Use the presented video frame’s media time to select its pose, including during buffering and rate changes. Avoid a second decoder. Confirm texture access with the media host’s CORS configuration. Faults fall back to ordinary video and the unmodified surface view.

## Evidence and acceptance

Keep the solver offline. A small, versioned sidecar should bind each record to the mission, source ID and digest, crop, pixel aspect, terrain edition, camera installation, clip and valid half-open PTS interval or still ID. Store GET and its basis separately. Include position and uncertainty, camera-to-world unit quaternion with explicit axis convention, intrinsics in corrected pixels, distortion, support masks, keyframe provenance, held-out errors, reviewer and failure reason. Follow [map.json](../../MISSION_DATA/15/catalog/surface/map.json) for east/up/south and use local true north for bearing. Convert the local tangent frame to the renderer explicitly. Check north, east, image handedness and lunar curvature.

Keep separate confidence for time, direction, position and depth. **Station only** gets a map link. **Direction verified** enables the pivot view. **Position and depth verified** enables projection from another viewpoint. A high-quality timestamp cannot promote geometry. Keep observations, rejected fits and decisions with the mission. Store large review packages under its Processing records directory.

Proposed prototype gates are design targets, subject to review on fresh data.

| Test | Decision rule |
| --- | --- |
| Still direction | On unseen controls aim for median angular error ≤0.15° and p95 ≤0.4°. Reject an unresolved competing bearing even if the contour fits. |
| TV continuity | At 640 × 480 display scale aim for median static landmark error ≤3 px and p95 ≤8 px over at least 10 s, with ≤2 px frame-to-frame jitter during a hold. Recheck after a return. Publish valid seconds over all attempted seconds. |
| Location and depth | Retain an uncertainty region. Permit displaced views only within the range where withheld near features stay within 8 display pixels and occlusion tests pass. Check sensitivity to terrain layer and observer height. |
| Interaction | Compare trail buffers after straight playback, random seeks and reverse seeks to the same GET. Require identical source IDs, no future data, no persistent astronaut copies and correct fallback at cuts. Measure p95 frame time, memory and stalls against the existing viewer. Target 30 fps on a named test machine. |
| Expansion | Repeat blind on a second Apollo 15 station and one Apollo 17 panorama. Report usable stations, TV seconds and still IDs by confidence, operator minutes per accepted minute or photo, and all failed cases. Count overlapping TV time only once for mission coverage. |

## Beyond Apollo 15

Start with 17 as a comparison against published station work, then 16 after checking its own timing and terrain. For 11, 12 and 14 build camera-specific inventories around the LM, tripod and walking stations. Check surviving signal and usable terrain first. For orbital and non-landing missions the same source, time, projection and confidence records can support spacecraft viewpoints. Those need trajectory, attitude, window geometry and an appropriate body model. Cabin views and broadcasts from Earth need their own scene or ordinary playback. No surface coverage is implied.

[TRACKER.md](TRACKER.md) is generated from the `spatial_media` area in mission issue registers by `uv run python scripts/issues.py`. Add a new mission there when work begins. Keep analysis code here and evidence under `MISSION_DATA/<mission>/catalog/spatial_media/`. The [Apollo 15 experiment](../../MISSION_DATA/15/catalog/spatial_media/README.md) is the starting baseline. No change to AiRT2, approved media or timing is required to reproduce it.
