# What can the Apollo 15 television add to the traverse?

29 December 2026 · Experimental measurements against AiRT2 edition `6a7aad11` · [Research tracker](../../../../research/spatial_media/TRACKER.md)

**Retain the published positions. Pursue short movement and event timing studies.** The strongest new observation is a contradiction. There is nobody posing at the flag at the assigned times of AS15-92-12448–51. The strongest spatial result is relative. At Station 7 a short approach fitted through changing zoom predicts four unused boot marks with 9.55 px median error, versus 63.06 px from the current walk. The fit puts the walker below the terrain. Using it as a replacement ground track would trade a visible timing problem for a height problem.

The stationary cameras can reject some configurations, especially south of the Station 7 crest. No trial isolated a new absolute position to metre accuracy after allowing for the camera, terrain and source dependencies. Where TV suggests moving a Hasselblad site, the film itself usually supplies stronger controls. Keep the catalog, viewer and movement files unchanged. None of the coordinates below is an approved fix.

[Flag timing](reverse_clock.jpg) · [Eight flag photographs](reverse_flag.jpg) · [Walking and sampling](reverse_people.jpg) · [Reciprocal views](reverse_photo.jpg) · [ALSEP](reverse_alsep.jpg) · [Skyline changes](reverse_sky.jpg)

## What is independent?

The decisive distinction is between a new measurement in the picture and an independent location on the Moon. The former is available much more often. The following paths describe the current inputs, including earlier editorial choices.

| Evidence | How it enters the estimate | What it can check |
|---|---|---|
| [Rover](../surface/rover.tsv) and [clocks](../surface/clocks.json) | 5,098 LROC reconstructed points, including stationary holds. EVA movement zero offsets are 430871, 512576 and 588002 GET seconds. Only EVA 3 dialogue has the extra 720 s. | These are the comparison tracks. The upstream reconstruction does not document every use of film and TV. Treat them as priors with unknown correlation. |
| [Crew](../surface/README.md) | 1,025 timed source rows for Scott on all EVAs and Irwin on 1 and 3. Scott EVA 3 +12536 uses the common route vertex. AiRT2 interpolates between fixes. | No independent observation of continuous walking between fixes. A photograph placed by the walk cannot verify that walk. |
| [Irwin EVA 2](../surface/irwin_eva2.tsv) | 841 estimated points from 200 untimed paths. 39 cue rows explicitly mention TV. See paths 395/475 at Station 6, 935 and 960 for 12201–24, 1050/1055 for Genesis and bagging, 1120/1130/1140 for the rake, 1205 for 12233, 1520/1600/1620 at Station 8 and 1760/1790/1795 at the flag. | Activity and film order already supply timing, including the early 12448 assignment. Fresh boot pixels and direction of motion can test how well the timed path projects. |
| [Photo positions](exposures.tsv), [assignments](assignments.tsv) and [placement decisions](placements.md) | Of 1,153 scans, 943 follow a walk including 196 on Irwin EVA 2, 15 use the rover, 78 hatch and 72 window use Falcon. 12201–22 share a crest estimate (916,4519). 11047–64 share the 11062 wheelbase estimate tied to rover fix 6. Five disputed 11867–71 remain unplaced. | The walk class includes fixed selections for 11781–11840, Scott fix 120 for 11864–66 and grouped Irwin stops for 11872–81. Film bearings can themselves depend on a terrain profile at the assigned point. Hub separation supplies scale relative to the rover. |
| [TV associations](tv.tsv), [time changes](timing.tsv) and [sequences](sequences.tsv) | 11446–65, 11047–64, 11864–66 and 11872–81 already use TV actions or bracketing. 11867–71 are bounded by other events. 12420–38 lacked a unique TV match. The selected 12448–51 seconds come from the traverse photo records. | A simultaneous-looking turn can support order or exclude an interval. None of these is an independently timed shutter. |
| [TV survey](tv.md), [pivots](tv_pivots.tsv) and [positions code](../../../../research/spatial_media/tv_sites.py) | Two ladder and two tripod sessions are separate. Original site numbers 3–16 start from rover holds, including an explicit EVA 2 return estimate at 10. Sites 7 and 12 incorporate wheel and bracket geometry from 11618 and 11062. Sites 10/11 incorporate the flag solution from film including 11866/11928 and TV. Site 16 uses Falcon struts. See [all original and active centres](reverse_stations.tsv). | Every attached direction inherits a choice of origin, directly through terrain or through shared calibration, tracked motion and transferred landmarks. A flag, wheel or strut used in that chain cannot certify the origin. Site 8 still uses the Station 7 rover hold. The four moving or disputed sessions provide no accepted translation baseline. |
| Physical data | [LROC heights and projection](../surface/README.md), orbital object coordinates, solar ephemeris, vehicle dimensions, film reseau, measured image coordinates, SG speech and order of actions. | Each can add a constraint, conditional on identification, local surface, attitude and scale. Two copies of one transmission share the scene. Repeated looks at one rock constrain relative pointing. Pure rotation has zero stereo baseline. |

