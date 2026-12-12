# Shared IRIG-B waveform correction and Apollo 7 T121 results

## Run or resume

Run in PowerShell from the repository root. These commands assume the verified T121 originals, stage 02 registration, survey and v2 denoise receipts in the pilot workspace. Stop on any failure. The one-tape commands reuse completed artifacts. The profiling wrapper calls the same CLI and measures the Python process after imports.

```powershell
$w = 'F:/Apollo_7_30-Track'
$m = 'F:/30-track-processing-metadata'
$t = 'A7_T121'
$a = @('--tape', $t, '--work', $w, '--metadata-root', $m)
$runner = 'scripts/30-track/one_tape.py'
uv run python $runner crosstalk @a --workers 10
uv run python research/profile_irig_runner.py irig-plan @a --workers 12
uv run python research/profile_irig_runner.py irig-plan @a --workers 12 --irig-diagnostics
uv run python research/profile_irig_runner.py irig-render @a --workers 10
uv run python $runner irig @a
uv run python research/audit_irig_waveform.py $w "$w/jobs/$t/audit-$(New-Guid).json"
uv run python research/check_irig_identity.py $w $m
```

Use `irig-plan` to build or verify the map alone. Add `--irig-diagnostics` to also write the corrected original and reference. Use `irig-render` for the post-04 output, with or without the diagnostics flag. The ordinary IRIG-first `flutter` and `run` routes use this same plan. A different active selection requires separate working and metadata roots. Never replace the selected map or reuse a receipt with a different map. The non-IRIG renderer retains its original interpolation and duration policy.

### Where the results live

Relative to `F:/Apollo_7_30-Track` unless given in full.

- Original survey and frame seed in `irig-survey/original/A7_T121/CH30.json` and `irig_frame_maps_v2/A7_T121/`.
- Stage 04 in `crosstalk_removed/A7_T121/CHnn/`. The normal runner completed 29 channels in 137.53 s with 10 workers. CH07, CH24 and CH26 had 0.50, 0.25 and 0.75 s treated respectively. The rest retained stage 04 bypass audio.
- Working plan, evidence, selection and packed map in `irig_waveform_v3/A7_T121/`. The portable selection is in `F:/30-track-processing-metadata/Apollo_07/tapes/A7_T121/flutter/`. Map SHA-256 is `a9eefffceaf29c3ef1de5315e3802bcf59614a27fa460b3a1ed58f6daffef352`.
- Production audio and receipts in `defluttered_shared/A7_T121/CH02` through `CH30`, named `deflutter.wav` and `review.json`. CH01 was absent. CH30 WAV SHA-256 is `fc6e68d7571dd629b0b457206e33de8c3519c7cc2d3245a7e8b57fa4712356ed`.
- Matched diagnostic files in `irig_diagnostics_v3/A7_T121/CH30_waveform_corrected.wav` and `CH30_synthesized_IRIG.wav`. The verified experiment remains in `irig_waveform_experiment/A7_T121-verified/`.
- Full audit, per-channel hashes and profiles in `jobs/A7_T121/waveform-audit.json`, `baseline.log`, `plan12.log`, `fitbench.log`, `diagnostics.log`, `production10.log` and `resume.log`. Identity check in `jobs/A7_T121/waveform-placement/irig/A7_T121/fit-5571fa6d20161181/`.

## Timing model

The implementation supports native 8 kHz mono IRIG-B. It refuses unsupported rates or conflicting segment evidence. The frame seed comes from the original PCM and the measured tape registration. The sequence check rejects strict labels outside their nominal physical slots, requires both terminal anchors, and checks the elapsed physical time times the measured pulse rate against each accepted step within 0.45 s. A discontinuity requires separate evidence. No recorder stop was inferred here.

The 12,660 one-second slots start at clock 25519668 (output 76.900 s). Of these, 11,149 decoded independently on the original and 1,511 were inferred. The separate closing marker makes 11,150 anchors. Evidence stores decoded and inferred clocks separately. Missing slots can use waveform evidence within four seconds of bracketing labels. Expected BCD, position markers and binary seconds come from that clock. Optional control bits come from the measured envelope and carry no timing authority.

