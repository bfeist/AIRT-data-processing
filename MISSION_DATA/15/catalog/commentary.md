# Apollo 15 commentary sources

The [mission checklist](../../../docs/mission_exports.md#commentary-transcript)
defines the separate commentary transcript. AiRT2 uses the journal edition.
Track the independent debrief review in `TXT-COMMENTARY`.

## Journal extraction

With the saved stage 02 journal blocks, spans and editorial decisions in
`.local/mission_data/`, run

```powershell
uv run python scripts/sg-audio/02_sg-transcript/sg_transcript.py commentary
```

Read `scraped_data/commentary_merged.tsv` there as unquoted TSV. The
`source_url` field links to the latest named time anchor at or before the
block in that chapter. The 268 opening entries before the first time mark
link to the chapter top and use its first GET with basis `next`. Keep
`block_key` for the exact passage and `html` for inline links. A shared
GET does not identify a unique comment.

On 29 December 2026 the 86 chapter files matched their snapshot manifest
hashes. The following totals include the notes moved from speech.

| Journal | Chapters | Comments | Moved notes | Total | Inline links |
| --- | ---: | ---: | ---: | ---: | ---: |
| AFJ | 40 | 6,322 | 37 | 6,359 | 795 |
| ALSJ | 46 | 6,728 | 63 | 6,791 | 2,575 |

The merge retained all 13,104 earlier entries at their original GETs and
recovered 41 comments starting with “Next,” or “Index” and five opening
notes. Only 40 “Index to events” labels and one empty `[]` block were
excluded from the journal comment blocks. All 100 selected editorial spans
are present, including 12 inline links. Checked the 12,882 named source
anchors against the saved pages and inline destinations against the
original markup after relative URL resolution. This check does not establish
live availability. The repeated merge gave SHA-256
`9362c1cfb249d111622fb16d48c3bc61a5f4927292fc811b9c5a75dd25e63a42`.

At [120:12:58](https://apollojournals.org/alsj/a15/a15.lrvdep.html#1201258),
block `alsj:a15.lrvdep:1201258+7`, the original “0.7 Mb” animation link
has only `../ ` as its target. The merge preserves its directory destination.
[Apollo 17's parallel passage](../../17/commentaryALSJ.csv#L403) names
`VLRV-unfold.mov`. It is a lead for verification.

## AiRT2 journal edition

After the journal merge, build a local preview with

```powershell
uv run python scripts/mission.py 15 commentary --input .local/mission_data/scraped_data/commentary_merged.tsv
```

Compare `.local/airt15/indexes/commentaryData.csv` with the merged rows.
Keep the reviewed [index](../indexes/commentaryData.csv) under the mission.
The Apollo 15 static index exporter copies it to
`../AiRT2/public/15/indexes/commentaryData.csv`.

The fourth field contains escaped prose, inline links and one final
`<a data-source>` link for the journal credit. AiRT2 renders the links
separately and searches the visible words. The speaker column carries crew
codes. Other attributions and technical headings stay in the original prose.
The saved pages contain two empty link labels, at 107:33:32 and 126:17:33.
Those links use their destination filenames as labels.

The 13,150 rows retain all 3,370 inline destinations in order. The reviewed,
app and built files share SHA-256
`a79946d261cd40eb047ac3310d4e2e5d3b13e86514342c3dcf578e3db8129796`.
Chrome followed the launch commentary during playback, opened the AFJ
launch chapter, the ALSJ landing passage and the P64 reference in separate
tabs, and found the simulation question among the entries at 104:39:24.
Browser tests checked the panel, seeks and search at 1440, 768 and 390 px.

## Historical debriefs

Both original scans under `Transcripts/original_docs/` matched the
[source catalog](source_additions_2026-12-13.tsv) by SHA-256 on 29 December 2026.

- [Technical debrief](https://apollojournals.org/alsj/a15/a15-techdebrief.pdf), 390 PDF pages.
- [Systems debriefing](https://apollojournals.org/afj/ap15fj/pdf/AS15-systems-debriefing.pdf), 11 PDF pages.

There are 395 AFJ and 419 ALSJ entries containing “debrief”. These are
leads for checking overlap. The journal count includes no independent
extraction from either PDF. Compare the page images with journal quotations
before assigning the speaker, passage boundaries and event time.
