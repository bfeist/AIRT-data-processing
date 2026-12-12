# IRIG-first routing verification

## Apollo 7 T121

I used a separate work directory and metadata selection without a source-records ZIP or source transcript. The replay reused the registered originals, measured stage 02 registration, original IRIG survey, frame seed and all 29 completed stage 04 channels. It built one waveform map and rendered all 29 corrected WAVs. Stage 06 discovered all 29. The [waveform report](30_2026-12-12_irig_waveform.md) covers the underlying fit.

| Check | Result |
| --- | --- |
| Original scan | CH01 absent. CH02 and CH03 had zero strict frames. CH30 had 11,301. Adjacent CH29 and CH28 had zero. |
| Original physical sequence | 11,150 accepted anchors spanning 12,660 seconds. The 151 rejected labels did not establish another clock segment. |
| Corrected CH30 | Independent full WAV decode found 11,739 strict frames. 11,614 accepted, 125 labels disagreed with their expected seconds. One consistent segment. |
| Rate and placement | −0.000116 ppm residual slope. Absolute p99 error against the original clock was 0.071455 ms. |
| Mission reference | [Apollo 7 range zero](../MISSION_DATA/7/catalog/range-zero.json) is 24,591,765 seconds from Jan 1 UTC. Corrected tape zero is 25,519,591.10005 seconds on that clock. |
| Stage 07 | Input and output grids equal, all rates 1. Earlier-row GET equals corrected tape seconds + 927,826.10005. The repeat timing invocation reused the selected mission reference and GET. |
| Transcription | Two bounded GPU ASR and forced-alignment jobs on corrected CH06 and CH16, one chunk each. No whole-tape ASR or final delivery claimed. |
| Head interleaving | In corrected seconds 2500–2540, CH16 followed common audio on CH09, CH15, CH23 and CH28 by 1.379125, 1.378125, 1.376875 and 1.376125 seconds. The local median of 1.3775 seconds is consistent with interleaved record heads. |
| Timestamp export | An isolated test used the actual 07b map slicer and TSV writer with this local stagger and CH16 ASR. All 90 boundaries of 8 segments and 37 words matched source time − 1.3775 + 927,826.10005 seconds to TSV precision. CH16’s corrected file origin was zero. |

The local shift tests the later-row placement convention. It does not establish all head assignments or transitions, a capture delay, or an unwanted echo. No head rows were selected from this test. Full 07b and delivery still require reviewed tape-wide per-channel measurements and the delivery channel map.

## Crosstalk verification on the working T121 edition

The separate read-only audit of `F:/Apollo_7_30-Track` checked the selected waveform map and all 87 WAV hashes across stages 03, 04 and 05b. Each of the 29 repeat-window records listed the same 29 denoised input hashes. No stage 04 receipt reported a missing donor. Every 05b source hash matched its stage 04 output.

Direct float32 sample comparisons found changes only on CH07 (0.50 s treated, later copy), CH24 (0.25 s, earlier copy) and CH26 (0.75 s, later copy). The other 26 channels passed through sample-identically. These are treatment durations, independent of the interleaved head stagger. This checks execution and provenance. Listening review would be needed to judge remaining bleed.

## Routing checks

The dispatcher tests exercise normal `run` and `resume` with instrumented stage boundaries. They check the exact call order and fail on SG preparation for a waveform tape even when SG paths are supplied. No blind census, blind 05a planning, transcript matching, transcript anchors, 07a correlation or hybrid fit was queued on the verified path. ASR followed verified GET. A completed transcript skipped the recognizer on resume. The real audio replay above ran the individual verification stages separately to protect live selections.

With no usable IRIG, the dispatch test reached census, shared render, ASR, fallback timing and delivery, then skipped the completed census on resume. The broader tests cover actual fallback DSP and SG fitting. Separate clock fixtures cover short uncoded edges, long gaps, false labels, a sustained clock step, wrong placement and missing range zero. An unresolved mission reference held GET publication after restoration. A changing stagger fixture with a nonzero capture origin checked segment and word times twice.

## Current verification

The preceding measurements describe the earlier isolated pilot. Its development directories have been retired. Use the [post-migration verification commands](33_apollo7_storage_verification.md) for the current layout. The current timestamp check uses synthetic segment and word boundaries on the measured CH16 interval. It does not require stored ASR chunks.
