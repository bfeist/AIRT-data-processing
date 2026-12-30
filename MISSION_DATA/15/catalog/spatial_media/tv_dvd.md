# Apollo 15 held television and the final park

All 11 additional chapters remain outside the approved edit. The timing tests distinguish the scheduled sound, the received picture and the physical event. Their differences matter even when two recordings agree.

## Liftoff

[SP-4029, Apollo 15 timeline, LM ascent ignition](https://www.nasa.gov/wp-content/uploads/2023/04/sp-4029.pdf) gives GET 171:37:23.2 (617843.2 s). The [original picture test](../video/dvd_picture_trials.tsv) used a file cue of 18.25 s for both DVD angles and found the 5.925 s discrepancy on the SG clock.

[New measurements](tv_dvd_clock.json) compare the original DVD at 30000/1001 frames/s with a separate PAL transfer on O. The picture test uses the first three consecutive frames with mean absolute change above 8 grey levels within x 180–339, y 210–399, relative to the median first 100 frames of each extract at 640 × 480. Check the sensitivity at five additional thresholds. Each event row gives threshold, zero-based decoded frame, file seconds, SG-based GET seconds and excess over ignition. The PAL repeat reuses the programme and provides a consistency check only.

| Source | File seconds | SG-based GET | Excess over ignition |
| --- | ---: | ---: | ---: |
| D6 T2 C2 angle 1 | 18.218 | 617849.093 | 5.893 s |
| DA7329 first transmission in the selected pair | 1254.920 | 617849.071 | 5.871 s |
| DA7329 rebroadcast | 2021.320 | 617849.071 | 5.871 s |

Two recordings therefore agree to within one PAL frame at onset. At threshold 50 the estimates differ by 0.137 s. Standards conversion, gain, field alignment and the difference between visible change and engine ignition limit precision. The same delay on the broadcast weighs against an error confined to the DVD edit. Both recordings can share an upstream delay.

Check the other clock using [SG 579](../sg_web/manifest.json) against T510097 channel 15 in AiRT2/public/15/MOCRviz/data/tape_ranges.csv. Five-second windows of 300–1500 Hz audio use signed normalized correlation in a wider 50 s extract. The JSON retains every window as SG GET, MOCR minus SG seconds and signed peak. All nine windows with absolute correlation at least 0.20 fall within 0.13 s of zero. Weak windows can jump by tens of seconds. Scheduled MOCR and SG have related calibration histories. Their local agreement does not independently certify absolute GET. No six-second adjustment is justified for SG. Keep separate physical-event and received-picture clocks. Seek a contemporaneous timecoded feed and an additional physical event before extending the short picture trial or releasing it.

## Other clock checks

The archived match tables are in Video edit and review.zip under Apollo 15 Processing records on N. The JSON binds each table by SHA-256 and fits GET = get_intercept + get_per_file × file seconds within the first and last retained markers. Use stream 0 for DVD and correlation at least 0.4. Adjacent markers can overlap. Never extend a fit through an untested edit.

- D3 T2 C2 has ten matches at file 32–72, maximum residual 0.030 s and GET rate 1.01251. The [EVA 1 journal](https://apollojournals.org/alsj/a15/a15.alsepoff.html#1240510) identifies the right-front wheel and then St. George. This agrees with the visible order but the comment's GET 446710 precedes the picture interval at about 446734–446769. Interference near 42 and 68 s and the chapter cards still require a field-level edit check.
- D5 T2 C38 has 41 matches at 4.115–176.115 s. The [flag decal at TV turn-on](https://apollojournals.org/alsj/a15/a15.clsout3.html#1674743) at 604063 and [camera adjustment](https://apollojournals.org/alsj/a15/a15.clsout3.html#1674949) at 604189 support the picture sequence. The first second already shows the fender. Recovery from the blank upward view near file 114–120 s falls around GET 604186–604192. These narrative times cannot establish the exact first field.
- D5 T2 C39 shows a small runner at the right entering around file 77 s. The fitted GET of 604333 is four seconds after [Scott's return](https://apollojournals.org/alsj/a15/a15.clsout3.html#1675209) at GET 604329. The 59 markers through 268.069 s and 75 from 280.069 s onward fit separately within 0.020 s. The clocks differ by 4.33 s near 274 s even as the picture holds. Locate the audio edit and check for repeated pictures before assigning any boundary. D5 T2 C40 gives no independent anchor. D5 T3 C1 and D6 T2 C7–8 are spacecraft checks.
- D6 T2 C1 ends with five qualifying matches over 2540–2576 s. C2 shifts by 4.45 s between 176 and 192 s. C3 starts with a separate 15-marker fit. Shared framing cannot fill the clock gaps.

### Last rover panorama

The crew equipment discrepancy table in the [Mission Operations Report M-933-71-15, table 13](https://www.apollojournals.org/afj/ap15fj/pdf/a15-mission-operations-report.pdf#page=92) records loss of the FM downlink at **211:30:06**. [Mission report chapter 14](https://apollojournals.org/alsj/a15/a15mr-14.htm) places turn-on about 13 minutes earlier. [JPL TM 33-452 III table 3-2](https://ntrs.nasa.gov/api/citations/19740012387/downloads/19740012387.pdf#page=39) lists MARS coverage of only seven minutes from GET 211:23. The PAO bulletin at 211:16:00 in AiRT2/public/15/indexes/utteranceData.csv describes Falcon, the console, then a rightward panorama. PAO identifies a Mount Hadley close-up at 211:27:23. Allen's 262:16:48 account gives a similar duration but a different relative day.

D6 T2 C9 has no accepted SG marker. The first ten samples are a card, then the descent stage, console and mountain views occur in that order. The final sample still shows terrain. If every second from sample 10 through 679 were consecutive and the programme ended at signal loss, the first picture would fall near 211:18:56 and PAO's close-up would be near sample 517. The latter shows terrain in close-up. This is a testable window only. Check for missing lead-in, splices and the decoder warning against 718270/1 and 718320/1. The DVD does not show a verified loss event.

## Repeated views

[Template measurements](tv_dvd_repeats.jsonl) cover all 7,729 samples. Match medians of D6 T2 C2 samples 0–9 and 200–239. Each sample stores both tests as peak normalized correlation, x and y shift in 160-wide pixels, and correlation within the lower struts. Runs give reference index, first and exclusive end sample at correlations ≥0.95 and ≥0.80 with each shift at most one pixel.

There are 380 pre-ascent repeats in C39, 2,570 in D6 C1 and 18 in C2. After ascent there are 446 in C2 and 791 in C3. No other chapter passes the fixed-frame test. C9 samples 10–28 consistently match the descent stage **18 pixels left and one down**, a different pan setting. C9 sample 30 has a superficially strong 0.917 peak but negative detail correlation. Retain all rejected candidates. Picture similarity does not establish continuity or a unique time.

## Falcon geometry

[Measurements](tv_dvd_geometry.json) and [overlay](tv_dvd_geometry.png) use the median first 100 DVD frames. Cyan shows the projected GLB silhouette, gold circles mark approximate pad observations and red arrows point to predictions. Green indicates held-out upper strut checks. The pose fields give bearing, elevation, roll, focal pixels at 640 wide, world Y rotation from west and model origin height relative to the eye. The nominal camera remains at (127.349, 21.344) m, 1.6 m above the valley DEM. Use the outer two ridge strips and three approximate pad centres at radius 4.23 m. Limb detail and pad centres are blurred. Pad residuals are training errors.

| Model | Focal px | Pad RMS px | Model top row |
| --- | ---: | ---: | ---: |
| Original level fit | 3451 | 37.37 | 196 |
| [Mission report attitude](https://apollojournals.org/alsj/a15/a15mr-7.htm), free yaw | 4026 | 11.33 | 173 |
| Same, free height | 3877 | 10.22 | 185 |
| [Four-photo attitude](object_falcon.json), fixed height | 3976 | 9.11 | 172 |

The original 23 px discrepancy used a single central top and bottom proxy. Fitting the gear separately improves the pads while moving the model top farther from the visible bright feature around row 223. The highest model vertex may be invisible on TV. The photo attitude also misses the three withheld upper strut picks by **22.85–26.54 px**. Its independent flag prediction lies beyond the right edge. Avoid treating the clipped white patch as a known pole centre. Check gear compression, actual upper joint heights and TV raster scale before trusting a rigid model.

A separate scale test uses the published photo rays for 11895 and 11925. Fit common angle offsets per image and tie the outboard pad mean to Falcon's nominal bearing. Estimate focal scale from the three pad picks and the TV ridge. The dome, upper tip and central attachment are withheld. Focal estimates are 3850 and 3951 px with withheld errors 3.30–12.66 px. The two angular translations differ by 2.67° horizontally. These are approximate pointing transfers with residual parallax. Neither verifies the absolute rover fix. Preserve both original photo poses.

## Reproduce

Start with a fresh .local/tv_dvd cache after a decoder or input change. Reuse tv_held.py, tv_liftoff.py and object_falcon.py outputs and the existing source media on N, O and V. No clip or app file is written.

```powershell
uv run python research/spatial_media/tv_dvd_clock.py
uv run python research/spatial_media/tv_dvd_repeats.py
uv run python research/spatial_media/tv_dvd_geometry.py
```