The [active audit](tv_audit.json) covers 122 cuts and 121,767 samples. Of these 10,625 have local skyline support, 91,235 estimated pointing and 19,907 no direction. Projected time is 25,459.41 s. Counting the estimated samples as independent mountain measurements would vastly overweight a few shared solutions.

## Can the rover be moved?

### Joint test across all fourteen parking sessions

For each candidate, one centre applies to the whole hold. Across all skyline-supported samples take the broadest clean contour per 8° bearing bin per cut, requiring 85 of 144 columns. Use the middle survey edge (luma threshold 53) and, at sites 3, 12 and 13, the most continuous adaptive contour. This yields 368 views, 243 candidate centres and 6,426 individual fits. Move east, west, north and south 1, 5 and 20 m, following the DEM, or change eye height by ±0.3 and ±0.6 m. Add combined height tests and the wheel solution at Spur.

The table gives the largest **95th percentile absolute change** over the tested directions at each distance with orientation frozen, in equivalent vertical pixels at 640 × 480. It measures picture sensitivity, not position error. The last column compares reserved error after refitting at the original centre and at the training winner. No reserve is available with fewer than three views.

| Site and hold | Views | 1 m | 5 m | 20 m | 0.6 m up or down | Reserved px, original → selected |
|---|---:|---:|---:|---:|---:|---:|
| 3 Falcon EVA 1 | 2 | .03 | .15 | 1.66 | .15 | — |
| 4 Station 1 | 43 | .16 | .79 | 3.27 | .36 | 1.292 → 1.249 |
| 5 Station 2 | 60 | .27 | 1.51 | 7.20 | 1.51 | 1.752 → 1.744 |
| 6 ALSEP | 29 | .15 | .92 | 2.33 | 2.47 | 1.762 → 1.745 |
| 7 Station 6 | 59 | .13 | .63 | 2.56 | .63 | 1.546 → 1.533 |
| 8 Station 7 | 34 | .46 | 39.57 | 120.94 | 11.25 | 1.230 → 1.270 |
| 9 Station 8 EVA 2 | 46 | .13 | .65 | 2.36 | 2.47 | 4.573 → 4.569 |
| 10 Falcon EVA 2 | 8 | .17 | .86 | 4.78 | 2.05 | 4.288 → .940 (see below) |
| 11 Falcon EVA 3 | 6 | .03 | .13 | .73 | .15 | 5.004 → 4.939 |
| 12 Station 8 EVA 3 | 1 | .01 | .07 | .27 | .03 | — |
| 13 Station 9 | 4 | .03 | .16 | .71 | .13 | 2.208 → 2.208 |
| 14 Station 9A | 43 | .03 | .14 | .57 | .06 | 3.355 → 3.352 |
| 15 Station 10 | 16 | .02 | .10 | .39 | .04 | 2.180 → 2.182 |
| 16 Falcon closeout | 17 | .09 | .56 | 3.32 | 1.73 | 3.786 → 3.793 |

