# 30-track pipeline

From PowerShell at the repository root, give the runner a mission and tape ID. For Apollo 7 tape 121, run

```powershell
uv run python scripts/30-track/one_tape.py run A7_T121
```

Repeat that command or use `uv run python scripts/30-track/one_tape.py resume A7_T121`. The runner finds the source ZIP on first use, reuses registered originals and checks completed work before continuing. It owns one tape at a time. Double-click [30-track-dashboard.cmd](../../30-track-dashboard.cmd) to watch progress.

**Both clock routes run denoise and crosstalk removal.** After checking the original clock, the runner measures capture offsets, denoises every available channel, then checks for unwanted repeats using the complete donor set. Only supported intervals change. The shared timing map reads the stage 04 WAVs, including channels that passed through unchanged.

| Clock evidence | What happens next |
| --- | --- |
| Verified IRIG | Fit the waveform on the original, correct all stage 04 outputs, independently verify the corrected clock, establish GET, then transcribe. |
| No usable IRIG | Use the shared tone survey and correction, transcribe, then use the existing timing fallback. |
| Ambiguous clock or missing evidence | Preserve completed work and report the evidence needed to continue. |

Both routes use measured head rows for final placement and export segment and word times through the same audio map. A roughly 1.38-second difference can be the interleaved record heads. It alone cannot identify an echo.

## Review and archive

On a hold, resolve the evidence named in the message and repeat the run command. Do not overwrite selected maps or approved audio. After reviewing local delivery, archive explicitly with `uv run python scripts/30-track/one_tape.py archive A7_T121`. This verifies the source and delivery before publishing to the archive.

## Where the runner looks

The Windows defaults use the Hansen delivery on `M:/stephen/Hansen Drive - Delivered Dec 10th 2026`, mission work on F: (for example `F:/Apollo_7_30-Track`), metadata in `F:/30-track-processing-metadata` and archives in `O:/30-track-audio`. Allow roughly 270 GiB plus scratch for a full-length tape. Before starting, the runner checks each volume for unfinished outputs and temporary files. A storage hold names the affected paths and reports required and available bytes. Free space or reconnect the drive and repeat the command. A path length hold requires a shorter root. The runner retains intermediate WAVs. Final audio travels with timed text and the channel key.

Back up the metadata root. `Apollo_07` holds the portable decisions and references. `_processing/Apollo_07` holds jobs, working receipts, ASR sessions, checkpoints and caches for resume. Older processors temporarily need some files beside WAVs. Let the runner finish cleanup or resume the same tape after an interruption. See the [migration and recovery report](../../docs/33_apollo7_storage_verification.md).

