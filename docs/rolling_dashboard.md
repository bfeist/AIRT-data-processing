# 30-track operations monitor

Open [30-track-dashboard.cmd](../30-track-dashboard.cmd) in its own Windows Terminal. Maximize the window and decrease font size until at least 200 columns and 60 rows fit. The overview adapts at each resize. Multiple monitors can read the same records. Use `.\30-track-dashboard.cmd --mission 8` to reconnect to Apollo 8. Press Q or Ctrl+C in this separate monitor to detach while processing continues.

For a live stage batch, the monitor also accepts processing commands. Press `[` or `]` to decrease or increase local workers and `-` or `+` to adjust Genus workers. Press **S** to drain the batch. These commands target the displayed mission's current session. Check the mission number and worker limits before changing them.

![Simulated 200-column mission overview](dashboard_previews/overview.png)

These are synthetic records for layout testing. The illustration uses the Rich text and styles with a dark palette and simplified progress fills. See the exact terminal text for [120 × 30](dashboard_previews/120x30.txt), [160 × 45](dashboard_previews/160x45.txt), [200 × 60](dashboard_previews/200x60.txt) and [240 × 75](dashboard_previews/240x75.txt). Rebuild with `uv run python tests/test_rolling_dashboard.py docs/dashboard_previews`. The color rendering uses Windows fonts.

## Finding a tape

| Key | What it shows |
| --- | --- |
| 1 or Esc | Overview |
| 2 | Operations, individual worker assignments and stage log paths |
| 3 | All tapes in catalog order, with one cell per scheduled stage |
| 4 | Resources, paths, transfers, assigned and reporting workers, performance |
| 5 | Original survey, independent clock verification, candidate references and fit evidence |
| 6 | Current alerts and timestamped history, newest first |
| 7 | Full queue with priority, stage and wait reason |
| ↑ / ↓ or PgUp / PgDn | Move the selected tape or scroll a list |
| Enter or D | Open the selected tape, including registered channels, decisions, disk usage, stage history and errors |
| A | Filter the pipeline and timing tables to active tapes |
| R / P | Refresh now or freeze just the monitor |
| H / Q | Help or quit |

The pipeline uses ✓ for verified or reused stages, a percentage or ◆ for active work, ► for ready, ◷ for waiting, ! for review, × for failure, – for bypass, · for pending and ? for unknown. The stage next to the wait reason explains what follows a completed ingest. Use 7 for long requirements. The activity table orders stages by start time. P and G are Proprius and Genus. Tape detail shows delivered channel identifiers from the registered inventory, including gaps. A channel dot means there is no specific active or completed report. The ASR ledger reports completed GPU groups, so the displayed channels identify the last finished group.

**Mission progress counts verified deliveries.** The footer separately inventories archive directories with a key and all listed WAVs, plus historical ZIPs with audio. This inexpensive presence check never authorizes cleanup. A delivery can be verified and still need cleanup or scientific review. Original IRIG coverage describes the survey. Verified span shows the independently confirmed clock bounds. Candidate overlaps and positive original surveys confer no timing authority.

The header counts started and unstarted tapes among available source ZIPs. Ingest counts as started as soon as it runs. Missing ZIPs appear separately from processing holds. The parked count is part of the held count.

For tapes parked on D, ✓ shows a completion recorded in the retained scheduler history and ! marks the stage that stopped. Older completions may have aged out of that history. Press Enter to see the parked size and stage records. The scheduler checks the restored files and receipts before reusing work.

## Measurement and diagnosis

Press **2** or start `.\30-track-dashboard.cmd --view 2` to follow individual channels. The worker table groups assignments by host and tape. PID identifies a process when the monitor can match it to the channel. Source labels come from the original filenames. Use the arrow keys or PgUp and PgDn to scroll to later workers and logs.

For denoise, progress, audio position, speed and ETA follow the current scan or render pass. The bar starts over when rendering begins. A dash means no measurement is available yet. Assigned means the stage has named the channel without reporting a cursor. Pending marks extra Genus work when all compute slots already report progress. Stages that only publish aggregate counters remain in the operations summary.

