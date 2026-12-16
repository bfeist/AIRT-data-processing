# A7_T120 timing review, 2026-12-15

Keep the timing hold. The HR1U note gives 08:47 to 12:19 on October 22, the same label times as T121. T120 has 13,610 whole seconds per channel, 890 seconds longer than the label span. Neither endpoint establishes an offset.

The archived Hansen ZIP has eight WAV parts per channel for CH02 through CH30. The parked originals under D:/30-track-parking/A7_T120/orig_concatenated have strong hum throughout. The 1,800-second IRIG previews have zero strict frames on every channel. The row survey found no stagger. The 667 local ASR chunks contain 162 segments, of which 142 are "uh", "you" or "thank you." The separate Hansen automatic transcripts have 54,152 Sync entries, including 28,251 unknowns, 13,794 "okay" and 7,323 "go". Repeated strings of digits also occur. No reliable phrase anchor emerged.

## Reading T120_signal.tsv

For each whole second of 8 kHz audio, use a Hann window and sum squared FFT magnitudes at 321–3199 Hz excluding bins within 5 Hz of every 60 Hz multiple. Compare 55–65 Hz power with that band in dB. Median hum exceeds the band by 20.4–26.2 dB. The 99th minus 1st percentile band levels span 0.73–7.43 dB across T120 channels. T121 delivered physical CH08, CH17 and CH25 span 37.45, 46.61 and 32.37 dB respectively. Processing differs between originals and delivered references.

For each reference use 3,600-second windows starting at file seconds 1000, 4600 and 8200. Difference the band dB series and standardize each window, extending the T120 windows by 1000 seconds on both sides before differencing and standardization. Compute valid cross-correlation divided by 3599. Report the best three-window mean and individual scores at that candidate. Lag is T120 minus T121 in seconds. These search maxima are unsuitable as clock anchors.

The strongest mean was 0.0491. Cross-check T120/T121 pairs 09/17 at +35 s, 12/17 at +32 s and 23/25 at −346 s using the loudest reference band second in each 800-second window starting at 500, 3500, 6500, 9500 and 11900. Compare three seconds centered on that second within ±4 s of each candidate. Keep 450–3000 Hz excluding ±6 Hz around hum harmonics. Absolute waveform correlation normalized by both clip standard deviations and reference length peaked at 0.062 or less, with inconsistent offsets. No timing was applied. This does not establish whether the physical reel contains recoverable speech.
