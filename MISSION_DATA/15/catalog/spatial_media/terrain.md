# Hadley reference terrain and download guide

[Research plan](../../../../research/spatial_media/README.md) · [Station 7 inputs](README.md) · [Download manifest](terrain_sources.tsv) · [Sector test](../../../../research/spatial_media/hadley.py)

**Use a separate measurement model.** For each camera site, trace a curved horizon on native elevations, retain the coordinates and source of each winning ridge point, then check the lightweight viewer against it. Keep different terrain solutions available during camera calibration. A smaller grid spacing does not guarantee a better fit.

## What we can download

These are digital heights unless labelled as imagery. A confidence mask or a sharper overhead photograph does not add terrain samples.

| Product and source | Resolution and extent | Use at Hadley |
| --- | --- | --- |
| [LROC NAC APOLLO15](https://data.lroc.im-ldi.com/lroc/view_rdr/NAC_DTM_APOLLO15) · [PDS notes](https://pds.lroc.im-ldi.com/data/LRO-L-LROC-5-RDR-V1.0/LROLRC_2001/DATA/SDP/NAC_DTM/APOLLO15/NAC_DTM_APOLLO15_README.TXT) | 2 m posts, approximately 3.503–3.690° E, 25.592–26.536° N. Reported LOLA RMS 1.74 m across seven tracks. | Original 146 MB DTM and [0.5 m orthophoto](https://data.lroc.im-ldi.com/lroc/view_rdr_product/NAC_DTM_APOLLO15_M111571816_50CM) already local. Check crater rims, station geometry and rover tracks. Confidence encoding needs review. |
| [LROC NAC APOLLO15_2](https://data.lroc.im-ldi.com/lroc/view_rdr/NAC_DTM_APOLLO15_2) · [PDS notes](https://pds.lroc.im-ldi.com/data/LRO-L-LROC-5-RDR-V1.0/LROLRC_2001/DATA/SDP/NAC_DTM/APOLLO15_2/NAC_DTM_APOLLO15_2_README.TXT) | 5 m posts, approximately 3.293–3.840° E, 25.111–26.871° N. LOLA RMS 1.79 m across 21 tracks. | Original 127 MB DTM and 1.2 m orthophoto already local. Use the whole valid footprint beyond the 11.52 km viewer crop. |
| [LROC NAC MONSHADLEY1](https://data.lroc.im-ldi.com/lroc/view_rdr/NAC_DTM_MONSHADLEY1) · [PDS notes](https://pds.lroc.im-ldi.com/data/LRO-L-LROC-5-RDR-V1.0/LROLRC_2001/DATA/SDP/NAC_DTM/MONSHADLEY1/NAC_DTM_MONSHADLEY1_README.TXT) | 3 m posts, 3.773–4.263° E, 25.782–27.169° N. June 2024 product. Reported precision 1.28 m, LOLA RMS 2.75 m across 19 tracks. | Downloaded [249 MB heights](https://pds.lroc.im-ldi.com/data/LRO-L-LROC-5-RDR-V1.0/LROLRC_2001/DATA/SDP/NAC_DTM/MONSHADLEY1/NAC_DTM_MONSHADLEY1_E265N0040.IMG) and [62 MB confidence](https://pds.lroc.im-ldi.com/data/LRO-L-LROC-5-RDR-V1.0/LROLRC_2001/DATA/SDP/NAC_DTM/MONSHADLEY1/NAC_DTM_MONSHADLEY1_CONF.IMG). Covers the summit, outside the original local grids. Available companion orthophotos M1471423196 and M1471437226 at 0.9 and 3 m/px. |
| [JAXA Kaguya SLDEM2013](https://darts.isas.jaxa.jp/datasets/sln-l-tc-5-sldem2013-v1.0) · [west tile directory](https://data.darts.isas.jaxa.jp/pub/pds3/sln-l-tc-5-sldem2013-v1.0/lon003/data/) · [east tile directory](https://data.darts.isas.jaxa.jp/pub/pds3/sln-l-tc-5-sldem2013-v1.0/lon004/data/) | Two 1° tiles, 26–27° N and 3–5° E, 4096 samples/degree. About 7.4 m north and 6.7 m east per sample, derived in part from 10 m camera data. | Downloaded 67 MB and both labels. Test ridge gaps outside NAC stereo coverage. These two tiles begin north of Station 7. Treat their horizontal and vertical registration as unknown until compared with controls. |
| [NASA LOLA and Kaguya SLDEM2015](https://pgda.gsfc.nasa.gov/products/54) · [PDS tile format](https://ode.rsl.wustl.edu/moon/pagehelp/Content/Missions_Instruments/Lunar%20Reconnaissance%20Orbiter%20%28LRO%29/LOLA/GDR/SLDEM.htm) | 512 samples/degree, about 59 m north and 53 m east. [Native 0–45° E float tile](https://imbrium.mit.edu/DATA/SLDEM2015/TILES/FLOAT_IMG/SLDEM2015_512_00N_30N_000_045_FLOAT.IMG) is 1.416 GB. | Regional reference without viewer decimation or height quantization. Also fetch the 315–360° E tile for all-site western rays crossing 0°. [Existing manifest](../../../../scripts/horizon_sources.json) includes labels and hashes. |

The published RMS numbers describe differences with laser profiles used in registration. They do not bound the error at a particular peak or camera. Both regional models share some source data. Agreement is useful but cannot replace independent controls.

## Reproduce

From the repository root run `uv run python research/spatial_media/hadley.py --fetch` to acquire missing comparison files, or omit `--fetch` to verify and use the cache offline. The new nine-file [manifest](terrain_sources.tsv) preserves hashes of original downloaded bytes, including label line endings. The native regional tile uses the existing horizon cache and its label normalization. The two local landing-site DTMs come from [surface sources](../surface/sources.json) under `../surface/raw/`. Restore those if needed with `uv run python scripts/airt15/surface_sources.py`. The original baseline also needs the staged fine grid and 1024 px photo as described in the [experiment](README.md). There is no transfer to the website.

The command writes `ridge.tsv` and `comparison.json` under `.local/spatial/ridge/`. Allow roughly 1.8 GB for new downloads plus temporary working space. The cached files are replaceable. Keep the manifests and checked results with this catalog.

## What actually forms the skyline

From the [Station 7 trial position](README.md), trace 2,001 bearings from 10° to 60° in steps of 0.025°. Sample ground range every metre to 500 m, every 2 m to 40 km and every 30 m to 96 km. Each ray follows a great circle on a sphere of radius 1,737,400 m. Evaluate apparent elevation using radius plus height at both ends. At the summit range, treating the site as flat would omit roughly 150 m of curvature drop.

The highest sampled point in this sector lies at **33.70° bearing and 9.53° elevation, 22.79 km away**. The combined model puts that point at approximately 4.1333° E, 26.6077° N. The 3 m stereo strip covers it. Across the entire sector the winning points range from 20.55 to 33.77 km. The [ray table](ridge.tsv) records each point, enabling footprint searches instead of a blanket download around Falcon.

In this experimental combination the 3 m product supplies 294 of 2,001 winning samples, JAXA supplies 1,674 and the 5 m valley supplies 33. In the narrower 25–45° sector 175 of 801 winners use the 3 m grid. These are source selections after confidence filtering. They are neither stereo footprint percentages nor validated terrain coverage. The combined profile differs from the interpolated baseline by a median 0.023°, p95 0.046° and maximum 0.070°. The baseline uses the decoded regional payload and native valley, not a screenshot of the renderer.

## Does more detail improve registration?

[AS15-90-12208](https://apollojournals.org/alsj/a15/images15.html#12208) provides 189 fitting rays and 51 withheld central rays. Reuse its original pointing first, then allow each candidate to refit the same outer columns within ±0.5° per angle and ±20 focal pixels. Entries are median / 95th percentile absolute elevation discrepancy in degrees on the withheld columns. [Full results](comparison.json) include fitted bearing, pitch, roll and focal length in that order.

| Height source | Original pointing | After refitting |
| --- | ---: | ---: |
| Baseline payload and valley | 0.0128 / 0.0429 | 0.0128 / 0.0429 |
| Regional, native SLDEM2015 and full valley | 0.0142 / 0.0263 | 0.0120 / 0.0305 |
| Regional with JAXA outside usable valley | 0.0145 / 0.0345 | 0.0119 / 0.0301 |
| Regional with 3 m Mons Hadley | 0.0173 / 0.0553 | 0.0145 / 0.0418 |
| All sources with 3 m preferred | 0.0173 / 0.0553 | 0.0140 / 0.0438 |

**Start with native SLDEM2015 and the original valley for matching.** JAXA gives a similar result after refitting. The small difference is insufficient to choose between them. Keep the 3 m surface for summit detail and compare it independently before allowing it to displace the regional reference. The full valley extent, sampling density and source masks also change from the baseline. This one image cannot tell us which factor caused the improvement. All five median errors are well below one pixel at this scan size.

A [denser check](comparison_005.json) at 0.005° spacing (10,001 bearings, about 2 m separation at the summit) places the highest point at 33.69°, 9.5312° elevation and 22,788 m. Of these rays, 1,479 peak on the 3 m product. Refitted p95 discrepancies are 0.03055° for native regional heights, 0.02994° with JAXA and 0.04358° for the combined heights. The recommendation holds at the denser spacing. Repeat with `--step .005 --out .local/spatial/ridge005`.

## Data quality and other inputs

- **Datum and masks.** The trial uses each raster’s labelled pixel origin. Native SLDEM2015 receives the existing valley offset from [results.json](../horizon/results.json). JAXA and the new NAC model are sampled as supplied. Require all four surrounding stereo posts to have confidence 10–14 for the 3 m and 5 m overlays, except that the first kilometre retains the original valley ground for comparison. No smoothing across seams or horizontal coregistration has been applied. At a seam, switching to another height source can create a false ridge. The `grid_m` codes 3, 5, 7 and 59 refer to the combined model’s winning source. Only this model has peak coordinates in the table.
- **Observer height.** The four 5 m confidence values under the rover are 14, 13, 13 and 3. Code 3 is suspect. The original 5 m surface gives −1850.779 m and the 2 m grid −1848.936 m. The older APOLLO15 confidence file reaches 139, with 85, 84, 81 and 81 at the rover. Its [published lookup](https://pds.lroc.im-ldi.com/data/LRO-L-LROC-5-RDR-V1.0/LROLRC_2001/DATA/SDP/NAC_DTM/APOLLO15/NAC_DTM_APOLLO15_README.TXT) ends at 15. Retain the file, leave its codes unclassified and verify the encoding before weighting that grid. Neither height establishes the optical centre.
- **Independent control.** Use the [Lunar ODE LOLA point query and footprint tools](https://ode.rsl.wustl.edu/moon/tools.aspx) around the rover, grid overlaps and the actual ridge points. Start at 25.97–26.00° N, 3.65–3.68° E for the rover and 26.55–26.67° N, 4.05–4.22° E for the summit. Retain orbit IDs, times, radii, quality flags and reference frame. Find tracks excluded from the source adjustments if possible. Fit horizontal shift, vertical bias and tilt on well-supported slopes, then test disjoint tracks and ridges. Laser profiles are sparse at this latitude.
- **Terrain texture and geometry.** Use the existing NAC orthophotos, [controlled low-Sun mosaic](https://data.lroc.im-ldi.com/lroc/view_rdr/NAC_ROI_APOLLO15LOB) and Mons Hadley orthophotos to identify persistent features. Seek other illumination angles for ambiguous craters. For appearance matching, render relief using the historical Sun direction and a consistent lunar frame. Avoid using baked orbital shadows as permanent landmarks. If holes matter, search [Lunar ODE](https://ode.rsl.wustl.edu/moon/index.aspx) for additional overlapping calibrated NAC images and their pointing and ephemeris kernels before attempting new stereo reconstruction.
- **Ground cameras.** For metre-scale placement, collect the best uncropped scans, calibration marks, stereo pairs, rover mount measurements, sketch maps, scan-line/crop calibration and any surviving pan, tilt or zoom command logs. Compare actual picture motion with commanded motion. These are independent requirements even with a perfect skyline.

## Rendering handoff

For the offline reference, retain a floating-point local tangent frame, physical vertical scale and the winning range plus source for each ray. Use a denser angular pass at narrow zoom. A profile alone only describes the silhouette. For low-altitude rendering, build a curved, depth-tested multiresolution mesh retaining the ridge crests, near ridges and intervening slopes. Compare edge positions and visibility in the final camera projection at several heights and offsets. Keep source imagery, confidence and uncertainty separate from geometry. Ship only the tiles or profiles the viewer needs. Preserve the existing staged scene until those comparisons pass.