[All grid scores](reverse_sky.tsv) · [Per-view attitude and errors](reverse_views.tsv) · [Contours](reverse_sky.jpg). Green is measured, cyan refitted at the active centre and orange refitted 20 m east or 5 m south at Spur. Coincident traces cover each other.

Refit yaw, pitch, roll and focal length separately for each view with ten damped robust steps from the registered pose. Use three of every four columns. Rank the shared centre on training columns excluding every third view. Reserve the remaining columns of those other views, fitting their nuisance parameters on their own training columns. Report mean absolute angular elevation residual times focal length, capped at 12 px per sample. `all_test_px` includes reserved columns across all views. These are internal prediction tests. The previous registration already saw the underlying imagery. The grid does not give a confidence ellipse.

**The apparent exception at site 10 is unstable.** In cut 82/865, moving 1 m east changes the predicted contour by just 0.018 px at p95 while the refitted median error jumps from 7.59 to 1.89 px. The solver is reaching different local solutions. A 20 m shift of the rover at Falcon is also inconsistent with the close equipment geometry. In most holds training runs to the grid boundary and the reserved gain is hundredths of a pixel. Even 0.1° of pitch moves a wide view by about 1.5 px. A 1 m shift gives less than half a pixel at p95 in every full hold. Individual foreground edges can be much more sensitive.

### The near ridge, vehicle headings and physical controls

At Station 7 the nearby crest can replace a distant mountain as the first visible skyline. At (915.178,4527.171), 1.60 m above terrain, all-view test error is 1.304 px. At 5 and 20 m north it is 1.245 and 1.256. At 5 and 20 m south it is 1.517 and 2.892. Raising or lowering the 5 m south camera 0.6 m changes its error to 1.397 or 1.760. The wheel-based aperture (913.879,4526.253) at 0.735 m gives 1.429 with a maximum predicted skyline change of 2.235°. This is a directional constraint with a strong height tradeoff.

[Masking the crew](reverse_crest.tsv) at 69/2821 leaves the 20 m south penalty intact. Removing that entire view gives 1.276 px at centre and 2.676 south, while 5 and 20 m north differ by only .003 px. On its unobstructed flanks alone, a 1 m south displacement moves the predicted edge by 9.88 px at p95. A 20 m shift can still fit those flanks better by changing pitch by over 7°. Use other bearings and demand that one mount can achieve them. The [panorama](panorama.md) and [wheel analysis](object_controls.md) already differ by roughly 4 m on the photographer. There is no clean reference to pick a new rover centre here.

