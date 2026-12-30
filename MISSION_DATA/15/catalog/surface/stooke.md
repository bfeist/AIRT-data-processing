# What Stooke’s maps add to Apollo 15

**Keep the long drives. Revisit movement around Falcon and the timing of short stops.** The strongest new spatial constraint is on Irwin’s walk with the experiments. The clearest missing rover movement is Scott’s EVA 2 steering test. This review changes no playback data.

## Which reconstruction did we get?

Gonzales et al., [LPSC 2022, 2672, Methods and Fig. 1](https://www.hou.usra.edu/meetings/lpsc2022/pdf/2672.pdf), identify [Stooke’s 2018 work](https://www.hou.usra.edu/meetings/lpsc2018/eposter/1007.pdf) as reference 7. They digitized his annotated track, adapted it to their parking solutions, assigned times to landmarks and speech, and interpolated between them. They also connected gaps with straight lines. The [LROC release](https://lroc.im-ldi.com/images/1198) credits him. The published example of a roughly 23 m deviation on a visible stretch illustrates the risk in extrapolating over a gap. It is not an error bar for every point.

The [July 2024 thread](https://mastodon.social/@PhilStooke/112806224393853707) begins with Orbiter 5 site selection. Stooke [identifies the shared maps](https://mastodon.social/@PhilStooke/112856924942602994), then [explains the exceptions at the LM and stations](https://mastodon.social/@PhilStooke/112862759282483283). His [Moon Chronicle, part 5](https://publish.uwo.ca/~pjstooke/moon-chronicle.htm) collects the maps in Figs. 229–244. The [Analyst’s Notebook](https://an.rsl.wustl.edu/apollo/map/apMap.aspx?m=15) also credits him. Agreement between those maps does not give independent confirmation.

I checked the 24 cached JSON and GeoJSON hashes against [sources.json](sources.json). The six rover files and both EVA 1 Irwin files fetched again from LROC matched after LF normalization. All 5,098 source rover points match [rover.tsv](rover.tsv) to within 1 mm in the [local projection](README.md) with identical EVA seconds. The staged A15 surface rover.json matches all rows in order, including GET and visibility. AiRT2 public/15/indexes/surfaceCrew.json matches [crew.json](crew.json) byte for byte. AiRT2 src/components/surface/tracks.ts and trails.ts suppress hidden positions and the legs touching them. These are data and code checks.

## EVA 1 · Carrying the ALSEP

![Eight estimated footprint marks compared with LROC’s two paths](stooke.svg)

The untimed Irwin route 860 runs south of crater C. Stooke’s [projected photographs](https://mastodon.social/@PhilStooke/112845779928327779) put the footprint trail north of it, close to Scott’s rover. See the [original comparison](https://mastodon.social/@PhilStooke/112862759282483283), [photographs](https://mastodon.social/@PhilStooke/112845709082456103) and [M122184104R](https://mastodon.social/@PhilStooke/112845654365997555). The orbital image contains all three outings. The early EVA 2 pair helps separate the first day’s tracks. The [ascent frame](https://apollojournals.org/alsj/a15/a15.ascent1.jpg) shows the combined traffic too coarsely to distinguish these alternatives.

In the timed file, Irwin 860 changes from walking at 124:22:49 to riding one second later. He disappears for 513 seconds until point 900 at 124:31:23. Simply changing the flag would draw a straight line and take much too long. The [ALSJ exchange](https://apollojournals.org/alsj/a15/a15.alsepoff.html#1242343) and AiRT2 utteranceData.csv give better bounds.

| GET in AiRT2 | Constraint |
| --- | --- |
| 124:23:41–43 | Irwin reports setting out. Scott reports boarding and driving. Scott’s last walking fix 985 is 18.8 m from the rover. |
| 124:26:09–51 | Scott guides Irwin another ten metres and then accepts the spot. The exact approach is uncertain. |
| 124:28:20 | Irwin has placed the power package. |
| 124:31:23 | The cable is connected. This is much later than arrival. |

**Measurement.** On the 1600 × 900 comparison, I fitted east X and south Z separately to 22 magenta rover bends and endpoints in rover.tsv. Pixel origin is top left. X = 0.108437 u − 124.274 and Z = 0.120864 v − 69.396 metres. Plan RMS is 0.21 m on the selected controls. Leaving one out moved the eight estimates by at most 0.05 m. This measures registration within a screenshot. The arrow placement, perspective correction and absolute ground accuracy remain uncertain.

| Tip u, v | Estimated X, Z (m) | Nearest segment of walk 860 (m) | Nearest rover segment, 1326–1341 (m) |
| --- | --- | ---: | ---: |
| 1057, 402 | −9.7, −20.8 | 18.2 | 2.4 |
| 998, 369 | −16.1, −24.8 | 18.3 | 2.4 |
| 943, 344 | −22.0, −27.8 | 16.8 | 3.1 |
| 884, 322 | −28.4, −30.5 | 15.2 | 4.6 |
| 825, 288 | −34.8, −34.6 | 14.7 | 3.6 |
| 763, 262 | −41.5, −37.7 | 13.2 | 0.8 |
| 696, 241 | −48.8, −40.3 | 10.4 | 1.9 |
| 619, 212 | −57.2, −43.8 | 7.6 | 5.7 |

Neither endpoint is marked. Use the middle section as a candidate corridor only. The [Station 8 sketch](https://mastodon.social/@PhilStooke/112924983437347321) clusters three parking spots within a few metres. The long LROC EVA 1 hold is about 21 m west of the EVA 2 hold. Placing the EVA 1 camera at the latter would put Central Station at azimuth 294°, far from 20° and 34° in TV cuts 44 and 48 (samples 170 and 540 in the local spatial media study, reverse_alsep.tsv). Those estimates disagree with each other too. Keep the present parking point pending independent checks of the instrument positions and camera bearings.

<details>
<summary>Registration controls for the comparison map</summary>

Each triple gives EVA 1 rover ID, u, v. These are manual readings of the pink line on [Stooke’s screenshot](https://mastodon.social/@PhilStooke/112862759282483283), SHA-256 `3ce1818bb1cd7068926c9bce535af9f3ba411b415fe3fbe95a1121e2afac90e8`. Fit one least-squares line per axis using the corresponding x_m and z_m columns. Project each tip onto the closest finite segment of each path, including endpoints.

```text
1313 1040 325    1315 1137 333    1319 1343 485    1320 1343 519
1323 1279 557    1328 1134 446    1329 1095 414    1334  877 268
1335  822 257    1336  718 255    1337  659 260    1341  300 232
1345  171 216    1346  156 240    1347  182 270    1350  322 300
1353  448 366    1356  621 401    1357  703 406    1358  795 422
1361 1057 437    1362 1082 451
```

</details>

## Rover checks on all three EVAs

| Test | Result in the exported data |
| --- | --- |
| [Elbow, EVA 1](https://mastodon.social/@PhilStooke/112868456928568568) | At the poster’s 123:30:58 bench cue, fix 792 is 63.5 m from the nearest outbound fix. At the 123:31:25 track sighting, 797 is 8.4 m from 614. The return converges on the outbound leg as mapped. |
| [Steering, EVA 2](https://mastodon.social/@PhilStooke/112885383810302750) | The poster’s panel 1 and Chronicle Fig. 237 mark a test near Falcon. Fixes 0 and 1 stay at (1.149, −6.658) until 143:11:13. [11470 and 11471](https://apollojournals.org/alsj/a15/a15.eva2prelim.html#1430352) show movement. Scott reports working steering at 143:04:45 and reaching the navigation site at 143:05:13. The [photo times](../spatial_media/exposures.tsv) are estimates. |
| [Earthlight, EVA 2](https://mastodon.social/@PhilStooke/112879773249557780) | At about 2,200 m south, fixes 534 and 1739 are 738 and 570 m east. Both pass east of the crater as in panel 2, clear of the old western route. |
| [Dune, EVA 2](https://mastodon.social/@PhilStooke/112896726807661769) | At Scott’s 146:47:15 track call, return fix 1557 is 1.42 m from outbound fix 664 at 143:36:20. The [five DAC frames](https://mastodon.social/@PhilStooke/112896760605335361) helped establish this line. Matching the same anchor cannot validate the intervening speed. |
| [Wolverine](https://mastodon.social/@PhilStooke/112919383293513241) and final parking, EVA 3 | Fixes 251 and 283 run northwest from (−382, −177) to (−440, −227) at 164:51:25–164:52:11. The loop south of the final parking site is already present at 167:34:36–167:35:24. See Figs. 242 and 244. Stooke [warns of false tracks](https://mastodon.social/@PhilStooke/112919445282653188). |

**Missing stops.** During the [first rear steering stop](https://apollojournals.org/alsj/a15/a15.trvsta6.html#1431332), 143:13:32–43, fixes 82–88 travel 30.16 m. The 143:17:17–24 stop is present. The further stop reported at 143:17:36 is absent. The first poster marker is near 150 m south, while fix 82 is already 301 m south. Holding at fix 47 or 82 from 143:13:32–43, then moving at constant pace to fix 206 at 143:17:17, predicts headings of 149° or 167° at 143:14:07 over a 16 m span. Irwin reports 155°. The first option requires a change in mean pace from 1.32 to 3.52 m/s across the stop, the second from 2.56 to 2.71. The call alone cannot select a location. The doublet they describe ahead and later identify as a triplet is a better test.

**Pace.** [79 intervals](rover_pace.tsv) exceed a diagnostic 6 m/s cut, 16, 27 and 36 by EVA. Each row divides horizontal distance between consecutive fixes by elapsed GET within one EVA. Whole-second rounding can inflate individual values. On EVA 3 the source itself advances 75.077 m between IDs 879 and 880 in one second, 166:33:40–41. The [720 s dialogue offset](clocks.json) cannot alter a time difference.

I tested constant speed along the same 540.33 m between fixes 780 and 890, keeping 166:30:10 and 166:33:51 fixed. At 2.445 m/s the jump vanishes. But at the [eastward sighting](https://apollojournals.org/alsj/a15/a15.trvlm3.html#1663240) at 166:32:32 the rover moves from (−1755, −65) to (−1560, −56). The eight-second centred direction changes from 76° to 52°, farther from east. At 166:33:51 the unchanged endpoint is 1.422 km from Falcon, consistent with Irwin’s 1.4 km call. The test shows why a blanket retime is unsafe.

**Other hidden walks.** On EVA 3 Scott drives away from Station 8 at 166:44:13. Irwin 1500 switches to riding at 166:44:31. He reports returning with the equipment at 166:45:23 and reads the rover instruments at 166:46:52, before his marker returns at 166:48:50. Scott 1735 also switches to riding at 167:52:08–30 on his final walk with the rover still at the VIP site. Both untimed paths survive. Separately, the null Irwin routes at EVA 1 ID 800 and EVA 3 ID 325 retain timed positions. The former occurs among repeated IDs across the Station 2 ride and the latter separates fixes about 3 m apart. Neither explains the ALSEP gap.

See [the register](../../review/issues.tsv) under MAP-ALSEP-WALK, MAP-ROVER-STEER, MAP-ROVER-PACE and MAP-RETURN-WALKS. Keep the approved EVA 2 Irwin solution and original LROC inputs intact.
