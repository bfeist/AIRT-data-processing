# Can Hansen improve our Apollo 8 transcripts?

**T205, 29 December 2026.** Add the Apollo Flight Journal vocabulary to the text review prompt first. Use Hansen to propose additional terms for listening. I would keep all changes out of the delivered transcript until reviewed.

In 54 selected utterances the glossary increased supported edits from 14 to 19 and cut unsupported edits from seven to two. With that glossary already present, adding Hansen recovered five more good edits but displaced one good edit. The result was 23 supported, five unsupported and one unresolved. This measures proposed replacements on a deliberately challenging sample. It does not estimate word error rate or yield per tape.

## What changed

| Text given to HGX | Supported | Wrong | Unclear | No edit |
| --- | ---: | ---: | ---: | ---: |
| Current ASR | 14 | 7 | 0 | 33 |
| ASR and Hansen | 17 | 8 | 2 | 27 |
| ASR and journal glossary | 19 | 2 | 0 | 33 |
| ASR, journal glossary and Hansen | 23 | 5 | 1 | 25 |

| Review subset | ASR | With Hansen | With glossary | With both |
| --- | --- | --- | --- | --- |
| 42 acronym cases, supported / wrong / unclear | 12 / 5 / 0 | 13 / 8 / 2 | 15 / 2 / 0 | 19 / 4 / 1 |
| 12 hand-picked CH17 cases, supported / wrong / unclear | 2 / 2 / 0 | 4 / 0 / 0 | 4 / 0 / 0 | 4 / 1 / 0 |

A useful review order emerged **after** listening. Compare the full proposed utterances from the two glossary passes, ignoring punctuation, spaces and case. They agreed on 18 edits, all supported in this sample. Of the 11 other utterances where either proposed a change, the Hansen pass had five supported edits, five wrong and one unclear. Another 25 had no edit from either pass. Agreement between two runs of the same model is correlated. Test this ordering on fresh audio before considering automation.

## Listen first

The numbered WAVs use the final channel's original PCM with two seconds of context on either side. GET in the key is the truncated segment start. The journal often times the beginning of a longer call. Each ID below is delivered channel and zero-based ASR segment.

| Clip | ID | What to listen for |
| --- | --- | --- |
| 03 | CH14-1607 | ASR has CMS. The glossary pass picked CSM. Hansen spelled out C M C and the combined pass recovered CMC. Listen also to CH14 segment 1604 about biases. |
| 09 | CH05-6152 | Only the combined pass recovered DSE from DSC. The journal confirms DSE at 082:51:42 even though Hansen has D S T. This looks like a useful prompt effect, not a verbatim rescue. |
| 12 | CH22-7118 | LMP column two. The glossary pass kept LNP. Hansen spelled it correctly. |
| 05 | CH16-13283 | The glossary pass recovered SPS. Adding Hansen flipped it to SCS. The journal gives SPS and the same 3320 figure at 091:37:52. |
| 10 | CH14-4847 | The conference call sounds like AFD. Hansen has A F D, yet the combined pass guessed FAO. |
| 11 | CH17-168 | Both recognizers missed what sounds like primary evaporator. The water discussion supports that reading. The combined pass changed operator to recorder. |

## Evidence and limits

- [Trial inputs, responses and model metadata](trials.json), [glossary responses](glossary.json), [digest](afj.txt), [listening judgments](review.tsv) and [input hashes](inputs.json) preserve the experiment. Model reasons are unverified. In the review, yes means I support the proposed edit, no means I reject it, pass means HGX proposed nothing and unclear means hold. A bad edit can replace an already wrong term. A pass can leave an error in place.
- I listened to every selected segment and checked nearby calls, the T205 recorder sheet and matching journal passages where available. These are one reviewer's judgments with the transcript visible. Soft letters and overlapping loops are real limitations. The two unclear proposals concern the last letter in a typed command and a dump timing acronym. Keep both unchanged.
- The reader scanned 327,369 ASR segments and 444,190 Hansen sync entries across 29 delivered channels. CH30 has no ASR segments. All 1,003 TRS member stems match original WAV parts. Twelve channels lack TRS for the last short part. Internal XML label aliases on CH04 and CH09 are checked explicitly. Labels do not assign tracks.
- The reader sums the original frame counts per channel and uses the existing stage 05 tape map to locate stage 06 segments on that source clock. All source offsets are zero on T205. Block bases give approximately 8 ms resolution. Delivered times come from the corresponding checked TSV segment. The search requires GET and never fills clock gaps. Hansen sync text can straddle turns. It is context, not a timing reference.
- Screen 5–32 word segments lasting over one and at most twelve seconds. Require matching words on both sides of a short difference, four matching words total or more. The screen found 963 differences containing exactly three or four separated letters on the Hansen side in 961 segments. For each of 42 strings occurring at least five times, choose the strongest matching flanks, skipping calls within 20 seconds of a previous selection. Monitored copies can inflate frequency. The 12 exploratory CH17 segments were chosen separately after reading both recognizers. The total covers 19 channels.
- Each request to HGX thinkingmachines/Inkling-2-Small contained one target utterance and at most one neighboring ASR segment on either side within six seconds. The optional Hansen window was capped at 60 words. HGX received text only. The original prompt already identified Apollo 8. Each arm allowed one minimal replacement or abstention. The two initial arms ran first. One truncated request was retried with a larger output allowance. All 216 saved answers finished with stop.
- I curated the digest after seeing the initial results, using the local Apollo 8 Flight Journal chapters 01–15 and 24–29. The digest contains vocabulary and meanings, no timestamps or dialogue. Chapters 16–23 covering the trial period were excluded and used separately for checking. The vocabulary choice and review were informed by this tape. The experiment is exploratory and the model can vary between runs.

## Reproduction

From the repository root with the original F, D, N and O locations mounted, verify the archived results and regenerate clips without contacting HGX. Use a new destination each time.

```powershell
uv run python research/apollo8_hansen.py verify
uv run python research/apollo8_hansen.py listen --out .local/airt8/listen-again
```

To rebuild the source scan and repeat the model calls, run the following. The comparison uses the newly selected cases. The glossary command uses the frozen trial texts to keep the comparison paired. Matching requests reuse the local cache. Keep all new editions separate and regrade any changed answers.

```powershell
uv run python research/apollo8_hansen.py prepare
uv run python research/apollo8_hansen.py compare --out .local/airt8/new-comparison
uv run python research/apollo8_hansen.py glossary --out .local/airt8/new-glossary
```
