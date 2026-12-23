# Apollo 13

Mission transcripts, editorial source tables, Premiere timelines, and Mission Control tape processing.

- [Mission utterances](A13_utterances.csv)
- [Legacy processing scripts](../../legacy/13/)
- [Source manifest](SOURCE-MANIFEST.tsv)

The canonical snapshot comes from [Apollo_13 at 17e2998](https://github.com/bfeist/Apollo_13/tree/17e2998). The manifest records each file’s original path, branch snapshot, source blob, and import status. Historical scripts retain their original layout and credential redactions.

## Seven-track audio and ground coordination

The project owner confirmed on 19 December 2026 that the Apollo 13
seven-track recordings include ground coordination audio. **Apollo 13 in
Real Time has never used that coordination audio.** This applies to the
coordination passages only. The same recordings also carry space-to-ground
audio and IRIG time code.

The source WAVs are on Britannia under
`N:/Projects/Apollo/Mission Data/Apollo 13/Audio/Internet Archive/`,
in reel folders `405-AAA` through `429-AAA`. For example,
`405-AAA/405-AAA_TRACK-1.wav` illustrates the naming convention.
The inventory check found 174 numbered WAVs across 25 folders.
Reel 414 has tracks 1–3 and 5–7 as archived.

No Apollo 13 coordination passages have been assigned to specific track
numbers or GETs in this review. For a future listening pass, compare tracks
at the same IRIG time and record the reel, track, interval and audible cues.
The [Apollo 15 track notes](../15/catalog/nara_tracks_2026-12-19.tsv)
give examples of production cues and station checks. Establish Apollo 13
feed assignments from its own audio.

## 30-track audio

The 30-track audio was denoised manually and defluttered with an improved version of Apollo 11’s legacy IRIG process. The space-to-ground (`sg_audio`) tapes also carry IRIG, so their alignment did not require transcript matching. Use that time code as the first timing reference for any rerun. Transcription for delivery is a separate step.

The source delivery is `O:/30-track-audio/Apollo_13_30-Track/Apollo_13_original_delivery.zip`. The adjacent `44.1/` directory contains `original/`, `denoised/` and `defluttered/`. The archive flags `concatenated_wav_files/` as unused and points to `44.1/defluttered/` for the correct reference audio.

Any reprocessing is deferred to the [post-Hansen comparison plan](../../docs/00_pipeline_overview.md#apollo-11-and-13-after-hansen).
