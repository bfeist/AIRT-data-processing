# Reading the Apollo 16 timing trial

See the [assessment](../../README.md) for the conclusions and editorial correction. These files describe a sampling experiment. None is a web edit, continuous speed map or master transcript. Use original decoded file seconds for seeks, including on 737. Channel 0 is left or mono and 1 is right. GET is elapsed time from [range zero](../range-zero.json). Dialogue rows give a single GET for each call. Fit differences are diagnostic measurements in seconds.

## Source lookup

* [recordings.tsv](recordings.tsv) lists every WAV and MP3 under `N:/Projects/Apollo/Mission Data/Apollo 16/audio`. Paths start at the Apollo 16 folder. The [Internet Archive](https://archive.org/metadata/Apollo16) MD5 column is the publisher's value. Names and byte counts were compared. Full audio files were not rehashed.
* [documents.tsv](documents.tsv) gives paths below `N:/Projects/Apollo/` and locally computed SHA-256 for the transcript tree, reference catalog, signal worksheet, Apollo 16 sample catalogs, traverse JPEGs and surface records. The [NASA SP-4029 PDF](https://www.nasa.gov/wp-content/uploads/2023/04/sp-4029.pdf) used for the event check has SHA-256 `2b8051684d39e0e8dfd914320908e3d67b3729b68ffc17d5ee96449fdeeb18af`. Page references use one-based PDF positions unless the printed page is specified.
* [video.tsv](video.tsv) gives ffprobe duration, audio codec/channel count/sample rate per stream and distinct timecode tags from container and streams. A blank audio column means no audio stream. A blank tag column means no timecode tag returned.

## Finding a passage

[locators.tsv](locators.tsv) gives one search lead per numbered file. Open the named AFJ or ALSJ page at GET and seek the audio to the window start. The matched word can be partway into the utterance. The longest phrase was used except on 657, where an ascent call avoids the countdown holds. Do not set a reel offset from a locator. The 702 ground briefing, for example, needs a live-versus-playback check.

[probes.tsv](probes.tsv) records 952 samples across the 67 files. The first pass used nine spaced samples per numbered WAV and two per other file. Follow-up samples targeted specific exchanges, speech energy peaks, channel differences, speed and direction. Starts can overlap. Each PCM hash covers the unfiltered source slice, interleaved channels, libsndfile float32 little-endian, starting at start_s × rate_hz, for length_s seconds. Playback rate −1 is a backwards test. The half-speed checks on 737 used 14 original seconds per 28 seconds of speech recognition. The spectral columns are blank for these checks. Other probes were resampled to 16 kHz with SciPy resample_poly. The peak is the strongest Welch bin from 30 Hz upward at 1 Hz resolution. Its fraction is relative to total spectral power. Stereo correlation is at zero lag.

Speech recognition used the cached distil-whisper/distil-large-v3.5-ct2 revision `9793ccc07920e0f830e1dba0343efcdf0ef8c903`, faster-whisper, English, beam 1, temperature 0, word timestamps and no previous-text prompt. Normal-speed probes used a 220–3750 Hz speech pass. Matching used lower-case alphanumeric tokens, removed apostrophes and omitted bracketed and parenthetical journal material. A five-token sequence had to occur once in the parsed journal set before extending the match. The parser screened 30 AFJ chapters for timed non-onboard dialogue and ALSJ pages for bold times followed by a speaker. It did not capture every markup variant. [candidates.tsv](candidates.tsv) counts hits and distinct window starts. Generic words can still give false hits, even in non-flight material. The counts are useful for finding weak reels, never for estimating GET coverage.

## Rechecking the times

[irig_scan.tsv](irig_scan.tsv) records 869 additional windows on 19 files. Each was resampled from 48 to 8 kHz. Both channels were tested with the [IRIG-B decoder](../../../../scripts/sg-audio/01_sg-nara/nara_irig.py), first as is, then with an additional 795–1205 Hz fourth-order Butterworth bandpass, applied forward and backward. Counts include both passes and channels. The earlier 16 kHz probe counts are separate. Strict means all marker positions and field ranges passed and straight binary seconds agreed with the time of day. The day field can still be wrong.

[irig_frames.tsv](irig_frames.tsv) contains the 658 pilot detections only. Use the 62-second windows starting every minute from 570 through 2010 file seconds. Take strict labels that agree with the flight day and local sequence. Convert day-of-year and UTC to seconds since January 1, then subtract 9,222,840. Group duplicate observations by decoded GET second and take the median file position. The 1,250 observations yield 649 unique seconds. The rejected day fields, isolated detections and repeated scans stay out of the timing data. The unfiltered search counts remain in the scan table. In [irig_checks.tsv](irig_checks.tsv) interpolate between the preceding and following retained markers at the indicated file position, then subtract the AFJ time. The code was not adjusted to fit speech.

For [speech_checks.tsv](speech_checks.tsv), calculate the rate from the two endpoint rows for each reel. For each interior row compute first GET plus rate times the change in file seconds, then subtract that row's GET. Check rows did not determine the rate. The tests use selected phrase openings and include the corrected Grand Prix exchange. Its short CAPCOM reply was identified in context on 737 right, independently of the five-token search.

**737 right, England at 121:50:08.** Recognition assigned the opening to file second 3127.02 during the pause after Young and collapsed several subsequent words to one instant. Listening at half speed from original second 3120 and measuring the end of the radio tone near 3132.70 places the spoken opening at about 3132.72. The corrected file position changes the endpoint residual from −8.479 to +2.952 seconds. The historical GET stays unchanged. The original recognition results remain separate.

[overlaps.tsv](overlaps.tsv) uses the [shared 8 kHz matcher](../../../../scripts/airt/matching.py) on 8-second windows stepped by 4 seconds in listening time. Read 737 right at half speed and compare with 683 or 686 left. For 700–702 compare the left channels of the short and long filenames at normal speed. Scores are feature correlations. Four isolated low-scoring returns from an initial misplaced search are flagged as rejected. The revised search produced consistent sequences at both ends of the EVA 1 bridge. None of these comparisons alone establishes absolute time.

## Testing a variable rate

This comparison measures agreement with selected transcript openings. Group consecutive calls on each reel until the gap exceeds 60 original file seconds. Keep the two original endpoints fixed. Exclude both endpoint groups from scoring. Withhold one whole interior group at a time so neighboring words in the same exchange cannot predict each other.

For every remaining interior group take the median file position and median of GET minus the endpoint prediction. Add the two endpoints with zero residual. Interpolate those residuals with SciPy PCHIP and add the result to the endpoint prediction for each withheld call. Both models below are scored on the same calls. Excluding endpoint groups reduces the counts for 690 and 696 relative to the main assessment.

| Reel | Calls | Single rate median absolute error | Curve median absolute error | Single rate worst | Curve worst |
| --- | ---: | ---: | ---: | ---: | ---: |
| 679 | 7 | 0.49 s | 0.67 s | 1.69 s | 1.46 s |
| 683 | 2 | 4.76 s | 1.89 s | 5.66 s | 2.10 s |
| 690 | 8 | 4.71 s | 0.62 s | 7.30 s | 4.26 s |
| 696 | 13 | 3.70 s | 1.77 s | 10.44 s | 5.76 s |
| 737 right | 35 | 1.37 s | 0.79 s | 4.82 s | 5.54 s |

These results do not establish a playback map. The [Apollo 15 fitter](../../../../scripts/sg-audio/03_sg-internetarchive-respeed/sg_drift_fit.py) selects slow drift by checking withheld blocks and models recorder stops as separate changes in placement. Use full verified word matches, replay exclusions, checked clock readings and edit boundaries before selecting a production curve. On 737 distinguish the nominal half-speed transfer from the smaller drift around it.
