# Combined 07c/08 final delivery

The final stage reads the active 07b channels, reduces residual historical hum, lifts presence on muffled speech, and measures one constant speech gain on the cleaned audio. Each delivered channel is a mono **8,000 Hz, 16-bit PCM WAV**. The filename carries the tape ID, stage-10 mapped track and label, and original channel folder. For example, `F:/Apollo_15_30-Track/final/A15_T510075/CH17/A15_T510075_CH15_CAPCOM_RT_origCH17.wav`. Channels without an assigned track use `<tape>_unmapped_origCHnn.wav`. `normalization.json` and the timing transcripts are beside the WAV. The 07b WAV remains the timing master.

The final root contains `tape_channel_key.tsv`, one row per published WAV. Each row identifies the tape's recorder/head, the delivered folder and original filename label, and the recorded track and channel name assigned by stage 10. Archive renders refresh the key on completion. See [channel identification and the final tape key](25_2026-11-29_channel_identification.md).

## Run the archive

Run this on Proprius. The coordinator starts Genus over SSH. Both hosts claim tapes and stage channels to local scratch. Reads from D: share the archive disk lock. Each host publishes its verified PCM to F: on a separate copy thread while the next input stages. The terminal dashboard shows the hosts, channels in flight, throughput, and ETA.

```powershell
uv run python scripts/run.py 08_normalize.py --all-tapes --all-channels --workers 8 --genus-workers 12
```

Open the dashboard separately, or stop both workers and resume later with the archive command.

```powershell
uv run python scripts/run.py 08_normalize.py --dashboard
uv run python scripts/run.py 08_normalize.py --stop
```

The queue and host status live in `final/.queue/` and the coordinator log lives in `final/.logs/`. On restart, the coordinator checks completed tapes against the current source and settings. Use a new output root for a different treatment. An interrupted render can reuse channels already published in full.

Both `07c_historical_hum.py` and `08_normalize.py` invoke this stage. The numbered pipeline accepts `07c` and `08` as names for this same operation.

## Cleanup

- Every eight seconds, a 16-second analysis window searches for persistent, narrow lines from 40 to 1,500 Hz. At least three four-second spectra must support a peak above the local background. Each measured line receives a raised-cosine cut of up to 6 dB, tapering to unity one hertz either side. Overlap-add blends the change into the original waveform. Each channel and each declared output join starts a fresh window sequence.
- The speech filter uses the native-rate CH13 pilot's symmetric FIR with up to 3 dB of lift near 2.1 kHz. Local activity, voiced evidence, and the ratio of midband to upper-band energy control its strength. Already bright speech, stationary carriers, and quiet intervals receive little or no lift.
- The measured time-code channel from the tape's 07b head-row record bypasses both treatments and speech gain. Its peak sets the delivery headroom.
- `--max-reduction-db` and `--presence-db` set the two caps. Zero bypasses that treatment. The channel report records both caps, the number of detected lines across windows, and the activity of the presence filter.
- Completed 07b inputs are checked against the decoded audio hash in `retime.json`. Verified output keeps the original frame count and the 07b placement recorded in `source_retime.json`. Both timed transcript and transcript-times sidecars are carried forward when present.

## Single channels and comparisons

Preview one completed retimed channel. Dry runs use temporary working audio and publish no files.

```powershell
uv run python scripts/30-track/08_normalize/08_normalize.py --tape A15_T510083 --channel 7 --dry-run
```

Remove `--dry-run` to write under
`F:/Apollo_15_30-Track/final/A15_T510083/CH07/`.
Use `--output-root` to select a different destination. A nonempty destination
is rejected; comparisons and completed outputs are never overwritten.

One explicit WAV (or a channel folder containing `deflutter.wav`/`retimed.wav`):

```powershell
uv run python scripts/30-track/08_normalize/08_normalize.py --input D:/audio/deflutter.wav --output D:/audio_normalized/CH07 --dry-run
```

All available channels on a tape:

```powershell
uv run python scripts/30-track/08_normalize/08_normalize.py --tape A15_T510083 --all-channels --dry-run
```

