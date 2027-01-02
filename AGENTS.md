# AiRT data processing

Put each mission’s source data, editorial records, and catalogs in `MISSION_DATA/<mission>/`. Keep historical processing code and its templates in `legacy/<mission>/`.

Treat everything under `.local/` as disposable. Keep unique evidence and
rollback records with the mission. For large records use
`N:/Projects/Apollo/Mission Data/Apollo <number>/Processing records/` and
verify the archived copy before clearing scratch. See the
[mission export guide](docs/mission_exports.md#processing-records).

## Processing another mission

Use NASA SP-4029, [Apollo by the Numbers](https://www.nasa.gov/wp-content/uploads/2023/04/sp-4029.pdf),
as the definitive source for mission facts. Cite the relevant mission table or
timeline in the catalog. Use the range-zero row for GET zero. Establish recording
offsets, gaps and channel assignments from the tape evidence.

After the issue review, read [the mission export guide](docs/mission_exports.md)
and run `uv run python scripts/mission.py 7 inspect` with the requested number.
Start with `scripts/airt/` and the existing subject pipelines. Keep source readers,
clock evidence, handovers and editorial choices with their mission. The commands
in `scripts/airt15/` still target the Apollo 15 edition.

For every mission, include `TXT-COMMENTARY` in the issue register. Follow the
[commentary checklist](docs/mission_exports.md#commentary-transcript) for a
separate timed transcript from the journals and historical mission debriefs.
Preserve a source link for each comment and all inline links.

## Outstanding work across sessions

- Agents maintain the [mission data checklist](MISSION_DATA/CHECKLIST.md) and
  [detailed to-do list](TODO.md) for the owner. Both are generated from
  `MISSION_DATA/<mission>/review/issues.tsv`. Keep procedures and evidence in
  their guides and catalogs. Do not maintain a parallel task list.
- For every mission touched, review its checklist before work. Whenever you
  find a source, deliver a pilot or edition, discover a gap or change a hold,
  update the corresponding checklist row and any related detailed issues in
  the same task. Include a short plain-language result, the next action and
  where to find the evidence. The owner does not edit the registers.
- When adding, correcting or using a source, update the mission's
  [website credits](docs/mission_exports.md#website-credits) in
  `MISSION_DATA/<mission>/catalog/credits.md` in the same task. Name the people
  behind the data, including later corrections, and link the original evidence.
  Keep research leads separate from credits for the edition in use.
- In the register's `checklist` column keep one row per applicable subject in
  `scripts/mission_checklist.py`. For example, use `SG` for work still to check,
  `SG/source` for recordings located and `SG/partial` for processing underway
  or a previous edition awaiting review. Keep these rows open. Blocked and
  verified status take precedence. Use `checklist_note` for a concise summary
  when the technical record needs explanation. Update it with the evidence.
  Use `-` for unused notes and for checklist tags on other detailed issues.
  Only verify the named scope with proof in `verified_by`. A pilot or a file
  on disk cannot establish complete coverage. Keep delivery holds visible.
  For a new subject, add its scope and a row for each applicable mission.
  Regenerate both views and read the affected mission sections before handoff.

- At the start of each task, after resuming and before finishing, run
  `uv run python scripts/issues.py`. Read the evidence for related entries,
  including upstream and downstream dependencies. Look for untracked gaps in
  the current reports, rejection lists and handoffs as well.
- Before omitting, substituting, deferring or bypassing suspect data, preserve
  the source and add or update a row in `MISSION_DATA/<mission>/review/issues.tsv`.
  Give the affected scope, evidence, next executable step and check for closure.
  A note in a report alone is insufficient.
- Work related issues now. Test the next hypothesis, seek alternate evidence,
  check the result in the actual output and repeat while progress is possible.
  Record the result and update the next step. Recheck blockers on each related
  pass. A workaround leaves the underlying issue open. Close only with recorded
  verification, reopen on regression and retain closed rows.
- Run `uv run python scripts/issues.py --require-clear 15 surface` (substitute
  mission and area) before calling that scope complete. A nonzero result means
  continue or report the specific remaining IDs, impact and blocker. Deliver
  verified partial results. Keep unrelated changes and approved media intact.

## Apollo 15 working rules

- Follow `SG-NARA-RETIME` in `MISSION_DATA/15/review/issues.tsv`. Process each
  NARA batch and append its coverage to `MISSION_DATA/15/catalog/nara_overlap.tsv`.
  Wait for the owner to confirm the final batch before a single combined
  30-track retiming pass. A new delivery alone does not release this hold.

- Check suspected duplicate PAO bulletins against the original
  `Transcripts/original_docs/AS15_PAO.PDF` before editing. If the PDF
  repeats a bulletin in error, keep the first occurrence in document order
  and remove the second from the export. Preserve the original and record
  both page references. Distinguish overlapping journal text, page breaks
  and intentional audio replays. See [PAO review](docs/apollo15_sg_export.md#duplicate-pao-bulletins).

## Tape-level flutter correction

These recordings are simultaneous 30-track tapes. The project owner's required
model is one shared tape-motion correction at each canonical tape time.

Stage 02 establishes where each original WAV starts on the shared tape clock.
Use its measured offsets for stage-04 donor matching and for stage-05 tracing,
planning, and application. Preserve the acquisition times in the source records.
For an existing archive, use the selective recovery command in the shared-map
guide to reuse completed work on tapes whose clocks still agree.

- Search and reuse saved evidence from every available channel on the tape.
- A usable correction established on one channel is available to every channel
  on that tape at the same canonical time. Missing tones or check events on a
  particular output channel must not independently disable that correction.
- Select one tape-level curve per interval, join it once, and apply the same
  inverse timing map to all output channels, preserving their existing offsets.
  Do not fit or duration-anchor a separate map for each output channel.
- Retiming (07) places the tape curve on the earlier head row, which carries the
  time code and is real time. At 07b each later-row channel is moved earlier by
  its measured stagger (about 1.38 s) through the same map, per channel and
  interval from the measured rows, never from delivered channel numbers. See
  `docs/23_2026-11-26_head_rows_and_real_time.md`.
- Bypass where no usable tape-level correction is available. Partial improvement
  is acceptable; retain smooth transitions and do not force correction into gaps.
- Count coverage as the union of eligible tape-time intervals across channels,
  not a sum of channel-seconds or one output channel's eligibility percentage.
- Reuse completed survey, planning, and map artifacts before considering new
  analysis. Keep previous results and approval-bound audio immutable.
- Legacy per-target plan decisions describe evidence gathered on that target;
  they are not the application gate for the shared tape map. Use the native
  shared tape map for new reviews. Active stage-05 commands require v2 denoised
  inputs; historical scientific modules are evidence readers only.

See `docs/08_2026-11-15_shared_deflutter.md` for selection and provenance details and
`docs/10_2026-11-15_deflutter_detection.md` for the check-tone-free detection census.

## Delivery and commands

Crosstalk research uses completed denoised channels as both target and donor.
Determine the actual signed interchannel delay from matching signals, including
local variation and fractional-sample alignment, before fitting subtraction.
The approximately 1.3-second offset is a search lead, not a fixed delay to assume.
Crosstalk subtraction precedes application of the shared de-flutter map.
Official stage 04 writes separate, provenance-bound crosstalk outputs from v2
denoised targets and donors. Stage 05b consumes these by default; denoised-only
comparisons require an explicit bypass. See `docs/06_2026-11-13_crosstalk_stage.md`.
Adjacent channels may intentionally record the same monitored source. Such a
channel remains a valid reference. Establish the extra delayed copy within the
target, preserve its main utterance, and subtract only the unwanted repeat.
The unwanted copy can be roughly 1.3 seconds earlier or later. Generally remove
the weaker occurrence within the target channel and preserve the stronger one.
Determine earlier-versus-later removal once for each channel on each tape and
keep that direction fixed for the entire tape. Track local changes in the delay
magnitude within that direction. Reuse the established direction in later tests.
Compare matched content levels within that channel, allowing for overlapping
speech. Treat relative level as a selection guide rather than an automatic gate.
Measure donor-to-main alignment separately from main-to-echo separation.
An interchannel match around 1.3 seconds alone does not identify an echo.

Use `uv run python ...`. Deliver matched WAV files for Adobe Audition, with
identical source interval, duration, cleanup, and gain. Do not create listening
web pages or start servers unless explicitly requested. Preserve A.wav and
B.wav when the user requests a new C.wav comparison.

## Line endings

Write every new or edited text file with LF line endings, never CRLF. This
includes code, docs, JSON and TSV. Git does not normalize the `-text` paths in
`.gitattributes`, so write LF there yourself. Exception: hash-bound sources keep
their exact bytes. These are the frozen denoise runtime, self-hashing `sg_*.py`
modules, qualification reports and `MISSION_DATA/15/catalog/sg_drift/`. Do not convert their
line endings unless the dependent hashes are deliberately re-bound.
