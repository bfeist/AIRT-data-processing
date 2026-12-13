# Apollo 7 T121 channel identification and delivery

On 2026-12-12, the pipeline delivered 29 WAVs and 29 timed transcripts, now available directly under `O:/30-track-audio/Apollo_07_30-Track/final/A7_T121`. Open `channels.tsv` there to find a file. CH01 was absent. CH02 is present and unmapped. The dominant-track fit leaves recorded tracks 7 and 26 without separate outputs. On 2026-12-12 the project owner [accepted the pilot audio quality](../MISSION_DATA/7/catalog/A7_T121-listening-review.json) after listening to the Flight Director loop channels. The review leaves the channel identification confidence ratings unchanged. The archive passed verification and cleanup reclaimed 55.77 GiB from F:. The source ZIP remains on M: for the separate bulk transfer.

## Reproduction

```powershell
uv run python scripts/30-track/one_tape.py run A7_T121 --workers 6 --local-only
uv run python research/verify_hansen_delivery.py A7_T121
uv run python scripts/30-track/one_tape.py run A7_T121 --workers 6 --local-only
```

The commands above apply before finalization. The standard command without `--local-only` also archives and reclaims working audio. For individual steps after 07b use `mapping` or `deliver` in place of `run`. The pilot also exercised these commands separately. Keep the original workspace and metadata together for resume.

- The portable directory is `F:/30-track-processing-metadata/Apollo_07/tapes/A7_T121`. Read `channel-map.json` for per-channel evidence, `channels.md` for the report and `channels.tsv` for the key. The `identification` directory contains the bound input manifest, speech evidence, system and user prompts, assessment responses, model and usage records, report and map. Per-channel normalization receipts include WAV hashes.
- The working directory is `F:/30-track-processing-metadata/_processing/Apollo_07`. Under `channel_id/A7_T121`, evidence editions use the input digest and individual answers use the stage 10 prompt key. The delivery audit is `audit-0bde044d3614b1d4.json`. Working sidecars live under `receipts/retimed` and `receipts/final`.
- Existing selections and reviewed catalog maps take precedence. Explicit `--maps` and `--assessments` retain the [historical formats](27_portable_tape_metadata.md). For automatic selection supply `MISSION_DATA/<mission>/catalog/<tape>-track-sheet.json` with tape, head, sheet, layout `reverse-30-irig01-annotation30-odd-early` and all 30 numbered tracks with label and position. A role description is optional. See the [pilot sheet](../MISSION_DATA/7/catalog/A7_T121-track-sheet.json). Use a separate edition for changed selected inputs.
- The automatic path binds the original inventory, consolidated transcripts, aligned states, timed TSV and receipt hashes, selected timing, measured rows and sheet. It checks timing-map and retime hashes and applied knots. A completed automatic selection verifies without a model call. An interrupted run reuses matching prompts and answers. Identical prompts share one request. The dashboard counts cached work as a baseline and shows at most two simultaneous requests. Stage 08 uses the requested CPU workers and serializes receipt and key publication.

## Evidence and model

The [Apollo 15 method](25_2026-11-29_channel_identification.md) used a reverse per-reel fit. All 38 portable Apollo 15 maps record LLM-Alpha-512K. Of nine HR2U maps, two place annotation on CH03 and seven on CH04. Their gaps vary. The [row review](23_2026-11-26_head_rows_and_real_time.md) includes actual changes of row, mixed copies and false timing alarms. The older raw GLM cache was absent from the historical D: location. The portable maps retain ranked answers, evidence and summaries. The original prompts are defined in channelid_llm.py. The Apollo 15 role descriptions, recorder tables, source paths and inferred offsets were excluded from the T121 fit.

The Pi ask-glm route returned HTTP 400 “Model not found”. The project's configured HGX endpoint listed only **thinkingmachines/Inkling-2-Small**. Both passes used that model with the existing stage 10 streamed JSON assessment client. No GLM response is claimed. Fields named glm in the shared-v2 format contain the recorded model's results. All 29 final answers completed with stop. The model saw sheet positions and distinctive speech without filenames, delivered numbers or physical predictions. Its summaries can misattribute monitored speech.

The full-resolution [photograph](../MISSION_DATA/7/sources/A7_T121/A7_121_HR2U_heatmap.HEIC) matched the catalog SHA-256. The HR2 portion of CH03's spoken roll call around 5100–5225 seconds corroborates the photo. Enlarging the print resolved track 5 as O + P OFFICER and track 26 as POS 78. The obscured letter in F?R remains marked. The corrected sheet changed every prompt. Both 29-answer sets survive. The first fit and the earlier CH26 naming receipts are in `history/A7_T121/first-sheet-10` under the working directory. Both fits chose identical tracks. Only the newly generated CH26 filename changed from O_F_OFFICER to O_P_OFFICER. Its WAV SHA-256 stayed identical. The production runner reverified the corrected receipt and rebuilt the key.

