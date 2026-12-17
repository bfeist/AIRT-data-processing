# Apollo 15 web export

For another mission, follow [the mission export guide](../../docs/mission_exports.md).
These commands use [shared code](../airt/) with Apollo 15’s clocks, inputs and reviewed edits.
Changing an output path alone still produces Apollo 15 content.

## Space-to-ground background audio

See the [MP3 rebuild and verification guide](../../docs/apollo15_sg_export.md)
and the [T510105 delivery correction](../../docs/apollo15_T510105_investigation.md).

Run `uv run python scripts/airt15/sg_media.py --index-only` to export the cataloged
GET schedule to `../AiRT2/public/15/indexes/sgAudio.json`. Add `--check` to
compare without writing. Override the mission folder with `--public`.

Run `uv run python scripts/airt15/sg_media.py` to rebuild the schedule, export
the index and stage MP3s under `N:/Projects/Apollo/media.apolloinrealtime.org/A15/SG_audio`. Run it with
`--check` to read back and decode the files, check their SHA-256 digests, rebuild
the timeline in memory, compare it with both JSON copies and probe the referenced
CAPCOM files. Media sync is separate.

Finish the [transcript export](../../docs/apollo15_sg_export.md#aligning-the-website-transcript) after the schedule is final. The exporter applies [shared SG stage 05](../sg-audio/README.md) to the timeline listeners will hear.

The exporter uses FFmpeg and ffprobe, the retimed IA and NARA deliveries under
`N:/Projects/Apollo/Mission Data/Apollo 15/Audio`, three additional IA masters
in `Internet Archive`, and the sibling AiRT2 checkout's Apollo 15 tape ranges.
Use `--audio`, `--media`, and `--ranges` to override these defaults. Stage
MOCR media first. The 8 kHz mono work cache under `.local/airt15/sg` is reusable.
Set aside about 20 GB for this cache and one temporary WAV during a fresh build.

The [mission catalog](../../MISSION_DATA/15/catalog/sg_web/) contains the
reviewed cuts and encode receipts. See the [timing audit](../../docs/apollo15_sg_replay_audit.md)
and the [AiRT2 handoff](../../docs/apollo15_sg_website_prompt.md).

## Mission Control export

T510105 uses corrected WAVs in `D:/Apollo_15_30-Track/corrected/A15_T510105`.
On a fresh machine run `uv run python scripts/airt15/tail105.py` once before
export. Keep the original stage-08 tree intact. The corrected tree sits next
to `final` and contains the WAVs and their correction receipts. The exporters
check the receipts and use the original tape key and transcript sources.
Rebuild the media and indexes together if the timing table changes.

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
shortened ranges. The range cuts preserve the audio files and GET origins.
For T510105 the measured overlap takes precedence over the minute census.
Playback switches at 247:47:15, with CH14 available through 247:47:48.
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
