# Apollo 15 sleep-period recordings, 16 December 2026

IA 567 and 568 contain six public affairs reports missing from the current
background audio. All six match the actual staged T510092 physical CH28
recording, mapped to web CH34 (HR2 track 4). That recording also carries
other controller conversations. The source reports are much cleaner.
Use the [review table](../MISSION_DATA/15/catalog/sg_web/ia_sleep_review.tsv)
for finding the recordings. Its reference GETs identify matches on the
current playback clocks and are unsuitable as absolute timing anchors.

## What was heard

The ten matches in `.local/mission_data/sg/sg_pao.tsv` represent three
reports on each reel. The opening announcements agree with PAO pages 576–581.
Use the spoken times. Several header times reflect a previous report or the
closing announcement. Raw source seconds below include about two seconds of
context for inspection.

| IA | Source seconds | Spoken GET or content | Matches on web CH34 | Matches on scheduled CH15 |
|---|---|---|---:|---:|
| 567 | 4130–4320 | 132:53 | 33 | 0 |
| 567 | 6126–6286 | 133:27 | 33 | 0 |
| 567 | 7265–7269 | Endeavour call | 1 | 1 |
| 567 | 7848–7931 | 133:55 | 16 | 0 |
| 568 | 261–392 | 134:54 | 23 | 0 |
| 568 | 4095–4178 | 135:58 | 22 | 0 |
| 568 | 7700–7741 | 136:58 | 14 | 0 |
| 568 | 10512–10526 | Honeysuckle voice check | 4 | 4 |

The 134:54 report closes at raw 389.5 s. Listening confirms line noise
immediately after the sign-off. The ASR interval ending at 497.986 s
overstates its length. The 567 call and the 568 voice check were found by
screening the audio outside the PAO intervals and listening. Both already
play on CH15. The 567 call matches that channel near 133:45:55, a separate
occurrence from the similar TEC call at 133:52:02.

The background schedule uses T510090 CH15 then T510093 CH15 at GET
487500 s throughout this gap. Keep that coverage between reports. The
10 crew and CAPCOM entries on TEC pages 636–637 include presleep and mass
spectrometer instructions. The local NARA time-coded manifest jumps from
608 to 640, with no coverage here. The recently added GOSS reels start
at 286:45:05. The CH34 matches extend through both neighboring IA reels
566 and 569 as well.

## Clock check

The T510092 text anchor table has no events between GET 474250.656 and
496732.153. At raw 567 second 7266 the same call appears at 481547.475
on CH34 and 481555.425 on CH15. Even on a different loop, T510090 CH7
lags T510092 CH50 by a median 6.575 s in 17 accepted flight director
windows nearby. That median changes from 1.45 s near GET 474165 to
7.063 s near 482615. The 1.375 s difference between the two loops near
481548 warrants a check of the actual head rows and competing copies.
The later Honeysuckle check agrees to 0.275 s on T510092 and T510093.

An alternating-window Theil–Sen fit against CH34 gives maximum held-out
residuals of 0.425 s for 567 and 2.805 s for 568. These are relative
measurements within the same reports. Test placement against independently
timed speech on T510090 and T510093 before preparing a listening edit.
Check the six reports for overlapping controller traffic before changing
any fallback ranges. Do not insert the two complete reels over the crew calls.

## 19 December 2026 update, order 172559Z

NARA 630 changes the coverage described above. Track 1 supplies the
132:53, 133:27, 133:55 and 134:54 announcements. The old CH15 edit
includes controller traffic during the reports. Keep the talkback
and other feeds in the source. Retain the distinct 133:45:55 call on
CH15 and use 630 track 4 for the later crew conversations, including
presleep and mass spectrometer instructions. The track 4 Honeysuckle
test at 14471 is simultaneous with the 133:27 report. It is separate
from the later IA 568 voice check.

The last 630 label is at 135:39:44 and the file ends at 135:45:44.
IA 568 still needs independent placement for 135:58 and 136:58.
Use the spoken minutes on PAO PDF pages 580 and 581 in the interim.
Their heading times would place the first report inside the preceding
one and the next nearly an hour early.

The second delivery archive contains sleep.tsv and sleep_selected.tsv.
With a minimum correlation of 0.55, T510092 CH34 minus the unshifted
630 clock has median offsets of −9.950, −10.425, −10.000 and −7.400 s
across the four reports. There are 36, 55, 27 and 57 matching windows
including parallel copies. On the short call around file second 15607,
T510090 CH15 is −2.325 s and T510092 CH34 is −10.275 s. This reproduces
the 7.95 s difference. The bracketing label times are at file seconds
15489.7 and 15846.7. Clock interpolation limits the absolute test here.

Track 4 against T510090 gives −2.325 s around 15737–15794, −2.350 s
at 15972–16011 and −1.550 s at 16615–16696. None of those intervals
gives a qualifying track 4 match on T510092 CH34. T510093 CH15 has a
median of +2.500 s from 21620 to 22598 including non-speech matches.
Check other T510092 loops and the measured head rows before applying
any clock change. Keep the four report openings on the 630 clock.

## Reproduce

Run `uv run python research/sg_ia_sleep.py` with the staged MOCR MP3s,
the IA masters, the original IA 566/569 retimed PCM cache and stage-08
flight director WAVs. The script caches decoded samples and writes
`matches.tsv` and `fd.tsv` under `.local/airt15/sg-ia-567-568/`.
Retain those tables and use a fresh directory after changing sources.
The comparison uses two-second spectral windows, a 25 ms hop and a
runner-up outside one second. Reject isolated peaks inconsistent with the
report's local delay. Keep rejected rows for review. A zero count means
no qualifying sequence, which alone cannot establish silence.
