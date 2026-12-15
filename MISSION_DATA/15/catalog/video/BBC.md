# Apollo 15 broadcast coverage

[Progress](PROGRESS.md) · [Source inventory](sources.tsv) · [Visual notes](observations.tsv) · [Review clocks](bbc_review.tsv) · [DVD exclusions](bbc_repeats.tsv)

## Full archive pass, 14 December 2026

[Per-master coverage](bbc_coverage.tsv) · [Review decisions](bbc_decisions.tsv) · [Selected cuts](bbc_cuts.tsv) · [Additional SG markers](bbc_markers.tsv) · [Web manifest](web.tsv)

All 14 masters went through picture and sound analysis. The scan decoded 1,299,877 PAL frames, compared 103,994 pictures with the DVD library and retained 41,828 local SG matches across the transfers. The 131 selected BBC MP4s total 4 h 54 min 34.12 s at source speed. This includes the original three cuts below. Twelve of the 13 contributing masters supply multiple cuts. I-09 is a compilation. Its edited TV excerpts repeat other sources or lack an independently established unique camera view.

### Simulations

The nine affected files total 20 min 49.72 s. This includes the studio rover demonstration, the two EVA simulations and lunar ascent models, animation and instruments. They carry a **SIMULATION** title prefix, simulation=1 in the two delivery tables and a true simulation flag in the JSON. The local **simulations.tsv** lists their filenames and hashes. **videoClips-no-simulations.json** excludes them without changing other clips. No added overlay obscures the source picture. Keep simulations separate from mission camera imagery in the player.

### Method and limits

- The [decisions](bbc_decisions.tsv) account for each full file. An include row identifies reviewed material eligible for timing. Only the bracketed portions in [the final cut list](bbc_cuts.tsv) passed the clock checks. The first three IDs use bbc_alignment.tsv. Other IDs use bbc_markers.tsv, with independent fits even when several cuts use the same SG file.
- Decode four audio channels, check packet continuity and resample at 8 kHz. Search eight-second windows against scheduled SG each second, or every four seconds across the mission for I-09. Use the channel with the most unambiguous matches per master, breaking ties by total score. Some channel pairs differ by about 22 ms. Refine four-second windows on a 1 ms grid within ±40 ms of each broad match. Measurements overlap and do not provide independent estimates of physical timing.
- Split on SG changes, timing jumps or gaps over five seconds. Require at least three matches, under 10 ms maximum fit residual and source bounds bracketed by matches. Preserve native PAL duration and use the index rate once. Leave an occasional one-frame guard where adjacent fits would otherwise overlap. No two BBC selections overlap on the GET clock.
- Use frame-change measurements at 25 fps, picture comparisons at 2 fps against 1 fps DVD references, and visual review of candidates and switches. All 81 previous DVD holds remain excluded. Very short inserts, reframed views, analog damage, sparse audio and low-contrast shots limit completeness. The dense data and QC contact sheets remain under .local/video. The known damaged block on the launch DVD affects the comparison source.
- The six D-04 and DA7443 motion checks used 200 s windows at DA7443 positions 200, 750, 1300, 1900, 2500 and 3000 s. Comparing successive grayscale differences over offsets 1315 to 1327.5 s in half-second steps gave the same 1320.5 s peak every time. Keep D-04 until 1480.28 s and DA7443 from 160 s. Their scheduled clips meet within 42 ms.
- DA7436 shows a close view of the command module at first spray, while D6T4C04 shows the parachutes above it. Spray appears by source 2000.04 s, roughly GET 1062711.8 using SG 600, about 1.2 s ahead of the physical cue 1062713. Retain the broadcast clock. The DVD picture trial remains separate. Aircraft, water recovery and deck views include different perspectives on the same events. Some original signal imperfections remain.
- The DA7329 replay starts a separate SG fit. Include the unique CBS sequence before the earlier animation and the later view from 2506.04 to 2574 s, after the repeated event range. DA7265 includes a shorter simulation before the original selection and several separate Mission Control shots. The DA7453 CBS studio and simulation inserts are distinct from DA7265.