The default `--input-root` is the 07b retimed root (`D:/Apollo_15_30-Track/retimed`); set it to the
05b root to normalize defluttered audio directly. Batch mode requires
completed source-stage manifests. A failed channel is reported and other
selected channels continue; the command exits unsuccessfully if any failed.

The main runner supports planning, one channel, or batch execution:

```powershell
uv run python scripts/pipeline.py plan --stages 08 --all-tapes
uv run python scripts/pipeline.py run --stages 08 --tape A15_T510083 --channel 7
uv run python scripts/pipeline.py run --stages 08 --all-tapes --normalize-from retimed
```

Runner `plan` displays commands only. The standalone `--dry-run` actually
measures audio. For a final archive render, use the default retimed input. Explicit defluttered inputs are available for comparisons.

## Measurement and safeguards

The normalizer measures median voiced RMS in 20 ms frames. A channel needs sustained periodic activity above its local noise floor with energy across several frequencies. The distribution of energy from 150 to 1,800 Hz must change between eligible frames 80 ms apart. This rejects stationary pulse trains that can otherwise resemble voiced speech. High-crest impulses and nearby frames are excluded from the speech measurement.

For an archive render, two distinct words from the same 07b transcript segment must each overlap measured voiced activity and have a recognizer probability of at least 0.65. Without that corroboration the channel can receive only unity gain or attenuation for headroom. A standalone WAV without a retime record uses the acoustic checks alone. Quiet or unusual speech can therefore remain below the target.

Candidates must also clear the same noise margin against the **full-band**
background. This second gate was added after full-channel testing on T510077:
the owner confirmed that CH01 and CH02 contain no speech, but the initial
band-only detector admitted about ten seconds of weak periodic activity per
channel. Their full-band contrasts were only 7.72 and 7.61 dB. Method v2 rejects
them below the 9 dB margin, leaving both gain and peak limiting bypassed.
Reports distinguish candidate duration from accepted speech duration.

| Setting                | Default  | Meaning                                                                      |
| ---------------------- | -------- | ---------------------------------------------------------------------------- |
| `--target-speech-dbfs` | -23      | Median RMS level across accepted voiced frames, not peak or LUFS             |
| `--max-boost-db`       | Disabled | Optional explicit limit on constant gain                                     |
| `--max-noise-dbfs`     | Disabled | Optional explicit ceiling on estimated background RMS after gain             |
| `--min-snr-db`         | 9        | Required margins against both the speech-band floor and full-band background |
| `--min-speech-seconds` | 3        | Minimum accepted voiced duration, independent of total tape length           |
| `--peak-ceiling-dbfs`  | -1       | Sample-peak ceiling for qualified speech renders                             |

The main runner exposes the first three as `--speech-target-dbfs`,
`--speech-max-boost-db`, and `--speech-max-noise-dbfs`.

Channels without enough qualifying speech get **no boost**, so tape noise on
silent or empty channels is not amplified. They keep unity gain, and are
attenuated only if their ordinary peak would exceed the ceiling.
Their isolated spikes are held at the ceiling by the same limiter (below).
`--timing-only` explicitly selects the bypass without any limiting: a timing
channel's whole sample peak sets its (attenuation-only) gain. Identified IRIG input
filenames or timing-only source roles also bypass. CH01 is not automatically
assumed to be timing-only based on its number.

Qualified channels request the gain required to reach the speech RMS target,
then check the available headroom of all ordinary audio. The final gain is
the smaller of those two values. The RMS target can remain unmet when reaching
it would overload loud passages. Stage 08 does not inherit the old denoiser's
+12 dB cap or impose a default background-level ceiling. Noise-only rejection
is a separate decision made before gain calculation. Explicit policy caps
remain available as optional flags.

The headroom scan compares each candidate peak with its surroundings out to half a second. A peak above three times the surrounding peaks can qualify as an isolated pop. The scan measures its extent above both the surrounding peak and 5% of its own peak. An isolated impulse can span up to 5 ms. A single-polarity flat-topped pop can span up to 20 ms if at least half its span reaches 98% of its peak on the same rail. The scan handles file edges, processing-block joins and partial final frames. Sustained clipping and ambiguous events constrain the channel gain. For each exempt interval the renderer limits peaks locally and verifies every protected sample.

