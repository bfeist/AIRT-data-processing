# Project to-do list

**26 open · 6 blocked**

[Apollo 7 (7)](#apollo-7) · [Apollo 9 (1)](#apollo-9) · [Apollo 11 (2)](#apollo-11) · [Apollo 15 (16)](#apollo-15) · [Apollo 16 (2)](#apollo-16) · [Apollo 17 (4)](#apollo-17)

Each mission register holds the evidence, closure checks and completed work. Edit the register and run `uv run python scripts/issues.py` to refresh this page.

## Apollo 7

[Mission register](MISSION_DATA/7/review/issues.tsv)

| ID | Status | Task | Next step |
| --- | --- | --- | --- |
| ZIP | blocked | T94 T102 T116 missing audio | Locate original transfers via digitization.tsv identifiers and register verified files |
| TIME | open | T100 T109 T119 selected partial clocks leave ends untimed | Check exported gap rows and investigate remaining speech against independent clocks. |
| ROWS | blocked | T120 parked pending Hansen follow-up on the HR1U transfer | Ask Hansen to confirm expected reel contents and locate a pre-export capture, alternate transfer or fresh digitization. Compare any new source with the parked originals. |
| MAP | open | T101 and T106 archived with unresolved labels | Review T101 unmapped channels and T106 CH02/03 against independent speech evidence before changing labels. |
| MULTI | open | T89 T98 T117 selected discontinuous clocks leave gaps untimed | T89 spoken HR2 readout corroborates the catalog sheet. Check each selected interval in timed output and seek additional independent support in the gaps. |
| NEXT | open | Before the next mission review scheduling, restarts, storage and completion reporting with owner | Compare stage batches with rolling tapes under disk limits. Review restart without interrupting denoise, worker recovery and Genus capacity, retry policy, residual files on F/D/Genus, source moves, archive paths and verified counts. |
| T119-RETIME | open | T119 CH26 failed during distributed retiming | Check local resume from 2026-12-18 07:35 and compare CH26 to the failed Genus attempt. Diagnose remote failure separately. |

## Apollo 9

[Mission register](MISSION_DATA/9/review/issues.tsv)

| ID | Status | Task | Next step |
| --- | --- | --- | --- |
| ZIP | blocked | T309 and T336 have no independent Hansen delivery | Locate independent transfers for T309 HR2U and T336 HR1U using catalog/digitization.tsv and compare against the retained originals |

## Apollo 11

[Mission register](MISSION_DATA/11/review/issues.tsv)

| ID | Status | Task | Next step |
| --- | --- | --- | --- |
| MAP-PHOTO | open | EVA photo times differ by up to 331 seconds | Check LM inspection 5894 to 5899 against TV and the Q1 deflector call before retiming |
| MAP-SPIKES | open | Isolated SLDEM2015 pixels can distort a distant skyline | Compare flagged elevations outside NAC coverage with LOLA shot data or independent stereo before using the screened grid for production. |

## Apollo 15

[Mission register](MISSION_DATA/15/review/issues.tsv)

| ID | Status | Task | Next step |
| --- | --- | --- | --- |
| SG-NARA-RETIME | blocked | Retime Apollo 15 30-track tapes once after the final NARA delivery | Update SG playback and catalog/nara_overlap.tsv with each batch. Wait for final delivery confirmation before retiming 30-track. Then do one combined pass covering T510079â€“T510082, T510097â€“T510099 and any further overlaps. |
| SG-107-ECHO | open | T510107 mapped CH15 carries a quieter copy after the main voice | Recover T510107 physical CH18 v2 target and donors from the source archive, measure the later copy across the tape and qualify a shared-map stage 04 rerender. |
| SG-TAIL | open | Other large residuals from the first SG edit | The partial replay at 20458 agrees with TEC 249:01:09 on the original. Check whether that replay belongs in the web edit and recompute scheduled offsets for 646, 652, 654, 655 and 561. |
| SG-IA | open | IA 567 and 568 contain six PAO reports absent from the background edit | Use SG-092-CLOCK results to time six isolated extracts. Check CH15 activity and report transitions in an isolated playback edit, retaining crew calls and the Honeysuckle check. |
| SG-092-CLOCK | open | T510092 and T510090 clocks differ during the IA sleep gap | Measure TEC 133:48 through 134:04 voice on T510090 CH15 relative to T510092 CH34. Check competing copies and row shifts against CH50 and CH7. Test later T510093 against the Honeysuckle check and 569. |
| SG-655 | open | NARA 655 voice offset still unresolved | Separate the late CAPCOM clock from 655 using independent speech and timing evidence. |
| VID-5 | open | Master 5 AS15-9 excluded pending shot review | Compare camera changes against the eight launch views and check cuts near timing gaps. |
| MAP-FRAMES | open | The LROC traverse photo list omits frames on every moonwalk and the stand-up EVA. | Continue the missing-frame census with stand-up EVA and the 11254 and 11348 magazine boundaries. Check ALSJ and NASA 70 mm index against orbital shots. Include the reviewed magazine 87 estimates in the next AiRT2 preview refresh. |
| SG-03190 | open | GOSS 03190 has no IRIG and the IA 600 and T510111 clocks diverge | Check late recovery calls against independent timed events and T510112 before choosing a clock. Keep the waveform transfer separate from the live edit. |
| SG-639-TR4 | open | NARA 639 delivery contains only tracks 1 through 3 | Check the donor inventory for 255-PAOa-639-AAA tr4. If supplied, survey it and recheck the shared map and mix in a new edition. |
| SG-651 | open | NARA 651 tracks 1, 2 and 4 have assumed start offsets | Compare each track with overlapping timed speech and transcript anchors before using it in the final fit. |
| SG-653 | open | Qualify recovered NARA 653 clock and track 3 speech for the press conference | Build an isolated track 3 review across the two switches at file 10566–10570 and 13566–13578 s. Check for lost words, the 578 s ambiguity and TEC p1429-r03 against other feeds. Compare with SG-597. |
| SG-597 | open | IA 597 playback drifts and carries delayed press conference audio | Fit IA drift in isolation against 653, keeping the two programme switches separate. Compare held-out calls with track 3 and T510109 and check both CAPCOM joins. |
| SAMPLE-TIME | open | Two loose rocks and 18 unclassified entries lack a confirmed sampling event | Seek independent LRL intake logs or original field photographs for 15498 and 15558, check curation updates for 15959 and other unassigned numbers. Compare with SCB 6 and 2 transfer records before linking. |
| SAMPLE-ADS | blocked | Refresh Apollo 15 publication links from NASA ADS | With ADS_API_TOKEN available run uv run python scripts/samples/refresh.py 15 --run 20261216 to resume, review ADS matches and apply with --offline --publish. |
| SG-EDITOR | open | Build the private expert transcript editor and import saved corrections | Package the 611 PAO opening and adjacent CAPCOM cuts with stable IDs. Check browser seeking from the editor origin. Pilot timing, speaker, wording, reorder, insert, remove, restore, split and merge. Pull and replay the log. |

## Apollo 16

[Mission register](MISSION_DATA/16/review/issues.tsv)

| ID | Status | Task | Next step |
| --- | --- | --- | --- |
| MAP-SPIKES | open | Isolated SLDEM2015 pixels can distort a distant skyline | Compare flagged elevations outside NAC coverage with LOLA shot data or independent stereo before using the screened grid for production. |
| MAP-PHOTO | open | 69 LROC frame IDs have two candidate times | Compare ALSJ camera activity and TV with both candidate times for each repeated ID. |

## Apollo 17

[Mission register](MISSION_DATA/17/review/issues.tsv)

| ID | Status | Task | Next step |
| --- | --- | --- | --- |
| MAP-TIME | blocked | General Apollo 17 clock correction awaits 30-track audio | After 30-track recovery align the mission transcript then rerun the surface comparison and check rover stops |
| MAP-ROUTES | open | 25 EVA 2 route geometries are null | 5035-40 and 2197-2205 have populated duplicates. Some station 3 IDs lack timed endpoints and five IDs are blank. Compare remaining paths with the original Station 3 traverse drawings |
| MAP-PHOTO | open | Duplicate frame records and differences between LROC and AiRT | Compare EVA 3 repeated panoramas with adjacent frames and EVA 1 frames 20395 to 20399 against the corrected clock |
| MAP-SPIKES | open | Isolated SLDEM2015 pixels can distort a distant skyline | Compare flagged elevations outside NAC coverage with LOLA shot data or independent stereo before using the screened grid for production. |