The automatic adapter uses 07b tape seconds for segment and word placement and stage 06 noise flags. The existing word index compares adjacent two-second bins, requires half the content words to match and removes lines heard on at least four other channels from the model excerpt. Local sharing is tagged. Up to 14 five-minute windows share a 4,500-word budget. The all-channel sharing matrix and broadcast counts remain available. The review below also searched the full transcripts, including broadcast traffic and vocabulary outside the excerpts. The deep research pass that reads entire transcripts with a model was not run.

The v2 solver tempers log speech probabilities by two, mixes weak channels with a no-track hypothesis and rewards a clear annotation readout. All 40 readout hits were on CH03. The 11,739 strict corrected IRIG frames fix CH30 to track 1. The search enumerates reverse starts and up to two interior skips at a cost of 4.605 nats each. From CH03 to CH30 the span is 29 recorded pitches across 27 delivered spacings, an effective ratio of 1.074. There are two one-track gaps, 19 recorded pitches apart. This measures effective registration between the anchors. It does not establish uniform head pitch or lateral motion.

Direct intervals contribute the original row likelihood, up to six nats for wrong parity, weakened for row changes. Held and sparse inferred intervals add no vote. Sustained mixed dominance on a stable row without direct bins contributes only 1.5 nats. Conditional placement probabilities are normalized within each skip set before weighting by that set's posterior. This avoids counting the tape likelihood twice and leaves the legacy replay default unchanged. The reported numbers are conditional on this geometry. Even 1.0000 can accompany very uncertain speech.

The automatic gate requires at least three top speech matches at p ≥ 0.5, a non-low tape fit, consistent available annotation, the fixed clock when present and row conflicts on at most one fifth of delivered channels. Without a verified clock the qualified path requires a clear consistent annotation and tests edge carriers. This branch has synthetic coverage only. Unqualified layouts still need reviewed input.

## Channel review

The table gives delivered number, recorded track and exact sheet identity, confidence, and the main check or limitation. The model ranked the mapped position first at p ≥ 0.5 on ten channels. The key has 11 high, 12 medium and six low entries.

| CH | Track | Sheet | Confidence | Review |
|---|---:|---|---|---|
| 02 | — | Unmapped | Low | Outside the annotation edge. Patch chatter, 852 words and no direct bins. |
| 03 | 30 | VOICE ANNOTATION | High | Reads both HR1 and HR2 from the sheet. |
| 04 | 29 | DOD MANAGER [RCVY] | High | Essex, Atlantic, recovery chiefs and aircraft calls. |
| 05 | 28 | COMM CONTROLLER | High | Circuit patches, sideband and Comtech exchanges. |
| 06 | 27 | GOSS 8 LOOP | Low | Repeated Goss 8 calls around 607–1026 s. Mixed with recovery traffic. |
| 07 | 25 | DOD EXEC [REC] | Low | Recovery chiefs and Osborne. Shares 681 local lines with CH06. Exact DOD position depends on the gap. |
| 08 | 24 | NETWORK CONTROLLER | Medium | Network and command traffic. 882 local matches with CH14. |
| 09 | 23 | FLT DIRECTOR | Medium | Capcom and EECOM calls from Flight around 1781–1907 s. Recovery monitoring confuses the ranking. |
| 10 | 22 | GOSS CONF LOOP | Medium | 91% broadcast words, strong Apollo 7 ground calls. Sheet position dominates. |
| 11 | 21 | MOCR SYS 1 LOOP | Medium | Stations, format and propulsion. Three direct intervals. |
| 12 | 20 | AFD CONF LOOP | Low | Explicit AFD conference calls. Only 352 words and one direct interval. |
| 13 | 19 | DOD MANAGER [MOCR] | Medium | Patrick, Atlantic and recovery coordination. Five direct intervals. |
| 14 | 18 | NETWORK CONTROLLER 2 | High | Network, remote stations and signal checks. |
| 15 | 17 | GUIDANCE RIGHT | Medium | Guidance and dynamics monitoring. RETRO ranked first. |
| 16 | 16 | GUIDANCE LEFT | Medium | Navigation loads, vectors and dynamics. Recovery passages affect the ranking. |
| 17 | 15 | A/G-1 LOOP | Low | Mostly Comtech tests and other traffic, including California at 334–951 s. One direct bin. Do not assume clean crew audio. |
| 18 | 14 | MOCR DYN LOOP | High | Both FIDO and RETRO traffic, vectors and residuals. |
| 19 | 13 | RETRO | High | Retrofire, vector and trajectory exchanges. |
| 20 | 12 | FIDO | High | Trajectory and footprint work. 494 local lines shared with CH19. |
| 21 | 11 | GNC | High | Guidance pulses, valves and controller calls. |
| 22 | 10 | EECOM | Medium | Ecom console reference around 1380 s and purge discussion. Network monitoring prominent. |
| 23 | 9 | BSE NO. 2 | Medium | 71% broadcast words. Flight, recovery and commentary dominate. Weak independent BSE identity. |
| 24 | 8 | BSE NO. 1 | Medium | 70% broadcast words, one mixed bin. BSE order comes from geometry. |
| 25 | 6 | FLT DIR LOOP | Low | 117 segments mention Flight. Plausible track 7 copy. See below. |
| 26 | 5 | O + P OFFICER | High | Procedure coordination, command, flight plan and AFD traffic. |
| 27 | 4 | ASST FLT DIRECTOR | High | AFD and procedure traffic shared with CH26. |
| 28 | 3 | FLT DIRECTOR | Medium | Flight calls and polling with 83% broadcast words. |
| 29 | 2 | MISSION DIRECTOR | Medium | Recovery traffic shared with CH04 and CH13. Console identity mainly physical. |
| 30 | 1 | TIME GMT IRIG B FORMAT | High | Verified clock. No distinctive speech. |

