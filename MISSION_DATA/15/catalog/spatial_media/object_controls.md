# Apollo 15 vehicle and flag controls

[Photo inventory](object_survey.tsv) · [Wheels](object_wheels.json) · [Lander](object_falcon.json) · [TV flag test](object_flag.json)

These are research controls. Neither a rover fix nor a terrain bearing establishes a surveyed camera position. Preserve the fielded photo estimates. All fits use east, up and south in metres. The vertical origin is local to the rover stop or to the plane beneath the level LM model. Bearings increase clockwise from north. Pixels start at the top left of the indicated square scan or TV raster. Residuals point from the observed mark to the projection.

## Photographic evidence

I inspected 12 sheets covering all 1,153 frames, then enlarged selected views and checked captions. The inventory indexes those sheets, with both sheet and row-major cell counted from zero. It lists 113 rover and 131 LM candidates, including possible edge fragments, distant specks, fittings, windows and shadows. A dash means no candidate identified at survey resolution. It cannot exclude a tiny object. Join on ID to [exposures](exposures.tsv) for scan hashes, approximate GET, station coordinates and pointing method. Only flagged measurements have picked image coordinates. Most close-ups cannot support an independent attitude. Do not treat an equipment mention as a hub measurement.

### Rover

[Projected GLB outlines](object_wheels.jpg) use cyan. Green circles mark fit observations, amber circles mark checks and red arrows show residuals. The [wheel file](object_wheels.json) has 15 hypotheses using 18 film frames and checking 11 additional scans, plus 18 visible or inferred TV head sightings. F/B are front/back and L/R are driver left/right. The [Apollo 15 press kit](https://www.apollojournals.org/alsj/a15/A15_PressKit.pdf#page=84) gives 90-inch wheelbase, six-foot tread and 32-inch wheel diameter. The AiRT2 mesh has wheel centre spacing of 1.829 m. Allow for tire compression and use 0.39 m rolling radius. Test a narrower 1.60 m track, scale apparent heights ±5% and start the optimizer ±45° from its seed.

For each group keep the calibrated photo rotations and fit one 3D observer-to-axle-centroid vector plus heading, nose-up pitch and right-side-up roll, all angles in degrees. Use weak 9° tilt priors. Loss includes the hub or apparent tread centre and available projected tire heights. The static observer assumption is tested by separate exposures where available. Sensitivity rows store track, tire image scale, initial heading change, solved angles and axle vector. The rover fix supplies the plan origin only. Ground contacts are geometric predictions. The valley clearance test samples the source DEM at the fix, the four predicted contacts, the TV proxy and the solved photographer. Positive values are above local terrain. The grid is coarser than the wheelbase. At Station 7 front and back differ from the grid by up to 0.32 m in opposite directions and the solved photographer is only 0.58 m above the DEM. At Station 10 that value rises to 2.49 m. Reject both absolute solutions. Station 2 side has all four contacts within 0.05 m and a plausible 1.25 m eye height. TV pitch and roll use the wide-view pan-axis sinusoid evaluated along the vehicle axes. The alternative joint solution adds those estimates with 2° weights and must not be used to validate the same TV bearings.

| Site | Result and limits |
| --- | --- |
| 1 | The 227 mutual image matches between 11411 and 11412 transfer a provisional orientation to 11411. With one in three matches withheld, median disagreement is 0.55°, p95 6.14°. The right tire in 11414 misses by 59 px at width 600. Heading 217° competes with 189°. Reject for transfer. |
| 2 | Rear views 11422 and 11438 and side view 11451 give 282.90°, 281.87° and 282.88°. Right-side-down roll 8–11° agrees with about 9° from TV. Pitch differs by up to 6.5°. The adjacent 11450 and 11452 wheel predictions miss by 8–10 px at width 1000. Scott and the antenna obscure the camera in this sequence. The inferred bracket toward Irwin gives about 163° bearing and +11.5° elevation. |
| 6 and 6a | 11618 gives 199.5° and 10.5° nose up, within 1° of TV tilt along both axes. The absolute photographer correction relative to the route exceeds 9 m. At 6a the 11658–61 wheels are clipped and lack independent skyline orientation. |
| 7 | 12217–18 give 293.76° with the photographer at (915.97, 4522.97), confirming the roughly 4 m conflict with the crest solution. 12219 misses by 22 px at width 600. The independent roll discrepancy exceeds 5°. |
| 8 | EVA 2 wheel-only 12433/37 admits 227° and 287° solutions. The 11852 distant pair gives 303° but is very sensitive to diameter. Adding TV tilt gives 296° and 298° respectively. EVA 3 11062 gives 298° with 11061 and 11063 hub errors of 6 and 4 px. Its return ray to the camera that shot 11062 is 59.63°, +1.98°. Check the [TV chronology](tv.tsv) before using it. |
| 9, 9A and 10 | Nominal headings 269°, 303° and 312°. 11108 has only one axle and implies a 13 m photographer shift. 11121 carries 12–17 px slip at width 600. At 10, 11168 implies about 9 m eastward change to the photo position. |
| Falcon and final park | The last EVA 1 fix is an approximate origin for 11603. The 11866 estimate has a pitch conflict exceeding 5°. VIP 11901 suggests 262°, but 11902 misses the hubs by 14–17 px at width 800 and the head is displaced. No extrapolation across rover moves. |

### Camera mechanics

The [RCA final report](https://apollojournals.org/alsj/GCTA-Report.pdf#page=54), Figure V-9, specifies the Apollo 15 rear blind sector of 20°, approximately ±170° about forward. The later stops of −134° and +214° do not apply. The drive pans on the chassis staff and tilts the cradle about a transverse axis. Nominal elevation limits are −45° and +85°, with a 6:1 zoom. The [RCA manual](https://apollojournals.org/alsj/GCTA-Manual.pdf#page=22) specifies diagonal fields of 54° to 9°. Active transfer crop and zoom must be measured. The [press kit](https://www.nasa.gov/wp-content/uploads/static/apollo50th/pdf/A15_PressKit.pdf#page=103) separates MESA, tripod and rover and gives the camera length as 18.1 inches. Do not use vehicle offsets on the ladder or tripod.

The mesh TV proxy is 0.431 m right and 1.394 m forward from axle midpoint, 1.10 m above the road. Fitting one point to sight lines from 11062, 12218, 11618 and 11120 yields 0.296 m right, 1.431 m forward, 1.128 m above road. Omitting each sighting in turn gives 0.225–0.391 m right. This mixes apertures and housings. It misses withheld 12436 by 0.461 m and 11902 by 0.564 m. The exact axes and displacement of the optical centre during rotation remain unresolved. Return rays point back toward the photographer, not necessarily down the TV optical axis.

## Falcon and flag

[GLB overlay](object_falcon.jpg) uses the same colours. Hold the LM origin and all photo directions fixed. Jointly estimate four observer translations and three attitude angles using 13 visible gear marks in 11796, 11839, 11866 and 11818. Nominal knee K and pad joint F radial distances and heights come from the 9.4 m model. P denotes a partly hidden foot withheld from fitting. Significant errors remain at buried feet and the flag-obscured east strut. The level model scores 22.86 px per-coordinate RMS at width 800. Using [mission report chapter 7](https://apollojournals.org/alsj/a15/a15mr-7.htm) tilt with a west-facing ladder scores 21.13 px. Allowing yaw and tilt gives 6.57 px. Start with +Z ladder toward west. Apply extrinsic world rotations Z −8.448°, X +5.278°, then Y −18.095° (18.095° clockwise). Holding out each full exposure for attitude and then solving only its camera translation gives 6.72–11.04 px coordinate RMS. Yaw spans 17.64–18.57° while omitting 11796 reduces the first tilt to −3.95°. These are fitted model angles. Retain the mission report as the vehicle attitude record.

Using 11866 and 11928 rays gives flag base (3.49, 0.22, −12.06) and tip (3.29, 2.33, −11.96). Independent flag checks on 11895 and 12447 miss by 6–8 and 10–14 px at widths 1000 and 800. Each photo translation uses its own gear marks. Sparse distant controls give 11928 a 65 m range versus about 95 m in the route. The reconstructed flag depends on this scale.

[TV overlay](object_flag.jpg) tests the 11866 gear and wheel origin using the mesh camera proxy. At the frozen original TV orientations, D4T3C06 samples 29, 44 and 58 imply camera locations near (−1.4, 1.5, −11.1) from the observed pole. The photo-only proxy (−0.71, 1.49, −11.44) misses the base by 35–40 px at width 400. D4T2C21 sample 970 gives (−1.49, 1.54, −10.83). Sample 1164 extrapolates the bottom outside the image and cannot check scale. Treat picks as approximate due to blur. The pole and wheel methods share 11866, so the metre differences are consistency checks. Recheck the north gear and two independent flag views before adopting an absolute location.

## Reproduction

Use [photo survey](../../../../research/spatial_media/survey.md) caches and the [TV scan and fit](tv.md) caches. Models are the sibling AiRT2 public/15/models files. SHA-256 prefixes are 73b84063c7bf01eb for Falcon, 4b223ac5545c3400 for the rover and 47dfcbdda1e08f4f for directions.json. Run from the processing root.

```powershell
uv run python research/spatial_media/object_survey.py
uv run python research/spatial_media/object_survey.py --inventory
uv run python research/spatial_media/object_wheels.py
uv run python research/spatial_media/object_falcon.py
uv run python research/spatial_media/object_flag.py
```

The first command regenerates disposable sheets under .local/spatial/objects. Use the same script with a size, column count and frame numbers for enlarged comparisons.