For an orientation check, rotate rays into the fitted staff frame and sweep possible chassis headings in 1° steps. Require each pan to avoid the [RCA 20° rear blind sector](https://apollojournals.org/alsj/GCTA-Report.pdf#page=54). With estimated views included, Station 6 allows 198–214° and Station 7 allows 272–298°, consistent with wheel estimates near 199.5° and 293.8°. Skyline samples alone leave 49 and 114 possible headings. Station 8 EVA 3 allows 255 headings even with estimated poses. Closeout admits none until the limits are relaxed by 3° on both sides, then four survive. This tests feasibility given staff tilt, a common mounting zero and pose propagation. It cannot determine heading from a single pan.

The [vehicle controls](object_controls.md) use 90 inches between axles, approximate 72 inch track and a 0.39 m radius. Film fits to 11618, 12218, 11062 and 11120 put the TV proxy 0.296 m right, 0.738 m above the axle and 1.431 m forward. Independent checks miss by up to 0.564 m. The offset between optical centre and rotation axes is poorly known. Treating pans as measured translations would require a much better calibration.

**Falcon, EVA 3.** Freeze the registered direction at 89/1470. Solve TV translation from four gear marks with LM attitude fitted omitting 11866. This avoids a direct rover prior in the translation fit, although the registered pose still carries the session history. The [gear solution](reverse_gear.tsv) is (−1.139,1.488,−12.261) in east, up, south metres relative to Falcon. Omitting one point at a time leaves errors up to 52 px at width 640. Using the alternate strut yaw near 164° instead of 182.87° moves the inferred camera about 3.9 m. With the film wheel attitude and heading 19.7°, the [axle midpoint](reverse_rover.tsv) moves from (−6.679,−8.422) to (−1.926,−10.911), 5.37 m horizontal and +0.50 m vertical. It sits 0.64 m too high for the DEM. Even interpreting the traverse fix as axle centre is an assumption. The gear, flag and alternate solutions differ too much for an absolute revision.

**ALSEP.** Use the [LROC human features table](https://lroc.im-ldi.com/data/support/downloads/2016_LROC_Coordinates_of_Human_Features.pdf#page=1) for Central Station (−92.39,−50.64) and candidate seismic package (−95.39,−52.16). Intersect the two backwards bearings and compare inferred eye heights. The active centre (−92.247,−41.401) becomes (−96.222,−39.986) in 44/170 and (−97.668,−42.896) in 48/540. These shifts are 4.22 m and 5.62 m, with +0.43 and +0.29 m in height. Perturbing both bearings independently by ±0.5° gives 0.79 and 0.49 m maximum plan change. Yet Central Station changes from 19.77° to 34.26° and the centres differ by 3.25 m. Within-cut repeats reproduce the discrepancy. In 12420, 12421 and 11064 the same test gives negative depths. A 2.7 m due-west separation motivated by the [mission report layout](https://apollojournals.org/alsj/a15/a15mrp1.pdf#page=28) restores positive depths but moves the photo sites by 15–23 m. Recheck blanket versus instrument centre, identification and cut 48 attitude before using either control. [Marks and predictions](reverse_alsep.jpg) · [Orbital solution](reverse_alsep.tsv) · [West sensitivity](reverse_west.tsv).

## People, activities and movement

The [manual observations](reverse_people.tsv) retain 69 boot and upper-silhouette pairs in the actual 320 × 240 pictures, including three uncertain ALSEP sightings each tested against both people. [Overlay](reverse_people.jpg) shows the picks in green, a scaled vertical in cyan and the existing track in orange where visible. A repeated body row with a different name is a hypothesis. A hidden foot, raised boot, backpack top or deep bend can move the effective mark by much more than the picking error.

* Intersect the boot ray with the first visible surface in 0.025 m steps out to 80 m. Use native 5 m valley and 2 m detail bilinear heights. Invalid data remain missing, including Station 6 detail. Test all 27 combinations of ±1° or zero bearing/elevation and ±0.3 m or zero camera height. Fine stepping cannot recover a trench, small crater lip or rock missing between posts. The [terrain confidence issues](terrain.md) also affect these tests.
* Independently of the ground hit, solve for horizontal range along the boot ray that projects a vertical of 1.85 m to the marked top row, accounting for roll. This is an assumed effective suited height. Test 1.70–2.00 m standing, lower limits 1.50 stepping, 1.45 at the picture edge and 1.25 bending or overlapping, ±10% focal length and ±4 px independently at each end. Kneeling or deeply bent figures cannot be treated as upright rulers. Report the nominal solution even when it fails.
* All ranges below are sensitivity bounds for the tested inputs, **not confidence intervals**. Add common pivot and registration uncertainty. Earlier [withheld motion tests](tv_withheld.tsv) give p95 angular errors of 14.40°, 1.71° and 0.94° for estimated Station 6, 7 and 8 EVA 3 samples. These describe the session, not a calibration for a particular frame. At 10 m, 1° gives roughly 0.17 m cross-track. A flat surface viewed from 1.6 m at 10 m range gives about 1.1 m range change per degree of depression. Grazing rays are worse.

Selected trials use (east, south) metres. Δup compares the scaled boot with the old walker's ground. Size ranges are from TV only, conditional on the existing attitude and pivot. The last column gives nominal valley / detail range.

| Cut/sample and hypothesis | Existing | Scaled from TV | Δplan / Δup m | Size range m and stress | DEM m |
|---|---|---|---|---|---|
| 30/408 Irwin | −1248.06,3645.69 | −1247.35,3652.09 | 6.44 / +1.63 | 25.61 [14.88,39.12] | 29.33 / 37.13 |
| 56/1502 Scott | 1284.22,4727.62 | 1286.77,4728.10 | 2.60 / −0.09 | 12.19 [8.27,15.68] | 11.70 / — |
| 56/1502 Irwin | 1285.40,4728.40 | 1285.60,4726.90 | 1.52 / −0.30 | 13.62 [7.64,17.68] | 13.90 / — |
| 69/940 Irwin | 900.06,4523.77 | 908.61,4524.95 | 8.63 / −1.59 | 6.93 [5.44,8.71] | 6.73 / 5.78 |
| 69/2975 Scott | 896.58,4523.69 | 902.57,4522.88 | 6.05 / −2.47 | 13.32 [7.67,16.78] | 7.60 / 6.25 |
| 92/332 Scott | −1.00,−19.68 | 1.93,−20.85 | 3.16 / +0.36 | 10.27 [7.73,13.57] | 15.23 / 17.15 |
| 95/658 Irwin | −68.35,−41.00 | −64.27,−45.81 | 6.31 / +0.06 | 5.93 [4.65,7.48] | 6.63 / 5.93 |

At **Station 6**, the trench activity and Scott identifying Jim digging around 144:26:37 support the bent versus approaching roles. The repeated gnomon and rock in cut 56 around samples 1502, 1530, 1850 and 1900 are useful bearing checks. The [gnomon foot](tv_landmarks.tsv) spans 10.60–37.10 m and the rock 8.28–21.60 m under the ray test. They cannot supply an independent surveyed depth. Scott's own 11.70 m terrain range spans 7.35–18.35 m.

At **Spur**, the colour sequence at 69/940, 2975 and 3160 helps identify Scott by the red leg stripe on the right. The Genesis Rock stills 11670–72 and 12227–28 show the sampling context. Around 145:42:00 TV has turned onto terrain (69/2470–2730), with both men back in view by 2770. No boot pick at the instant of discovery is justified. The bent figure at 2975 ends up 1.34 m below the valley surface. The boulder knob, bright chip and shoulder rock in [earlier repeated views](tv_landmarks.tsv) have estimated ranges 12.50, 6.63 and 7.85 m, all dependent on the same terrain and pivot. None is an independent scale. At 145:54:58–145:55:01 Scott sends Irwin for the rake and discusses the gnomon. With the foreground figure approaching the rover and the other bending farther back at 71/1080, this supports the identity assignment. A turn, bend or arm gesture constrains action order more strongly than absolute depth.

### Test movement against an offset track

Fit relative 3D positions on alternate marks. Predict the intervening marks without their boot or top pixels. As a control, give the existing track a free constant 3D offset fitted to the same training data. Compare a stationary stance and constant velocity. Repeat with the training and test marks swapped. [Individual predictions](reverse_motion.tsv) · [Both splits and all controls](reverse_controls.tsv) · [Tracked pack](reverse_cap.tsv).

| Interval | Existing motion | Measured model and first position (east,south) | First Δplan / Δup m | Median unused boot error in px, baseline → translated → model |
|---|---|---|---|---|
| Station 2, 30/408–490 | 0.28 m | Irwin holds near (−1246.76,3652.88) | 7.30 / +1.77 | 25.79 → 5.66 → 6.61, n=3 |
| Station 7, 71/1075–1110 | 6.66 m | Irwin from (903.31,4521.75) to (907.84,4523.76) | 3.08 / −1.59 | 63.06 → 46.53 → 9.55, n=4 |
| Falcon, 92/305–346 | 1.36 m | Scott holds near (1.94,−20.80) | 2.93 / +0.40 | 138.57 → 2.40 → 1.75, n=3 |
| Station 8, 95/525–666 | 2.99 m | Irwin turns near (−64.41,−45.84) | 5.46 / −0.06 | off frame → 55.14 → 7.27, n=6 |

Station 2 provides no evidence for a new motion model. The figure is only about 35 px high. The 11452 bending action is repeated. At Station 7, follow the top of the bright foreground pack in a moving ±42 px window over 36 consecutive samples as focal length changes from about 1997 to 1267 px. The fitted 8.76 s approach is 4.53 m east and 2.01 m south. Reversing the split gives 6.07 m total instead of 4.95 m and 5.46 px median boot error versus 47.09 translated. A hold gives 12.37 and 13.56 px but misses the top by 8.54 and 11.01 px versus 1.65 and 2.23 walking. The trajectory runs 0.35–1.06 m below the valley. The direction and change of range are defensible. Speed and contact height remain conditional.

At Falcon the picture supports a pause around 163:59:24–34. By sample 364 Scott is moving back. Much of the apparent gain is simply translation. **Station 8 is the strongest pause test.** During 164:26:17.6–52.9 the 35.25 s sweep is consistent with a small adjustment of stance. The reverse split gives 7.06 px holding versus 43.12 translated. Fitting free motion gives 0.48–0.66 m displacement, typical of pivoting or pose error. A near-zero or negative optical depth makes baseline pixel errors huge or undefined here. Treat these as outside the picture. The existing grouping of panoramic stills already recognises the stop, while the continuously interpolated walk does not. Neither this interval nor the rake approach observes an entire traverse leg.

**Shadow check.** With rounded [ALSJ solar geometry](https://apollojournals.org/alsj/alsj-EarthSun_AltAz.html) (altitude/azimuth 21°/101° and 38°/112°), cast an assumed 1.85 m vertical onto slopes −5°, 0° and +5° along the shadow. [Marked tips](reverse_shadow.tsv) at 92/290 agree to 3.18 px on level ground but imply ranges 8.19–10.18 m. At 92/332 the level miss rises to 12 px. At 35/540 it is 62 px with possible ranges 7.31–11.27 m. The blurred tip, pack outline, local slope and shared height prevent precise triangulation.

## Did TV improve individual Hasselblad sites?

[Paired views](reverse_photo.jpg) · [Centres and return rays](reverse_photo.tsv) · [Landmark errors and sensitivity](reverse_checks.tsv) · [Neighbouring photographs](reverse_neighbors.tsv). The green chest proxy is compared with the cyan reverse ray from the GCTA aperture seen on film. In the stills, arrows run from measured points to predicted ones, orange for the existing site and cyan for the TV estimate. Use the frozen film orientation and reseau. Estimate lens range from suit size less 0.25 m for a chest camera facing the rover. Stress the range from 80% less 0.4 m to 120% with zero offset. Reciprocal rays test collinearity. Their agreement alone supplies no distance.

| Film and TV sample | Current lens → TV estimate (east,south) | Δplan / Δup m | Return miss at width 320 | Landmark RMS px, existing → TV → two-point film fit |
|---|---|---|---|---|
| 11864, 92/293 | (−0.95,−21.78) → (1.45,−20.47) | 2.73 / +0.29 | 21.79 | 162 → 49 → 14 |
| 11865, 92/313 | same → (2.13,−21.73) | 3.08 / +0.26 | 1.24 | 167 → 27 → 12 |
| 11866, 92/333 | same → (2.13,−21.73) | 3.08 / +0.27 | 2.27 | 166 → 25 → 13 |
| 11062, 95/658 | (−65.48,−44.88) → (−64.46,−45.57) | 1.23 / −0.03 | 14.66 | 152 → 43 → 0.41 |

At Falcon the TV body estimate does not use the three still gear picks at width 800. The film fit uses the two knees, so its RMS includes training points. The third buried foot is a better check. In 11866 it misses by 19.9 px for TV and 23.0 for film. The agreement is promising for relative geometry, but the solutions differ by 1.44 m in plan and both depend on the LM model. The alternate TV origins in the table of trials move all three estimates together. The picture suggests moving the lens east of the track, without a secure absolute correction.

**AS15-82-11062.** The best-looking reciprocal pair is partly circular. Remove 11062 from the bracket calibration, keep the rover fix and the wheel-derived attitude, and use the TV boot, top and chest independently of the new hub picks. At 164:26:51 the reciprocal error is 1.88°. The TV site is 0.18 m in plan from the wheel-only solution (−64.55,−45.41). Yet range stress puts the TV lens anywhere from (−65.61,−44.89) to (−63.22,−46.30). The two hubs at width 1000 are training observations for the film fit. A stronger test uses neighbouring images at width 600.

| Unused for the TV range estimate | Existing px | TV px | Wheel fit px |
|---|---:|---:|---:|
| 11061 rear hub | 111.17 | 22.32 | 6.35 |
| 11063 front hub | 25.38 | 19.80 | 3.73 |
| 11063 TV head | 22.32 | 23.10 | 14.10 |

The film geometry explains more of the change. These neighbours have also been used in earlier wheel research. Preserve the 164:26:46–54 facing interval and the existing estimated second. The [original timing review](tv.tsv) already used the turn and completion call. There is no identifiable shutter signal. At the earlier trench pair 11874–75, cut 94/1318 and 1342 show the activity but the stills truncate the wheels. By 1414 the suit blocks the camera. No alternative full-scale solution there.

### Flag portraits give a timing test

For 12444–51 use a different geometry. Recover the **subject** from TV suit span, then subtract the film subject vector using the same assumed height. Hold out the LM marks on those eight frames. Compare a simpler solution from the pole foot and finial alone, using the existing flag model. The TV pivot shares flag evidence from other photographs and TV views, so these are cross-predictions within that model.

At 1.85 m the median per-image gear RMS at width 800 falls from about 924 px (often off the frame) to 45 px using TV and 18 px using the pole alone. The pole wins on all eight. For 12447 the current (10.63,−11.99) becomes (0.91,−21.77), a 13.79 m change and +0.11 m up. Varying the height from 1.70 to 2.00 m moves south coordinate from −20.88 to −22.66. The pole gives (1.73,−22.20). This is strong evidence of an internal placement conflict. It does not separate errors in flag location, film attitude, time and walk. [Both crew and lens comparisons](reverse_flag.tsv) · [Old and candidate TV times beside film](reverse_flag.jpg).

For the last four, the [selected LMP times and alternate CDR entries](../surface/photo_times.tsv) span 148:56:08–11 and 148:56:09–17 respectively. **At the selected seconds the flag is unattended.** The alternate seconds also precede the posing sequence. Cut 84/698–710 shows the empty flag and 730–744 the arrival. The journal commentary at 148:56:10 describes the exchange. Check the settings discussion at 148:56:43 and :51 and commentary at 148:56:56 and 148:57:05 against AiRT2 `utteranceData.csv` and `commentaryData.csv`.

[Side-by-side DVD and BBC PAL pictures](reverse_clock.jpg) confirm the same sequence. Each tile counts seconds after 148:56:00. Two [local clock fits](reverse_clock.json) to reel SG 573 use 30 DVD and 130 PAL audio matches with maximum residuals 0.0128 and 0.0015 s. These residuals describe the audio fits only. They do not measure downlink latency, picture delay or shutter time. The two transfers share a downlink and audio reference.

| Tentative pairing in film order | Visible gesture, cut 84 | Approximate GET |
|---|---|---|
| 12448 | first salute, 829–843 | 148:56:40.7–44.2 |
| 12449 | arm down, 847–890 | 148:56:45.2–56.0 |
| 12450 | second salute, 894–904 | 148:56:57.0–59.5 |
| 12451 | third salute, 918–923 | 148:57:03.0–04.2 |

These are [sampled gesture windows](reverse_windows.tsv), conditional on one picture per salute and the lowered arm between the first two. The first pair has a similar viewpoint. More than one exposure during one gesture, a missed exposure or a second lowered-arm interval at 907–914 could change the assignment. Samples 836, 872, 899 and 920 are probes, not shutter detections. Preserve the source alternatives and revisit Irwin's path timing together with the four records.

## Reproduce and interpret the measurements

Run from AIRT-data-processing with the matching AiRT2 checkout adjacent. [Input digests](reverse_inputs.json) bind the public indexes, timing, model files, referenced cut hashes and selected 320-wide frame stacks. [Survey records](tv_trials.jsonl) give the ordered clip IDs and approved media hashes. [Exposures](exposures.tsv) carries scan hashes. Use the mounted [terrain sources](../surface/sources.json), regional horizon and staged Apollo media described in [TV processing](tv.md) and [photo processing](../../../../research/spatial_media/survey.md). The clock check also reads the archived Video edit and review ZIP on N: and BBC DA7265.mxf on O: at the paths in [reverse_clock.py](../../../../research/spatial_media/reverse_clock.py).

Use one BLAS thread. Reuse the existing scan cache. For a fresh workspace run `scan_survey.py`, `tv_scan.py` and then `tv_network.py` in [research/spatial_media](../../../../research/spatial_media/) with `uv run python`. These recreate `.local/spatial/survey`, `.local/spatial/tv_scan` and `.local/tv26`. Use matching versions of both repositories. No production solve or export is needed. Verify the existing evidence before overwriting any experimental tables. Run in a separate workspace to compare editions.

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
uv run python research/spatial_media/reverse_check.py
uv run python research/spatial_media/reverse_sky.py
uv run python research/spatial_media/reverse_crest.py
uv run python research/spatial_media/reverse_people.py
uv run python research/spatial_media/reverse_photo.py
uv run python research/spatial_media/reverse_validate.py
uv run python research/spatial_media/reverse_motion.py
uv run python research/spatial_media/reverse_flag.py
uv run python research/spatial_media/reverse_clock.py
uv run python research/spatial_media/reverse_check.py
```

* A reference like 95/658 means zero-based clip ordinal and quarter-file-second sample. GET seconds equal `start + sample / (4 × rate)`. The decoder uses the first presentation timestamp on or after the grid tick. The [flag windows](reverse_windows.tsv) retain both scales. Marks, masks and alternative assignments are literals in the scripts so every fit is rerunnable without redrawing the picks.
* Use east X, up Y and south Z from Falcon at 3.63330° E, 26.13239° N. Crew, motion and ALSEP tables use valley DEM heights. Rover, flag and film checks subtract the DEM at Falcon, except 11062 which subtracts the Station 8 rover-fix terrain height. Existing heights are modelled at ground, 0.39 m for axle and 1.40 m for photo lens. TV height is relative to local ground. Differences are candidate minus baseline. The app comparison uses `surfaceCrew.json` and `exposure_position` at the sample time. [Track and terrain conventions](../surface/README.md) describe the projection.
* TV people and reciprocal errors use pixels at 320 × 240, skyline and struts at 640 × 480. Still measurements use widths 600, 800, 1000 or 1440 as specified above and in the scripts. Missing ground hits use `-`, unavailable scores use −1 and behind-camera motion checks use `nan`. A negative depth in the ALSEP table is a failed geometric result. Pixel precision in the tables is for reproduction.

## Decision

Keep the absolute rover, Scott, Irwin and photo positions for this edition. No full reconstruction is warranted from these rotations. The best return is to review short pauses and action order where the picture distinguishes competing timelines. Start with the flag exchange and the Station 8 pan. Keep a measured interval separate from a single estimated second. At Spur, a translated view with measured scale and a local surface tied to the same rocks would be more valuable than additional registered pans. Before accepting a new position require positive depths, consistent ground heights, an independently checked pivot and better predictions on other objects or a different camera. The [register](../../review/issues.tsv) retains the unresolved scale, clock and equipment checks under SPACE-REVERSE, SPACE-FLAG-TIME and SPACE-ALSEP.


The full spatial review remains open. In addition to those three findings, SPACE-TERRAIN, SPACE-POS and SPACE-TV-CONTROL cover unresolved ground, mount and landmark checks. SPACE-PHOTO, SPACE-TV and SPACE-TV-SOURCE cover uncertain placements, gaps and missing footage. SPACE-SCALE requires independent validation and review costs. SPACE-VIEW covers viewer behaviour outside this study. See the [generated tracker](../../../../research/spatial_media/TRACKER.md) for the evidence and closure tests.
