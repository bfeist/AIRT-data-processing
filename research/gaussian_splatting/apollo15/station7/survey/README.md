# Station 7 · Panorama, rover television and local 3D

[Station viewer](../../../../../.local/gaussian_splatting/station-wide/Station7.html) · [Full panorama](../../../../../.local/gaussian_splatting/station-wide/pan.jpg) · [Scene measurements](models.json) · [Source inventory](../scans.tsv) · [Build scripts](../../../README.md)

![All 22 panorama exposures projected around the compass](overview.jpg)

The updated viewer is 118 MB and opens on the [movable rover](../rover/README.md). Select **360° panorama** and drag past the rover. **3D sites** moves the camera within a local group. Scroll to approach. **Rover TV** follows the indexed direction and zoom. Use opacity to compare the earlier film behind it. **Photos** includes all 69 scans in time order and jumps to the nearest available TV sample with its time difference. **LRO ridge** identifies where TV contributed colour on measured terrain.

The panorama covers every bearing. The 12 earlier models and the new rover reconstruction support local translations. Their scales and origins differ. A shared direction, a gnomon moved by the crew or a match on a spacesuit cannot establish how the sites connect. The time sequence mixes exposures within groups. For the pre-collection state use the separate [Genesis reconstruction](../../genesis.md). No production poses or media have changed.

## How much of the station is represented?

