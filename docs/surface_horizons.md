# Distant lunar terrain for Apollo 11, 15, 16 and 17

This is a local experiment. No application or staged media changes are required. Start with the plots in each catalog. They show the lander skyline at two camera heights. Compare the pale foreground outline to the teal regional outline. Where orange shows through, a 30 km cutoff misses a higher ridge.

- [Apollo 15](../MISSION_DATA/15/catalog/horizon/horizon.png) uses the 11.52 km valley square. The regional grids cross the prime meridian west of Hadley and use the adjoining 315-360 E tile. The farthest winning ridge is 102.08 km away from the western traverse. At Falcon, the regional skyline rises by more than 0.1 degrees in 77.22% of directions at 1.6 m and 89.79% at 32 m.
- [Apollo 16](../MISSION_DATA/16/catalog/horizon/horizon.png) uses the central 12 km square of the [2 m NAC stereo model](https://data.lroc.im-ldi.com/lroc/view_rdr/NAC_DTM_APOLLO16). This is a test crop containing all 4,478 rover positions.
- [Apollo 17](../MISSION_DATA/17/catalog/horizon/horizon.png) uses the valley layer. The regional grids are centered on the crop to keep the western traverse in the inner grid. This experiment uses positions only. The mission clock is still provisional.
- [Apollo 11](../MISSION_DATA/11/catalog/horizon/horizon.png) uses the detail layer. At 32 m even flat ground beyond the small existing crop fills a conspicuous gap below horizontal.

## Measured sizes and errors

The table uses decimal kB and pools all tested viewpoints and heights per mission. Angular errors are relative to the screened regional grid, not to photography.

| Site | Small kB | Small p95 / max degrees | Fine kB | Fine p95 / max degrees |
| --- | ---: | ---: | ---: | ---: |
| 15 | 97 | 0.077 / 0.227 | 443 | 0.026 / 0.102 |
| 16 | 106 | 0.052 / 0.169 | 394 | 0.019 / 0.073 |
| 17 | 113 | 0.099 / 0.515 | 508 | 0.013 / 0.064 |
| 11 | 97 | 0.047 / 0.167 | 353 | 0.007 / 0.073 |

Use the fine grid for 15, 16 and 17. The wider innermost grid on 17 reduces the worst western traverse error from 0.274 to 0.064 degrees for an additional 90 kB. For 11 start with the small grid. At a 46 degree vertical field of view on a 1080 pixel canvas, one tenth of a degree near the center spans about 2.2 pixels.

## How to use the result

Keep the existing detailed local tiles. Download the small height file first for low bandwidth, or use the fine file for closer skyline agreement. Both include distant terrain. The files are alternatives. Neither includes textures, lighting, indices or GPU buffers. The experiment measures angular errors and compressed bytes. It does not benchmark a browser or determine actual surface accuracy from photographs.

Build a separate, curved mesh for the region. Transform every vertex to a lunar body-fixed position at radius 1,737,400 m plus elevation and project onto local east, up and south axes after subtracting the origin. Apply the same curvature to the foreground and markers. Flat terrain would miss about 259 m of drop at 30 km. In AiRT2 the surface perspective camera currently ends at 30 km. Consider a separate far pass with a longer near plane, clearing depth before drawing the foreground to preserve depth precision. Stitch adjacent levels and blend the foreground edge over the overlap. Check the actual triangle mesh from moving cameras against profiles.tsv before shipping. These profiles use bilinear sampling. Use low-detail shading on the distant mesh to avoid streaming full-resolution imagery.

## Apollo 15 texture loading

The current AiRT2 surface viewer loads valley/overview (6 m imagery and 20 m elevation posts) and requests nearby valley (1.2 m) and detail (0.5 m) tiles within square windows of half-width 950 and 450 m around frame.center. At every whole GET second along the available Scott, Irwin and rover tracks and at Falcon, the viewer functions buildTracks, frameAt and nearby selected 44 valley images including the overview, plus 65 detail images. The 135 other image and elevation pairs total 37,086,269 bytes in the verified local build. This count reflects current tracks and controls, including the missing Irwin EVA 2 track. Keep all 244 images for future camera changes.

The regional heights are additional geometry. Keep the existing overview as the base inside its bounds. Shade terrain outside the valley separately. Do not stretch the overview past its footprint. The test uses the 5 m source heights throughout the valley. The viewer's overview is coarser, so the measured angular errors do not describe the live renderer. Compare rendered views with [these sightlines](../MISSION_DATA/15/catalog/horizon/profiles.tsv) after integration.

## Inputs and reproducibility

[SLDEM2015](https://imbrium.mit.edu/DATA/SLDEM2015/TILES/FLOAT_IMG/) combines LOLA with Kaguya terrain camera data. The three source images have 512 samples per degree, about 59 m north to south. Apollo 11 crosses the equator within sightline range. Use both hemispheres. [NASA landing coordinates](https://nssdc.gsfc.nasa.gov/planetary/lunar/lunar_sites.html) agree with LROC. Credit NASA/GSFC/ASU for LROC and the LOLA and SELENE teams for the regional heights.

Run `uv run python scripts/horizon.py` followed by `uv run python scripts/horizon_plot.py` from the repository root. Both accept space-separated mission numbers. Use --offline on the first command to verify cached data. Windows Arial is used for the comparison plots. Regional hashes are in scripts/horizon_sources.json, Apollo 16 data in its horizon sources.json and the Apollo 11, 15 and 17 foregrounds in their surface catalogs. If absent, recover the latter with scripts/surface_catalog.py for 11 and 17 or scripts/airt15/surface_sources.py for 15. Regional images are cached once under .local/horizon/raw. Binary outputs are in .local/horizon/<mission>/.

## Measurement and file format

Sample every quarter degree clockwise from north at the LM and geographic extremes of the traverses. Apollo 11 shares one northern and western point. The eyes are 1.6 and 32 m above the local terrain. Neither is a reconstructed exact astronaut or camera pose. Rays follow great circles to about 96 km with 1, 5 and 30 m radial steps. At Apollo 15 continue to the mesh boundary because 13 of 14,400 rays peak beyond 96 km. Elevation angles include lunar curvature. The 30 km comparison uses ground range, an approximation of the viewer cutoff. This range test applies to low viewpoints, not high orbital views.

The regional surface receives a constant vertical bias from the median overlap with the NAC grid. A 100 m transition at the foreground edge avoids a step. Check results.json for residual scatter. spikes.tsv lists isolated regional samples more than 60 m outside the range of all eight neighbors. The experimental grids use their neighbors' median. profiles.tsv retains the unscreened reference for comparison. Check the review registers before using these estimates for production. Neither source has been edited.

Each gzip file contains signed little-endian 16-bit heights in half metres. Add biasMetres after decoding. Read levels from results.json in order. For each, iterate row then column from -half through +half inclusive. Skip locations with max(abs(row), abs(column)) below inner. Multiply each offset by step, then add centerPixel to get column c and signed row r. Longitude is (c+0.5)/512 east and latitude is -(r+0.5)/512 north. Prefer the finest covering level. The outer collars duplicate some posts for stitching. Use the source coordinate transform for each layer.

profiles.tsv compares local terrain alone, the screened regional reference, the decoded fine and small grids, the unfiltered regional reference, distance to the winning screened sample, and the 30 km regional cutoff. The two error arrays in results.json give 95th percentile and maximum absolute differences in degrees per view against the screened reference. These exclude registration, projection, camera and source uncertainties.
