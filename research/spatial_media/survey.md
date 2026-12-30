# Apollo 15 photo survey

[Results, sources and limits](../../MISSION_DATA/15/catalog/spatial_media/placements.md) · [Frame catalog](../../MISSION_DATA/15/catalog/spatial_media/exposures.tsv) · [Tracker](TRACKER.md)

## Reproduce the viewer index

Run from the processing repository with the matching AiRT2 checkout alongside it. The shipped directions, rover solution, master, route fixes and assignment ranges suffice. The builder checks that the crew file in the app agrees byte for byte and that each surface GET matches Photography. Review any discrepancies before replacing the two generated outputs.

```powershell
uv run python scripts/airt15/photos.py --include-estimates --check
uv run python research/spatial_media/surface_photos.py
Get-FileHash .local/spatial/photos/surfacePhotos.json, ../AiRT2/public/15/indexes/surfacePhotos.json
Get-FileHash .local/spatial/photos/unplaced.tsv, MISSION_DATA/15/catalog/spatial_media/unplaced.tsv
uv run python -m pytest -q tests/test_spatial_media.py tests/test_surface_catalog.py scripts/airt15/test_photos.py
```

## Review times and locations

Order exposures within their own magazine, including suffixes. For an unlocated run record the preceding and following located frames even across a handover. Film order supplies relative constraints. Anchor seconds separately from the audio, visible crew actions and shutter opportunities. The GET on a journal link can denote a whole conversation. A route point derived from the same photograph offers no independent check. A skyline helps distinguish stations or a turn within a sequence. It cannot date an isolated exposure at a stationary camera.

[Sequences](../../MISSION_DATA/15/catalog/spatial_media/sequences.tsv) give working windows and the reason for each decision. [Timing](../../MISSION_DATA/15/catalog/spatial_media/timing.tsv) retains each previous and chosen estimate. Spread unobserved shots in film order between the chosen anchors when a sweep has a known start and end. Preserve a shared time where the group itself is uncertain, as for 11867–71. Review metadata changes with the [flight timing guide](../../MISSION_DATA/15/A15_photos.md). Rebuild the Photography preview before generating the surface index.

Use the staged media in N:/Projects/Apollo/media.apolloinrealtime.org/A15. The following commands make disposable contact sheets under .local/spatial/tv. Parameters are start GET, seconds per sample, number of samples, columns and width per tile. The helper checks each staged D-series clip against the catalog hash and clock, converts GET to file time through rate and offset and checks decoded presentation time. Black cells can indicate missing coverage or an excluded clip. A sampled stance still leaves uncertainty about the moment of exposure.

```powershell
uv run python research/spatial_media/tv_checks.py 123:16:10 4 20 5 210
uv run python research/spatial_media/tv_checks.py 123:17:01 1 8 4 330
uv run python research/spatial_media/tv_checks.py 148:02:20 4 20 5 185
uv run python research/spatial_media/tv_checks.py 148:02:30 2 16 4 240
uv run python research/spatial_media/tv_checks.py 163:59:01 7 32 6 184
uv run python research/spatial_media/tv_checks.py 163:59:13 2 20 5 205
uv run python research/spatial_media/tv_checks.py 164:12:45 13 40 6 185
uv run python research/spatial_media/tv_checks.py 164:20:56 3 28 5 213
uv run python research/spatial_media/tv_checks.py 164:21:45 2 33 5 208
uv run python research/spatial_media/tv_checks.py 164:21:47 1 14 4 278
uv run python research/spatial_media/tv_checks.py 164:22:00 1 20 5 200
uv run python research/spatial_media/tv_checks.py 164:22:47 1 40 7 168
uv run python research/spatial_media/tv_checks.py 164:23:23 0.6 20 5 215
uv run python research/spatial_media/tv_checks.py 164:23:25 2 24 6 177
uv run python research/spatial_media/tv_checks.py 164:24:45 7 20 5 200
uv run python research/spatial_media/tv_checks.py 164:26:04 2 28 7 205
```

## Refit the directions

Use PowerShell 7 with the staged full scans and [terrain](../../MISSION_DATA/15/catalog/spatial_media/terrain.md). Start from the reviewed rover_fix.json and Station 7 panorama.json. The scan and skyline caches in .local/spatial/survey reuse existing files. Use a fresh cache after a media or terrain change. Review, rover, position and ground scripts update the mission evidence. Recheck angular solutions after changing an observer.

```powershell
uv run python research/spatial_media/scan_survey.py
uv run python research/spatial_media/sky_survey.py
uv run python research/spatial_media/fit_survey.py > .local/spatial/precise.jsonl
uv run python research/spatial_media/overlap_survey.py > .local/spatial/ties.jsonl
uv run python research/spatial_media/telephoto_survey.py > .local/spatial/tele.jsonl
uv run python research/spatial_media/telephoto_ties.py > .local/spatial/tele_ties.jsonl
uv run python research/spatial_media/horizon_survey.py > .local/spatial/horizons.jsonl
uv run python research/spatial_media/review_survey.py --rebuild-links
uv run python research/spatial_media/rover_fix.py
uv run python research/spatial_media/review_survey.py
uv run python research/spatial_media/check_sweep.py
uv run python research/spatial_media/position_survey.py
uv run python research/spatial_media/ground_survey.py
```

