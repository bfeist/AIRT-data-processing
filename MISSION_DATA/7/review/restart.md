# Apollo 7 processing review, 2026-12-17

## Timing selected for partial coverage

Keep every WAV in full. Only the intervals supported by corrected CH30 timecode receive ground elapsed time (GET). A tape summary's first and last GET do not imply continuous coverage. The selected timing plan's `get_placement.segments` gives the actual boundaries. Untimed transcript endpoints retain their local times.

| Tape | Interval candidate | GET segments | Seconds without GET | ASR segment starts in gaps |
|---|---|---:|---:|---:|
| T89 | acc9954df76d10a46bdd | 6 | 31,414.27 | 162,332 |
| T98 | bdc86c770999b3f2eec9 | 2 | 10,362.99 | 32,533 |
| T100 | 6d0627de26fe260f286e | 1 | 19,578.42 | 51,750 |
| T109 | c1cff685c2cccceb2c1f | 1 | 1,257.12 | 58 |
| T117 | 59e49548d11c9f7e5f51 | 7 | 41,626.84 | 131,113 |
| T119 | 34dd00704f741693ab97 | 1 | 4,564.43 | 16,318 |

Counts use stage 06 start frames divided by 8000 plus canonical origin, before row shifts, across all channels. They include duplicates and possible recognition errors. They show why the uncovered material must be preserved. The gap durations count each tape second once.

Replayed native verification against the saved decode, calibration and flutter evidence. Checked that the selected segments cover only accepted spans, that the complement matches the gaps and that all 29 targets retain the measured rows. T89 and T117 combine only touching windows with identical offsets. The shared stage 07 curve differs from unity by less than a millisecond of accumulated displacement before head placement. No gap was bridged. For example, T98 has 4,695 frame detections inside the internal gap but no accepted continuous clock there. Its two supported offsets differ by about 18.5 seconds. The T100 companion fit supplied no additional anchors.

## Channel identification

T89 CH03 reads the HR2 assignments from 290 to 400 seconds after a separate HR1 list. The ordered recording positions agree with the HR2 sheets on T101, T107 and T117. The later readout identifies RETRO at position 117, resolving the truncated opening readout. The catalog cites T117's photograph and the T89 transcript separately. The sheet describes recorded positions only.

Stage 10 formerly used a verified clock channel only on continuously synchronized tapes. The selected partial clocks also identify a physical track. Recheck native evidence and the selected row and decoder hashes before using that track as the IRIG anchor. Keep the original automatic confidence tests.

T106 has 57,398 strict frames on CH30. CH02 and CH03 have 80 and 81 annotation hits. Both are on the later row. Nine ten-second comparisons from 120 to 46,000 seconds found a common signal displaced by 1,466–1,467 samples. The readout counts are not independent votes. The clock-constrained solve passed with six speech confirmations. CH02 remains unassigned and CH03 is a medium-confidence fit to recorded track 30. Preserve its speech disagreement.

T101 has 57,800 strict frames on CH30 and 73 annotation hits on CH03. Automatic mapping still failed on nine row conflicts. The reviewed map keeps the proposed fits in the channel records and withholds disputed labels. CH08 and CH09 have competing positions. CH17 and CH25 have direct measurements opposite to the proposed row. CH10, CH22, CH24, CH27 and CH28 lack convincing agreement between the proposed identity and the observed speech. CH02 remains outside the fit. Retain all ten WAVs as unmapped. Of the other flagged channels, CH06 has 12 of 13 direct windows on the expected row, CH07 has 14 of 14 and CH26 has three of three. Their speech supports the assignments. Preserve low confidence and the measured interval shifts. No timing was inferred from track numbers.

See [T120's separate review](T120_signal.md) for the parked transfer.
