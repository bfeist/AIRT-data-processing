# Apollo 15 · Station 7 camera experiment

29 December 2026 · [Plan](../../../../research/spatial_media/README.md) · [Tracker](../../../../research/spatial_media/TRACKER.md) · [All trials](fits.json) · [Terrain comparison](terrain.md)

The skyline can connect a photograph and two sweeps of rover TV to the same part of the landscape. The camera centres remain undetermined. This page preserves the original pilot. The [later survey](placements.md) revised photo estimates and the local viewer indexes.

![Station 7 ridge in the terrain model, AS15-90-12208 and TV at file seconds 530 and 595](skyline.svg)

**[Full-resolution panorama follow-up](panorama.md)** · Six candidate directions, the LM check, detector failures and a three-view test of foreground movement. [All 22 scan grids and overlaps](panorama.json) · [Ground matches](photo_tracks.tsv)

**[Lunar Surface photo indicators](placements.md)** · The AiRT2 layer uses individual GETs and photographer positions. The survey extends the six original bearings to 798 across the surface, including all 22 in the Station 7 panorama.

## Source checks

- The [NASA preliminary science report, fig. D-11](https://www.apollojournals.org/alsj/a15/as15psr.pdf#page=542) identifies AS15-90-12201–22 as the Station 7 panorama. The [70 mm index, PDF p. 315](https://www.nasa.gov/wp-content/uploads/static/history/alsj/a15/a15.photidx.pdf#page=315) lists the LMP, 60 mm, north for 12205 and Mt. Hadley for 12206–09. This supports the direction sequence at a broad level. The pilot used a shared 145:28:12. The [master](../../A15_photos.csv) now spreads the 22 exposures through 145:29:29.
- [Rover points](../surface/rover.tsv) 1260 and 1261 share 3.666879029093831° E, 25.983093463594397° N from GET 145:26:33 to 146:16:09. Use this as a common trial position. [Irwin path 935](../surface/irwin_eva2.tsv) explicitly uses the panorama. His estimated track cannot independently verify the camera position.
- [web.tsv](../video/web.tsv) and staged `A15/video/videoClips.json` agree on `eva2-genesis`, D04-T02-P02, source [15, 980) s, GET [523903.641833, 524870.186924) s, file offset zero and about 0.998401429 file seconds per GET second. The staged hash matches. The earliest TV picture here is later than the panorama estimate. The [source review](../video/PROGRESS.md) notes a sound edit near the end. Do not bridge the gap to the next chapter. The [JSC duration comparison](../video/jsc_durations.tsv) does not establish complete transmitted coverage.
- The MP4 reports 720 × 480, pixel aspect 8:9, display 4:3, 60000/1001 frames/s. This is the delivery cadence. [NASA’s photography description](https://www.nasa.gov/wp-content/uploads/static/history/alsj/a15/Apollo15LunarPhotogrphyNSSCD70-07.pdf#page=10) describes field-sequential transmission, different mounts and a resolution limit of 200 TV lines per picture height. Do not count every decoded frame as an independent measurement.

## Fixed-position experiment

Run `uv run python research/spatial_media/station7.py` from the repository root. The default staged root is `N:/Projects/Apollo/media.apolloinrealtime.org/A15`. Override with `--media` or pass a byte-identical local MP4 with `--video`. Outputs go to `.local/spatial/measurements/`. Compare with [fits.json](fits.json) and [skyline.svg](skyline.svg). A second run against staging reproduced both files byte for byte. Photo digests are for the 1024 px variants.

The baseline uses the original valley heights within the crop and the decoded fine regional payload outside it, with a 100 m blend. Trace rays at 0.25° increments out to 96 km on the lunar sphere at an assumed 1.6 m eye height. This test uses neither the exact TV pivot nor a measured Hasselblad height. The separate [terrain trial](terrain.md) evaluates source-resolution replacements. The [site-wide horizon study](../../../../docs/surface_horizons.md) traces farther at other stations.

Take the first bright edge every four columns after a 7 × 7 median filter. Ignore borders and reserve the central 20% of the width from pose fitting. Search all bearings in one-degree steps with focal-length seeds. Refine promising candidates by robust least squares in approximate pixel units. Assume a centred pinhole, square display pixels, no lens distortion and independent frames. The 60 mm starting estimate uses about 194 px per 10 mm cross interval. The focal bounds are exploratory. Report absolute elevation mismatch at each observed ray’s bearing in degrees. Columns share terrain, optical and processing errors. These statistics are neither independent position errors nor a confidence interval on camera direction.

| Source | Candidate bearing | Withheld median / p95 | Interpretation |
| --- | ---: | ---: | --- |
| 12205 | 341.41° | 0.014° / 0.046° | A nearly flat skyline. An earlier coarse seed gave 162.54°. Check overlaps. |
| 12206 | 359.14° | 0.014° / 0.036° | Turns through north toward the mountain. |
| 12207 | — | insufficient central edge | The summit leaves the frame. A separate, post hoc left holdout gives 27.32°, 0.013° / 0.034°. |
| 12208 | 34.26° | 0.013° / 0.043° | Best comparison to the TV summit and notch. |
| TV 530 s | 35.45° | 0.182° / 0.703° | GET 145:40:34.487. Sweep across the summit. |
| TV 595 s | 28.08° | 0.518° / 1.466° | GET 145:41:39.589. Return across the same ridge. |

The 20 m east control repeats the photo solve at the same height above the local ground. Bearings changed by 0.03–0.04° for the three central fits and median mismatch changed by at most 0.001° at reported precision. **Do not infer a metre-scale position from this silhouette.**

TV samples 526, 528, 530, 532 and 534 s suggest increasing bearings from 22.49° to 45.78°. At 534–538 s the estimates differ by only 0.03°. The independent 515 s estimate has a small residual but an abrupt change in both bearing and effective focal length. At 550 and 580 s the p95 errors reach 12.12° and 7.91°. At 565 s there is insufficient edge. These frames are retained as failure controls.

A second threshold of 42 instead of 60 on the 8-bit TV luma proxy moves the 530 and 595 s estimates to 36.01° and 28.94°. The estimated focal lengths become 870.7 and 867.9 px, and held-out medians fall to 0.029° and 0.124°. This is a useful lead for dark slopes. It still fails at 565 s and hits the focal bound at 550 s. Keep both runs. Validate with new frames and tracked features before selecting a threshold. The graph shows the original fits.

In [fits.json](fits.json), `frame` is the zero-based presentation index checked against the decoder timestamp. `target_s` is the requested file second. `az` is clockwise from true north, `pitch` is positive up, and positive `roll` lifts the right-hand ray. `f_px` is focal length at square-pixel display scale. `fit_med`, `test_med` and `test_p95` use degrees. The alternate fits remain nested under their original samples.

## Long TV excerpt

The [standalone experiment](../../../../research/spatial_media/prototype/README.md) uses 8,541 consecutive review frames from staged `eva2-genesis`, file seconds 465–750. Take every second 60000/1001 picture from the first at or after 465 s, display at 640 × 480 and add the scheduled space-to-ground sound. GET is the web catalog start plus source presentation time divided by the web rate. Original SHA-256 is `0a0c135c5a679353b230df9320606f1532d3267673be6a7157ec3f2953dc1acc`. The display trim is x = 0.016–0.961 and y = 0.018–0.965 from the bottom. The Original mode retains the edges.

The web video is picture-only. The [SG schedule](../sg_web/manifest.json) assigns the entire excerpt to `SG_audio/A15_SG_572-AAA.mp3` with transcript timing. The [encode digest](../sg_web/encodes.json) matches the staged file. GET 524369.400932–524654.841930 maps to decoded MP3 seconds 882.476932–1167.917930. The local packager adjusts for the video clock ratio and copies the picture stream unchanged. Five half-second comparisons at 0.2, 65, 142, 222 and 284 s matched the scheduled source with correlation ≥0.995 and absolute lag below 1 ms. This checks the mux against the schedule. The original transcript and TV alignments have their own uncertainty.

[Station 7 track](station7_track.json) has one row per five review frames, starting at frame zero. Columns are unwrapped bearing, pitch, roll in degrees, focal length in 640-wide pixels and status. Use the same convention as the short trials. Status 1 means skyline support, 2 means estimated and 0 means unplaced. Ignore all numeric pointing fields for status 0. The latter are internal seed values only.

The [solver](../../../../research/spatial_media/prototype/solve.py) uses measured pauses and approximate pan rates from the clip, an inclined mount, and hand-estimated tilts and zoom endpoints. It refines the visible skyline outside a central 110 px strip. Bright subjects, large colour errors and obstructed columns limit support. Smoothing is local to each visible stretch. Distributed forward/backward flow supplies relative timing within supported zoom transitions only. Tracks fixed in screen coordinates make a poor pan reference. At the final close-up the heading and roll stay fixed. The manual seed timings use nominal file seconds, accurate to one source frame at the start.

| Diagnostic at 640 × 480 | Result |
| --- | --- |
| Support at five-frame intervals | 634 skyline, 961 estimated, 114 unplaced out of 1,709. Approximately 106, 160 and 19 seconds respectively. |
| Central strip on supported samples | 14,260 detected points. Median absolute elevation discrepancy scaled by focal length 1.02 px, p95 3.79 px. This tests the contour locally and is conditional on successful fits. |
| Central strip on estimates | 14,907 detected points, median 10.51 px and p95 120.50 px. Includes false edges from interrupted signal and foreground. These are unreliable as measurements of camera error. |
| Opposite sweeps, off-ridge | [check.py](../../../../research/spatial_media/prototype/check.py) compared nine overlapping pairs. Of up to 297 candidate locations, 31 patches passed visibility, texture and uniqueness checks. Median offset 4.24 px, p95 10.93 px, including a search-boundary hit. |
| Lens sensitivity | Allowing ±4% focal variation in the wide sweep gave 35 matches, median 4.12 px, p95 12.17 px. Retain the tighter 879 ±1 px wide setting to avoid lens changes during the steady pan. Matches differ between trials. |
| Mesh sampling | Against the native regional reference at 10–60° the mesh skyline differed by about 0.0013° median, 0.0058° p95 and 0.021° maximum. This compares representations of the terrain only. |

The patch experiment remaps the second image to the first using the two orientations, then searches ±15 px for each 41 × 41 patch below the skyline. It favours high-contrast repeatable features. Weak and large-displacement matches can be missed. The discrepancy exceeds the proposed 3 / 8 px median / p95 goal. Neither test establishes a globally correct pan angle or a surveyed origin. Inspect the 530 / 595 and 533.5 / 590.5 s pairs in particular. The trail uses reviewed left and right limits in [trail.py](../../../../research/spatial_media/prototype/trail.py), skips damaged samples and stops updating before the close-up. All signal remains available during playback.

## Web edition

[Development viewer](https://dev.apolloinrealtime.org/15/station7/) · [AiRT2 deployment](https://github.com/bfeist/apolloinrealtime.org/actions/runs/52622960791) · [Build procedure](../../../../research/spatial_media/prototype/README.md#development-site)

AiRT2 revision `80376ad5f31f61268cd0c2446d77b40ec249ee6d` loads `A15/spatial/station7/e41050a5aa1a/` from the media site. The scoped media sync added five files. The remote check and all five public downloads matched the staged set. A request for MP4 bytes 327680–328703 returned 206. Chrome showed the second sweep moving across the skyline, a clean background with the TV layer hidden at 04:12, and the separate unplaced frame at 01:41. After skipping ahead the selected trail patch replayed its displayed GET 145:40:32. The player is separate from the main mission routes.

## Missing frame follow-up · MAP-FRAMES

Compared exact master IDs against [photo_times.tsv](../surface/photo_times.tsv) and case-sensitive filenames under staged `images/flight/{100,1024,4175}/`. All 107 IDs below are in the master and absent from the LROC list. All 321 filenames were present. This is a presence check, not an exposure-time determination.

| AS15 magazine and frame range | Count | Handling |
| --- | ---: | --- |
| 84-11235–53 | 19 | Stand-up EVA telephoto. [NASA index p. 40](https://www.nasa.gov/wp-content/uploads/static/history/alsj/a15/a15.photidx.pdf#page=40) confirms the change to EVA 1 at 11254. |
| 85-11353–82 | 30 | Stand-up EVA 60 mm. Keep later [window views from 11383](https://apollojournals.org/alsj/a15/a15.postseva.html#1073157) separate. |
| 87-11730–58 | 29 | Stand-up EVA colour sequence. See [ALSJ 11758](https://apollojournals.org/alsj/a15/images15.html#11758). |
| 84-11254 | 1 | [Station 2, first strip](https://apollojournals.org/alsj/a15/images15.html#11254). |
| 84-11347–52 | 6 | [NASA index p. 313](https://www.nasa.gov/wp-content/uploads/static/history/alsj/a15/a15.photidx.pdf#page=313) supports Station 6 through 11349. [ALSJ](https://apollojournals.org/alsj/a15/images15.html#11350) places 11350–52 in orbit. |
| 90-12201–22 | 22 | Station 7 panorama. Keep the sequence even without LROC events. |

The counts include orbital controls and overlap earlier reviews. Do not add them to earlier missing-frame totals. See the [mission register](../../review/issues.tsv) for remaining census work.