For Apollo missions, existing selections take priority. The runner looks under `MISSION_DATA/<mission>/catalog/` for `range-zero.json`, `timing/<tape>/head_rows.json` and `maps/<tape>.json`. Supply reviewed records only. A track sheet alone cannot establish the head rows. See [portable metadata and fallback timing](../../docs/27_portable_tape_metadata.md#mission-references). Optional source records can be supplied with `--records`.

For a restoration-only run, add `--through flutter` to run or resume. This stops after the shared 05b render, before ASR and timing. To continue, repeat without the option. After an interruption use the same roots. Keep separate editions in separate audio and metadata roots. Use the same metadata root for all simultaneous jobs sharing a workspace.

Explicit `--zip` or `--tape` with `--work` retains the previous manual configuration for alternate editions. See `--help` for overrides. Historical Apollo 15 data remains protected. See the [Apollo 11 and 13 comparison plan](../../docs/00_pipeline_overview.md#apollo-11-and-13-after-hansen) before using legacy archives.

## IRIG-first routing

The search tries delivered CH01, CH02, CH03, CH30, CH29 and CH28, skipping absent WAVs, then scans the remaining channels if necessary. A continuous decoded clock ends the search. Partial coverage restricts subsequent checks to available neighbors within two channels. Multiple partial hits or a clock discontinuity require review. The original WAV hash, strict frames and acquisition clock are retained. The separate irig command checks rendered audio.

Both run and flutter select IRIG automatically when available. Use irig-render to require it. Stage 04 must finish first. IRIG tapes skip the blind tone pipeline. The 8 kHz waveform edition fits the original recording against the expected modulated clock. It applies one shared map after stage 04. Use `irig-plan` for map construction alone and add `--irig-diagnostics` to either IRIG planning or rendering for the corrected original and synthesized reference. The listening pair and its checksum record go under `F:/30-track-development/Apollo_07/irig_diagnostics_v3/<tape>/` for a standard Apollo 7 run. For other stores, development defaults to `30-track-development` beside the metadata root. Use `--development-root` to choose another independent location. Repeat with the same plan to verify and reuse the files. Production verification works without them. See [T121 waveform results and commands](../../docs/30_2026-12-12_irig_waveform.md). The nearest minute of measured rate on each side supplies the corresponding uncoded end. This changes WAV length. Stage 07 verifies the resulting clock and establishes GET placement with an identity rate. Head rows still require evidence. The ordinary non-IRIG map retains its duration anchor.

The waveform fit tests strict labels against physical second slots across missed frames. Review separate consistent clock chains as possible recorder breaks. Internal gaps beyond 60 seconds and uncoded ends beyond 120 seconds need adjacent evidence or review. Shorter uncoded ends are rate estimates. The 120-second review threshold allows T121â€™s 78- and 68-second ends while limiting extrapolation.

On this route, `timing` independently decodes the corrected clock channel and checks its absolute second slots, rate and span against the original. The permanent tape folder retains the original surveys under `irig/original/` and corrected clock evidence under `irig/verified/`. See [what to keep](../../docs/27_portable_tape_metadata.md#what-to-keep-for-a-hansen-tape). Require at least 90% of the original accepted count, ends within 60 seconds of the original anchors, at most 1 ppm residual drift and at most 1 ms p99 absolute error. A missing documented mission range zero leaves the restoration intact and GET unresolved. If the catalog lacks the reference, supply `--calibration` once. Subsequent runs reuse it. A missing head-row file permits verified 07 timing and blocks 07b.

Stage 06 transcribes the corrected 05b WAVs once. No transcript search, SG correlation, 07a anchors or hybrid fit runs for waveform tapes, even with SG options present. The earlier row carries IRIG. Interleaved record heads can put the same speech roughly 1.38 seconds later on the other row. Use measured per-channel, per-interval knots. This lag alone cannot establish a stage 02 capture delay or a stage 04 echo. Stage 07b moves the later row earlier once. The TSV exporter adds the verified GET offset to the audio mapâ€™s output time, which already contains this placement. See the [T121 routing checks](../../docs/31_irig_first_verification.md).

For non-IRIG tapes the optional genus-census stage can run after alignment alongside denoise. It checks the original survey first and skips IRIG tapes. It uses SSH and SCP with Genus-local scratch under ~/.local/share/airt, then verifies and publishes returned blocks. The local flutter stage reuses them. After a transfer hold, repeat `genus-census` with the same roots. Genus checks staged originals by hash, and the coordinator verifies returned blocks before publication. A changed published block needs review. The dashboard shows the transfer, Genus activity and verification separately. Use --workers 6 for the CPU stages. For stage 03, --backend numba checks the archived Windows runtime and qualification hashes. Qualify representative source material before using this option. The default remains reference.

## Dashboard details

The dashboard can attach before or after processing starts. Ctrl+C closes only the monitor. Add `--once` for a snapshot. It discovers missions under `_processing` on every refresh, including when audio is offline. Use `--metadata-root` for a different store. Optional `--work` filters by audio location and also reads legacy jobs.

- **Stages** shows the latest stage per tape. Complete means that stage succeeded. The rate is in the displayed units per wall hour. ETA covers that stage. A stale job has missed 45 seconds of heartbeats.
- **Busy workers** counts local runners by machine. Add `--cluster <path-to-status.json>` for each independent stage 03 or 05 coordinator to see active workers and limits on Windows and Genus.
- **Archived finals** counts tape ZIPs containing audio in `O:/30-track-audio/<mission>_30-Track/final/`. The dashboard refreshes this every 30 seconds and shows unknown if the archive is unavailable. Local metadata does not establish delivery.
