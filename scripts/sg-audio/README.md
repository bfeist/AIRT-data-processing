# Space-to-ground audio and transcript processing

Every mission finishes SG processing by checking transcript times against the audio listeners will hear. A correct reel speed does not guarantee that a public feed carried each call live. Compare both the scheduled speech and the mission clock before revising a transcript time. Preserve historical timestamps and wording in the source records.

## Live timing evidence

For every mission, mark repeated broadcasts as playback material before fitting speed. Record the full intervals in `catalog/sg_refit/exclusions.json` and the reviewed playback clips in `catalog/sg_web/replays.tsv`. Use empty lists or a header-only table when the review found none. [Apollo 15](../../docs/apollo15_sg_export.md#refitting-the-source-wavs) shows the units and file formats. A repeat may restore a missing call for listeners, but its position cannot date that call or establish recorder speed. Exclude repeats in the reference channels as well. Repeat the source fit and transcript checks whenever the review changes.

## Processing order

1. Inventory available recordings and transcribe them with word timing. Use the applicable source paths in `01_sg-internetarchive` and `01_sg-nara`.
2. Reconcile the editorial transcript and journals in `02_sg-transcript`. Keep stable event IDs, the source timestamp and the best existing timing estimate for each line.
3. Fit the initial reel speed from transcript anchors or the recorder time code. Once the 30-track edition exists, [refit the SG source curve](03_sg-internetarchive-respeed/sg_refit.py) against matched speech, the actual IRIG intervals and the original transcript evidence. Render corrected WAVs before encoding. Preserve the original fit and the time-coded masters. [Apollo 15 commands and evidence](../../docs/apollo15_sg_export.md#refitting-the-source-wavs) describe the required input tables.
4. Prepare the retimed delivery and segment manifests. Assemble the mission's playback schedule including cuts, replays and fallback intervals. This schedule is a separate input from the reel inventory.
5. Run [transcript alignment](05_sg-transcript-alignment/sg_onsets.py) before publishing the main transcript. Review the audit and use the selected seconds in the mission exporter. Repeat after changes to the transcript, schedule or timing evidence.

The early-stage readers and web packaging depend on the mission's holdings. [Apollo 15](../../docs/apollo15_sg_export.md#aligning-the-website-transcript) runs stage 05 inside `export_sg.py`. Other exporters can call `sg_onsets.align` with normalized events and observations, or use the command below. This stage does not change audio, the playback schedule or the 30-track timing maps.

## Stage 05 command

Run from the repository root. Substitute the mission number and paths for the prepared edition.

```powershell
uv run python scripts/run.py sg_onsets.py --mission <number> <events.tsv> <aligned.tsv> --direct <observations.tsv> --runs <runs.csv> --final <final-directory> --refit <map.json> --timing-audit <audit.tsv>
```

The command reads `MISSION_DATA/<number>/catalog/sg_web/manifest.json` unless given `--manifest`. Supply either evidence source or both. Supply the stage 03 map for a refitted edition. The scan and observations must use the first-pass file coordinates used in that fit. Omit --refit for a first-pass recording. Direct observations alone can corroborate a return to a source stamp, but cannot displace it. If no scheduled audio or usable evidence is available, preserve the existing times and record that alignment is pending.

| Input | Required fields and clock |
| --- | --- |
| Events TSV | `event_id`, `stamp` in signed whole GET seconds, `who`, `text`. Optional `irig_get_s` records an earlier independent 30-track time-code measurement. Optional `key` identifies a journal entry and `baseline` defaults to the stamp. An AFJ ground table can use `block_key`, `get_seconds` and `speaker_label` instead. |
| Schedule JSON | Each SG item in `segments` has `kind: "sg"`, `start` and exclusive `end` in GET seconds, and `offset` in retimed file seconds. Supply `reel` or use the file stem without the `A<number>_SG_` prefix. A file second maps to `start + file_s - offset` inside the cut. |
| `--direct` TSV | One identified opening per row with `event_id`, `reel`, `asr_text` and `file_s` in the **retimed** file. Convert raw reel coordinates with the approved speed map first. For a voice-corrected time-coded recording use `irig_get_s` instead, valid only in an active `irig` segment. |
| `--runs` CSV and `--final` | Continuous CAPCOM waveform matches with `source`, `first_center`, `last_center`, `offset` and `peak`. Centers are retimed file seconds. Here `offset` is CAPCOM GET minus file seconds. Use the matching delivery's `tape_channel_key.tsv` and `timed_transcript.tsv` beside each final WAV. All recorder banks are eligible by default. Repeat `--head` to restrict to known reference banks. |

## Review and export

Use `get_seconds` from the aligned TSV or the returned selection by event ID, falling back to the baseline for unselected events. The aligned TSV also retains `stamp`, `baseline`, IDs, speaker and wording. Keep additional editorial fields in the mission source tables and join by event ID. Do not feed these playback times back into the reel drift fit.

The audit compares the first-pass onset (`heard`), corrected audio (`rendered`), Mission Control, earlier IRIG evidence and the selected whole second. A blank selection retains the baseline. Keep one-second differences unless a measured adjacent reply must move to preserve the exchange. A changed time needs agreement between the corrected recording and Mission Control within 0.65 seconds, or evidence for restoring the source timestamp. Conflicting IRIG readings block a change. Short calls need cross-channel agreement and a consistent neighboring exchange. Even between two confirmed minute errors each change needs measured speech. Inspect large changes, repeated replies and competing matches. Verify that the final transcript keeps all speakers and words, and spot-check transcript seeks against the scheduled files.

Run `uv run python -m pytest tests/test_sg_onsets.py tests/test_script_layout.py -q` to check the shared stage and command registration.
