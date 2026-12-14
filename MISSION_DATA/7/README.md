# Apollo 7 mission sources

[Raw file checksums](raw_manifest.tsv) · [Audio inventory](sg_reels.tsv) · [Machine transcript](indexes/sg_transcript.tsv) · [Flight Journal matches](catalog/sg_afj_matches.tsv)

## Space-to-ground audio

The two Prime GOSS recordings total 3 h 13 min of reel time, including silence.
The table gives the first and last supported Flight Journal matches on each reel.
The times do not imply uninterrupted coverage.

| NARA recording | First GET | Last GET | Matches |
| --- | --- | --- | ---: |
| [255-AVTa-07-03001](https://catalog.archives.gov/id/157685097) | 000:03:15 | 001:29:33 | 63 |
| [255-PAOa-718-AAJ](https://catalog.archives.gov/id/78075671) | 242:45:31 | 243:38:19 | 11 |

All three NARA MP3s matched NARA's SHA-256 object metadata. The Glenn Lunney
interview, highlights and AFJ liftoff clip have separate roles. They are excluded
from matching. No continuous SG collection was found in the Apollo 7 holdings.

Audio paths in the inventory are relative to `F:/Apollo_7_data/processing/sg`.
The `wav` directory contains PCM16 decodes. The first pass in `timing_transcripts`
used these five WAVs. The selected Prime GOSS pass in `speech_transcripts`
uses mono 16 kHz derivatives in `speech`. For 03001 the right channel carries
a strong 1.27 kHz tone. The left channel yielded substantially more speech alone.
The mono 718-AAJ has a strong 16.9 kHz component. FFmpeg filters used before
resampling were `pan=mono|c0=c0,highpass=f=180` and
`highpass=f=180,lowpass=f=3800:p=2,volume=10dB`, respectively.

The machine transcript uses elapsed seconds from each WAV's first sample.
It is unreviewed timing evidence. Segments flagged `word_spans_vad_gap` may
include long gaps. Each AFJ match pairs an aligned phrase onset with the
printed time of its utterance. At least five consecutive words match uniquely
among timed ground entries, with similar offsets in two other exchanges.
The offset is GET minus source seconds. These provisional matches are unsuitable
as a calibrated stage 07 timing map.

## Internet Archive follow-up

The [supplemental inventory](catalog/ia_supplement.tsv) and [machine transcript](indexes/ia_supplement.tsv)
cover nine MP3s from seven items, including overlapping versions of the same
excerpts. The recording key names a file under `F:/Apollo_7_data/processing/ia_review/mp3`.
Times are in seconds from the start of the corresponding 16 kHz mono review WAV.
These tables are separate from the SG timing sources and the rebuild below.

On 2026-12-13 the Internet Archive API returned 10,033 distinct John Stoll
uploads. Screening titles and identifiers, searching mission and reel aliases,
and checking the Apollo file lists found no full Apollo 7 SG reels. The
[mission item](https://archive.org/details/Apollo7) lists the transcripts and
metadata. The [highlights WAV](https://archive.org/details/Apollo7Highlights)
and three original transcript PDFs matched the local files by MD5.
Search responses are under `.local/mission_data/7/ia_search`.

The [WKZO recording](https://archive.org/details/apollo-7-broadcasts-wkzo-tv-audio-only)
contains CBS launch, in-flight TV and recovery coverage. The
[VOA recording](https://archive.org/details/sraa-launch-of-apollo-7-11-october-1968)
covers launch. Short clips from other collections overlap the highlights.
Samples from both parts of the [Schirra recording](https://archive.org/details/Apollo_Mission_Willy_Schirra_Blast_Off_Orbit_Landing)
identify Mercury Sigma 7 coverage, so it is excluded.

## Journal and documents

Raw paths in the manifest are relative to `F:/Apollo_7_data/raw`. Audio and
transcript snapshots came from `N:/Projects/Apollo/Mission Data/Apollo 7`,
supplemented by the [Flight Journal](https://apollojournals.org/afj/ap07fj/index.html)
launch clip and [mission documents](https://apollojournals.org/afj/ap07fj/a07-documents.html).
Apollo 7 flew in Earth orbit and has no lunar surface journal.

Rebuild the tables from the staged files and verified transcription stores with
`uv run python scripts/sg-audio/02_sg-transcript/apollo7.py`.
The working tables are in `.local/mission_data/7/scraped_data/`.

* `journal_afj.tsv` and `journal_spans_afj.tsv` cover 14 chapters, preserving
  commentary, editorial insertions and media links. `afj_ground.tsv` contains
  16,909 explicitly timed utterances without onboard labels.
* `transcript_pages.tsv` indexes the embedded text of all 2,693 NASA transcript
  pages. `transcript_tec.tsv` and `transcript_cm.tsv` are partial row extractions.
  OCR errors leave some stamps unreadable and 209 technical transcript pages
  without parsed rows. `transcript_pao.tsv` keeps OCR lines with header times
  where readable. Those times apply to the section, not individual words.
* `document_pages.tsv` covers the final flight plan, mission report, press kit
  and photography screening report. Pages without embedded text retain their
  page number. Consult the PDF for images and scanned tables.
