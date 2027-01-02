# Project to-do list

[Mission data checklist](MISSION_DATA/CHECKLIST.md) · Compare collection and processing across missions. Counts below cover detailed issues.

**153 open · 14 blocked**

[Apollo 7 (11)](#apollo-7) · [Apollo 8 (6)](#apollo-8) · [Apollo 9 (3)](#apollo-9) · [Apollo 10 (2)](#apollo-10) · [Apollo 11 (4)](#apollo-11) · [Apollo 12 (9)](#apollo-12) · [Apollo 13 (2)](#apollo-13) · [Apollo 14 (6)](#apollo-14) · [Apollo 15 (46)](#apollo-15) · [Apollo 16 (71)](#apollo-16) · [Apollo 17 (7)](#apollo-17)

Each mission register holds the evidence, closure checks and completed work. Edit the register and run `uv run python scripts/issues.py` to refresh this page.

## Apollo 7

[Mission register](MISSION_DATA/7/review/issues.tsv) · [Data checklist](MISSION_DATA/CHECKLIST.md#apollo-7)

| ID | Status | Task | Next step |
| --- | --- | --- | --- |
| ZIP | blocked | T94 T102 T116 missing audio | Locate original transfers via digitization.tsv identifiers and register verified files |
| TIME | open | Eight single-interval plans retain untimed ends, longest on T100, T119 and T109 | Check unplaced speech at the ends against independent clocks, starting with T100 and T119. |
| ROWS | blocked | T120 parked pending Hansen follow-up on the HR1U transfer | Ask Hansen to confirm expected reel contents and locate a pre-export capture, alternate transfer or fresh digitization. Compare any new source with the parked originals. |
| MAP | open | T101 and T106 archived with unresolved labels | Review T101 unmapped channels and T106 CH02/03 against independent speech evidence before changing labels. |
| MULTI | open | T89 T98 T117 selected discontinuous clocks leave gaps untimed | Seek independent timing for unplaced speech in T89, T98 and T117 gaps. Check any extensions against held-out calls. |
| NEXT | open | Before the next mission review scheduling, restarts, storage and completion reporting with owner | Check the first Apollo 8 batch against verified stage counts and recovery receipts. Reconcile remaining Apollo 7 scratch with O: journals before any cleanup. |
| T119-RETIME | open | T119 CH26 recovered locally and archived. Distributed retiming failure remains unexplained | Reproduce Errno 22 with a separate Genus test render and capture the failing operation. Keep the archived local result. |
| T119-PART | blocked | T119 delivered CH23 lacks fragment 30 | Request A7_T119_HR2L_CH23_FD_296-08-10-00_296-08-40-00-30.wav from Hansen and ingest it in a separate edition. |
| HEADS | open | 25 archived channels lack a measured head row | Review independent common speech on the flagged channels, starting with T106. Compare signed delays and strength against measured early and late references. |
| TXT-COMMENTARY | open | Build the separate journal and debrief commentary transcript | Trace AFJ matches to full chapters and check the document index for crew debriefs. |
| RECORDER-GAPS | open | Check inferred recorder windows against reel lists and recorder logs | Match window dates and HR numbers to original shelf and transfer logs. Check recorder downtime and label errors before assigning any tape ID. |

## Apollo 8

[Mission register](MISSION_DATA/8/review/issues.tsv) · [Data checklist](MISSION_DATA/CHECKLIST.md#apollo-8)

| ID | Status | Task | Next step |
| --- | --- | --- | --- |
| ZIP | blocked | Obtain missing T203 and T212 recordings | Seek T203 and T212 per catalog/transfer_request.md. Verify any replacement against reel identities and fragment counts. |
| T208 | blocked | Hansen A8_T208 contains Apollo 12 T593 launch audio. Locate the actual Apollo 8 HR2U transfer. | Obtain an independent A8_T208 capture from Hansen. Keep this delivery out of Apollo 8 GET, companion timing and publication. Check any replacement as a separate edition. |
| GAPS | open | Seek additional timing evidence for unplaced audio on ten tapes, nonblocking | Compare new verified peer audio with the selected unsupported ranges, especially a genuine T208 with T209. Try independently timed SG audio and verify held-out calls. Leave approved editions unchanged. |
| TXT-COMMENTARY | open | Build the separate journal and debrief commentary transcript | Check the AFJ document index for crew accounts and compare the medical debrief with timed events. |
| T213 | open | Verify T213 production timing, delivery and unsupported ends | Resume the mission and run uv run python research/apollo8_check_placement.py A8_T213 after delivery. |
| RECORDER-GAPS | open | Check inferred recorder windows against reel lists and recorder logs | Match window dates and HR numbers to original shelf and transfer logs. Check recorder downtime and label errors before assigning any tape ID. |

## Apollo 9

[Mission register](MISSION_DATA/9/review/issues.tsv) · [Data checklist](MISSION_DATA/CHECKLIST.md#apollo-9)

| ID | Status | Task | Next step |
| --- | --- | --- | --- |
| ZIP | blocked | T309 and T336 have no independent Hansen delivery | Locate independent transfers for T309 HR2U and T336 HR1U using catalog/digitization.tsv and compare against the retained originals |
| TXT-COMMENTARY | open | Build the separate journal and debrief commentary transcript | Follow AFJ references to locate debriefs and inventory the full chapter sequence. |
| RECORDER-GAPS | open | Check inferred recorder windows against reel lists and recorder logs | Match window dates and HR numbers to original shelf and transfer logs. Check recorder downtime and label errors before assigning any tape ID. |

## Apollo 10

[Mission register](MISSION_DATA/10/review/issues.tsv) · [Data checklist](MISSION_DATA/CHECKLIST.md#apollo-10)

| ID | Status | Task | Next step |
| --- | --- | --- | --- |
| TXT-COMMENTARY | open | Build the separate journal and debrief commentary transcript | Match crew and photo debrief passages to AFJ events and check overlap. |
| RECORDER-GAPS | open | Check inferred recorder windows against reel lists and recorder logs | Match window dates and HR numbers to original shelf and transfer logs. Check recorder downtime and label errors before assigning any tape ID. |

## Apollo 11

[Mission register](MISSION_DATA/11/review/issues.tsv) · [Data checklist](MISSION_DATA/CHECKLIST.md#apollo-11)

| ID | Status | Task | Next step |
| --- | --- | --- | --- |
| MAP-PHOTO | open | EVA photo times differ by up to 331 seconds | Check LM inspection 5894 to 5899 against TV and the Q1 deflector call before retiming |
| MAP-SPIKES | open | Isolated SLDEM2015 pixels can distort a distant skyline | Compare flagged elevations outside NAC coverage with LOLA shot data or independent stereo before using the screened grid for production. |
| VID-JSC | open | Compare the two restoration sets to the DVD EVA | Ask for source and timing logs for each restoration reel, including duplicated margins. |
| TXT-COMMENTARY | open | Audit the separate journal and debrief commentary transcript | Trace the merged rows to both journals and compare them with the original crew debrief. |

## Apollo 12

[Mission register](MISSION_DATA/12/review/issues.tsv) · [Data checklist](MISSION_DATA/CHECKLIST.md#apollo-12)

| ID | Status | Task | Next step |
| --- | --- | --- | --- |
| VID-JSC | open | Identify overlap in the two camera-failure masters | Compare start and end events for 725252/2 and 743570/5 with the first four DVD chapters. |
| ZIP | blocked | Missing 13 of 35 Hansen audio ZIPs | Obtain the 13 missing transfers per catalog/transfer_request.md, verify identities and retain the separate T593 duplicate. |
| T590 | open | Check T590 ends against the missing T591 recording | Compare the unplaced opening and closing speech with T591 after delivery. |
| T599 | open | Identify T599 CH02 and check recorded tracks 09 and 28 | Compare CH02 with independently identified Flight Plans and Track Left calls on adjacent HR1 reels. Keep both track numbers unassigned pending evidence. |
| SHEETS | open | Check the recorder 2 change on T605 CH13 at GET 100 hours | Compare the T605 CH13 waveform around GET 100 h with independently identified Booster and ALSEP calls. The missing T606 may supply a reference. |
| T593 | open | Check T593 against T592 and T594 at the unplaced ends | Test shorter waveform matches against T594 CH12 and withhold CH04 and CH27. Check the lead against T592 independently. Preserve both ends until verified. |
| T597-T598 | open | Review interval placement and unresolved head rows on T597 and T598 | Test short-window drift on T598 CH20 against T599 CH22, withholding CH19. Recheck T597 against T598 and T599 for matching end calls and row evidence. |
| HYBRID | open | Check the T616 local timing excursion near GET 195:28:32 | Compare raw T616 CH30 phase and independent calls with T617 across GET 703705–703726. Verify the interior seconds on a separate test render before changing any shared map. |
| TXT-COMMENTARY | open | Build the separate journal and debrief commentary transcript | Match technical debrief pages to both journals and check for repeated excerpts. |

## Apollo 13

[Mission register](MISSION_DATA/13/review/issues.tsv) · [Data checklist](MISSION_DATA/CHECKLIST.md#apollo-13)

| ID | Status | Task | Next step |
| --- | --- | --- | --- |
| TXT-COMMENTARY | open | Audit the separate journal and debrief commentary transcript | Resolve the blank times against source chapters and recover attribution before merging debrief excerpts. |
| REEL-IDS | open | Identify NASA reel numbers for T911 through T927 and resolve the T716 and T717 box discrepancy | Obtain reel and sticker images or a NASA-to-NARA transfer log for 911 through 927 AAB and check the original pull records for 931 and 932 AAB. |

## Apollo 14

[Mission register](MISSION_DATA/14/review/issues.tsv) · [Data checklist](MISSION_DATA/CHECKLIST.md#apollo-14)

| ID | Status | Task | Next step |
| --- | --- | --- | --- |
| VID-JSC | open | Locate the EVA 2 closeout and equipment jettison on tape | Check 718327/1 end time against D4 T6 and T7 and compare EVA 1 reel boundaries. |
| TXT-COMMENTARY | open | Build the separate journal and debrief commentary transcript | Compare both journals with the technical debrief and identify event times for unique excerpts. |
| MCC-090 | blocked | T509090 has unsupported recording ends | Compare the tail with T509094 and T509091 when verified overlap is available. Check SG calls and review the native-only candidate without extrapolation. |
| MCC-091 | open | Verify T509091 shared rendering after the IRIG split | Check the production hybrid_maps/A14_T509091/selection.json and evidence.json, then all 29 stage 05b render receipts and the independent timing review. |
| MCC-095 | open | Verify T509095 interval head rows and review the tail | Compare production decisions and head_rows.json with the replay after restore. Check CH10 and the last four intervals from 54031.879 s against T509094 and independent speech. Verify GET outside the native span separately. |
| MCC-098 | open | Verify T509098 capture recovery on restored originals | Verify the production offset report and check that stages 04 and 05 used the same measured origins. |

## Apollo 15

[Mission register](MISSION_DATA/15/review/issues.tsv) · [Data checklist](MISSION_DATA/CHECKLIST.md#apollo-15)

| ID | Status | Task | Next step |
| --- | --- | --- | --- |
| SG-NARA-RETIME | blocked | Retime Apollo 15 30-track tapes once after the final NARA delivery | Update SG playback and catalog/nara_overlap.tsv with each delivery. Wait for final delivery confirmation before retiming 30-track. Then do one combined pass covering T510073, T510079 through T510084, T510086 through T510090, T510092 through T510095, T510097 through T510099 and any further overlaps. |
| SG-107-ECHO | open | T510107 mapped CH15 carries a quieter copy after the main voice | Recover T510107 physical CH18 v2 target and donors from the source archive, measure the later copy across the tape and qualify a shared-map stage 04 rerender. |
| SG-TAIL | open | Other large residuals from the first SG edit | Check whether the 649 partial repeat belongs in the web edit and recompute scheduled offsets for 646, 652, 654 and 655. Use the verified 561 result as a replay control. |
| SG-IA | open | Two IA 568 sleep reports still lack independently timed playback | Seek the next time-coded recording after 135:45 or qualify the T510092 to T510093 handoff for the two remaining IA 568 excerpts. Check for live speech at both cuts and retain the Honeysuckle check. |
| SG-092-CLOCK | open | T510092 and T510090 clocks differ during the IA sleep gap | Test 090 CH7 and 092 CH50 and alternate Endeavour feeds around 630 file seconds 15607–16696 against the measured head rows. Use the later Honeysuckle check and 569 to bridge to 093. Keep SG-NARA-RETIME on hold. |
| SG-655 | open | NARA 655 voice offset still unresolved | Separate the late CAPCOM clock from 655 using independent speech and timing evidence. |
| VID-5 | open | Master 5 AS15-9 excluded pending shot review | Compare camera changes against the eight launch views and check cuts near timing gaps. |
| MAP-FRAMES | open | The LROC traverse photo list omits frames on every moonwalk and the stand-up EVA. | The documented 16 mm camera check comes after this interval. Inspect the start of the original magazine F for any earlier coverage of Irwin's walk. Compare the rover track pattern with new controls. Determine orbital GETs for 11350–52 using the ground track and Langrenus lighting. Resolve the four disputed flag seconds together with the Irwin EVA 2 timing cues. |
| SPACE-TERRAIN | open | Select and validate the offline reference terrain for Hadley | Check the 2 m confidence encoding with the source team or product-specific documentation. Compare overlap against independent laser tracks and test a second station and withheld photo before stitching. Check local clearance at the Station 7 rake approach against independently scaled terrain. |
| SPACE-PHOTO | open | Resolve the remaining photo positions and check estimated bearings and times | Check the 11242–43 pan order and 12259–61 target names against independent landmarks. Cross-check 11751–52 and test the 27 shadow estimates against TV or independent ground features. For the 350 position-only scans seek additional controls on repeated ground and rover details. Resolve 11867–71 under MAP-FRAMES before pinning. Resolve SPACE-FLAG-TIME and compare the fitted pole against an independent landmark. |
| SPACE-TV | open | Recover missing TV directions and check pan and zoom estimates | Compare the tearing around 596.6 s on a second transfer. Calibrate row scale against the two 530 / 595 bands and the remaining 533.5 / 590.5 outlier. Try independent mount and equipment controls in 53, 93 and 63, then rescore the unused returns. Check cut 17 against the revised 16 and look for cleaner fields at the three signal breaks in 13. Check the Station 2 zoom centre against another transfer. |
| SPACE-POS | open | Separate camera location from direction | Check wheel contacts against local stereo topography and obtain the bracket axis and lens offsets. Resolve the Station 7 crest conflict, tripod locations, absolute flag scale and the closeout and final park struts on additional photos. Test a separately scaled translated view at Spur and compare the off-frame flag assignments under SPACE-FLAG-TIME. |
| SPACE-VIEW | open | Check TV trail accuracy on repeated seeks and remove moving crew from the trail | Measure retained suit pixels and missing ground on labeled clips, especially dark suits and bright terrain. Check repeated backward seeks, subsecond losses and delivery latency on slow sources. |
| SPACE-SCALE | open | Validate photo and TV estimates at independent sites and measure review time | Reserve independent station controls and an Apollo 17 sequence before refitting. Record review time and check unseen ridge landmarks, bearing transfer and position uncertainty. |
| SG-03190 | open | GOSS 03190 has no IRIG and the IA 600 and T510111 clocks diverge | Check late recovery calls against independent timed events and T510112 before choosing a clock. Keep the waveform transfer separate from the live edit. |
| SG-616-CLOCK | open | 616 has no confirmed IRIG after GET 049:04:47 | Check the next overlapping timecoded delivery against 616 and IA 549. Use shared calls to bound the late drift without treating T510080 as independent evidence for its own fit. |
| SG-651 | open | NARA 651 tracks 1, 2 and 4 have assumed start offsets | Compare each track with overlapping timed speech and transcript anchors before using it in the final fit. |
| SG-653 | open | Qualify recovered NARA 653 clock and track 3 speech for the press conference | Build an isolated track 3 review across the two switches at file 10566–10570 and 13566–13578 s. Check for lost words, the 578 s ambiguity and TEC p1429-r03 against other feeds. Compare with SG-597. |
| SG-597 | open | IA 597 playback drifts and carries delayed press conference audio | Build an isolated audition with track 3 across the two programme changes and check for lost words. Check the first six seconds at the incoming join. Align the outgoing join to the measured programme and check for one copy of each call. |
| SAMPLE-TIME | open | Two loose rocks and 18 unclassified entries lack a confirmed sampling event | Seek independent LRL intake logs or original field photographs for 15498 and 15558, check curation updates for 15959 and other unassigned numbers. Compare with SCB 6 and 2 transfer records before linking. |
| SAMPLE-ADS | blocked | Refresh Apollo 15 publication links from NASA ADS | With ADS_API_TOKEN available run uv run python scripts/samples/refresh.py 15 --run 20261216 to resume, review ADS matches and apply with --offline --publish. |
| VID-JSC | open | Resolve the post-ascent TV and trans-Earth differences | Check 718270/1 and 718320/1 against D6 T2, request the 718384/1 and 718295/1 breakdown and verify 718317/2 vehicle. |
| SG-EDITOR | open | Build the private expert transcript editor and import saved corrections | Package the 611 PAO opening and adjacent CAPCOM cuts with stable IDs. Check browser seeking from the editor origin. Pilot timing, speaker, wording, reorder, insert, remove, restore, split and merge. Pull and replay the log. |
| SG-PAO-OVERLAP | open | Review remaining PAO and journal overlaps in the combined transcript | Recheck misplaced rows under GET 4–10 h on pages 20–21, 225–227, 956, 1024 and 1093–1094 against their own recordings. Compare the page 1124 headers and AFJ entries against the actual 649 programme, then check the remaining pairs by source ID and audio. |
| CH11-RECOVERY | open | Render repaired CH11 on T510082 and recover CH11 on T510084 in the next edition | At the next approved processing pass, use the corrected fragments from O originals in a separate edition. Recheck capture offsets, common motion maps and recorded positions. Coordinate mission timing with SG-NARA-RETIME. |
| MCC-HGX-QUALITY | blocked | Both HGX passes can agree on a wrong glossary expansion | Leave 06b dormant. If the owner reopens this experiment, compare the Hansen acronym test on a separate channel against the audio and measure elapsed time. |
| TXT-COMMENTARY | open | Complete the Apollo 15 journal and debrief commentary transcript | Compare the crew and systems debrief pages with journal quotations and time unique excerpts. Verify the Apollo 17 rover link lead against the original animation. |
| CREDITS-PAGE | open | Reconcile Apollo 15 source credits and build the website credits page | Match the [credits draft](MISSION_DATA/15/catalog/credits.md) to the selected AiRT2 edition. Check use of Javier Anderson's tables and confirm film transfer credits. Build the page and retain photo and journal credits in context. |
| CREDITS-LROC | open | Reconcile the Hadley map display credit with current LROC guidance | Check the selected map, preview and credits page against the [LROC policy](https://lroc.im-ldi.com/about/terms). Use the current image tag in new displays and keep the original research byline. |
| CREDITS-UTD | open | Credit the UT Dallas tape recovery students and staff by name | Match the UT Dallas operator and processing roster to the tape sessions. Confirm names, roles and approved visuals with Hansen and Slater for the digitization feature. |
| MAP-ALSEP-WALK | open | Irwin disappears while carrying the ALSEP on EVA 1 | Register 11470 and 11471 to the crater and track crossings in M122184104R. Test joins to the LM and Central Station against 124:23:41, 124:26:09 and 124:26:51. |
| MAP-ROVER-PACE | open | Rover timestamps compress parts of all three drives | Check the EVA 3 turns against the 166:32:32 to 166:34:20 calls and the Dune DAC frames against 146:47:15. Test local timing between confirmed features. |
| MAP-ROVER-STEER | open | EVA 2 steering test and short stops are missing from playback | Compare the wheels and Solar Wind Collector in the two frames. Locate the reported doublet against the 143:14:07 heading and test both proposed stops. |
| MAP-RETURN-WALKS | open | Two return walks on EVA 3 are marked as rides | Bound Irwin’s return with the 166:45:23 departure call and 166:46:52 navigation readings. Compare Scott’s 1725 and 1735 paths with the final TV pan and 167:52:09 call. |
| SPACE-TV-SOURCE | open | Identify mixed footage and missing downlinks before spatial playback | Check an independently timed original of D6 T2 C2 and recover the continuous C9 transmission around 211:23. Resolve the D3 T2 C2 insert, D4 T2 C1 identity and D5 T2 C38–39 clock against independent cues before release. |
| SPACE-TV-CONTROL | open | Resolve conflicting fixed objects and TV trajectories | Check the gnomon range with overlapping scans, remeasure lens parallax on the rack and hold out a full sweep at Station 6. Test the 155 one-sample gaps with new ground tracks before joining them. Check the two ALSEP identities under SPACE-ALSEP and the unstable cut 82 sample 865 fit before transferring poses. Measure the early Falcon rack steps at full cadence and compare the lander centre against the model. Check cut 25 ridge and flare on a second transfer before placing samples 141–398. |
| SPACE-FLAG-TIME | open | Resolve the four early flag portraits of Scott and the crew swap | Match the first pair's film viewpoints and arm positions to the setting calls and test repeated exposures per salute. Reconcile the Irwin paths and the two source credits before changing any times. |
| SPACE-REVERSE | open | Check absolute scale and motion in the reverse TV trials | Measure a second translated camera baseline and a local surface at Spur. Check against reserved objects and an independent picture clock. Check the Station 8 pause against separate start and completion cues before revising movement timing. |
| SPACE-ALSEP | open | Reconcile the Central Station and seismic bearings | Check the blanket centre and both instrument centres on independent orbital images. Refit cut 48 yaw and scale from a separate ridge. |
| TRAJ-CAMERA | open | Resolve suspect camera state vectors and clock differences | Verify the two display sign corrections on the original scans and compare M-2744 against adjacent positions. Compare the anomalous CTE fields with source scans, starting with P-9561. Recheck M-0476, M-1429 and M-2538. Record supported corrections separately, compare against GRS and rebuild the arc list. |
| TRAJ-GRS | open | Check Apollo 15 spectrometer trajectory records against independent data | Obtain the IBM merge layout and check the two clock transitions against the archived X-ray records, especially near GET 200:38 and 202:33. Check gaps on revolutions 13, 45 and 47. |
| TRAJ-COAST | open | Reconstruct and test both Earth–Moon coasts | Check 003:33:49.5 against the AS-510 flight evaluation and tracking. Test TLI and entry velocity residuals. Verify return frame against the archived X-ray records. |
| TRAJ-OVERLAY | open | Project Apollo 15 orbital photographs on the 3D Moon | Check held-out landmarks, 91 recovered poses and sweep timing. Classify outside_tables.tsv before adding any more projections. Test deployed CORS and WebGL when published. |
| TRAJ-DISK | open | Check crew photo times inferred from the Earth disk | Recheck lens changes and crop using film borders, independent cloud orientation and the flight plan. Verify the presumed 13136 time and orientation before transferring its scale. Compare alternate 80 mm fits. |
| TRAJ-CRATERS | open | Match craters in each spacecraft photo to refine exposure time and location | Deferred by owner. Review each timed and untimed spacecraft frame from lunar approach through orbit and return, including CSM and LM. Test AS15-91-12353 (Newcomb) and 12357 (Kirchhoff) with the 250 mm lens on revolution 1, allowing for track clock uncertainty. Also test the 215:00:39 group. Match crater patterns to lunar coordinates and test candidate passes against vehicle trajectory, lens, lighting and film order. Check mapping and panoramic projections independently. |
| TRAJ-HIRES | open | Link high-resolution panoramic and mapping photos and rename the “Space Photos” tab to “Panoramic and Mapping Photos” | Match each camera ID to its archive page and verify the largest available whole-frame link. Check additional archive entries separately. Offer the link alongside the preview and update the tab label while keeping crew photography and the full flight path accessible. |

## Apollo 16

[Mission register](MISSION_DATA/16/review/issues.tsv) · [Data checklist](MISSION_DATA/CHECKLIST.md#apollo-16) · [Processing checklist](MISSION_DATA/16/TODO.md)

| ID | Status | Task | Next step |
| --- | --- | --- | --- |
| SRC-MANIFEST | open | Hash the original recordings and freeze the source manifest | Create raw_manifest.tsv with paths, byte counts, checksums and provenance. Compare IA checksums and document mismatches. |
| SRC-REELS | open | Build sg_reels.tsv with recorder, channel and programme identities | Map the NASA index, PAO ranges, file durations and alternate 700–702 transfers. Identify launch-visit, highlights, recovery and non-flight material. |
| SG-CLOCK | open | Establish the flight clock changes and compare recorder time with actual GET | Decode both channels through the reels. Check coherent days and advancing seconds. Locate the first change in the 682 audio and verify which clocks changed when against PAO, TEC and GMT. |
| SG-CHANNELS | open | Prepare the correct channel and listening speed for each source | Compare both channels along each recording. Isolate 737 right at half speed for speech, retain the left tones and separate 710 recovery feeds. Preserve the sample conversion back to the original. |
| SG-ASR | open | Transcribe every numbered recording from start to finish with word times | Set explicit Apollo 16 input, transcript and evidence roots. Run the verified channel selections including both versions of 700–702 and retain chunk receipts and settings. |
| SG-EXTRA | open | Transcribe and classify the launch recordings, highlights and NARA excerpts | Decode selected MP3s with preserved offsets and transcribe relevant audio. Compare the two Track 07 versions. Keep unrelated material separate. |
| SG-ASR-QA | open | Verify transcript chunks and align word starts to the audio | Run verify on the selected store. Inspect silence, missing chunks, repeated text, VAD gaps and collapsed words. Refine uncertain starts with forced alignment. |
| TXT-SNAPSHOT | open | Freeze the technical, PAO, onboard and journal editions | Record page order, hashes, source URLs and missing pages. Reconcile snapshots against the local scans. |
| TXT-PRINT | open | Extract and proof the technical, PAO, CM and LM transcripts | Adapt page headers, tape changes, day fields and OCR. Keep source IDs for time and wording decisions. |
| TXT-JOURNAL | open | Parse the complete Flight Journal and Surface Journal | Extract dialogue blocks, timestamps, speaker labels, editorial spans, media links and onboard sections with stable IDs. |
| TXT-SPEAKERS | open | Resolve speakers, callsigns and simultaneous conversations | Map crew, CAPCOM and PAO changes. Distinguish onboard, downlink, uplink and concurrent CSM and LM exchanges. |
| TXT-WORDS | open | Separate spoken words from annotations and reconcile competing readings | Compare printed and journal utterances, listen to disputes and document corrections outside the dataset. |
| TRANSCRIPT | open | Assemble the corrected dialogue with one resolved GET per utterance | Reconcile TEC and PAO with AFJ and ALSJ. Separate live, onboard and simultaneous conversations. Use only the resolved GET in working rows and document corrections outside the dataset. |
| TXT-COMMENTARY | open | Build the separate journal and debrief commentary transcript | Retain linked AFJ and ALSJ comments and compare the ALSJ debrief chapter with the original scan. Keep recorded PAO openings in dialogue. |
| SG-IRIG | open | Decode timecode through both channels and map valid runs and breaks | Measure advancing labels, marker spacing, day and rate across the full sources. Check carrier speed and the strong 737 left tones. |
| SG-PAO | open | Identify PAO interruptions before matching crew and CAPCOM | Match ASR words to PAO announcements. Save reel intervals, source event IDs and confidence in sg_pao.tsv. |
| SG-ANCHORS | open | Match full word transcripts to TEC, AFJ and ALSJ utterance starts | Find distinctive phrase votes and local offsets, then refine onsets with neighboring calls. Save sg_offsets.tsv, sg_anchors.tsv, rejected candidates and coverage by reel. |
| SG-EDIT | open | Mark source cuts, recorder stops, alternate transfers, silence and replays | Trace repeats back from the 701 announcement, compare both channels and both editions at cuts, then index each jump, silence and replay against TEC and PAO. |
| SG-REPLAYS | open | Trace repeats to first broadcasts and freeze the excluded intervals | Compare waveform matches, PAO playback announcements and TEC sequences. Record sg_refit/exclusions.json and sg_web/replays.tsv. |
| SG-DRIFT | open | Fit a gradual drift curve to each reel using verified transcript anchors | Use native sample coordinates with the correct nominal speed. Compare robust linear and quadratic drift on held-out time blocks. Allow separate offsets across verified cuts. Review sparse spans separately. |
| SG-DRIFT-QA | open | Check each proposed speed curve against independent evidence | Use withheld utterances, coherent IRIG, overlapping reels and independently timed pictures. Review high residuals and unsupported ends. |
| SG-EVA1 | open | Verify both handoffs and unique coverage on EVA 1 reel 737 | Extend both waveform matches to their boundaries and time the intervening speech locally against TEC and TV. |
| SG-WAV | open | Render speed-corrected WAVs from approved curves | Apply the inverse speed map once, preserve channels and generate hashes, source-to-output times and the delivery manifest. |
| SG-HANDOFF | open | Choose live sources and check both sides of every handoff | Build edits and edges from waveform overlaps. Audit PAO-only intervals, sleep, loss of signal, recovery and missing material. |
| SG-SCHEDULE | open | Build the GET playback schedule and measure coverage | Record offsets and exclusive ends in catalog/sg_web/clips.json. Generate manifest.json and preview sgAudio.json. |
| SG-MEDIA | open | Encode and verify the SG MP3s and index | Measure levels, encode the reviewed edition and stage SG_audio with receipts. Rebuild the index from the same schedule. |
| SG-ONSETS | open | Audit transcript onsets against the actual scheduled audio | Run the onset audit with the final map and direct observations. Review disagreements manually where Mission Control corroboration is absent. |
| TXT-EXPORT | open | Export and check utteranceData.csv and commentary | Write the reviewed Apollo 16 edition with stable speakers, resolved times, original wording and separate editorial notes. |
| DVD-EXTRACT | open | Finish chapter and angle extraction from all six original DVDs | Cache chapter streams with every audio track under .local/airt16. Start with D01T13 angles 1–5 versus T14–18, then the EVA TV. Reconcile still chapters and check the two empty slots against menu navigation. |
| DVD-ANGLES | open | Compare duplicate launch titles, alternate angles and gallery material | Compare full picture sequences and sound, including the D05T09 composite and its separate views. Log source intervals and duplicate decisions. |
| DVD-ASR | open | Transcribe all relevant DVD and broadcast soundtracks with word times | Preserve each track before filtering. Compare dialogue to the reconciled transcript and identify dubs, PAO, repeats and silence. |
| DVD-AUDIO | open | Screen entire DVD soundtracks for timecode and live speech | Scan all available channels beyond the openings, including material under titles. Keep coherent date sequences. Match live calls to original reels and flag dubs, clock jumps, repeats and silence. |
| DVD-CLOCK | open | Resolve the 5.26 s difference between Disc 2 and reel 659 | Recheck Young at 008:54:24 and the suspect audio matches at DVD seconds 0 and 768. Compare the TEC and PAO pages, live calls before and after TV and visible events. |
| DVD-FITS | open | Match DVD audio densely to the corrected SG schedule | Keep multiple candidates until repeats are resolved. Fit local runs, separate jumps and log rejected points and uncovered intervals. |
| VID-SYNC | open | Identify the FR masters and verify film timing independently of added sound | Identify the shots in FR-9342 and FR-9347 and compare their sound and BBC recovery coverage with live SG and event times. |
| VID-BBC | open | Review BBC coverage for original pictures, dubs and repeats | Inventory Apollo 16 masters and match the recovery coverage to crew and PAO calls. Classify studio inserts, simulations and reused film. |
| DVD-EDIT | open | Recover original moving pictures and remove editorial inserts | Review launch and EVA 1 at field rate, split picture and sound changes independently, and log every retained or held interval. Remove titles, stills, simulations and composites. Keep distinct camera angles. |
| VID-PICTURE | open | Check camera timing, cadence and visual landmarks on every retained shot | Check field order, telecine, film speed, repeated or missing frames and offsets from dubbed audio. Seek a second independent visible event. |
| VID-REVIEW | open | Render and review the cut list and local playlist | Build catalog/video/clips.tsv and generate review copies from the original sources with cue sheets and separate records for held shots. |
| VID-ENCODE | open | Encode clean, silent web clips from approved originals | Bind source hashes, trim decisions, camera IDs, selected cadence, audio policy and playback offsets to each output. |
| VIDEO-WEB | open | Stage verified video and check videoClips.json against the rendered files | After picture review, encode individual silent cuts, bind trims, clock fits, offsets and paths to hashes and stage approved indexes under A16. |
| PHOTO-SPACE-GAPS | open | Reconcile five AFJ film groups absent from the flight scan inventory | Compare each AFJ exposure and chart with the NASA index and locate matching 70 mm, UV and 35 mm scans. |
| PHOTO-METRIC-1372 | open | Resolve the missing Apollo 16 mapping browse image | Compare the archive scan for AS16-M-1372 with the staged thumbnail and adjacent frames. Check the two zero corner pairs against landmarks. |
| PHOTO-SELECT | open | Select the best scan and orientation for each exposure | Review magazines, alternate scans, borders, rotations and dark or bright scenes. Identify six charts separately. |
| PHOTO-WEB | open | Generate the native 4175, 1024 and 100 flight image sets on Britannia | Compare originals with existing versions across dark sky, bright terrain, Earth and cabin frames. In a separate tree, stage native scans from the preferred sources in `4175/` in place of `full/` and regenerate `1024/` and `100/` at the correct sizes. |
| MAP-PHOTO | open | Resolve the 69 repeated LROC photo IDs with conflicting times | Compare ALSJ camera activity and TV with both candidate times for each repeated ID. |
| PHOTO-MASTER | open | Build A16_photos.csv with exposure times, captions and source evidence | Cross-reference the photographic index, magazines and timed TV. Keep one master row per flight scan with unresolved times blank. Exclude charts and identify duplicates. |
| PHOTO-INDEX | open | Export photoData.csv and test image URLs and ordering | Check the master with flight end 265:51:05. Export only ready rows, preserving unresolved times in the master. |
| PHOTO-PUBLIC | blocked | Publish and verify the approved flight images | After PHOTO-WEB, obtain release authorization. Inspect dry runs for both hosts and restrict the upload to approved files under `A16/images/flight/`. |
| FP-PAGES | open | Match plan versions, page scans, printed numbers and revisions | Map 20 plan PDFs and companion material to page IDs, effective revisions and physical page positions in flight_plan/fp_pages.tsv. |
| FP-OCR | open | Read page geometry, time rulers, OCR and activity blocks | Adapt the reader for Apollo 16. Compare text layers with scans and preserve page coordinates. |
| FP-ACTUAL | open | Match flight-plan updates to actual mission events | Link read-ups and delays to recorded dialogue, the mission report, signal worksheet and Apollo by the Numbers. |
| FP-MEDIA | open | Render and verify all plan page sizes | Stage the page images under A16 with input and output hashes. |
| PLAN | open | Build flightPlanData.json and verify timed page navigation | Map PDF positions to printed pages, separate planned times from actual GET and compare orbit and signal changes against documented events. |
| NAV | open | Build the table of contents, mission stages and crew status | Generate TOCData.csv, missionStagesData.csv and crewStatusData.csv from reviewed milestones and crew records. |
| MAP-TIME | open | Verify EVA clock origins and align tracks to dialogue and photographs | Check each EVA start, suit and rover visibility, stops and station changes against independent GET events. |
| MAP-SPIKES | open | Verify suspect terrain heights against independent elevation data | Compare flagged elevations outside NAC coverage with LOLA shot data or independent stereo before using the screened grid for production. |
| MAP-EXPORT | open | Export surfaceCrew.json and check terrain and traverse playback | Use Descartes coordinates and verified EVA clocks for crew and rover tracks, station overlays and terrain. |
| SAMPLE-CATALOG | open | Reconcile the sample inventory, catalog documents and specimen IDs | Stage the catalog, reference documents, specimen metadata and link checks. Resolve duplicates and missing records. |
| SAMPLE-BAGS | open | Reconcile sample bags, stations and return containers | Cross-check container numbers, transfers, splits and collection contexts against geology transcripts and catalogs. |
| SURFACE-SAMPLES | open | Connect sample collections to the surface timeline | Build catalog/samples/events.tsv by matching station, bag and sample IDs to dialogue, photographs and original moving footage. Check traverse positions against the same GET. |
| SAMPLE-PAPERS | open | Refresh and validate the specimen bibliography | Stage references for the reconciled specimen list. Review ambiguous sample numbers and duplicate records. |
| SAMPLE-WEB | open | Build the sample guide, inventory, details and publication indexes | Generate the Apollo 16 guide, metadata, specimen pages and cross-links to stations and photos. |
| EDITION-PILOT | open | Build and review the landing and EVA 1 playback trial | Combine the approved schedule, speech, pictures, navigation and photo seeks. Extend through both EVA 1 handoffs. |
| EDITION | open | Check the full Apollo 16 timeline without Mission Control loops | Build a landing trial at 104:16:08–104:41:26, extend through EVA 1, and integrate approved audio, video, dialogue, navigation and photographs. |
| WEB-CHECK | open | Validate indexes, paths and staged media together | Regenerate previews, run shared tests and reconcile manifests against the A16 staging roots and AiRT2 indexes. |
| WEB-MEDIA | open | Publish authorized audio, film and supporting media and verify downloads | After approval inspect both dry runs, scope transfers to approved paths and prevent deletions. |
| WEB-APP | open | Release and verify the AiRT2 mission configuration and indexes | After authorization deploy the reviewed Apollo 16 configuration and indexes with their matching media edition. |
| VID-MOCR | blocked | If 30-track recordings arrive, check the seven films with added room audio | Once Apollo 16 30-track arrives, identify the timed CAPCOM and relevant MOCR channels. Match distinctive room speech to them shot by shot and record source positions, tape, channel, GET and any edits or drift. |
| VID-JSC | open | Account for the longer DVD EVA 2 and shorter trans-Earth program | Request the EVA 2 part boundaries and 718323/1 log, then check the separate LRV sun-angle source. |
| RECORDER-GAPS | open | Check modeled recorder windows from terminal countdown through recovery | Compare both recorders with shelf lists and operating logs. Check downtime before assigning IDs. |

## Apollo 17

[Mission register](MISSION_DATA/17/review/issues.tsv) · [Data checklist](MISSION_DATA/CHECKLIST.md#apollo-17)

| ID | Status | Task | Next step |
| --- | --- | --- | --- |
| MAP-TIME | blocked | General Apollo 17 clock correction awaits 30-track audio | After 30-track recovery align the mission transcript then rerun the surface comparison and check rover stops |
| MAP-ROUTES | open | 25 EVA 2 route geometries are null | 5035-40 and 2197-2205 have populated duplicates. Some station 3 IDs lack timed endpoints and five IDs are blank. Compare remaining paths with the original Station 3 traverse drawings |
| MAP-PHOTO | open | Duplicate frame records and differences between LROC and AiRT | Compare EVA 3 repeated panoramas with adjacent frames and EVA 1 frames 20395 to 20399 against the corrected clock |
| MAP-SPIKES | open | Isolated SLDEM2015 pixels can distort a distant skyline | Compare flagged elevations outside NAC coverage with LOLA shot data or independent stereo before using the screened grid for production. |
| VID-JSC | open | Resolve the two liftoff entries and extra DVD EVA 1 time | Compare time ranges for 718271/1 and 718321/2 and cross-reference 718322 and 718319 to the field-sequential sources. |
| TXT-COMMENTARY | open | Audit the separate journal and debrief commentary transcript | Reconcile the AFJ source and untimed rows with the published index. Verify debrief selections against the original and retain other historical sources. |
| RECORDER-GAPS | open | Check modeled recorder windows from terminal countdown through recovery | Obtain the list for the 43 NARA tapes. Check 512-114, the final 14 minutes and actual handovers. |