The same constant gain applies across the complete file; there is no silence
gate, section leveling, or per-utterance automatic gain. Isolated exceptional peaks are restrained by a symmetric
5 ms peak-envelope limiter with block halos, preserving sample positions and
duration. The limiter makes local nonlinear changes only around those
limited peaks. It is not click repair, a true-peak limiter, or a new analysis
master. Rendering fails rather than publishing if limiting touches any sample
outside the recorded impulse intervals and their 10 ms processing halos.
Reports count affected samples, maximum reduction, and protected samples altered
(required to be zero). A sustained or ambiguous disturbance remains protected
and can constrain gain.

The v3 CH04 trial was rejected after listening: deriving +20.09 dB from the
quiet speech median forced approximately 207 seconds of louder audio into
the limiter. V4 adds the ordinary-audio headroom constraint above, rather than
restoring an arbitrary boost cap. The total-file percentage of limited samples
is no longer an acceptance test; on a long sparse recording it hid this failure.

Completed v2 denoise outputs retain their recorded gain. Current console/launcher workers omit
the former endpoint-aware peak normalization and write at unity gain, without
an extra gain scan or WAV rewrite. Stage 08 measures its supplied
input directly; any explicitly requested boost cap limits additional gain,
and a bypass retains any earlier gain. No denoising or tone survey is repeated. Existing retime gain
behavior is also unchanged.

## Delivery format

Stage 08 writes the only final copy: **8,000 Hz, 16-bit PCM WAV**
under its delivery filename. The earlier stages keep their 32-bit float working files.
The source tapes are 8 kHz, so no full-rate or high-bit-depth final copy is kept.

1. **Resampling.** An input that is not at 8 kHz is first resampled with
   `scipy.signal.resample_poly` (Kaiser window, beta 5.0, constant padding).
   It is streamed in 30 s blocks with input halos, which gives the same
   samples as one whole-file call. The speech measurement, the headroom scan
   and the limiter then all see the delivered 8 kHz samples. All current
   05b/07b audio is already 8 kHz, so this step records `applied: false`.
2. **Gain and headroom.** There is one constant gain per channel. Every
   channel's output peak stays at or below `--peak-ceiling-dbfs` (default
   -1 dBFS). That leaves 1 dB, about 3,500 LSB, below full scale, which no
   gain or conversion step can clip.
3. **Bit depth.** Samples are converted to 16-bit with **TPDF dither**
   (±1 LSB, the difference of two uniform variates, no noise shaping), then
   rounded. The dither generator (PCG64) is seeded from the decoded checksum
   of the input, so a rerun gives identical bytes.

`normalization.json` records the resampler (`resampling`), the dither type
and seed (`dither`), the delivery format (`delivery`) and the output
checksum (`output.decoded_int16_sha256`).

## Output verification

Each report binds the source path, size, timestamp, decoded float32 hash,
settings, implementation hash, accepted frame intervals, speech/noise levels,
gain decision, output hash, and limiter statistics. The writer checks the
source again while rendering and reads the output back before publication.
Output is mono 16-bit PCM WAV at 8 kHz. Its duration is the input's: the
frame count is the same at 8 kHz input, or scaled by the resampling ratio.
Source manifests are preserved as `source_denoised.json`, `source_review.json`
or `source_retime.json`. `markers.csv` and the 07b `timed_transcript.tsv/.json`
are copied unchanged: they are in seconds, and resampling keeps the timeline.
No timing map is fitted or altered by normalization.

Use the dry-run measurements and matched Audition excerpts to calibrate before
an archive-wide run. Synthetic regressions cover sparse speech, silence,
noise and tone bursts, interior spikes, gain caps, limiter block boundaries,
source mutation, and output immutability. These checks do not establish speech
recognition accuracy on every historical channel.
