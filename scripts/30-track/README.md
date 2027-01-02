# 30-track pipeline

## Apollo 8 stage batches

Run from PowerShell at the repository root. Omit `--execute` for a read-only plan.

```powershell
uv run python -u scripts/30-track/one_tape.py mission 8 --batch all --execute --backend numba --workers 10 --genus-workers 12
```

The processor opens its dashboard in the same Windows terminal. Use `[` and `]`
for local workers (1–16), `-` and `+` for Genus (0–16), `3` for the stage
matrix and `7` for the queue. Host limits apply within the stage caps in the
[scheduler guide](../../docs/rolling_missions.md). The 03, 04, 05b, 07b and 08
channel pools adjust dispatch during processing. Running assignments finish.
Other jobs pick up the limits on their next launch. The command line sets the
initial limits on each restart.

Stage 07b uses the local worker pool for reviewed interval plans as well as
continuous clocks. Workers read the selected tape map and render separate
channels. The parent writes the receipts and timed transcripts. To limit large
transfers to Genus during this stage alone, add `--genus-stage-limit retime=2`
to a mission command with Genus enabled.

Press `S` to drain, then repeat the command to resume from checked receipts.
`P` freezes the display only. `Q` switches to line logs and leaves the processor
running in that console. Keep the console open. Use `--plain` for line logs from
startup. A separate `dashboard.py --mission 8` can also control a live batch.

During denoise, free local or Genus workers can start another tape as channels
finish. All active tapes share the host and stage limits. Checkpoint recovery
runs locally. Other passes process one tape at a time. A tape on hold stays visible
while other tapes continue. The native clock path verifies GET before transcription.
Mixed tapes can need review after transcription. Replace `all` with a pass name
such as `align` or `denoise` to stop after that pass. Missing sources and unresolved
holds give a nonzero exit. The archive count requires verified O: deliveries.

A batch retries temporary Strata availability errors and specific Windows file
sharing and network errors after 30 seconds, 2 minutes and 5 minutes. Other
eligible tapes can proceed during the wait. Each retry rechecks receipts.
While running, the scheduler checks both incoming and archived originals for
missing ZIPs. An untried verified companion can reopen a timing review.
A changed input, failed verification or disagreement in the evidence still
requires investigation.

The batch skips an unchanged unsuccessful interval search or unresolved head
row measurement when the saved evidence still matches. A tape with no usable
IRIG, remaining companion or configured SG search stays tape-relative.
The scheduler cannot select timing from a saved review. Supply new evidence
or use `--retry-reviews` to repeat the searches and full audio checks. An
explicit SG search or companion selection also reruns the relevant work.
See the mission snapshot and per-tape logs for detailed review paths.

Active processing and receipts use F:. Only replaceable intermediate WAVs
go to `D:/30-track-scratch/<tape>/`. This RAID-0 cache shares a single
transfer lock with parking. Keep other D: work idle. A verified save can overlap
processing another tape. The worker releases 03 on F: after saving 04 and restores
03 for 05. It keeps 05b on F: for timing comparisons and restores 07b from D:
for delivery. Resume with the same batch command after interruption. A missing
or changed scratch copy holds the affected tape for recovery from retained inputs.
Keep original ZIPs in `O:/30-track-audio/Apollo_08_30-Track/originals/`. Stage 08
builds on F:. D: holds scratch and unzipped copies of the final delivery under
`D:/Apollo_08_30-Track/final/<tape>/`. Keep all processing records under
`F:/30-track-processing-metadata/`. Leave active scratch and parked audio in
place until the corresponding work finishes.
Production publishes one ZIP per tape to `O:/30-track-audio/Apollo_08_30-Track/final/`
with ZIP_STORED (level 0) and the tape directory at the root. Verify the working
files and all ZIP members against their receipts before releasing F: files.

Under `_processing/Apollo_08/` on F:, `receipts/final/<tape>/` retains the
channel records. Each `jobs/<tape>/` holds the ZIP index (`final_zip.json`)
and cleanup journal. The scheduler checks the archived ZIP directory and
channel key against the saved records even if D: is offline. Publication,
cleanup and audio comparisons still use the unzipped working files. To
restore a missing working copy, extract the verified ZIP into the mission's
`final/` directory on D: with its top-level tape folder intact.

## Rolling missions

The [rolling mission scheduler](../../docs/rolling_missions.md) overlaps independent stages and shares the worker limits across tapes. Run the first command for a read-only inventory and dispatch plan. The second executes the mission, including verified publication and cleanup.