The fit uses overlapping 10 s cores with 1 s margins. A nine-state cycle search scores pulse shapes and carrier continuity, followed by a compiled robust complex waveform refinement. The measured and synthesized baseband signals are each computed once per fit block. The reference WAV reuses saved control bits, avoiding another full source resampling. Symmetric overlap-add Gaussian filtering, quarter-second joins, amplitude confidence and a half-second cosine taper around suspect gradients return the fit to frame timing. The gradient taper affected 117.19075 s. The uncoded lead and tail use the nearest measured minute at 0.9854795311 and 0.9858246465 nominal seconds per recorded second. Together these estimates cover 146.254 source seconds, about 144.154 output seconds.

The shared map stores 64 native ticks per record with a double-precision origin, slope and residual scale and signed 16-bit residuals. The builder checks reconstruction within 0.00005 sample, strict monotonicity and inverse increments in [0.88, 1.12], including joins. Each channel takes only canonical ticks inside its registered source interval. Subtracting the measured source origin converts positions to local sample indices. No target-dependent fitting, pitch pass or endpoint stretch occurs. The compiled 32-tap interpolator tabulates the existing 8x Kaiser FIR and cubic spline impulse response at 8,192 phases with linear interpolation. File boundaries use zero extension, so the first fractional sample can differ slightly from a finite spline.

## Quality checks

| Measurement | Original | Verified waveform | v3 original diagnostic | v3 production after 04 |
|---|---:|---:|---:|---:|
| Median carrier, Hz, 192 windows | 986.776759 | 1000.000373 | 1000.000373 | 1000.000388 |
| Centered adjacent spacing p95, ms | 1.832658 | 0.03897973 | 0.03897980 | 0.03446024 |
| Independently confirmed slots | 11,149 | 11,609 | 11,609 | 11,613 |

The spacing calculation uses adjacent matched clocks. The production subset has an original p95 of 1.833319 ms. Production and diagnostic use different input cleanup. Compare the diagnostic to isolate the algorithm change. Its spacing p95 rose by about 0.00000007 ms. The production carrier window absolute p95 was 0.004662 Hz versus 0.004499 Hz on the diagnostic.

Production yielded 11,739 strict candidates overall. Two fell outside the span and 124 in-span labels were rejected. The remaining 10,773 adjacent transitions and 839 transitions over gaps all agreed with physical slot counts. The normal runner's verification in `retiming/waveform/<map SHA>/<code SHA>/A7_T121/verification.json` counts the valid terminal anchor at 12736.89996 s as well, giving 11,614 accepted and 125 rejected overall. It measured −0.000116 ppm rate error and 0.07145 ms p99 absolute placement error against the original clock. The diagnostic rejected 121 in-span labels, with 10,768 adjacent and 840 gap transitions. The synthesized reference independently decoded 12,658 slots. On both corrected recordings 10:43:53, :54 and :58 decoded, while :55 through :57 remained inferred. The original decoded :53 and :58. No stop or extra seconds were introduced.

All 102,433,229 diagnostic samples were compared with the frozen experiment. Peak and RMS position differences were 6.393e-6 and 5.300e-7 sample. Float audio differences were 2.787e-6 peak and 1.023e-7 RMS. In the six damaged seconds the respective peaks were 2.377e-6 sample and 1.379e-6 full scale. Peak position errors at packing, fit and render boundaries were 2.98e-8, 2.742e-6 and 7.45e-9 sample. No additional cycle slips or block jumps were found. Inverse increments ranged from 0.97034624 to 1.06967103. This comparison cannot rule out errors shared with the baseline in damaged audio.

All 29 production files are 12,804.153625 s, starting at tick zero as measured on this tape. The map has one extra endpoint tick outside the last available source sample. The audit rehashed all inputs and outputs and independently resampled 4,096 samples at the start, middle and end of every channel with the original spline, agreeing within 1e-6 full scale. A synthetic fractional-offset test also checks slicing. Stage 07 input and output grids were identical and every rate was exactly one. The earlier-row placement was GET = output seconds + 927826.10005 with 0.0658 ms RMS residual. No 07b head-row assignments were inferred or applied. Measured interval-specific staggers remain required.


## Measurements on Proprius