## Initial three web selections, 14 December 2026

[Broadcast cuts](bbc_cuts.tsv) · [SG measurements](bbc_alignment.tsv) · [Local delivery manifest](web.tsv)

| Selection | Source seconds | GET seconds | Markers | Maximum fit residual |
| --- | --- | --- | ---: | ---: |
| Broadcast launch cameras | H-01, 1562.32–1582.72 | −12.357904 to 8.041894 | 23 | 1.1 ms |
| CBS News EVA 2 simulation | DA7265, 1001–1319 | 535021.248544–535339.449491 | 319 | 6.6 ms |
| CBS News lunar ascent animation | DA7329, 1619.52–1685.60 | 618213.716833–618279.802434 | 70 | 1.8 ms |

The launch and ascent trims sit just inside the camera switches. The longer EVA 2 sequence begins after Mission Control and ends before the studio presenters. The two CBS selections are broadcast alternatives to the camera-only edit. Preserve their titles. All 81 DVD holds remain in place.

Using the broad matches as search centres, video_bbc_align.py compares four seconds of channel zero every second with the scheduled SG programme. It interleaves 25 phases of the spectral features at 1 ms spacing over ±400 ms. Retain interior peaks scoring at least 0.35. These overlapping windows measure broadcast sound alignment. Residuals describe the linear fit and cannot establish camera latency or physical event time. Each cut is bracketed by measurements with no gap over five seconds. Apply the fitted rate once in the player.

The initial three clips contain 20,224 decoded PAL fields delivered as progressive frames. First, middle and last pictures matched the source fields within 1.67 mean absolute grayscale levels. The originals and shorter review MP4s remain unchanged.

## Earlier local SD review, 14 December 2026

Play these silent 4:3 H.264 copies with the mission SG programme. They run at 50 progressive frames per source second. Use the table in bbc_review.tsv for playback rate and exclusive GET end. The original four-channel audio stays on the masters. The web index uses the longer cuts above.

| Local video | Source seconds | GET seconds | Evidence |
| --- | --- | --- | --- |
| [Launch broadcast](../../../../.local/video/bbc/BBC-H-LCA1137L-01-launch.mp4) | H-01, 1563–1582 | −11.675 to 7.325 | Six markers from SG 540. Close pad hardware and ignition switches differ from the eight DVD angles. Stop before the distant view. |
| [CBS News EVA 2 simulation](../../../../.local/video/bbc/BBC-DA7265-CBS.mp4) | DA7265, 1144–1292 | 535164.343–535312.432 | 38 markers from SG 573, maximum fit error 13 ms rounded up. The on-screen label identifies a simulation. |
| [CBS News lunar ascent animation](../../../../.local/video/bbc/BBC-DA7329-CBS.mp4) | DA7329, 1622–1684 | 618216.200–618278.200 | 17 markers from SG 579. Trimmed inside the animated burn, before the return to surface TV. |

The launch and ascent markers agree at the 25 ms search resolution. These clocks locate programme sound. Broadcast switching, transmission delay and simulated motion can differ from the timing of physical events. Use the channel names in the review table when displaying these views.

## Initial survey and review leads

The following notes describe the earlier survey. The decisions and coverage tables above supersede its open review leads.

The 14 PAL sources total 51,995.08 s including leaders, signal loss, edits and repeats. The [picture search](../../../../.local/video/bbc/pictures.tsv) compared 1,740 samples at 30 s spacing to 1 fps pictures from 213 cached DVD chapters/angles and eight original launch angles. It uses normalized grayscale images with three central crops. Exclude runs with at least two successive scores of 0.80 or higher on the same chapter advancing 30 ± 3 s per step. The 81 runs on nine masters are conservative holds. Their bounds are inclusive sample positions, not measured cut frames. A run can contain a broadcast insert. Check such inserts separately. Short repeats, held views, reframing and damaged material can escape this screen. Unmatched material stays out until reviewed.

