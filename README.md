# Apollo in Real Time data processing

**[Project to-do list](TODO.md)** · [Apollo 15](TODO.md#apollo-15)

Start here for open and blocked work across missions. Each task links back through its mission register to the evidence and the check needed to close it. Run `uv run python scripts/issues.py` to refresh the list.

**[Start another mission](docs/mission_exports.md)** with `uv run python scripts/mission.py 7 inspect`. The guide covers shared audio, photo, film, flight-plan and sample tools, local previews and mission-specific decisions.

**[Start the 30-track pipeline and dashboard](scripts/30-track/README.md)** for a Hansen ZIP. The guide covers a local pilot, resuming a tape, timing and channel requirements, and verified archival on O:.

**[Process space-to-ground audio](scripts/sg-audio/README.md)** for any mission. Finish each transcript export by aligning the dialogue to the scheduled audio and reviewing the timing audit.

**[Plan for the expert transcript editor](docs/transcript_editor.md)** covers waveform editing, private Docker hosting, flat-file saves and importing corrections for future audio editions.

Mission inputs, editorial decisions, and catalogs are organized by Apollo mission. The [website](https://github.com/bfeist/apolloinrealtime.org) consumes the published indexes and media.

| Mission | Data and processing |
| --- | --- |
| [Apollo 11](MISSION_DATA/11/) | [Merged transcript](MISSION_DATA/11/A11_merged_utterances.csv) Â· [Legacy scripts](legacy/11/) Â· [Source manifest](MISSION_DATA/11/SOURCE-MANIFEST.tsv) |
| [Apollo 13](MISSION_DATA/13/) | [Mission transcript](MISSION_DATA/13/A13_utterances.csv) Â· [Legacy scripts](legacy/13/) Â· [Source manifest](MISSION_DATA/13/SOURCE-MANIFEST.tsv) |
| [Apollo 15](MISSION_DATA/15/) | [Source inventory](MISSION_DATA/15/raw_manifest.tsv) Â· [Timing and channel catalogs](MISSION_DATA/15/catalog/) Â· [Audio restoration guide](MISSION_DATA/15/README.md) |
| [Apollo 17](MISSION_DATA/17/) | [Master transcript](MISSION_DATA/17/A17%20master%20TEC%20and%20PAO%20utterances.csv) Â· [Sample and paper refresh](scripts/samples/README.md) · [Legacy scripts](legacy/17/) Â· [Source manifest](MISSION_DATA/17/SOURCE-MANIFEST.tsv) |

See the [pipeline overview](docs/00_pipeline_overview.md) for the active processing commands and the [storage guide](docs/21_2026-11-26_data_locations.md) for recordings and large processing outputs.
