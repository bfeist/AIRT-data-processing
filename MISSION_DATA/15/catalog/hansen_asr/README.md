# Apollo 15 stage 06b listening check

On 29 December 2026 I checked the first 1,930 segments (IDs 0 through 1929) of A15_T510073, delivered CH03, mapped CH30 VOICE TECH. The [listening table](A15_T510073_CH03_pilot.tsv) uses local seconds in `D:/Apollo_15_30-Track/final/A15_T510073/CH03/A15_T510073_CH30_VOICE_TECH_origCH03.wav`. Each listening interval included half a second of extra audio on each side.

I reconstructed the two prompts from the delivered TSV and time-matched Hansen text using 06b at 6efab34. I read the cached responses by prompt hash with SQLite in read-only mode and reapplied the production word checks. These are provisional edits. The channel was still in progress. No new model requests were made.

Of 1,894 eligible utterances, 1,742 produced no eligible first edit, 40 had conflicting readings, 48 had invalid or incomplete output, 17 looped again at medium and 47 passed both checks. These counts include reused answers. They measure utterances rather than unique requests.

I listened to all 47. I judged 12 changes better and 17 worse. For six more I heard little support for the proposed word and also doubted the ASR. The remaining 12 were unclear. These are subjective judgments on a single channel with repeated loop lists. The sample cannot establish a mission-wide error rate. The main failure was a shared bias toward familiar glossary terms, including expanding clearly spoken RTC and MOC into RTCC and MOCR.

## Offline comparison

I tested two additional conditions on these same responses. The first would call HGX only for a Hansen window containing at least one uppercase term from the current 06b vocabulary that is absent from the ASR target. Compare case-insensitively using whole tokens matching `[a-z0-9&-]+` after case folding. The second would require the agreed replacement to be one of those terms.

The first condition retained 300 of 1,894 candidates and 19 of the 47 edits. The second retained 14 edits. These were the 12 improvements, one regression at segment 233 and one uncertain reading at 828. Both exceptions proposed CONTROL. The reduction in eligible utterances is 84%. Actual elapsed time savings are unmeasured. The selection also excludes names and terminology absent from Hansen. Check a different channel before considering a change. The owner stopped the pilot on 29 December 2026. The cache passed SQLite quick_check with 2,127 entries. Only CH01 and CH02 had finished, and no tape selector was published. Stage 06b remains available as a standalone experiment outside routine processing.