The [delivery comparison](../../../../.local/video/bbc/cut_pictures.tsv) screened 810 frames at 2 fps. At 1178, 1186.5 and 1214 seconds on DA7265, the best DVD positions advanced by one second over one second with both scores at least 0.80. [Side-by-side checks](../../../../.local/video/bbc/pairs.jpg) showed unrelated views at all three positions and at the strongest EVA and launch matches. Repeat after encoding with `uv run python scripts/video/video_bbc.py check-cuts`.

The selected review shots received an additional 2 fps comparison and visual checks of the strongest DVD candidates. High single-frame scores included unrelated cabin and low-detail views. The launch DVD decode reported a damaged MPEG-2 block during comparison. All three review files decoded without errors.

The [audio search](../../../../.local/video/bbc/hits.tsv) found matches on all 14 masters at 178 of 209 sampled times, sampled every 240 s. Four channels can repeat the same programme. Count each time once. The survey searched GET −10000 to 1070000. Dense pilot checks use 4 s steps. The review clocks use channel zero only.

- DA7329 jumps from GET 618278.200 at 1684 s back to 617751.750 at 1924 s. Keep the later repeat out. Check the earlier launch sequence against both D6T2C02 angles.
- DA7436 has a strong SG 600 fit near water contact. Around source 2001 s the spray ring is already large. Hold the recovery transfer pending comparison with D6T4C04 and another visual cue.
- Compare D-04 around 4770 s with DA7443 around 3450 s. Both reach the same DVD 3 sequence. Check Mission Control cutaways for unique coverage. Treat I-09 as an edited compilation.
- Review remaining camera switches and short inserts at full cadence. Never use the complement of the exclusion table as a cut list.

## Rebuild from repository root

Use the existing SG cache, DVD chapter thumbnails and direct launch MKVs. The comparison and SG search use CUDA. The sampling and pilot commands use PyAV. Keep diagnostics under the ignored .local/video/bbc folder. Use a fresh cache if the masters change.

~~~powershell
uv run python scripts/video/video_sources.py --bbc-only --out .local/video/bbc-sources.tsv
uv run python scripts/video/video_bbc.py sample
uv run python scripts/video/video_bbc.py compare
uv run python scripts/video/video_bbc.py sync
uv run python scripts/video/video_bbc.py pilots
uv run python scripts/video/video_bbc.py render
uv run python scripts/video/video_bbc_align.py
uv run python -m pytest -q scripts/video/
~~~

Compare the proposed inventory, local repeats.tsv and bbc_alignment.tsv with the catalog before replacing them. The MOV sound is packed AES3. The MXFs carry 24-bit PCM and 32 extra lines above the 576-line picture. Rendering checks the saved exclusions and audio fit, skips existing files and writes only local review copies. Use the [web build](../../../../scripts/video/README.md) for the longer delivery cuts.

## Rebuild the full scan and selection

Run from the repository root after the survey. The scan caches approximately 422 GB of master copies while processing. The dense command reuses completed measurements. Use a new cache if the masters change. Local picture and sound tables, thumbnails and scores stay under .local/video/bbc/dense. The original runs used 3600 s SG tiles through DA7443. The remaining DA7453, DA7247 and D-04 searches used 300 s tiles. The smaller tiles are now standard, so check matches near tile edges on a fresh run.

~~~powershell
uv run python scripts/video/video_bbc_scan.py
uv run python scripts/video/video_bbc_dense.py
uv run python scripts/video/video_bbc_select.py MISSION_DATA/15/catalog/video/bbc_decisions.tsv
~~~

Compare proposed cuts, coverage and per-cut markers with the catalog. Run the [standard MP4 build and local staging checks](../../../../scripts/video/README.md) for catalogued selections. Keep existing verified encodes when changing trims by using a fresh destination for revisions.
