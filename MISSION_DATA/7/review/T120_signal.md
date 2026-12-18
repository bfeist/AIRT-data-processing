# A7_T120 remains parked after denoising

## Status on 2026-12-17

The pipeline completed denoising, crosstalk processing, flutter processing and transcription. Denoising ran on all 29 channels and substantially reduced the 60 Hz hum in the samples below. The hum was also present on other Apollo 7 tapes. It does not establish a bad transfer.

The hold is on timing. We have no verified mission time (GET), no measured head stagger and no repeatable speech match to T121. The processed samples have unusually little variation. Three short listening checks found no clear words. Whether recoverable speech exists elsewhere, or whether processing attenuated it, remains unknown. The original transfer and the processed WAVs are preserved under `D:/30-track-parking/A7_T120/`.

## Hansen follow-up on 2026-12-18

The owner listened to the transfer and reported that it appears to contain only noise. A recheck of the saved local automatic transcripts found 162 segments across 29 channels. Of these, 142 consist of “uh,” “you,” or “thank you.” Every local segment contains at most two words. The few remaining candidates include “Come on” on CH17 at file time 02:39:55.73 and “Bye” on CH07 at 03:00:00.90. These recognizer outputs are unverified. The separate Hansen automatic transcripts also contain text, as described below.

Ask Hansen to confirm the expected contents of T120 HR1U and whether a pre-export capture, another transfer, or a fresh digitization is available. Compare any new capture against the parked originals and check for repeatable speech or valid timecode before selecting GET and head rows. Keep the present transfer and processed audio parked.

## Original review on 2026-12-15

Keep the timing hold. The HR1U note gives 08:47 to 12:19 on October 22, the same label times as T121. T120 has 13,610 whole seconds per channel, 890 seconds longer than the label span. Neither endpoint establishes an offset.

The archived Hansen ZIP has eight WAV parts per channel for CH02 through CH30. The parked originals under D:/30-track-parking/A7_T120/orig_concatenated have strong hum throughout. The 1,800-second IRIG previews have zero strict frames on every channel. The row survey found no stagger. The 667 local ASR chunks contain 162 segments, of which 142 are "uh", "you" or "thank you." The separate Hansen automatic transcripts have 54,152 Sync entries, including 28,251 unknowns, 13,794 "okay" and 7,323 "go". Repeated strings of digits also occur. No reliable phrase anchor emerged.

## Reading T120_signal.tsv

For each whole second of 8 kHz audio, use a Hann window and sum squared FFT magnitudes at 321–3199 Hz excluding bins within 5 Hz of every 60 Hz multiple. Compare 55–65 Hz power with that band in dB. Median hum exceeds the band by 20.4–26.2 dB. The 99th minus 1st percentile band levels span 0.73–7.43 dB across T120 channels. T121 delivered physical CH08, CH17 and CH25 span 37.45, 46.61 and 32.37 dB respectively. Processing differs between originals and delivered references.

For each reference use 3,600-second windows starting at file seconds 1000, 4600 and 8200. Difference the band dB series and standardize each window, extending the T120 windows by 1000 seconds on both sides before differencing and standardization. Compute valid cross-correlation divided by 3599. Report the best three-window mean and individual scores at that candidate. Lag is T120 minus T121 in seconds. These search maxima are unsuitable as clock anchors.

The strongest mean was 0.0491. Cross-check T120/T121 pairs 09/17 at +35 s, 12/17 at +32 s and 23/25 at −346 s using the loudest reference band second in each 800-second window starting at 500, 3500, 6500, 9500 and 11900. Compare three seconds centered on that second within ±4 s of each candidate. Keep 450–3000 Hz excluding ±6 Hz around hum harmonics. Absolute waveform correlation normalized by both clip standard deviations and reference length peaked at 0.062 or less, with inconsistent offsets. No timing was applied. This does not establish whether the physical reel contains recoverable speech.

## 2026-12-17 comparison after denoising

The earlier T121 comparison used different processing stages. Hum alone does not diagnose a failed transfer. T120 denoise completed 29/29. Compared T120 and T119 originals and defluttered_shared WAVs on CH02–30 using the band and hum measures above, sampling 30 seconds starting at 500 + 1100k seconds for k = 0 through 11. On T120 the per-channel median hum relative to band power went from +20 to +26 dB on originals to −35 to −28 dB after processing. The processed band level spread (p99 minus p01, median across channels) was 2.4 dB on T120 versus 36.6 dB on T119. These are different heads and recorded periods. This measures variation, not intelligibility.

Five-second processed T120 checks centered approximately on CH02 at 518 s, CH09 at 9329 s and CH18 at 6000 s contained noise and short tones without clear words. Check the common event near 518 s and isolated bursts against originals and T121 for recognizable signal before attributing the problem to the transfer. No clock or head row established.