AMD Ryzen 9 9950X3D, 16 physical cores, local F: workspace. Values are observed runs, with overlapping background work and cache effects. These are not isolated hardware limits. Times exclude interpreter startup. CPU is process CPU time including worker threads. Bytes are Windows process I/O counters, including cached reads and pipes but excluding memory-mapped page traffic and separate ffmpeg CPU. Peak is the process working-set high-water mark through the indicated step. Decimal MB and GB are used. Scratch and retained file sizes are measured separately. No GPU backend was used. The measured CPU path already streams the fit and uses a compiled fractional-delay kernel. A GPU speedup has not been established.

### Full original-track experiment

The baseline profiler ran the unmodified algorithm with phase timers. Its dense inverse SHA-256 matched the verified run. The full run took 472.44 wall seconds, 440.59 CPU seconds, 2,045 MB peak, 3,479 MB read and 819 MB written through ordinary I/O. It also wrote an 819,465,960-byte mapped residual scratch file and an equal-sized dense map. The two WAVs added 819,465,992 bytes. The maximum working files occupied about 2.458 GB.

| Stage | Baseline wall / CPU s | Baseline read / write MB | v3 wall s, one fit worker unless noted |
|---|---:|---:|---:|
| Seed sampling and phase calibration | 99.33 / 98.05 | 248.23 / 0 | 6.01 for block sampling |
| Reference synthesis including demodulation | 6.89 / 6.70 | 0 / 0 | 6.64 |
| Recorded demodulation and fit | 58.32 / 58.28 | 3.32 / 0 | 6.63 + 17.76 |
| Join and compile | 6.41 / 2.78 | mapped | 2.90 for packing and map arithmetic |
| Corrected WAV | 107.47 / 98.86 | 208.44 / 409.73 | 14.35 combined with reference, validation and file hashes |
| Diagnostic reference WAV | 120.49 / 116.45 | 226.64 / 409.73 | included above |
| Decode corrected original | 40.39 / 34.52 | 409.86 / 0 | 27.40 |
| Decode reference | 31.00 / 22.83 | 409.73 / 0 | 28.31 |
| Verification statistics | 0.67 / 0.66 | 36.86 / 0 | 0.89 |
| File hashes and report | 1.39 / 1.38 | 1932.97 / 0.006 | included in build and diagnostic generation |

Single-worker substeps are timed inside the streaming build. They omit setup, flush and scheduling. Parallel worker sums overlap and cannot be added to elapsed time. The v3 map has no tape-length residual scratch. It occupies 243,279,232 bytes, a 70.31% reduction. The portable copy takes the same space. Each optional diagnostic WAV takes 409,732,996 bytes. The runner verified the original survey in 0.69 s warm. Its first pass needed 26.65 s including the missing negative CH02 survey, while reusing CH30.

| v3 phase | Wall s | CPU s | Peak MB | Read MB | Written MB |
|---|---:|---:|---:|---:|---:|
| Build, 12 workers, actual selected map | 16.54 | 59.70 | 717 | 788.92 | 0.20 + mapped map |
| Both diagnostic WAVs | 14.35 | 8.44 | 485 | 1274.34 | 819.47 |
| Load for independent audit | 2.81 | 2.72 | 393 | 246.44 | 0 |
| Rehash baseline and diagnostics | 6.88 | 1.53 | 393 | 2458.40 | 0 |
| Dense and audio comparison | 5.47 | 5.42 | 1218 | 819.48 | 0 |
| Diagnostic decode and statistics | 28.29 | 27.64 | 1218 | 446.60 | 0 |
| Reference decode and checks | 28.33 | 27.30 | 1218 | 412.54 | 0 |
| Production CH30 decode and statistics | 33.93 | 32.66 | 1218 | 446.60 | 0 |
| Independent input/output rehash and offset checks | 17.32 | 16.98 | 1218 | 23936.98 | 0 |
| Production 05b, 10 workers | 71.93 | 332.30 | 551 | 56226.40 | 11882.63 |
| Whole irig-render invocation with completed plan | 79.88 | 340.03 | 551 | 64652.28 | 12126.12 |