The scheduler publishes `_processing/<mission>/mission.json` with one progress record per running stage. It retains up to 2,000 recent events and 2,000 stage outcomes across restarts. Logs in `jobs/<tape>/logs` retain child output. Local render progress uses the staged WAV size so neither monitor opens the live checkpoint. This estimate can lead the committed cursor by one block. Recovery uses the verified checkpoint. Rates exclude reported resumed work. Elapsed time covers the scheduled operation, while ETA and finish time cover its **current measured substep**. A question mark or dash means that a counter or estimate is unavailable.

During rolling denoise, the active row shows busy Proprius and Genus slots. The resource rows compare busy workers with reservations. A prefetched upload waits for a Genus slot. The progress bar counts rendered channel equivalents, including partial checkpoints. Activity shows average scan and render progress among workers in each phase. Scan speed and the render Rate each measure source audio hours per wall hour. They cover separate passes over the same audio, so do not add them.

The monitor measures each channel from its first observed cursor in each phase. Rates need at least 45 seconds of samples and use about five minutes of history. A one-shot snapshot shows warm-up. The denoise ETA uses measured pass speeds and the longest remaining worker queue, including prefetched work. It stays blank while necessary measurements are missing. Transfer and verification delays can extend the estimate.

The monitor refreshes every two seconds. Job or scheduler heartbeats older than 45 seconds are flagged. An exited scheduler can leave a final waiting or idle report. If it ages out, read the last queue and events to distinguish a normal stop from an unexpected exit. A stalled-progress warning requires unchanged measured units over a continuous monitoring period, ranging from 30 minutes for ingest or identification to two hours for denoise and crosstalk. The monitor does not infer a stall from a long operation without counters.

The bars show measured utilization. Slots are scheduler assignments and can include preparation, transfer and verification. Local CPU and memory use psutil when installed. Windows working-volume rates use logical disk performance counters when available. GPU statistics use the first device returned by nvidia-smi, sampled every ten seconds. The GPU mean covers up to 720 samples from this monitor. HGX counts come from the stage 10 request queue. An idle client cannot establish model service availability. The monitor does not submit inference probes.

When Genus is configured and the scheduler is running, the monitor samples Linux CPU and RAM over a noninteractive SSH connection every 90 seconds. During remote denoise the same probe reads scan and render cursors every 15 seconds. Use `--no-remote` to skip these requests. Cached drive and archive checks refresh about every 30 seconds. Hardware and network probes run independently from rendering. Stale samples retain the last good values with an alert. Monitor-local connectivity events last for this window. The scheduler preserves production events independently.

Storage headroom excludes active reservations and the safety floor. Estimated need includes eligible work and can exceed free space. View 4 lists the roots. The forecast uses historical stage times scaled by original PCM size, accounts for native and missing-clock paths and completed stages, divides estimated slot-seconds by resource capacity, then checks the longest remaining tape chain. It is a low-confidence delivery estimate. An unresolved hold or failure blocks the estimate. Unknown routes and unobserved stages show Learning. Mean tape duration uses recorded ingest-to-archive spans. The 24-hour count is limited to recorded archive completions.

## Snapshots and standalone jobs

```powershell
uv run python scripts/30-track/dashboard.py --once --mission 7 --view 3
uv run python scripts/30-track/dashboard.py --once --view 7 --ascii
uv run python scripts/30-track/dashboard.py --standalone
```

The default follows the newest mission record. Supply `--metadata-root` and `--archive-root` for alternate stores. Use `--work` to filter by audio location. Without a rolling record, the standalone view shows the latest **individual stage report** and historical companion summaries. A completed stage alone gives no indication of the next scheduler decision. Repeat `--cluster <status.json>` to include independent stage 03 or 05 coordinators in the standalone view. Interactive keys target Windows Terminal. Other terminals can select a view at startup with `--view` and use Ctrl+C to detach.