The [existing survey](../README.md) tested all 2,346 pairs in the Station 7 window. We used its 12 exported solutions. For the mission chronology see [NASA SP-4029, Apollo 15 timeline, pp. 204–209](https://www.nasa.gov/wp-content/uploads/2023/04/sp-4029.pdf). The [exposure register](../../../../../MISSION_DATA/15/catalog/spatial_media/exposures.tsv) supplies estimated GETs. The panorama uses [Irwin’s 22 film directions](directions.json), 12201–22. Every scan is projected at its own focal length, pitch, bearing and roll and blended toward its optical axis. [Ownership](owner.png) gives the dominant exposure minus 12200 or zero for missing coverage. The 10,800 columns cover north through east and back to north. Elevation runs from +30° to −45°. Parallax can duplicate the rover wheel. See the [seam checks](../../../../../MISSION_DATA/15/catalog/spatial_media/station7_seams.tsv).

- 50 photos entered dense reconstruction. Fifteen are also panorama frames. Seven others contribute only to the panorama, giving 57 distinct mapped pictures.
- 11685, 11694 and 12223–32 remain individual sources. See the [failed contrast trial](../contrast.tsv) and [Irwin pose hypotheses](../controls.json). The weak eight-point 12204–06 group remains in the panorama, with 12206 also used in a stronger group.
- 3,158,858 candidate Gaussians were fitted across the 12 groups. This total counts overlapping ground in more than one model. The strongest coverage is around the sampling stops. Blue holes include shadows, crosses and places without sufficient matches.

![Translated FastGS renders of all twelve groups](sites.jpg)

The [stereo pass](../../../station_depth.py) uses 480-square masked images and the two best linked pairs per frame with at least 25 shared points. In each direction, search 160 inverse-depth levels based on the sparse depths, correlate local high-pass patches, require agreement within 1.4% of range and reject low parallax and isolated support. Retain a source pixel, partner frame and correlation per candidate. The training loop uses the [source-built FastGS backend](../fastgs.md) for 18 passes of degree-zero colour fitting. Depth stays fixed. Only Genesis has detailed activity masks. Conservative columns exclude obvious crew areas in 12218–20 and 12233/35/36. Changing shadows, film damage and movement remain in these research models.

For each group the [reserved trial](reserved.json) kept the strongest pair and excluded the best linked remaining frame from dense matching and training. All photos still inform the original camera solution and sparse depth bounds. Compare mean absolute 8-bit RGB error before and after fitting where alpha reaches 0.98. Nine trials improved. 11686 and 12216 worsened, and 12218 had zero comparable pixels. The [19 additional leave-one-out checks](retry.json) across four weaker groups confirmed the zero, improved for 12219–22, and found only 3,522–4,841 comparable pixels each in 12233–36. That last cloud has a wide depth spread and should not guide navigation. These are appearance checks at known poses.

## What TV contributes

The [TV sampler](../../../station_tv.py) checks the [approved edits](../../../../../MISSION_DATA/15/catalog/video/web.tsv), [audited index](../../../../../MISSION_DATA/15/catalog/spatial_media/tv_audit.json) and [clip rates](../../../../../MISSION_DATA/15/catalog/spatial_media/tv_trials.jsonl). Five clips share the Station 7 camera position. We sampled at roughly two file seconds within each of 26 runs. The [1,013 records](timed.json) preserve clip, decoded PTS, time base, GET, orientation, focal length and pose flags. Both surrounding samples have ridge support for 115 frames. The rest depend at least partly on estimates. Gaps are skipped. The panorama and TV centres differ by about eight metres in the index, and both are tentative. The opacity comparison aligns directions only.

[Angular overlap](overlap.json) counts half-degree grid samples in the displayed band, including sky, equipment and crew. Of 60,187 TV samples on this grid, 8,503 fall outside film coverage. The 122 reciprocal patch candidates across 94 frames use the panorama projected into each 640 × 480 TV view. Entries give dominant film ID, projected film x/y, TV x/y and correlation. They do not establish depth.

![Nearest TV samples for Irwin’s 12223–32, including two views with the crew](near.jpg)

[Near-time comparisons](near.json) search up to 12 TV frames within ±12 seconds per exposure using contrast normalization and reciprocal RootSIFT matches. Of 69 photographs, 45 have nearby indexed frames. The panorama precedes the first available TV sample and 12235–36 follow the last. Across 524 comparisons the maximum was six tentative correspondences, insufficient here for a reliable 3D tie. The nearest frames to 12227–28 face away from the sampling area. 12229–30 show the crew in TV but require independent ground controls. Times and pose flags remain unchanged.

![Film in pale grey, added TV in amber and modern relief in dark blue](sources.jpg)

We applied the [existing terrain method](../../README.md) to 12208–09 and 12 anchored TV frames, indices 239–250. The [ridge model](ridge.json) keeps film on 408,092 of 410,691 visible centres and takes median TV colour where at least three accepted observations fill a hole. Most of the 1,295 additions lie under a masked film cross. The [display](ridge.jpg) offsets TV RGB by the median shared difference. The raw median is preserved separately. Six return frames provided over 100 checks each on the additions, with brightness correlations from 0.67 to 0.86. They share the same pivot and calibration assumptions. The TV provides additional texture and history here. It cannot independently measure the shape of the ground at the crew’s feet.

## Reproduce

Restore [the COLMAP datasets](../README.md#reproduce), [FastGS](../fastgs.md#local-build-and-reproduction), [terrain and scans](../../README.md), staged approved videos and the audited AiRT2 surfaceTv.json. Use the existing normalized station images and masks. Run at the repository root.

```powershell
uv run --with pycolmap==4.2.1 python research/gaussian_splatting/station_depth.py
uv run --with pycolmap==4.2.1 python research/gaussian_splatting/station_depth.py --reserve
uv run --with pycolmap==4.2.1 python research/gaussian_splatting/station_depth.py --retry
uv run python research/gaussian_splatting/station_pan.py
uv run python research/gaussian_splatting/station_tv.py
uv run python research/gaussian_splatting/tv_overlap.py
uv run python research/gaussian_splatting/station_near.py
uv run python research/gaussian_splatting/station_ridge.py
uv run --with pycolmap==4.2.1 python research/gaussian_splatting/spur.py
uv run --with pycolmap==4.2.1 python research/gaussian_splatting/spur_cloud.py
uv run python research/gaussian_splatting/spur_pack.py
uv run python research/gaussian_splatting/station_visit.py
uv run --with pycolmap==4.2.1 python research/gaussian_splatting/station_preview.py
uv run python -m pytest -q tests/test_station_survey.py
```

The original panorama-first edition stays in the first archive. See the [rover edition](../rover/README.md) for the updated viewer. The [55-file archive manifest](archive.sha256) covers the verified copy at `N:/Projects/Apollo/Mission Data/Apollo 15/Processing records/Gaussian splatting/Station 7 survey 01/`. The output is under `.local/gaussian_splatting/station-wide/`. A numbered PLY uses its own anchor camera coordinates scaled by median sparse depth. The matching NPZ contains poses in frame order, sigma, trained RGB and observation rows with XYZ, partner number, initial RGB, source number, pixel x/y, source depth and correlation. Each numbered JSON records training metrics as eligible pixels, compared pixels and mean error. GPU sums can vary slightly. The viewer uses a compact CPU rendering approximation. All packed centres and colours were compared to the training outputs, all embedded images decoded, and JavaScript syntax passed. Chrome automation blocked local file URLs, leaving browser interaction unverified.
