# Apollo 15 web export

From the data-processing checkout run

```powershell
uv run python scripts/airt15/indexes.py
uv run python scripts/airt15/media.py
uv run python scripts/airt15/media.py --check
```

These commands stage local files. Publishing the website and syncing the media host
are separate operations. The default paths assume sibling `AiRT2` and
`AIRT-data-processing` checkouts. Both exporters accept `--final` for the stage-08
delivery root (default `D:/Apollo_15_30-Track/final`) and `--media` for the output
directory (default `N:/Projects/Apollo/media.apolloinrealtime.org/A15/MOCR_audio`).

## Mission indexes and speech

`indexes.py` extends the four-column legacy tape schema for Apollo 15
when writing `../AiRT2/public/15/MOCRviz/data/tape_ranges.csv`. Each pipe-delimited
line contains tape ID, head, rounded start and stop GET, logical channel,
precise start GET seconds, precise stop GET seconds, and file offset seconds at
start. File time is GET minus precise start plus offset. Shared tape plans under
`F:/30-track-processing-metadata/Apollo_15/tapes` (`--metadata`) must match the
SHA-256 in each channel's `source_retime.json`. Where a placement changes mid-tape,
the exporter uses the shared timing map to find each segment's file offset.

The stage-08 `tape_channel_key.tsv` maps physical deliveries to logical channels.
HR1 uses mapped track numbers directly, HR2 adds 30. IRIG and unmapped
recordings are excluded. The 38 tapes provide 1,045 recordings and 1,127 playback
ranges. Missing channels have no row for that tape. The website supplies the
display names and descriptions.

The exporter copies the table of contents, mission stages and crew status from
`MISSION_DATA/15/indexes`, extending the initial stage and crew status to
the first recorded countdown. Use `--public` to change the destination mission
folder, or `--indexes-only` to skip the following media outputs.

- `transcripts/CH{logical}_transcript.txt` contains whole-second GET and
  machine-recognized segment text from each delivered `timed_transcript.tsv`.
  Untimed segments are skipped. Overlapping recordings use the site's first
  matching tape at the utterance start.
- `tape_activity/tape_activity_{start}-{end}.json` contains active logical
  channels per second based on those timed speech spans. Activity estimates
  speech and can miss other audible signals. Chunks contain up to 1,000 seconds,
  indexed from GET -12:07:47 through 296:59:25 inclusive.

The full export also generates `transcripts/A15_allChannelsTranscript.zip`.
To rebuild just the download from the 58 staged channel files, run
`uv run python scripts/airt15/indexes.py --zip-only`. This reads only the
transcript directory under `--media`. The ZIP contains one UTF-8 text file,
`A15_all_channels.txt`, with LF-delimited rows such as
`1044228|CH15|Contact.`. Rows are ordered by signed GET, then channel number,
preserving each channel’s order within a second. The script reports the number
of rows, whitespace-separated words in the speech text, total uncompressed
bytes including timestamps and channel labels, and ZIP bytes. It checks the
archive CRC and reads back the staged ZIP to verify the copy.

## Choosing the recording during overlaps

A reel can contain hours of blank tape after its replacement started recording.
For each physical tape we counted timed segments with more than eight bytes
of transcript text across mapped tracks in each GET minute. For outgoing
reels with quiet tails, the last minute of a run of three or more consecutive
minutes each containing more than 20 such segments is recorded in
`LAST_ACTIVE_MINUTE`. We checked the neighboring tapes for sustained speech.
These are Apollo 15 editorial decisions for the current deliveries.
Recheck them if source alignment or transcript processing changes.

The outgoing range ends at the start of that last active minute if another
recording of the channel is available. Otherwise it retains that minute,
then shows a gap. Playback, transcripts and activity all use those same
shortened ranges. No audio files or GET origins are shifted or truncated.
For example, T510087 gives way to T510088 at 102:02:00 on channel 15.
At 104:42:28 the transcript then contains "Contact." Other long quiet tails
occur on T510084, T510097 and T510099.

## Audio and waveforms

`media.py` needs FFmpeg with libmp3lame and ffprobe on PATH. It stages MP3s under
`T510073/A15_T510073_CH8.mp3` and matching BBC waveforms under
`T510073/audiowaveform_512/A15_T510073_CH8.dat` for each mapped tape and track.
Each waveform pixel contains signed 8-bit extrema over 512 samples at 8 kHz.
Use `--tape T510073 --channel 8` for a single track, `--workers` to set the
encoder count and `--force` to regenerate existing pairs. Rerun to resume.

Run the export tests without accessing the archive with
`uv run python -m pytest scripts/airt15`.
