# T205 unattended correction trial

The owner wants an automatic decision on every utterance. Run the two prompts at low and medium effort first. Each effort votes for one edit only if the ASR prompt and the ASR plus Hansen prompt yield the same amended utterance after validation. Otherwise it abstains. Both use the frozen Apollo 8 journal vocabulary. When low and medium differ, including one abstention, run both prompts at high effort. Apply an edit only if two settings agree. Otherwise keep the original. No manual queue. This is a research output and does not change the delivery.

Skipping high after agreement gives the same two-out-of-three decision by construction. In this run low and medium agreed to edit 20 times and both abstained 168 times. The four splits were CH03-9897, CH04-11941, CH08-78 and CH03-9367. High backed an edit on all four. I heard three improvements and one uncertain reading. The adaptive replay needed 776 requests versus 1,152 planned, saving 376. It used 1,324,562 reported tokens versus 2,531,420 from completed benchmark answers. These counts exclude failed attempts and retries. The interrupted VPN run cannot establish sustained throughput.

## Listening check

| Decision | Supported | Wrong | Unclear | Changes |
| --- | ---: | ---: | ---: | ---: |
| Low pair | 18 | 3 | 0 | 21 |
| Medium pair | 19 | 3 | 1 | 23 |
| High pair | 22 | 1 | 2 | 25 |
| Low and medium with high on a split | 20 | 3 | 1 | 24 |

High alone with both prompts was the strongest observed option here. It cost 1,231,650 reported tokens for 382 completed calls. Median successful request durations for low, medium and high were 2.51, 5.20 and 7.64 seconds across mixed network conditions. Two high ASR-only requests, CH12-13232 and CH07-7519, remained incomplete after bounded retries. They count as abstentions. Low and medium both abstained on each, so neither request was needed in the adaptive run. All 776 required responses were available. Use a maximum of 16 concurrent requests on this VPN.

The 192 fresh T205 segments span 28 channels. The first 64 were sampled from disagreements with spelled acronyms. The other 128 were selected randomly from timed 5–32 word segments lasting over one and at most twelve seconds with nearby Hansen text. Exclude normalized repeats and calls within 30 seconds of earlier selections or the original 54 examples. The adaptive rule changed 22 of the acronym cases and two of the random sample, Carnarvon and FIDO. The three rejected edits were LOST to LOS, GCC to G&C and CPE to DSE. Even unanimous text models can mishear a term. No letter-count rule is used.

I checked the union of edits against the recordings and nearby calls after the decisions were made. [Listening results](listening.tsv) are evaluation only. They do not feed the algorithm. These are judgments by one listener, with the texts visible. They measure proposed edits on selected segments, not overall word accuracy. The observed differences are small and do not establish a winner across missions.

## Reproduction

[Segments](segments.tsv) includes original text, automatic text and individual votes, with empty votes indicating abstention. [Saved responses](responses.json.gz) retain input text, system prompt, model, settings by effort, response keys and usage. The original machine's delivery hashes are in the parent inputs.json. Resolve source locations as described in the [first trial](../README.md). Replay the saved edition offline or choose a fresh output path for a model run. The runner reuses exact prompt caches. Add --benchmark to collect all three effort levels. On a fresh checkout the source scan is rebuilt if needed.

```powershell
uv run python research/apollo8_hgx_auto.py verify
uv run python research/apollo8_hgx_auto.py run --workers 16 --out .local/airt8/new-automatic
uv run python -m pytest -q tests/test_apollo8_hgx_auto.py
```