The selected gaps are **7 and 26** (joint probability 0.8035). Leaving out any one of seven row bins kept both gaps, with joint probabilities 0.623–0.804. Removing the model scores also kept both. Removing all row evidence reduced the best pattern to 0.115. CH25 is mixed in all seven bins. Without the mixed-row term, the 6/7 choice is effectively tied. With it, track 6 has 0.8179 and track 7 has 0.1821. The [independent placement review](37_irig_dominant_signal.md) found only a 2.13 dB aligned-energy advantage on CH25, versus 8.91 dB on CH06. No selected sequence switches rows. Brief slides and residual bleed remain possible. Neither gap rules out partial pickup.

## Delivery audit

The standard cleanup and normalization retained each 07b frame count, ranging from 102,433,216 to 102,433,229 samples at 8 kHz. These differences and the file origins of −1.379852038 to 0 seconds were already present at 07b. All 29 outputs are mono PCM16. There was no resampling. Twenty-seven speech gains ranged from −1.0825 to +2.5606 dB. CH02 had insufficient qualifying speech and CH30 bypassed speech cleanup as timing only. Both retained unity gain. Maximum peak was −0.99985 dBFS, within dither tolerance of the −1 dBFS ceiling. No protected samples were limited.

The audit reconstructed the key and checked the original inventory count, methods, input audio, copied metadata, complete WAV and decoded PCM hashes, peak, gain formula, format and duration for every channel. It checked 864,090 segment and word boundaries against the shared map, file origin and GET offset 927826.10005 s. Maximum error was 0.05001 ms or less. Sixteen four-second comparisons per channel searched ±2 seconds against the retimed waveform. All 464 peaked at zero samples. This tests normalization timing independently of transcript agreement. It does not establish listening quality.

The two standard runs after the catalog correction took 56.7 and 55.0 seconds. Both reused 29 retimed WAVs and 29 timed transcripts. The second run preserved sizes and modification times for 264 inventoried files including six WAV generations, final transcripts, both keys, map and both assessment caches. The mission index reads Delivered. The selected map SHA-256 is `0bde044d3614b1d421ea854c1518070dd001aca75a70f572b7b2a1d4c6a661cd` and the key SHA-256 is `adb5eac89811678a48e642ea61bb2183dbf06c65b2593cfdbe6c8c8ba68a1cb1`.

## Regression checks

The local suite passed 190 tests and 101 subtests. It includes simulated assessment reuse and changes, duplicate quiet prompts, reverse skips, row conflicts, hard anchoring, non-IRIG fallback, automatic dispatch and resume, plus production DSP and delivery fixtures. No live second mission was processed.

```powershell
uv run python -m pytest -q tests/test_channelid_auto.py tests/test_channelid.py tests/test_one_tape_irig.py tests/test_irig_rows.py tests/test_irig_timing.py tests/test_irig_search.py tests/test_irig_waveform.py tests/test_tape_metadata.py tests/test_30_track_dashboard.py tests/test_pipeline.py tests/test_script_layout.py tests/test_hansen_zip.py tests/test_head_rows.py tests/test_timed_transcript.py tests/test_shared_tape.py tests/test_crosstalk_stage.py tests/test_final_delivery.py tests/test_timing_transcribe.py tests/test_speech_normalization.py tests/test_normalization.py --tb=short
```