The matched four-channel test used CH02Ã¢â‚¬â€œ05, whole files, five-second blocks and four threads. The previous frame-only 05b path took 187.19 wall / 452.98 CPU s, 397 MB peak, 7.155 GB read, 1.639 GB written. v3 took 19.18 wall / 36.45 CPU s, 426 MB peak, 7.961 GB read, 1.639 GB written. This 9.76x throughput comparison changes both the map and the interpolation implementation. One v3 worker took 29.57 wall / 21.41 CPU s. Both v3 outputs matched production float PCM exactly despite the different block lengths. WAV container hashes can vary with creation time.

Full-tape map builds at 1, 4, 8, 12 and 16 workers took 41.26, 16.84, 16.15, 17.62 and 15.96 wall s respectively, using 42.31, 46.61, 55.97, 63.88 and 56.75 CPU s. All generated identical map and evidence hashes. The 8- and 16-worker results were close. See `fitbench.log` for the complete counters. All-channel benchmarks use 30 s blocks and compare each decoded float32 digest with the production receipt. One pass writes 11,882,256,884 bytes of WAVs. Temporary WAVs are renamed in place and the production runner skips a second pair of file hashes on fresh renders. Resume rehashes both files.


| Full 29-channel render | Wall s | CPU s | Peak MB | Read / written GB |
|---|---:|---:|---:|---:|
| 6 threads | 68.82 | 278.47 | 492 | 56.215 / 11.883 |
| 12 threads | 53.31 | 284.91 | 568 | 56.215 / 11.883 |
| 16 threads | 53.51 | 300.28 | 611 | 56.215 / 11.883 |

The fastest observed configuration was 16 fit workers and 12 render workers. Use separate `irig-plan --workers 16` and `irig-render --workers 12` invocations on a new tape with compatible inputs. This is a combination of measured stage winners. The 12-worker render processed 55.72 million output samples/s, or 6,966 channel-seconds/s. Every PCM digest matched the selected 10-worker run in all three trials. The render remains the largest production cost. At 12 workers, the render loop consumed 241.55 CPU s and output verification 28.30 CPU s. File SHA calls used 29.95 CPU s across phases, including input and output checks. The input bucket includes the first audio block. The optional audit spends most of its time independently decoding WAVs. The full resume with diagnostics also reverified unchanged data (34.17 GB of logical reads, 112.96 s during competing disk activity). A separate 12-worker resume using the selected portable plan without diagnostics took 15.83 s wall, 20.22 s CPU, 402 MB peak, 31.27 GB read and 12,565 bytes written (`selected-resume.log`). No completed audio was rewritten.

### Reproduce the performance runs

The following uses a fresh scratch directory so previous results remain immutable. Allow about 45 GB. The original full experiment is instrumented at phase boundaries. No Apollo_Audio_Processing comparison run is needed. Reported files are under `irig_waveform_experiment/{profile-v3,render-v2,v3-1,v3-4,fit-*,all-v3-*}`. Each multichannel folder has its own `profile.json`.

```powershell
$b = "$w/irig_waveform_experiment/bench-$(New-Guid)"
$seed = "$w/irig_frame_maps_v2/$t"
$plan = "$w/irig_waveform_v3/$t"
uv run python research/profile_irig_baseline.py "$seed/plan.json" "$b/profile-v3"
uv run python research/profile_irig_map.py $w 1 4 8 12 16 --output $b
uv run python research/profile_irig_render.py $w $seed "$b/render-v2" 4 4
foreach ($n in 1,4) {
    uv run python research/profile_irig_render.py $w $plan "$b/v3-$n" $n 4
    if ($LASTEXITCODE) { throw 'Four-channel benchmark failed' }
}
foreach ($n in 6,12,16) {
    uv run python research/profile_irig_render.py $w $plan "$b/all-v3-$n" $n 29 30
    if ($LASTEXITCODE) { throw 'Full render benchmark failed' }
}
uv run python -m pytest -q tests/test_irig_waveform.py tests/test_irig_timing.py tests/test_irig_search.py tests/test_tape_metadata.py tests/test_script_layout.py tests/test_head_rows.py tests/test_shared_tape.py tests/test_crosstalk_stage.py
```

The test run passed 62 tests and 52 subtests. The research audit and identity commands are specific to T121. They make no listening approval or final delivery decision.
