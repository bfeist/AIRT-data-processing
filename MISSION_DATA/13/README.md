# Apollo 13

Mission transcripts, editorial source tables, Premiere timelines, and Mission Control tape processing.

- [Mission utterances](A13_utterances.csv)
- [Legacy processing scripts](../../legacy/13/)
- [Source manifest](SOURCE-MANIFEST.tsv)

The canonical snapshot comes from [Apollo_13 at 17e2998](https://github.com/bfeist/Apollo_13/tree/17e2998). The manifest records each file’s original path, branch snapshot, source blob, and import status. Historical scripts retain their original layout and credential redactions.

## 30-track audio

The 30-track audio was denoised manually and defluttered with an improved version of Apollo 11’s legacy IRIG process. The space-to-ground (`sg_audio`) tapes also carry IRIG, so their alignment did not require transcript matching. Use that time code as the first timing reference for any rerun. Transcription for delivery is a separate step.

The source delivery is `O:/30-track-audio/Apollo_13_30-Track/Apollo_13_original_delivery.zip`. The adjacent `44.1/` directory contains `original/`, `denoised/` and `defluttered/`. The archive flags `concatenated_wav_files/` as unused and points to `44.1/defluttered/` for the correct reference audio.

Any reprocessing is deferred to the [post-Hansen comparison plan](../../docs/00_pipeline_overview.md#apollo-11-and-13-after-hansen).
