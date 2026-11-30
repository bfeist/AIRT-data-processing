# Stage 10 channel identification and the final tape key

Open `F:/Apollo_15_30-Track/final/tape_channel_key.tsv` and filter by tape. To identify a file, find its `CHnn` folder in `delivered_channel` and read `mapped_channel_name`. To find a particular loop, filter by its mapped name and open `final_wav` relative to the final folder.

| Tape | Head | Delivered folder | Original filename label | Mapped track | Mapped channel name |
| --- | --- | --- | --- | --- | --- |
| A15_T510073 | HR1U | CH03 | MD | CH30 | VOICE_TECH |
| A15_T510075 | HR1L | CH17 | POS_EECOM | CH15 | CAPCOM_RT |

`HR1` and `HR2` identify the historical recorders. `U` and `L` identify their upper and lower head stacks. Each final folder keeps its delivered channel number. The two name columns preserve the short labels used in the original WAV filenames, including underscores and suffixes such as `_LT` and `_RT`. The last column of the key gives the concatenated source WAV basename.

## How stage 10 identifies a track

The playback head read the recorded tracks in reverse numerical order. Its lateral position varied by reel, so a delivered channel can skip over a recorded track or fall beyond the recorded tracks. Sharing a recorder and head stack does not guarantee two reels have the same mapping.

Stage 10 compares simultaneous stage-06 transcripts to isolate speech distinctive to each channel. GLM ranks likely console positions from these excerpts without seeing the delivered numbers or filename labels. The fit combines those rankings with the technician's voice-annotation readout (true CH30), decoded IRIG-B time code (true CH01) where available, and evidence of weak bleed at the edges.

The v2 fit also uses measured head-row stagger from 07a to constrain odd/even track identity and checks for the 1 kHz time-code carrier. It fits placement and skipped tracks per reel. The key reports the selected track and the saved per-channel confidence and posterior. `No track` with an empty mapped name means the map assigns no recorded track to that delivered WAV. It may still contain bleed. A head can straddle tracks or slide during a reel, so the entry describes the tape-level identification. See [head rows and real time](23_2026-11-26_head_rows_and_real_time.md#channel-maps-stage-10-channelid-shared-v2).

## Saved maps and commands

The delivery reads `D:/Apollo_15_30-Track/channel_id/shared-v2/maps/<tape>.json` with grouping `tape`. Each record contains the source filename, the delivered-to-true assignment, and its evidence. In the same edition, `labels/<tape>.md` gives a readable per-reel report and `true_channels.tsv` gives the reverse lookup, including missing recorded tracks. The initial solves live in `channel_id/maps/` and the earlier head-grouped edition in `channel_id/shared/`.

Rebuild the key for the WAVs already published in a final folder. This reads saved maps and filenames and requires no audio processing or model calls.

```powershell
uv run python scripts/run.py final_channel_key.py --output-root F:/Apollo_15_30-Track/final
```

When the underlying evidence changes, the following commands update assessments for one tape and refit the v2 maps from saved assessments across the archive. The first command uses the configured GLM endpoint. The second command uses the saved answers.

```powershell
uv run python scripts/30-track/10_channelid/10_channelid.py run --tape A15_T510075
uv run python scripts/30-track/10_channelid/10_channelid.py shared --grouping tape
```