1. Normalize each scan to 4000 × 4000. Fit an affine film transform using the réseau marks. Require at least eight usable crosses and RMS below 1.6 normalized pixels for the main search. Measure upper edges in a 1000 × 1000 copy with two thresholds and a gradient detector.
2. Reserve every fourth accepted edge sample. Start at each integer bearing, estimate pitch and roll, then refine up to four separated candidates against the nearby terrain profile. [Trials](../../MISSION_DATA/15/catalog/spatial_media/trials.jsonl) retain competing minima and failures. A held-out strip still shares terrain and optical errors with the fit.
3. The 276 direct wide-angle fits require at least 78 samples, a clipped mean error below 0.085°, held-out median below 0.075° and 85th percentile below 0.16°. Reject ambiguous alternatives. For two additional frames (12199 and 12200), run the upper-edge search in `review_survey.py` on the cached scans. Require all three brightness cuts (75, 95, 115) to pass the same checks with bearings within 0.1° of the middle fit. Retain the original search and all three trials. Another 13 use documented sweep sectors and contour agreement. Six retain the earlier Station 7 calibration.
4. Mask crosses and borders before matching overlapping scans. Test the rotation on withheld features. In the initial pass allow at most two transfers on wide frames and four for telephoto. For the 500 mm lens require a documented sector and a matching neighbour before accepting a direction as an anchor. There are 42 such anchors and 32 transfers.
5. [Trace local contrast](horizon_survey.py) on the full catalog. If fewer than eight crosses fit, the scan stage retries with an affine consensus before repeating the grid quality check. This recovers 65 grids. Check edges of either polarity against smooth sky. Penalize roughness above the candidate and find the strongest continuous path with a slope limit and a penalty for vertical movement. Mask cross centres and bridge gaps without scoring missing columns. Retry the search from row 12 as well as row 42. Reject traces with median row below 32 to exclude film borders. Record counts even for uncalibrated and disputed frames. There are 94 new wide views classified by local contrast.
6. For a short or ambiguous arc, try the rotation from an overlapping image as a starting point. Restrict the skyline refit to one degree on each axis. Reserve every fourth point, require a median below 0.045° and p85 below 0.1°, and reject fits pinned to the search limits. Three Station 7 frames use this method. The 30 other wide transfers rely on shared features alone.
7. For remaining wide arcs, sample separated column pairs to estimate pitch and roll at half-degree bearing steps. Refine with Cauchy loss. Require at least 75 samples, 16 mm of held-out inlier span and 61% support within 0.105° on both partitions. The median on held-out inliers must be below 0.022°. Require a mean training error clipped at 0.105° below 0.055° and a margin over 0.012° against alternatives more than 4° away. This adds 38 partial ridges. Propagate supported rotations again, preserving the depth limit.
8. [Check the Station 7 turn](check_sweep.py) at common azimuths, including the seam across the end of the roll sequence. Compare the original track point and nearby terrain fits. Record a higher resolution feature comparison where the skyline leaves the frame.
9. Refit rotation at different observer positions for eight groups. Check the rover scale against the adjacent frame. For the disputed close-ups, search all other 60 mm views within 200 m of Falcon. The ground table lists comparisons with at least five mutual matches and a computed homography. Keep the disputed group off the map until independent evidence ties it to a place.


## Check every scan for a horizon

The first review command above rebuilds the overlap caches. The second reuses them. Run with `--rebuild-links` again when scans, grids, targets, controls or the visual inventory change. The original scans stay in the staged media tree. No network upload is involved.

1. Run the local contrast path search on all scans. In `sky_audit.py`, flag a dark span with supporting edges, a smooth graded sky above an edge or a coherent path spanning at least 120 pixels with at least 30 measured columns. The last test catches glare. Retain the three diagnostics even on rejected frames.
2. Inspect contact sheets and enlarged top borders independently of bearing. Record visible, possible and absent skylines as `yes`, `possible` and `no` in [sky_review.tsv](../../MISSION_DATA/15/catalog/spatial_media/sky_review.tsv). Review every changed hash. Check ambiguous dark patches against the wider landscape. The review fails if a positive or possible case has no camera solution.
3. The [hatch fit](hatch_survey.py) masks hardware and solves rotations jointly across the two magazines. [Ground matches](ground_survey.py) use an essential matrix for camera translation during a pan. For planar patches, test the homography on withheld features and resolve the ground normal against the reference camera before transferring a view.
4. [Ridge fits](ridge_survey.py) combine neighbouring telephoto strips in common angular coordinates, then fit the skyline in a target sector. [Cross-lens matches](scale_survey.py) compare reduced telephotos to wide scans at similar angular resolution. Their inlier residuals are training errors. Preserve references in the trials even when an independent skyline supplies the view. Repeated terrain can link up to eight passes of the strip search within a site and session.
5. In [shadow_survey.py](shadow_survey.py), only use visually checked photographer shadows. The supplied horizontal windows distinguish the photographer from tools and companions. A distance transform finds the broad helmet below the crown. Back-project the reference crowns and use the median direction and roll as controls. Keep the initial shadow estimate in the trials when a partial skyline improves held-out projection.
