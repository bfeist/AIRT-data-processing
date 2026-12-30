# Apollo in Real Time data processing

This repository turns Apollo recordings, transcripts, photographs, film and flight plans into synchronized media and indexes for [Apollo in Real Time](https://github.com/bfeist/apolloinrealtime.org).

[Mission data checklist](MISSION_DATA/CHECKLIST.md) · [Mission data](#mission-data) · [Processing guides](#processing-guides) · [Open and blocked work](TODO.md)

## Mission Control recordings

| 30-track restoration | Reels with audio | Final WAVs | Timing and restoration notes |
| --- | ---: | ---: | --- |
| [Apollo 7](MISSION_DATA/7/README.md) | 12 | 348 | [Mission time intervals](MISSION_DATA/7/catalog/get_intervals.tsv) · [Reading the archive](MISSION_DATA/7/README.md#8-reading-the-archive) |
| [Apollo 8](MISSION_DATA/8/README.md) | 9 | 261 | [Restoration by reel](MISSION_DATA/8/README.md#11-restoration-by-reel) · [Mission time intervals](MISSION_DATA/8/catalog/get_intervals.tsv) · [Missing transfers](MISSION_DATA/8/catalog/transfer_request.md) |
| [Apollo 12](MISSION_DATA/12/README.md) | 22 | 638 | [Restoration by reel](MISSION_DATA/12/README.md#11-restoration-by-reel) · [Mission time intervals](MISSION_DATA/12/catalog/get_intervals.tsv) · [Missing transfers](MISSION_DATA/12/README.md#12-reels-still-sought) |
| [Apollo 15](MISSION_DATA/15/README.md) | 38 | 1,139 | [Restoration by reel](MISSION_DATA/15/README.md#appendix-d-restoration-by-reel) · [Corrections](MISSION_DATA/15/README.md#december-changes-and-pending-checks) · [NARA overlaps](MISSION_DATA/15/catalog/nara_overlap.tsv) |

The counts describe the archived editions. A recording can contain audio outside the intervals placed on ground elapsed time (GET). In a timed transcript, use `start_s` to seek within the WAV and `get_start_s` to locate the same words on the mission clock. A blank GET means the mission time is unresolved.

The audio lives outside Git. On the archive drive, open `O:/30-track-audio/Apollo_08_30-Track/final/A8_tape_channel_key.xlsx` to find an Apollo 8 loop. For other missions, change both the folder and the workbook prefix, for example `Apollo_07_30-Track/final/A7_tape_channel_key.xlsx`. D: holds scratch copies.

## Mission data

Each [mission folder](MISSION_DATA/) holds its source records, catalogs and editorial decisions.

Use the [Apollo 7–17 checklist](MISSION_DATA/CHECKLIST.md) to compare sources, processing, verified results and blockers. Select a mission number for its next steps. Agents refresh this page from the same records as the detailed to-do list.

| Mission | Sources and processing |
| --- | --- |
| [Apollo 7](MISSION_DATA/7/) | [Source manifest](MISSION_DATA/7/raw_manifest.tsv) · [Space-to-ground audio and documents](MISSION_DATA/7/README.md#appendix-b-space-to-ground-audio-and-mission-documents) |
| [Apollo 8](MISSION_DATA/8/) | [Source inventory](MISSION_DATA/8/catalog/source_inventory.tsv) · [Channel identification](MISSION_DATA/8/catalog/channel_review.md) · [Timing review](MISSION_DATA/8/catalog/timing_review.md) |
| [Apollo 9](MISSION_DATA/9/) | [Source inventory](MISSION_DATA/9/catalog/source_inventory.tsv) · [Reel identities](MISSION_DATA/9/catalog/tape_identities.tsv) · [Archive check](MISSION_DATA/9/catalog/archive_check_2026-12-15.tsv) |
| [Apollo 10](MISSION_DATA/10/) | [Source inventory](MISSION_DATA/10/catalog/source_inventory.tsv) · [Reel identities](MISSION_DATA/10/catalog/tape_identities.tsv) · [Digitization records](MISSION_DATA/10/catalog/digitization.tsv) |
| [Apollo 11](MISSION_DATA/11/) | [Merged transcript](MISSION_DATA/11/A11_merged_utterances.csv) · [Legacy scripts](legacy/11/) · [Source manifest](MISSION_DATA/11/SOURCE-MANIFEST.tsv) |
| [Apollo 12](MISSION_DATA/12/) | [Mission overview](MISSION_DATA/12/README.md) · [Source inventory](MISSION_DATA/12/catalog/source_inventory.tsv) · [Reel identities](MISSION_DATA/12/catalog/tape_identities.tsv) · [Restoration data](MISSION_DATA/12/catalog/restoration.tsv) · [Lunar EVAs](MISSION_DATA/12/catalog/surface/README.md) |
| [Apollo 13](MISSION_DATA/13/) | [Mission transcript](MISSION_DATA/13/A13_utterances.csv) · [Legacy scripts](legacy/13/) · [Source manifest](MISSION_DATA/13/SOURCE-MANIFEST.tsv) |
| [Apollo 14](MISSION_DATA/14/) | [Source inventory](MISSION_DATA/14/catalog/source_inventory.tsv) · [Reel identities](MISSION_DATA/14/catalog/tape_identities.tsv) · [Lunar EVAs](MISSION_DATA/14/catalog/surface/README.md) |
| [Apollo 15](MISSION_DATA/15/) | [Source inventory](MISSION_DATA/15/raw_manifest.tsv) · [Timing and channel catalogs](MISSION_DATA/15/catalog/) · [Flight plan](MISSION_DATA/15/flight_plan/) · [Indexes](MISSION_DATA/15/indexes/) |
| [Apollo 16](MISSION_DATA/16/) | [Mission overview](MISSION_DATA/16/README.md) · [Space-to-ground audio](MISSION_DATA/16/catalog/sg_pilot/README.md) · [Film](MISSION_DATA/16/catalog/video/README.md) · [Processing checklist](MISSION_DATA/16/TODO.md) |
| [Apollo 17](MISSION_DATA/17/) | [Master transcript](MISSION_DATA/17/A17%20master%20TEC%20and%20PAO%20utterances.csv) · [Sample and paper refresh](scripts/samples/README.md) · [Legacy scripts](legacy/17/) · [Source manifest](MISSION_DATA/17/SOURCE-MANIFEST.tsv) |

## Processing guides

- [Start a mission](docs/mission_exports.md) with `uv run python scripts/mission.py 8 inspect`. Substitute the mission number to inspect another collection.
- Use the [commentary checklist](docs/mission_exports.md#commentary-transcript) for each mission's separate journal and debrief transcript. Find `TXT-COMMENTARY` under each mission in [TODO.md](TODO.md).
- [Run the 30-track pipeline and dashboard](scripts/30-track/README.md) to ingest a Hansen ZIP, resume processing or verify a delivery.
- [Process space-to-ground audio](scripts/sg-audio/README.md) and check the timing of exported dialogue against scheduled playback.
- [Review the transcript editor plan](docs/transcript_editor.md) for waveform editing, private hosting and importing corrections.

The [pipeline overview](docs/00_pipeline_overview.md) lists commands by stage. The [storage guide](docs/21_2026-11-26_data_locations.md) covers recordings and large outputs.

Run `uv run python scripts/issues.py` to refresh the [project to-do list](TODO.md) from the mission registers. Each register records the evidence, next step and checks needed to close an issue.
