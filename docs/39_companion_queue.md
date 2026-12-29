# Rolling mission scheduling and companion evidence

See the [rolling pipeline guide](rolling_missions.md) for migration, limits, restart and a scheduling simulation. See the [monitor guide](rolling_dashboard.md) for controls and rendered examples.

**Companion transfer remains experimental.** The Apollo 9 excerpt below failed independent validation. Leave companion selection disabled. A positive original scan alone never authorizes clock transfer.

## Commands

Run the read-only assessment first. The second command executes the rolling queue, publishes verified deliveries and reclaims working audio. Omit `--genus-workers` to use local processing only. Open the dashboard in another terminal.

```powershell
uv run python scripts/30-track/one_tape.py mission 7 --backend numba --workers 6 --genus-workers 6
uv run python scripts/30-track/one_tape.py mission 7 --execute --backend numba --workers 6 --genus-workers 6
.\30-track-dashboard.cmd
```

A mission can supply `--sg-reference` and `--prior` together. The latter is a directory containing one prior JSON per tape, named by mission-qualified ID. Missing calibration, unresolved channel or head assignments, contradictory IRIG, insufficient space and other review holds remain visible. A failed tape does not cancel the rest of the queue. The command reports remaining holds after processing the mission.

## Decisions and provenance

The starting point is `O:/30-track-audio/Apollo_all_tape_channel_key.xlsx`. Within each mission use worksheet order, the recorder family, explicit assignments, recording dates and clock times, GET, UTC and IRIG frame ranges. A label crossing midnight advances its stop by one day. Overlaps are pairwise, so staggered changes can leave more than one opposite recorder in scope. Estimated overlaps in the workbook are seconds per candidate. Split historical bounds may span a gap. Digitization timestamps never enter the match.

Each tape advances independently. A missing original clock promotes relevant unsurveyed companions, and unrelated work continues while their evidence is gathered. Completed clocks are checked against the original survey, corrected frame decode, selected waveform map, identity-rate placement and mission calibration. A clock with an unresolved GET cannot lend authority. Unknown surveys stay pending. Missing sources leave open dependencies. Native timing takes priority. Two verified deliveries get a speech cross-check using their separately applied head rows. A companion can corroborate an uncoded native edge when the reference clock covers it and the measured placement agrees. Conflicting edges and discontinuities require review. A single partial chain with long gaps now enters [mixed processing](../scripts/30-track/README.md#partial-irig-and-mixed-processing) automatically. The runner does not rewrite a selected native curve to force agreement.

A recipient without native IRIG keeps its own stage 02 offsets, stage 03/04 processing and shared 05b map. Stage 06 identifies shared four-word sequences across available channels. The solver measures recipient head rows without forcing any time-code channel. For an archived delivery it checks transcript hashes, GET placement and matched WAV identities, then reads windows directly from the archive. A retained local 05b reference uses its measured head shifts. Neither route imports reference transport corrections.

The solver refines speech leads with normalized waveform correlation and fractional peak interpolation. It withholds every fifth minute, with guards around block boundaries. It limits votes to one per five seconds for fitting, rejects isolated observations and splits large rate changes and gaps over 180 seconds. It uses a monotone cubic curve with unit slope at each supported edge. Gaps retain unity rate and receive no transcript GET. All channels use one 07b map and their own measured row knots. Independently validated companions can contribute to the same fit. A derived clock can never lend authority to a subsequent tape.

The current experimental acceptance thresholds are three held-out minutes per supported interval, p99 at most 25 ms and maximum at most 50 ms. These are engineering checks, not production qualification. A validated candidate remains on hold by default. The opt-in `--select-companion` enables publication of candidates that pass the checks. Do not use this switch for release until a new independent blind test passes. If no usable solution exists, the timing stage attempts configured external references and otherwise retains tape-relative work.

Portable mission metadata under `Apollo_NN/companions/` contains an atomic current record per tape and content-addressed history. The queue mirrors records into an existing mission archive outside the immutable delivered tape trees. The selected timing plan and curve travel with the ordinary tape archive. Local processing checkpoints stay under `_processing`. The dashboard reads portable summaries. The master generator reconstructs candidate columns from mission sources and joins measured decisions from the summaries. Close the workbook before publishing. Regeneration replaces spreadsheet edits.

## Pilot evidence

All experimental data are under `F:/30-track-development/companion-pilot`. The pilot uses separate audio and metadata roots. No pilot command selects production timing.

* Apollo 7 T120 had 29 delivered original WAVs of 13,610.4365 seconds each. The existing detector returned zero candidates and zero strict frames on every channel. Stage 02 returned reuse. The exploratory raw ASR pass produced no four-word lead against any of the 29 archived T121 transcript channels. Strong 60 Hz interference was present. A raw ASR failure cannot rule out recoverable speech after restoration.
* T121's independently rechecked corrected decode accepted 11,614 frames with p99 placement residual 0.071455 ms. The supported clock runs from 08:47:48 to 12:18:48 UTC on 1968-10-22. This is narrower than the delivered audio bounds. T120 has no confirmed GET. T119 has a separate five-minute label overlap with T120.
* The alternate Apollo 9 test used one 1,800-second original fragment per channel, fragment 10 of T306 and fragment 0 of T307. The CH30 waveform corrections independently verified 1,746 and 1,644 frames respectively. T307 provided the clock. The solver used raw speech, excluding CH30, with separately measured row families near 1.40 and 1.36 seconds. The reference inverse converted matches into recorded clock seconds. The T306 inverse was consulted only after freezing the fit. This is an excerpt experiment without the complete restoration chain. Fragment-relative origins assume simultaneous fragment starts. It does not establish a mission-wide GET or qualify either delivery.
* Across the 28 voice channels per side the run found 1,379 waveform leads and accepted 123 fit anchors. Supported coverage was 1,397.06 of 1,800 seconds (77.61%). Two internal breaks separated three intervals. Unsupported T306 seconds were 0â€“8.90, 1130.41â€“1167.80, 1234.49â€“1236.05 and 1444.91â€“1800. Breaks in support do not establish physical tape cuts.

| Comparison | Median absolute ms | p95 ms | p99 ms | Maximum ms | Signed endpoint drift ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| T306 native clock, 13,972 samples at 0.1 s spacing | 4.782 | 31.964 | 42.837 | 85.708 | +14.002 |
| 110 withheld waveform matches | 26.024 | 78,163.128 | 1,231,570.467 | 1,308,236.372 | +14.858 |

Drift is the last signed error minus the first over supported samples. The held-out leads include grossly inconsistent matches. Their residuals measure association failures as well as timing error. Neither comparison supports automatic release. The results include a preliminary subset run and a subsequent all-channel run on the same excerpts. Fresh material is needed for independent qualification.

Reproduce the experimental steps with the local cached ASR model and original Hansen sources.

```powershell
$p = 'F:/30-track-development/companion-pilot'
foreach ($stage in 'ingest','irig-scan','align') {
    uv run python scripts/30-track/one_tape.py $stage A7_T120 --work "$p/work" --metadata-root "$p/meta"
    if ($LASTEXITCODE) { break }
}
uv run python research/companion_pilot_asr.py
uv run python research/companion_pilot.py
uv run python research/companion_excerpt.py
uv run python research/companion_blind.py
```

The isolated continuation waits for an active T120 denoise stage and resumes through restoration, transcription and experimental fitting. It writes `progress.json` on a hold or when ready for review. The alternate fragment evidence is in `alternate/`, including `blind_matches_all.json`, `blind_fit_all.json` and `blind_report_all.json`. Preserve the inputs and these results when evaluating a new edition.