```powershell
uv run python scripts/30-track/one_tape.py mission 7 --backend numba --workers 10 --genus-workers 12
uv run python scripts/30-track/one_tape.py mission 7 --execute --backend numba --workers 10 --genus-workers 12
```

The [companion pilot results](../../docs/39_companion_queue.md) describe timing review. Companion transfer remains experimental after the Apollo 9 excerpt test failed independent validation.

From PowerShell at the repository root, give the runner a mission and tape ID. **Standard production runs archive to O: and remove verified working audio and local delivery files from F:.** Add `--local-only` to stop for review and retain them.

```powershell
uv run python scripts/30-track/one_tape.py run A7_T121
```

Repeat that command or use `uv run python scripts/30-track/one_tape.py resume A7_T121`. The runner finds the source ZIP on first use, reuses registered originals and checks completed work before continuing. It owns one tape at a time. Double-click [30-track-dashboard.cmd](../../30-track-dashboard.cmd) to watch progress.

**All clock routes run denoise and crosstalk removal.** After checking the original clock, the runner measures capture offsets, denoises every available channel, then checks for unwanted repeats using the complete donor set. Only supported intervals change. The shared timing map reads the stage 04 WAVs, including channels that passed through unchanged.

| Clock evidence | What happens next |
| --- | --- |
| Verified IRIG | Fit the waveform on the original, correct all stage 04 outputs, independently verify the corrected clock, establish GET, then transcribe. |
| One consistent partial IRIG chain with long gaps or ends | Use [mixed processing](#partial-irig-and-mixed-processing), transcribe the entire tape and prepare an interval timing candidate. |
| No usable IRIG | Use the shared tone survey and correction, transcribe, then use the existing timing fallback. |
| Ambiguous clock or missing evidence | Preserve completed work and report the evidence needed to continue. |

All routes use measured head rows for final placement and export segment and word times through the same audio map. A roughly 1.38-second difference can be the interleaved record heads. It alone cannot identify an echo.

## 06b terminology correction

**Standalone experiment only.** The [Apollo 15 listening check](../../MISSION_DATA/15/catalog/hansen_asr/README.md) found more regressions than improvements on the sampled channel. The owner stopped the trial on 29 December 2026. Normal run, resume, batch and mission processing proceed from ASR to the applicable timing steps. They never schedule 06b. Stage 07b uses the original ASR even when experimental patches are present.

An explicit `uv run python scripts/30-track/one_tape.py correct <tape> --workers 8` on an active Apollo tape after ASR saves experimental patches only. For a separate edition of delivered transcripts use the backfill command below. Its `--run` option selects completed tapes for future transcript exports. Neither command is required for delivery.

Each request examines one utterance with nearby speech and mission vocabulary. The second high-reasoning request adds time-matched Hansen text only if the first proposed a safe edit. Both must independently return the same change. One unique word can change to a glossary spelling. Missing context, disagreement, ambiguous word alignment or exhausted structured-output retries leave ASR intact. There is no manual approval queue. The model receives text only.

If HGX repeats a short phrase or block six times in succession, 06b closes that response and retries the same prompt once at medium reasoning. The usual agreement and word checks still apply. A second loop keeps the ASR and counts as `thinking_loop`. Each new request starts at high. The channel record lists `medium_retries` by segment and pass, and resume reuses the cached outcome. This applies to either pass with or without `--watch-hgx`.

The reader uses `O:/30-track-audio/hansen_transcripts/Hansen-Transcripts-A<number>.zip`, the delivered fragment stems, recorded ingest gaps and the shared 05b inverse map. It never matches on assigned console names or GET. Apollo 8 uses its Flight Journal digest. Other missions use [the shared vocabulary](06b_correct/apollo_terms.txt) plus `MISSION_DATA/<number>/catalog/mcc_terms.txt` when available. Keep the vocabulary fixed during a run.

Add `--watch-hgx` to a 06b backfill or the standalone `correct` command to watch the HGX server's thinking and JSON answer as they arrive. Each request identifies the tape, channel, segment and pass (ASR or ASR+Hansen). A proposed change still has to pass both checks. Cached answers and completed channels produce no new model output. Use `--watch-hgx --workers 1` for immediate text updates on a standalone run. Concurrent workers group streamed text into short labelled chunks. Thinking text stays out of the response cache and correction records. After five seconds without server data a waiting message appears. Ctrl+C stops a standalone backfill even during a stalled request. Repeat the same command to resume.

### Previously delivered transcripts

Apollo 15 examples follow. The first command inventories the final key and receipts without calling HGX. The other two commands process one tape or the full mission, respectively. The full mission command also resumes a partial run.

```powershell
uv run python scripts/30-track/06b_correct/correct_final.py 15
uv run python scripts/30-track/06b_correct/correct_final.py 15 --tape A15_T510073 --run --watch-hgx
uv run python scripts/30-track/06b_correct/correct_final.py 15 --run
```

Use a single mission number per invocation. Set `--workers 8` to reduce VPN traffic. A service failure stops the run after retries. Repeat the same command to reuse completed channels and cached prompt responses in `_processing/Apollo_15/correction/`. The tools require the extracted final key and channel folders on D, or the older loose delivery on O. Use `--final`, `--metadata` and `--hansen` for other roots.

Apollo 15 output goes in `D:/30-track-transcript-editions/Apollo_15_30-Track/<tape>/`. The version folder contains each channel's corrected TSV and `correction.json` with hashes, counts and word substitutions. Each tape becomes visible to the AiRT transcript exporter only when its `active.json` is written after all channels pass verification. A rerun checks existing results. To revert a tape, retain its version folder and move its selector out of the way before rebuilding the export. Finish the mission before rebuilding if a mixed edition is undesirable.

The standard run copies and verifies the patches and tape manifest under `N:/Projects/Apollo/Mission Data/Apollo 15/Processing records/30-track transcript corrections/` before selecting a tape. Those records can rebuild the TSVs with the same inputs if the D scratch copies are lost. Alternate final roots use local records unless given `--records`.

The historical D delivery, O archive, WAVs, ASR, time columns and receipts stay unchanged. This command neither retimes audio nor publishes a website. Historical Apollo 15 still cannot use the rolling runner. CH11-RECOVERY and SG-NARA-RETIME remain separate work.

## Automatic channel identification and delivery

Every row disagreement stays visible and lowers the channel confidence.
Only a majority of directly measured intervals against a proposed row counts
against the overall layout. The clock, annotation, geometry and independent
speech checks still apply. Reviewed maps can leave uncertain channels unmapped.

After 07b, run and resume use a selected map or a reviewed catalog map first. Otherwise the runner uses `MISSION_DATA/<mission>/catalog/<tape>-track-sheet.json` with an explicit recorder head and qualified layout. Stage 10 compares synchronized speech, scores the reverse track order with possible gaps, and checks the clock, voice annotation and measured rows. The model never sees filename labels or delivered numbers.

Stage 10 first checks HGX for `thinkingmachines/Inkling-2-Small`. The URL and
key come from the `hgx-emss-proxy` provider in `~/.pi/agent/models.json`.
Keep credentials there. If the provider or model is unavailable, the mission
runner uses local Strata at `http://192.168.0.2:47832/v1` with
`glimmer-ud-q4_k_xl`. Configure the fallback with `AIRT_STRATA_URL`,
`AIRT_STRATA_MODEL` and optional `AIRT_STRATA_API_KEY`. Use `--hgx-requests 1`
for a single request at a time. The default is two.

On loss of HGX access during assessment the runner restarts that tape's votes
from the Strata cache. Models use separate cache keys. Invalid answers and
uncertain mappings remain evidence problems. They do not switch providers.
Selected maps are verified and reused independently of model availability.

### Sharing the GPU with Whisper

The production processor uses Strata Terminal on the Windows PATH to identify
the current local Desktop runtime (profile `app-1`, overridable with the
`AIRT_STRATA_PROFILE` environment variable). Load Muse-Glimmer 1.5 UD-Q4_K_XL
in Desktop with 128K context. Stage 10 sends text only, so either image encoder
works. Leave Desktop running. The
inference gateway and the runtime control address are separate. The bundled
Strata client authenticates only to the verified loopback runtime.

Stage 06 waits for Strata requests to finish, unloads the configured model
and verifies that it has released the engine before starting Whisper and
alignment. Subsequent tapes check residency again. Stage 10 loads the local model
only for uncached fallback requests. A shared workstation lock covers both operations
across production 30-track missions. The rolling scheduler also excludes
simultaneous transcription and mapping.

The dashboard shows the handoff. A model mismatch, a busy runtime after two
minutes or an unconfirmed transition holds the tape. Resume with the same
command once the runtime is ready. Other applications can wake Strata by
sending requests during transcription. The processor leaves their settings
and the server process alone.

To identify after a completed 07b, run `uv run python scripts/30-track/one_tape.py mapping A7_T121 --workers 6`. To deliver or verify locally, use `deliver` in place of `mapping`. Both operations are included in the normal run. Use `--maps` or `--assessments` for the [explicit input formats](../../docs/27_portable_tape_metadata.md). A changed selection requires a separate edition.

Read `final/<tape>/channels.tsv` beside the audio and `tapes/<tape>/channels.md` in mission metadata. The probability describes physical placement under the fitted model. Check confidence and warnings before attributing an utterance to a console. See [T121 results, validation and limitations](../../docs/38_hansen_channel_identification.md).

## Mission catalog

Open [the combined workbook](O:/30-track-audio/Apollo_all_tape_channel_key.xlsx) for all nine Apollo missions. Standard stage 07 clock updates, catalog, delivery and archive jobs refresh this file. Local-only jobs and alternate workspaces do not publish it. If Excel locks the file or O: is unavailable, the pipeline reports a pending refresh. Rebuild from the standard metadata root without processing audio using `uv run python scripts/30-track/one_tape.py master-catalog`. The mission workbooks and delivery-only TSVs remain available.

After a new source transfer, run `uv run python scripts/30-track/catalog_sources.py` with M: and O: mounted, then rebuild the master catalog. The first command snapshots the Hansen transcript ZIP directories, Hansen audio ZIP filenames and O: archive filenames in each mission's `source_inventory.tsv`. Routine workbook refreshes reuse those snapshots. Filter **Tapes** by **Transcript ZIP** = Yes and **Audio evidence** = No audio located to find transcript references without matching audio.

The **Tapes** sheet uses completed delivery bounds when present. Otherwise it shows historical IRIG GET if available. For Apollo 11 split transfers these are outer bounds only. **Earlier processing** preserves all parts and the original notes. Apollo 14's incomplete ID 509 is kept there without a join. **Digitization** records the evidence window, basis, caveats and filenames from reels.csv. Upload dates and mission dates have separate meanings. The combined workbook includes recorder gap estimates. Detailed delivery keys remain in the mission workbooks and TSVs.

The combined **Tapes** view fills missing GET and UTC from dated labels using the mission catalog's SP-4029 range zero. Earlier IRIG GET also supplies UTC. Blue GET cells describe the intended reel window, including the quarantined T208. A label stop before its start rolls into the next UTC day. These estimates do not establish recorded coverage.

Amber **Gap** rows are search leads. Each recorder uses the union of overlapping physical labels and transfer bounds so partial transfers do not imply new reels. Gaps of at least eight hours are divided by the median full reel length (14 to 18 hour labels, fallback 16 h 40 min). Prefer a count consistent with alternating decks if that gives 12 to 18 hours per reel. Otherwise use the nearest count with a maximum mean length of 18 hours. Internal splits are approximate. At the edges only the other recorder constrains the missing span. Neither an unknown deck nor a skipped number proves a tape exists. Filter **Timing source** for **Inferred gap** or **Inferred edge**. These rows have no physical ID. The processing reader excludes them and removes display-only estimates before companion discovery. Regeneration recomputes gaps when new sources arrive.

Make durable edits in `MISSION_DATA/<mission>/catalog/`. The December 12, 2026 imports are `digitization.tsv` from reels.csv and `earlier_processing.tsv` from the [processing status workbook](https://docs.google.com/spreadsheets/d/1boAei7hRXhxlNZdyL524hrfmAtdAsZT035Ga5Jvt0KA/edit). These are snapshots and refreshes do not contact Google. The Apollo 15 `historical_delivery.tsv` preserves the GET and UTC bounds of the frozen release. Rebuilds replace the combined workbook from these records and the portable F: metadata.

Each missionâ€™s `tape_identities.tsv` links the master **Tape** key to the photo catalog, NASA reel, archive marking and digitized ID. Digital IDs were checked against the Hansen transcript ZIP directories from December 10, 2026. Deliveries also confirm digital IDs. Blank fields indicate missing evidence. Use **Tape** for companion lookup. Archive markings include the suffix and can differ from filenames. The archive_photo field identifies the source image under Tape images or Apollo 11 PICS - Track Sheets.

Apollo 11 has 30 processing keys. See [the photo matches](../../MISSION_DATA/11/catalog/a11_photo_matches.tsv) for the 28 photo links. Six rely on track sheets alone. The 0520 to T651 association is provisional. Apollo 13 has 22 processing keys, including five reels bearing separate archive identifiers in the 928â€“932 AAB series. The master keeps the original CSV identifiers under **Digitization**.

After local delivery, `run`, `resume` and `deliver` refresh the mission catalog automatically. Name each mission workbook with its unpadded mission ID, for example `A8_tape_channel_key.xlsx` or `A12_tape_channel_key.xlsx`. Open the workbook in `final/` for the GET-sorted **Tapes** sheet and the complete **tape_channel_key** sheet. The companion files are `final/tape_summary.tsv` (one row per tape) and `final/tape_channel_key.tsv` (one row per WAV). The mission metadata folder keeps matching copies under `shared/`. Each delivered tape also has a readable `summary.md` beside its `channels.tsv`.

Run `uv run python scripts/30-track/one_tape.py catalog A7_T121` to seed or rebuild the mission workbook, even before ingest. The tape ID selects the mission. Use the same metadata and final roots as the original run. Close the workbook first if Excel locks it.

The local **Tapes** sheet combines the photo inventory in `MISSION_DATA/<mission>/catalog/reel_label_candidates.tsv` with selected clocks and completed deliveries by tape ID. Edit label readings in the TSV and rebuild. Workbook edits are overwritten on refresh. Source photos are relative to `D:/Tape images/A<mission>/` and identified by SHA-256 in the TSV. Label times are provisional readings. A stop earlier than the start suggests midnight rollover. Possible companions are mutual best overlaps between opposite recorders covering at least 60% of the longer span. Check the photos and confirm shared audio before transferring timing. These fields do not set a clock, select a donor or assign delivered channels.

First and last IRIG (UTC) refer to the accepted frames at the limits of a selected timecode fit. They can fall inside the delivered span and do not imply continuous coverage. After corrected clock verification, the workbook can show them before GET placement using the label year. With calibration the mission year comes from range zero. Stage 07 refreshes the workbook. Delivery fills the GET and UTC span and adds the channel rows. The TSV indexes, channel sheet and archived catalogs remain delivery-only. The historical Apollo 15 release is read-only. Its separate [inventory](../../MISSION_DATA/15/catalog/A15_tape_channel_key.xlsx) retains the historical GET ranges and channel key.

The time range covers all delivered audio, including quiet ends. It starts at the earliest 07b output origin and ends at the latest origin plus that channel's duration. The outer GET offsets place those endpoints. The head-row shift is already included. Audio span excludes changes in the GET offset across recorder breaks. Unknown GET and UTC values remain blank. Delivered UTC bounds require a dated range-zero reference. The workbook uses the checked-in `10_channelid/catalog.xlsx` layout and the project's existing XML library, so production machines do not require Excel.

## Review and archive

Standard `run`, `resume` and `deliver` publish ordinary WAVs and timed transcripts in `final/<tape>/CHnn/` and portable records under `metadata/`. Open the production WAVs on D:. O: keeps a ZIP_STORED file per tape and the portable records. The runner looks first on M: and falls back to the exact Hansen ZIP in the mission’s O: originals folder after a bulk transfer. Archive publication checks the ZIP against ingest records, tests its CRCs and records its SHA-256. The owner transfers originals separately in bulk. The pipeline never writes to the archive's originals folder. The archive catalog lists tapes with archive receipts. The runner verifies the archive, checks the local files against the selected records, then removes the matching F: intermediates and staging files for that tape. It keeps mission indexes, processing metadata, the incoming ZIP and unrelated files. Alternate work, metadata or final locations require an explicit `--archive-root` to enable automatic publication.

For an existing local delivery, use `uv run python scripts/30-track/one_tape.py finalize A7_T121` to archive and reclaim space. Use `archive` instead of `finalize` to keep the local files. After a hold, correct the reported problem and repeat the command with the same roots. If deletion was interrupted, the runner rechecks the archive and continues with the remaining files. For a review run, include `--local-only` each time you resume.

## Where the runner looks

The Windows defaults use the Hansen delivery on `M:/stephen/Hansen Drive - Delivered Dec 10th 2026`, mission work on F: (for example `F:/Apollo_7_30-Track`), metadata in `F:/30-track-processing-metadata` and archives in `O:/30-track-audio`. Allow roughly 270 GiB plus scratch for a full-length tape. Before starting, the runner checks each volume for unfinished outputs and temporary files. A storage hold names the affected paths and reports required and available bytes. Free space or reconnect the drive and repeat the command. A path length hold requires a shorter root. Final audio travels with timed text, the channel key and tape summary.

Back up the metadata root. `Apollo_07` holds the portable decisions and references. `_processing/Apollo_07` holds jobs, working receipts, ASR sessions, checkpoints and caches for resume. Older processors temporarily need some files beside WAVs. Let the runner finish cleanup or resume the same tape after an interruption. See the [migration and recovery report](../../docs/33_apollo7_storage_verification.md).

For Apollo missions, existing selections take priority. The runner looks under `MISSION_DATA/<mission>/catalog/` for `range-zero.json`, `timing/<tape>/head_rows.json` and `maps/<tape>.json`. Supply reviewed records only. A track sheet alone cannot establish the head rows. See [portable metadata and fallback timing](../../docs/27_portable_tape_metadata.md#mission-references). Optional source records can be supplied with `--records`.

For a restoration-only run, add `--through flutter` to run or resume. This stops after the shared 05b render, before ASR and timing. To continue, repeat without the option. After an interruption use the same roots. Keep separate editions in separate audio and metadata roots. Use the same metadata root for all simultaneous jobs sharing a workspace.

Explicit `--zip` or `--tape` with `--work` retains the previous manual configuration for alternate editions. See `--help` for overrides. Historical Apollo 15 data remains protected. See the [Apollo 11 and 13 comparison plan](../../docs/00_pipeline_overview.md#apollo-11-and-13-after-hansen) before using legacy archives.

## Capture alignment recovery

When the standard stage 02 searches remain inconclusive, the runner tests the measured WAV end differences as possible capture delays. It checks ten independent broadband passages against distinct reference channels. For weak tracks it combines cross spectra over three separate 640-second passages and requires a stable peak within eight samples of the proposed position. File length alone cannot authorize a shift. Conflicting or insufficient evidence retains a review hold.

The next mission start retries older alignment holds once. Successful recovery preserves the prior report and adds measured evidence to `capture-offsets.json`. Stage 02 retains acquisition times and supplies one registered tape clock to later stages. The [rolling scheduler](../../docs/rolling_missions.md#resuming-a-tape-during-a-rolling-run) detects changed capture evidence. Use `mission 14 --resume-tapes A14_T509098` to request a fresh alignment attempt after a worker fix.

## IRIG-first routing

The original survey and the separate `irig` search on rendered audio reuse current full decodes first. For new work, check the first 30 minutes of delivered CH30, CH01, CH02, CH03, CH29 and CH28, then the other available tracks in ascending order. Skip absent tracks. For a recording of 30 minutes or less, one decode covers the whole recording. A promising opening (at least 1,000 strict frames) triggers full verification of that candidate. A continuous clock ends the search. Partial coverage restricts subsequent checks to available neighbors within two channels. Multiple partial hits or a clock discontinuity require review.

Only after the opening checks fail to resolve the search does the runner look for later code across the remaining full recordings. The monitor distinguishes opening checks, full verification and fallback. Local preview counts in `_processing/<mission>/irig-previews/<tape>/` are reusable hints. Only full surveys supply original WAV hashes, strict frames and acquisition clocks for planning. Independent verification of the corrected clock still covers the full recording.

Both run and flutter select IRIG automatically when available. Use irig-render to require it. Stage 04 must finish first. Only whole-clock waveform tapes skip the blind tone pipeline. The 8 kHz waveform edition fits the original recording against the expected modulated clock. It applies one shared map after stage 04. Use `irig-plan` for map construction alone and add `--irig-diagnostics` to either IRIG planning or rendering for the corrected original and synthesized reference. The listening pair and its checksum record go under `F:/30-track-development/Apollo_07/irig_diagnostics_v3/<tape>/` for a standard Apollo 7 run. For other stores, development defaults to `30-track-development` beside the metadata root. Use `--development-root` to choose another independent location. Repeat with the same plan to verify and reuse the files. Production verification works without them. See [T121 waveform results and commands](../../docs/30_2026-12-12_irig_waveform.md). The nearest minute of measured rate on each side supplies the corresponding uncoded end. This changes WAV length. Stage 07 verifies the resulting clock and establishes GET placement with an identity rate. Head rows still require evidence. The ordinary non-IRIG map retains its duration anchor.

The waveform fit tests strict labels against physical second slots across missed frames. Review separate consistent clock chains as possible recorder breaks. Internal gaps beyond 60 seconds and uncoded ends beyond 120 seconds trigger mixed processing when the neighboring scans leave a single consistent chain. Shorter uncoded ends are rate estimates. The 120-second review threshold allows T121ÃƒÂ¢Ã¢â€šÂ¬Ã¢â€žÂ¢s 78- and 68-second ends while limiting extrapolation.

On this route, `timing` independently decodes the corrected clock channel and checks its absolute second slots, rate and span against the original. The permanent tape folder retains the original surveys under `irig/original/` and corrected clock evidence under `irig/verified/`. See [what to keep](../../docs/27_portable_tape_metadata.md#what-to-keep-for-a-hansen-tape). Require at least 90% of the original accepted count, ends within 60 seconds of the original anchors, at most 1 ppm residual drift and at most 1 ms p99 absolute error. A missing documented mission range zero leaves the restoration intact and GET unresolved. If the catalog lacks the reference, supply `--calibration` once. Subsequent runs reuse it. Verified timing can stand alone. Run and resume measure missing rows after alignment.

Stage 06 transcribes the corrected 05b WAVs once. No SG transcript search, SG correlation, 07a anchors or hybrid fit runs for waveform tapes, even with SG options present. The earlier row carries IRIG. Interleaved record heads can put the same speech roughly 1.38 seconds later on the other row. Use measured per-channel, per-interval knots. This lag alone cannot establish a stage 02 capture delay or a stage 04 echo. Stage 07b moves the later row earlier once. The TSV exporter adds the verified GET offset to the audio mapÃƒÂ¢Ã¢â€šÂ¬Ã¢â€žÂ¢s output time, which already contains this placement. See the [T121 routing checks](../../docs/31_irig_first_verification.md).

### Automatic IRIG head rows

Run `uv run python scripts/30-track/one_tape.py irig-rows A7_T121 --workers 6` to measure or recheck rows alone after alignment. Run, resume and retime use the same stage automatically. The verified IRIG channel stays at zero. The stage compares synchronized waveforms, checks aligned speech on separate windows and retains disagreements. Follow block progress and ETA in the dashboard. Repeating the command verifies and reuses checkpoints under `_processing/<mission>/irig_rows/<tape>`. When two copies compete, the stage estimates their levels within the target and favors the dominant signal. The row record distinguishes direct measurements, inferred placement, mixed intervals, weaker opposing signals and unresolved channels. An unresolved channel keeps its existing timing with a flag. Individual mismatches are review items. Missing tape-wide support or failed independent validation still holds the tape and preserves GET and ASR. Use `--head-rows` only for a reviewed plan before selection. See [measurement, evidence and T121 review](../../docs/36_irig_head_rows.md).

Use `uv run python scripts/30-track/one_tape.py retime A7_T121 --workers 6` for local 07b alone. The IRIG renderer uses bounded parallel channel jobs and serializes metadata publication. Retimed WAVs are under the mission audio root. The maps, timed TSVs and per-channel receipts are under `_processing/<mission>/receipts/retimed/<tape>`. Include the output origin in each receipt when comparing files on the tape clock. For a generated plan, run `uv run python research/verify_irig_row_render.py A7_T121` after rendering. See the [dominant-signal pilot](37_irig_dominant_signal.md) for interpretation and limitations.

### Partial IRIG and mixed processing

The mission scheduler replays saved scans. A single consistent chain with long gaps or uncoded ends shows as **mixed**. Competing partial channels, discontinuities and inconsistent labels still need review. A mixed tape can proceed through alignment, denoise, crosstalk, restoration and transcription without waiting for another tape.

Stage 05 runs the ordinary qualified all-channel tone census. It removes IRIG spans from the tone selection before computing the tone correction. Inside each coded span the original carrier and strict frame slots establish the rate. An initial inverse can expose additional strict markers within that span. The waveform fitter uses those markers without extending its boundaries. Both methods fade at their boundaries. Unsupported time keeps unity rate and accumulated displacement. Stage 05b renders each stage 04 WAV once through the same inverse map. The portable flutter selection and evidence list the contributing intervals.

Stage 06 transcribes all channels. The mixed **irig-rows** job then decodes the corrected track and measures row shifts. For clock authority each span must meet the same residual and coverage checks as synchronized IRIG. A failing long span is rechecked in fixed half-hour windows. Only independently passing intervals can lend GET. The portable evidence lives under `irig/intervals/`. Inspect `verification.json` for checked and rejected intervals. An empty list of verified intervals leaves the tape eligible to receive evidence.

The rolling mission command automatically runs shared-speech matching against available verified references. An independent reference can also be a reviewed archived SG solution. Record that review under `MISSION_DATA/<mission>/catalog/timing/<tape>/reference.json` with `tape`, `independent` set to true, documented `source`, `timing_sha256` of the selected plan, `calibration_sha256` of shared range zero and approved `intervals_s` pairs in post-05b tape seconds. The reader restricts them to SG support. Companion-derived timing cannot become a reference.

Supply `--sg-reference` and `--prior` to include a prepared mission SG reference. The mission prior is a directory with one JSON per tape. A standalone timing command takes a single prior file. The solver keeps verified native placement and accepted speech knots, fits remaining supported SG regions, and leaves holes tape-relative. A standalone run only uses the tape's own evidence and configured SG inputs.

A continuous verified native interval may advance with at most 1,200 seconds of unsupported ends **in total**. For multiple native spans, stage 07 can recover a continuous clock from strict corrected labels. It tests the actual interpolation against withheld labels (p99 ≤25 ms and maximum ≤50 ms). For internal holes longer than 60 seconds and at most 600 seconds, a 1 kHz carrier measurement must agree with the bounding labels within 1 ms before a second strict decode. Phase correction is for decoding only. The selected map keeps native rates and leaves unsupported ends unplaced at unity rate. Recovered extensions never become reference clocks for other tapes.

For Apollo 8, the rolling timing worker also checks [the Flight Journal](../../MISSION_DATA/8/catalog/timing_review.md#additional-reels) against the aligned ASR when one clean native span covers at least half the tape and its ends exceed the automatic limit. This runs after companion scheduling, with no supplied SG reference, row override or catalog selection. It requires the [catalogued chapters and reader](../../MISSION_DATA/8/catalog/timing/journal.json) and writes `journal-*.json` beside the candidate. Only the original native span can advance. Text alone cannot establish transport speed on an entirely uncoded reel.

Other mixed timing candidates stop for review even with `--select-companion`. Find the candidate in the job log under `_processing/Apollo_NN/interval_candidates/<tape>/<edition>/`. Inspect `review.json` for unsupported ranges, overlap checks, held-out errors and provenance. A usable candidate includes the stage 07 plan, map, curve and measured rows. After review, select it with the existing `timing <tape> --solution <folder> --head-rows <folder>/head_rows.json` command while the mission is stopped. Repeating the mission reuses that selection.

When a native map has been reviewed against a stage 05b test render before ASR completes, the mission catalog can retain the exact decision in `catalog/timing/<tape>/intervals.json`. Record the review evidence in `source` and the reviewed [candidate fingerprint](reviewed_intervals.py) in `candidate`. The rolling timing worker requires the normal transcription, verified interval clock and measured rows. It rechecks every WAV, rebuilds the native-only candidate and compares its source, calibration, decode, verification, solver, map, placement and unsupported intervals with the record. A mismatch stops selection. This path cannot select a speech fit or extend the clock that another tape can borrow.

### Non-IRIG processing

For non-IRIG tapes the optional genus-census stage can run after alignment alongside denoise. It checks the original survey first and skips IRIG tapes. It uses SSH and SCP with Genus-local scratch under ~/.local/share/airt, then verifies and publishes returned blocks. The local flutter stage reuses them. After a transfer hold, repeat `genus-census` with the same roots. Genus checks staged originals by hash, and the coordinator verifies returned blocks before publication. A changed published block needs review. The dashboard shows the transfer, Genus activity and verification separately. Use --workers 6 for the CPU stages. For stage 03, --backend numba checks the archived Windows runtime and qualification hashes. Qualify representative source material before using this option. The default remains reference.

## Dashboard details

Double-click [30-track-dashboard.cmd](../../30-track-dashboard.cmd) or run `uv run python scripts/30-track/dashboard.py --once`. It follows the latest rolling mission in `_processing` and falls back to standalone reports for earlier runs. Use `--mission 7` to pin Apollo 7, `--standalone` for individual recovery jobs and `--metadata-root` for an alternate store. Ctrl+C closes only the monitor.

The [operations guide and rendered previews](../../docs/rolling_dashboard.md) cover keyboard views, worker and hardware measurements, evidence markers, forecast limits and offline diagnostics.
