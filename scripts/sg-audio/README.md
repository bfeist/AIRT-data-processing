# Space-to-ground audio and transcript processing

Every mission finishes SG processing by checking transcript times against the audio listeners will hear. A correct reel speed does not guarantee that a public feed carried each call live. The website transcript follows the scheduled speech. Preserve historical timestamps and wording in the source records.

## Processing order

1. Inventory available recordings and transcribe them with word timing. Use the applicable source paths in `01_sg-internetarchive` and `01_sg-nara`.
2. Reconcile the editorial transcript and journals in `02_sg-transcript`. Keep stable event IDs, the source timestamp and the best existing timing estimate for each line.
3. Correct reel speed where needed. The IA drift fit uses transcript anchors. Time-coded NARA recordings use their own clock.
4. Prepare the retimed delivery and segment manifests. Assemble the mission's playback schedule including cuts, replays and fallback intervals. This schedule is a separate input from the reel inventory.
5. Run [transcript alignment](05_sg-transcript-alignment/sg_onsets.py) before publishing the main transcript. Review the audit and use the selected seconds in the mission exporter. Repeat after changes to the transcript, schedule or timing evidence.

The early-stage readers and web packaging depend on the mission's holdings. [Apollo 15](../../docs/apollo15_sg_export.md#aligning-the-website-transcript) runs stage 05 inside `export_sg.py`. Other exporters can call `sg_onsets.align` with normalized events and observations, or use the command below. This stage does not change audio, the playback schedule or the 30-track timing maps.

## Stage 05 command

Run from the repository root. Substitute the mission number and paths for the prepared edition.

```powershell
uv run python scripts/run.py sg_onsets.py --mission <number> <events.tsv> <aligned.tsv> --direct <observations.tsv> --runs <runs.csv> --final <final-directory> --timing-audit <audit.tsv>
```

The command reads `MISSION_DATA/<number>/catalog/sg_web/manifest.json` unless given `--manifest`. Supply either evidence source or both. Use direct observations alone if there is no final 30-track edition. If no scheduled audio or usable evidence is available, preserve the existing times and record that alignment is pending.

| Input | Required fields and clock |
| --- | --- |
| Events TSV | `event_id`, `stamp` in signed whole GET seconds, `who`, `text`. Optional `key` identifies a journal entry and `baseline` defaults to the stamp. An AFJ ground table can use `block_key`, `get_seconds` and `speaker_label` instead. |
| Schedule JSON | Each SG item in `segments` has `kind: "sg"`, `start` and exclusive `end` in GET seconds, and `offset` in retimed file seconds. Supply `reel` or use the file stem without the `A<number>_SG_` prefix. A file second maps to `start + file_s - offset` inside the cut. |
| `--direct` TSV | One identified opening per row with `event_id`, `reel`, `asr_text` and `file_s` in the **retimed** file. Convert raw reel coordinates with the approved speed map first. For a voice-corrected time-coded recording use `irig_get_s` instead, valid only in an active `irig` segment. |
| `--runs` CSV and `--final` | Continuous CAPCOM waveform matches with `source`, `first_center`, `last_center`, `offset` and `peak`. Centers are retimed file seconds. Here `offset` is CAPCOM GET minus file seconds. Use the matching delivery's `tape_channel_key.tsv` and `timed_transcript.tsv` beside each final WAV. All recorder banks are eligible by default. Repeat `--head` to restrict to known reference banks. |

## Review and export

Use `get_seconds` from the aligned TSV or the returned selection by event ID, falling back to the baseline for unselected events. The aligned TSV also retains `stamp`, `baseline`, IDs, speaker and wording. Keep additional editorial fields in the mission source tables and join by event ID. Do not feed these playback times back into the reel drift fit.

The audit shows each candidate in `heard`, the reel, channel count, direct match flag and selected whole second. A blank selection retains the baseline. Zero channels without a direct match on a populated candidate denotes an estimate between two corroborated minute errors. Short calls need agreement across channels and a consistent neighboring exchange. Inspect large changes, repeated replies and competing matches. Verify that the final transcript keeps all speakers and words, and spot-check transcript seeks against the scheduled files.

Run `uv run python -m pytest tests/test_sg_onsets.py tests/test_script_layout.py -q` to check the shared stage and command registration.
