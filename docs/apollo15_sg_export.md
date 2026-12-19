# Rebuild Apollo 15 space-to-ground MP3s

The entry point is [scripts/airt15/sg_media.py](../scripts/airt15/sg_media.py). Run it from the data-processing repository root. It stages whole recordings and a separate GET playback schedule. The browser follows the schedule to restore pauses, place delayed calls and select CAPCOM fallback. The MP3s themselves still contain the original broadcast sequence.

## Restoring the timing evidence

The [mission archive](mission_exports.md#processing-records) holds the original
scan and transcript inputs needed for a refit or transcript export. From the
repository root, restore them into an empty working area with PowerShell.

```powershell
@'
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

records = Path("N:/Projects/Apollo/Mission Data/Apollo 15/Processing records")
for name, folder in [("Transcript and source records", ".local"),
                     ("SG pause scans", ".local/airt15")]:
    with ZipFile(BytesIO((records / (name + ".zip")).read_bytes())) as archive:
        archive.extractall(folder)
'@ | uv run python -
```

The transcript exporter selects the original T510105 scan by its recorded
hash. The stage 03 render below can use the cataloged fit directly. Run it
before a full MP3 rebuild when the intermediate WAVs have been cleared.

## Refitting the source WAVs

Stage 03 uses the original transcript fit as its first pass. The 30-track joint fit consumed those SG times and recorded its proposed segment offsets separately. A clock derived from the same reel cannot independently establish a new placement. Use the final 30-track timing maps and the CAPCOM waveform scan of the **first-pass** recordings. Never scan the corrected WAVs back into the same fit.

```powershell
uv run python scripts/run.py sg_refit.py fit --mission 15 --work .local/mission_data/sg --cache .local/airt15/sg --metadata F:/30-track-processing-metadata/Apollo_15 --key D:/Apollo_15_30-Track/final/tape_channel_key.tsv --audio "N:/Projects/Apollo/Mission Data/Apollo 15/Audio" --output .local/airt15/sg-refit
uv run python scripts/run.py sg_refit.py render --mission 15 --audio "N:/Projects/Apollo/Mission Data/Apollo 15/Audio" --output .local/airt15/sg-refit
```

Before fitting, review the [replay audit](apollo15_sg_replay_audit.md). The [audible replay cuts](../MISSION_DATA/15/catalog/sg_web/replays.tsv) cover the selected playback clips. The [wider exclusions](../MISSION_DATA/15/catalog/sg_refit/exclusions.json) cover the full known repeats, including unplayed passages. IA intervals use original source seconds. Flight mixes and the mapped CAPCOM channel use GET. Every interval includes its start and excludes its end. If the review changes, regenerate the fit. The map records both review file hashes.

Stage 03 removes repeat anchors before estimating speed and rejects entire waveform runs whose two-second windows intersect a repeat on either recording. It also disables inherited joint offsets on affected reels. The Apollo 15 fit removed 22 previously used anchors on 551, 558, 579 and 582 and re-estimated those reels from the remaining anchors. This base speed revision applies even where waveform support is weak. The excluded sections retain the first-pass playback map. Stage 05 skips replay cuts and filters the underlying direct and Mission Control evidence. No replay supplies a new transcript time.

Inspect `source-fit.tsv` and [the fitted map](../MISSION_DATA/15/catalog/sg_refit/map.json) before rendering. The fit checks the joint fit's original map hash and the saved anchor residuals. Only covered time-code intervals from the HR1 bank used by the CAPCOM scan are independent clock evidence. For dependent clocks, compare sustained waveform offsets to local transcript residuals. Reject conflicting large shifts. An additional waveform correction needs at least 20 seconds of matched support with a displacement of one second or more in a continuous section. Corrections taper away across long unsupported stretches. Opposing short matches can stop backward extrapolation. Replay cuts stay fixed.

Map knots give first-pass file seconds and displacement in seconds. On IA the renderer composes the polynomial and these knots before a single inverse resampling of the original 48 kHz stereo source. On NARA a delay in the broadcast can occur on an accurately running recorder. The renderer derives a 44.1 kHz communications mix from the verified IRIG mix only where both the dialogue and CAPCOM support the delay. Keep the original IRIG tracks, 30-track maps and first-pass WAVs immutable. The map is monotone, anchors the ends and places faster changes in low-energy pauses. Inspect abrupt changes and remaining disagreements, particularly near noise and music.

Use a fresh output directory for a new edition. Render accepts repeated `--reel` arguments. The current edition needs roughly 70 GB for WAVs plus the initial PCM cache, derived PCM and scratch space. The exporter checks the source map and rendered WAV digests before encoding and keeps an isolated cache per map. Use `--refit-root` if the WAV directory differs. Rebuild the timeline and transcript after a new fit.

## Build and verify

To refresh only the website index from the current catalog, run
`uv run python scripts/airt15/sg_media.py --index-only`. This writes
`../AiRT2/public/15/indexes/sgAudio.json` without accessing media. Use
`--public` to override the mission directory or add `--check` to verify the copy.
The full build also exports this index.

```powershell
uv run python scripts/airt15/sg_media.py
uv run python scripts/airt15/sg_media.py --check
uv run python scripts/airt15/sg_verify_refit.py
uv run python -m pytest scripts/airt15/test_sg_media.py -q
```

To verify an existing delivery without rewriting it, omit the first command. For an editorial change, update the reviewed catalog, run all four commands and inspect the manifest diff. Unchanged encodes can be reused. The normal build requires no replay search, GPU or language model.

The staging destination is `N:/Projects/Apollo/media.apolloinrealtime.org/A15/SG_audio`. The 14 December 2026 delivery has 60 MP3s and 430 scheduled segments, including 113 replay segments. These counts describe that edit and may change. The exporter also writes [encodes.json](../MISSION_DATA/15/catalog/sg_web/encodes.json) and [manifest.json](../MISSION_DATA/15/catalog/sg_web/manifest.json) in the repository. Media upload and website deployment are separate.

## Duplicate PAO bulletins

Check the page images in `Transcripts/original_docs/AS15_PAO.PDF` against
the [source manifest](../MISSION_DATA/15/raw_manifest.tsv). Use PDF page
order, since a bad time header can sort the later copy first. When the PDF
itself repeats a bulletin in error, retain the first and suppress the second
in the export. Record both source IDs and pages, keep the original intact
and verify that the complete report appears once. Preserve genuine replays
and unique continuations at page breaks.

The 19 December check used the original 1238-page PDF. The 51:08 report
occurs once on PDF page 171 (137/1). The closing after the announced replay
occurs once on page 412 (309/1). Both overlap AFJ text in the combined
export. Pages 168 and 169 repeat the unfinished phrase about a conjecture
across a tape break. The export retains that phrase once and continues the
report. None of these is a second printed bulletin.

## Timecoded flight tapes

Update SG playback with each [NARA delivery](19_2026-11-24_nara_flight_tapes.md#adding-a-delivery).
Only the combined 30-track retiming pass waits for the last delivery.
Compare speech against the current edit and transcript. Prefer the timecoded recording
where it carries the same live programme or restores missing material. Keep complete
calls, intentional replays and older audio across recorder stops. Check both sides of
each switch for repeated or missing speech.

In [nara_programme.json](../MISSION_DATA/15/catalog/sg_web/nara_programme.json)
record the selected respeeded track, SHA-256 hashes of its WAV and tape JSON,
the segment's GET at file zero and half-open spans in file seconds. Use only
spans within that clock segment. Record confirmed PAO openings in file seconds
by transcript event ID. The export checks that each opening plays on the expected
clock. This handles reports sharing a printed timestamp without changing their text.

The 16 December edit has 69 MP3s and 448 ranges. Twenty passages use 611 track 1,
615 track 1, 619 track 2 and 639 track 1. They replace portions of IA 544, 548
and 553 and restore material over CAPCOM fallback, including the 67-hour report
and Glenn Lunney's briefing. Keep IA 548 at 45 hours across the stop on 615.
Keep IA 600 at splashdown pending SG-03190. The MP3s use a 150 Hz high-pass
and a narrow 1 kHz notch to reduce timecode bleed.

The [19 December delivery](19_2026-11-24_nara_flight_tapes.md#19-december-2026-delivery)
adds 27 passages (5293 seconds) in six files. The edit has 75 SG MP3s
and 466 ranges. 612, 616, 627 and 634 use track 1 for commentary, 623
uses track 2. Keep the 616 shift briefing, the original Endeavour call
and the announced replay on 627. Keep 634 track 3 from 22374 to 22440
for both calls to Hadley Base and Scott's German reply. The simultaneous PAO
opening remains in the transcript and track 1 MP3. The edit switches back
before Allen continues. The short name 634-TR3 uses the same 634-AAA
metadata and file clock.

The 46-hour report was embedded in the 45-hour text. The exporter splits
it at the printed page heading. At the 627 replay closing the AFJ supplies
the first two sentences and the printed text continues at 3492.6. The
51:08 report uses the AFJ reading once for both witnesses. The
[IA opening measurements](../MISSION_DATA/15/catalog/sg_web/ia_openings.json)
refer to the hash-checked staged 549 MP3 where 616 loses its clock.
The result retains 23878 utterances, with 35 changed timestamps among
retained IDs. All 81 start, middle and end waveform checks on the new
passages gave zero sample lag. Both 634 MP3s decode with 46 extra samples
of tail padding, over 459 seconds beyond the last selected audio.
Eleven full-resolution samples clipped across 612 track 1, 616 track 2
and 627 track 1. Only 627 track 1 has clipping inside a selected span,
near 3487.26 s. The replay closing is intelligible there. No mix clipped.

The [second 19 December order](19_2026-11-24_nara_flight_tapes.md#19-december-2026-order-172559z)
adds 62 passages (15,768 seconds) in eight files. There are now 83 staged
SG MP3s and 548 ranges. All 186 decoded start, middle and end comparisons
peak at zero samples with correlation at least 0.952. Both 630 MP3s have
38 samples of tail padding, well beyond the last selected audio.

* On 609, keep the news announcement and the announced SPS replay around
  the live traffic. On 622 the briefing at 18944 replaces headset audio
  after crew sign-off. The songs, tests and partial repeat remain in the
  source. The full briefing recordings on 609, 626 and 630 track 1 are
  available separately where they conflict with calls.
* On 626 the direct track 3 calls supersede the 561 replay excerpts
  previously used at transmission time. Keep replays.tsv unchanged as
  an input to the historical refit. The 107:31 PAO interruption is timed
  concurrently from track 1. The announced seven-and-a-half-minute replay
  starts at 8368. Return to the live feed in the pause at 8571, before the
  Falcon call at 8580 and the subsequent overlapping Endeavour traffic.
  Track 3 has the original hammock exchange, track 1 the announced
  40-second repeat with its closing, and track 2 the 111:26 report.
  Never use these delayed copies to time the crew.
* Keep the live calls during the Gold Team briefing on 630 and the
  announced Hadley replay afterward. See the [sleep review](apollo15_sg_sleep_review.md)
  for the track 4 calls and four newly available reports.
* On 638, keep the jettison and impact sequence intact. The 183:51
  report also plays on 639 at 1431.8. Keep that handoff.

The [PAO](../MISSION_DATA/15/catalog/sg_web/pao_witnesses.tsv) and
[crew](../MISSION_DATA/15/catalog/sg_web/crew_witnesses.tsv) decisions
identify printed pages, retained passages and recorded seconds.
Each digest covers the omitted wording followed by every retained row,
joined with LF. Recheck the source if either witness changes. The original
PAO PDF has one announcement per reviewed passage. Pages 573–574 continue
one report. Pages 930–931 and 953–954 have short continuations already
covered in the journal. Page 943 overlaps the beginning of the complete
deorbit account on 944. Page 55 combines two announcements at file seconds
11928.45 and 12861.9 on 609. Split them without losing any words.

AS15_TEC.PDF pages 360, 636–637 and 1201 establish the sequence of the
calls. The original file has SHA-256
`c69e4881c7d49fa7b13046e345575a404790a304b55b7a5e6eb7553d3ef79849`.
Several second witnesses were placed five hours late. Keep distinct
repeated calls such as Parker calling in the blind on 638. The export
retains 23,850 rows after one split and removal of 17 PAO and 12 crew
overlaps. There are 94 additional scheduled PAO openings including the
639 overlap, one simultaneous PAO opening and 31 crew openings.

With verified renders in `Audio/nara_retimed`, reuse the other MP3s and rebuild both indexes.
For a separate render directory pass `--nara-root` pointing to the respeed folder.

```powershell
uv run python scripts/airt15/sg_media.py --nara-only
uv run python scripts/airt15/sg_media.py --check
uv run python scripts/run.py export_sg.py D:/Apollo_15_30-Track/final ../AiRT2/public/15/indexes/utteranceData.csv --timing-audit .local/airt15/programme.tsv
```

Compare the transcript and schedule diffs with the reviewed passages. Stage media
before releasing the indexes. Public uploads and app deployment are separate.

## GOSS reels

The 15 December 2026 edit contains 65 MP3s and 436 ranges. Five NARA GOSS reels supply 7:42:55 of playback between GET 286:45:05 and 294:28:20. T510111 CH15 covers 291:30:50–291:31:10 across the gap between 03187 and 03188. Return to IA 600 in the quiet after the VHF check to retain commentary through entry. All five MP3s include the complete retimed reels.

The normal build includes GOSS. To reuse the other encodes and verify the staged result, run

```powershell
uv run python scripts/airt15/sg_media.py --goss-only
uv run python scripts/airt15/sg_media.py --check
uv run python scripts/airt15/sg_goss_check.py
```

To refit, run `uv run python scripts/airt15/sg_goss_fit.py .local/airt15/goss-scan --scan` with CUDA and a fresh work directory. Omit `--scan` to reuse its search tables. Review the changes to `goss_maps.json` before rendering. Use the original MP3s under `Audio/NARA/255-AVTa-15-0318*`. The source receipt records SHA-256 and TEC identifications. The initial scan used staged T510111 CH15 and the original IA 600 fit. CH14 is absent on this tape.

The search compares two-second spectral windows at half-second intervals. The fit takes medians in 120-second bins inside reviewed delay ranges, interpolates between knots and extends the local slope to each end. On 03188 the offset changes from about −43.5 to −40.6 seconds across a quiet stretch at file seconds 1051–1254. The interpolation there has no independent speech clock. IA 600 extends the unused tail of 03189. A 180 Hz high-pass reduces hum before windowed-sinc retiming and standard SG encoding.

Two passages per reel were withheld from the fit. On 15 December the decoded playback differed from CH15 by at most 50 ms in 105 accepted eight-second windows. The 17 overlapping IA 600 matches differed by at most 225 ms. These measure agreement with the mission edit. Absolute GET still depends on the reference clocks. After the T510105 repair the transcript exporter locates the original scan by its stage 03 hash under `pause-scan/original-105`.

## Inputs

- Install the project environment with `uv`. Put FFmpeg with `libmp3lame` and ffprobe on PATH. Allow about 20 GB of local scratch space for the PCM cache and temporary WAV during a fresh build. Replay scans require additional space.
- The default `--audio` directory is `N:/Projects/Apollo/Mission Data/Apollo 15/Audio`. The exporter reads `internet_archive_retimed/manifest.tsv` and `nara_retimed/manifest.tsv`, selecting rows with a GET start. It reads the retimed IA WAVs and NARA mixed WAVs under their tape folders. IA 583 is superseded by time-coded NARA. The schedule also needs `nara_retimed/segments.tsv`.
- Three additional original WAVs for IA 586, 597 and 600 come from `Internet Archive` under the audio directory. [sg_late.py](../scripts/airt15/sg_late.py) checks their source hashes on preparation and applies the saved [late drift maps](../MISSION_DATA/15/catalog/sg_web/late_maps.json). The exporter calls this helper automatically.
- The default `--ranges` file is `../AiRT2/public/15/MOCRviz/data/tape_ranges.csv`. Stage [Mission Control media](../scripts/airt15/README.md#mission-control-export) first. The schedule references CH15 and CH14 files in the sibling `MOCR_audio` directory without copying them into SG.
- `--media` points to the **SG_audio directory itself**. Supply the same overrides to build and check. An alternate media directory still uses the repository catalog and local cache. Use a separate checkout for an isolated trial.

## What the scripts do

1. [sg_media.py](../scripts/airt15/sg_media.py) prepares 8 kHz mono signed 16-bit PCM under `.local/airt15/sg`. It measures power in quarter-second blocks and sets one gain per reel, targeting −17 dBFS at the 99th percentile with gain limited to −12 through +18 dB. FFmpeg applies a latency-compensated limiter at 0.84 and encodes 16 kbps constant-bitrate MP3 with LAME.
2. The exporter decodes each new encode, checks its format and length, then copies it through a temporary file and verifies SHA-256 before replacement. Local `.receipt` files record filename, duration, gain and hash. The catalog combines them in `encodes.json`.
3. [sg_timeline.py](../scripts/airt15/sg_timeline.py) resolves the [reviewed web catalog](../MISSION_DATA/15/catalog/sg_web/), [IA timing maps](../MISSION_DATA/15/catalog/sg_drift/sg_drift_maps.json), [NARA voice offsets](../MISSION_DATA/15/catalog/nara_voice/nara_voice_offsets.json) and MOCR ranges into one non-overlapping schedule. The exporter writes the catalog manifest and website index.
4. `--check` hashes and fully decodes the cataloged MP3s, rebuilds the schedule in memory, checks source bounds including referenced MOCR file lengths, and compares both manifests byte for byte. It verifies the staged delivery against the catalog. It does not compare every original WAV with its cached PCM or establish transcript accuracy.

## Aligning the website transcript

The Apollo 15 exporter runs [shared SG stage 05](../scripts/sg-audio/README.md) automatically. After changing the soundtrack schedule, regenerate the transcript from the data-processing root.

```powershell
uv run python scripts/run.py export_sg.py D:/Apollo_15_30-Track/final ../AiRT2/public/15/indexes/utteranceData.csv --timing-audit .local/airt15/programme.tsv
uv run python -m pytest tests/test_sg_onsets.py scripts/airt15/test_sg_media.py tests/test_sg_match.py -q
```

The [spectral check](../scripts/airt15/sg_verify_refit.py) compares the decoded MP3s and first-pass PCM to the same reference recordings. It tests the rendered displacement and residual timing. It does not establish the accuracy of the reference clock.

The historical transcript and journal supply the words and source times. The earlier exporter used the median of accepted channel and NARA checks, retaining source times for unmatched lines. Its four-word matcher missed short calls. A reel's correct speed or IRIG time code also cannot tell us when a delayed voice entered the public feed.

[export_sg.py](../scripts/sg-audio/02_sg-transcript/export_sg.py) converts the existing `.local/mission_data/sg/{sg_anchors,nara_transcript_check}.tsv` to reel observations. [sg_onsets.py](../scripts/sg-audio/05_sg-transcript-alignment/sg_onsets.py) checks the baseline against the scheduled programme using these observations, the final tape key and aligned HR1 segment tables, and `.local/airt15/sg/pause-scan/runs.csv` from [sg_scan_report.py](../scripts/airt15/sg_scan_report.py). Reuse the scan for schedule-only changes. Regenerate the spectral matches and report when the underlying reels or CAPCOM recordings change.

- Direct evidence uses the original IA onset after the reel's speed correction and the scheduled cut, or a voice-corrected NARA onset in an active IRIG interval.
- For a Mission Control onset, at least three channels on the same tape must agree within half a second. A local CAPCOM waveform match supplies the offset to the SG file. Only portions actually played contribute. This measures when the listener hears the voice and can differ from transmission GET.
- One- and two-word calls need at least four channels and a nearby different line with a consistent shift. Ambiguous matches and unsupported changes that would cross a stationary neighbor are withheld. A minute correction needs corroborated neighboring speech and a measured onset for each line.
- The optional audit records the source stamp, earlier export baseline, candidate time, reel, channel count, direct evidence flag and selected whole second. A blank selection retains the baseline. The audit distinguishes original and rendered onsets, the CAPCOM clock and the reason for each decision. A delayed broadcast alone cannot override a historical time. The opening countdown remains separately keyed. This transcript step leaves the audio, clock maps, printed records and editorial wording unchanged.

## Editing and cache behavior

| File in `MISSION_DATA/15/catalog/sg_web` | Time basis and purpose |
|---|---|
| `edits.tsv` | Original IA seconds. Omit a passage, use a numbered timing segment such as `s2`, or place its beginning at a stated GET. |
| `edges.tsv` | Usable boundaries in retimed file seconds. |
| `replays.tsv` | Retimed MP3 start and end seconds plus the original transmission GET in seconds. Split at removed pauses when the offset changes. |
| `manifest.json` | Generated playback rows. At GET t, seek to `offset + t - start` while `start <= t < end`. |

PCM reuse depends on file timestamps. Encode reuse depends on a current receipt and a matching staged hash. A changed encoder setting alone does not invalidate receipts. For a clean rebuild after code changes, a source swap with preserved timestamps or a change of input roots, use a fresh checkout or set aside the existing cache before building. Keep the original masters and reviewed catalog intact. A source hash failure on a late reel calls for checking the source and map pairing.

## Optional replay research

[sg_replay.py](../scripts/airt15/sg_replay.py) searches known passages with eight-second windows. [sg_scan.py](../scripts/airt15/sg_scan.py) searches with two-second windows every half second on CUDA. [sg_scan_report.py](../scripts/airt15/sg_scan_report.py) groups matches and flags differences against the current manifest. [sg_replay_audit.py](../scripts/airt15/sg_replay_audit.py) estimates timing sensitivity from archived evidence. These scripts use their own default data paths. The exporter's command-line overrides do not propagate to them.

Review candidates against speech, TEC and PAO before editing the TSVs. A controller recording can contain the same delayed broadcast. Generated proposals do not automatically replace the reviewed cuts. See the [replay audit](apollo15_sg_replay_audit.md), [T510105 investigation](apollo15_T510105_investigation.md) and [website handoff](apollo15_sg_website_prompt.md).
