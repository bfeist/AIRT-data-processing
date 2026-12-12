# 30-track storage and recovery verification

The checks on 2026-12-12 used synthetic Gemini 8 tapes, private Windows test roots and the configured Genus worker. The operatorâ€™s A7_T121 process was already running. It remained independent. No migration, incoming edit, archive publication, live selection or production render was part of these checks.

The document 33 suite plus eight new tests passed **160 tests and 87 subtests** in 96.94 seconds with live Genus enabled. The focused storage check passed three tests. The offline dashboard and `git diff --check` also passed.

## Reproduce

Run from the checkout in PowerShell. The environment variable enables real SSH and SCP. Omit it to skip that one test. The tests generate fresh sources and run IDs. The dashboard command below used the temporary directory from the focused offline check. Substitute the current pytest directory on another run.

```powershell
$env:AIRT_TEST_GENUS="1"; uv run python -m pytest -q tests/test_one_tape_irig.py tests/test_irig_timing.py tests/test_irig_search.py tests/test_irig_waveform.py tests/test_tape_metadata.py tests/test_30_track_dashboard.py tests/test_pipeline.py tests/test_script_layout.py tests/test_hansen_zip.py tests/test_head_rows.py tests/test_timed_transcript.py tests/test_shared_tape.py tests/test_crosstalk_stage.py tests/test_final_delivery.py tests/test_timing_transcribe.py tests/test_channelid.py tests/test_storage_followup.py --tb=short
uv run python -m pytest -q -s tests/test_storage_followup.py --tb=short tests/test_one_tape_irig.py -k "separate_final or tape_only or space_and_offline"
uv run python scripts/30-track/dashboard.py --once --metadata-root "$env:TEMP/pytest-of-Feist/pytest-532/test_space_and_offline_dashboa0/meta" --archive-root "$env:TEMP/pytest-of-Feist/pytest-532/offline"
git diff --check
```

The [fixture tests](../tests/test_storage_followup.py) use the Python executable supplied by uv for the child commands. Each child receives the following arguments, substituting its own tape, work and metadata roots.

```powershell
uv run python scripts/30-track/one_tape.py run G8_T42 --work "$root/work" --metadata-root "$root/meta" --through flutter
uv run python scripts/30-track/one_tape.py resume G8_T42 --work "$root/work" --metadata-root "$root/meta" --through flutter
```

## Inventories

The counts include files in hidden directories. Metadata includes both selections and working state. The setup helper registers its own source WAV, ingest manifest and timerange marker. The runner collects these two sidecars. Counts below come from recursive fixture inventories. Metadata byte sizes vary with temporary path lengths, timestamps and processing times.

| Fixture and observation | Audio root files | Audio root bytes | Metadata files |
| --- | ---: | ---: | ---: |
| 72 s before processing | 3 | 1,152,648 | 12 |
| Exit at the first committed checkpoint | 9 | 3,212,987 | 22 |
| Exit with adjacent receipts after denoise | 7 | 3,468,220 | 23 |
| Recovered | 4 | 8,064,260 | 36 |
| Independent clean run | 4 | 8,064,260 | 36 |
| Two concurrent 24 s tapes after success | 8 | 5,376,520 | 67 |
| 24 s before and after low-space hold | 3 | 384,655 | 12 |
| Same tape after completion and low-space resume | 4 | 2,688,260 | 36 |
| 1,020 s clock after plan | 1 | 16,320,044 | 22 |
| Clock after census skip and two diagnostics runs | 1 | 16,320,044 | 24 |
| Genus before transfer | 1 | 384,044 | 13 |
| Genus after interruption | 1 | 384,044 | 17 |
| Genus after verified reuse | 1 | 384,044 | 22 |

Successful restoration left just the original, denoised, crosstalk and shared-map WAVs. The metadata inventories contained no WAV. The conflict fixture retained its original WAV, intentionally conflicting ingest file and unrelated notes file. The saved ingest hash did not change.

## Recovery observations

A child-only test hook called `os._exit(73)` immediately after a real atomic replace. The first stop left 512,000 of 576,000 samples committed, no published denoised channel and a marker lease. The test appended an uncommitted tail. Resume acquired the OS lock, recovered the checkpoint and released the lease. The second stop occurred at publication of the stage 04 repeat decisions while adjacent files still existed. The next resume preserved the denoised WAV modification time and collected the temporary receipts. Two overlapping jobs held one tape at its checkpoint while the other finished. The first retained its marker, both index rows survived and the final owner removed the marker.

The no-IRIG recovery test used measured-format zero offsets and an identity fixture map. The clean run supplied only four-byte WAV PEAK creation timestamps to the replay so file hashes could be compared directly. The test compared gain, cleanup log hash, source hash, direction, variant, treated seconds, map hash, frame count and start time. All four file hashes matched in the final suite. A new clean run generates new PEAK timestamps and can change the last row.

| WAV | SHA-256 |
| --- | --- |
| Original | `3b147c6cd271ab70e72e6cf2fc392bb206fa6f08292d4517b98a9d93a93acd6b` |
| Denoised | `812260632bae947a0d77c45f72fc93927d0ee487fb6ee621dc2b3696a52e013c` |
| Crosstalk and shared-map output, each | `35087893b520888838f8ba201d098de91a3e2f1de72ae0544fcf54883bb54959` |

The low-space fixture required 6,464,070 bytes and had a simulated 4,194,304 available. It held before any write. After completion the same allowance was enough to resume. A separate final destination exercised C: and F: with simulated low free space on F:. An unavailable destination, overlap, protected history and an overlong path all held without modifying the fixture. After moving the fixture audio offline, the dashboard showed G8_T42 complete at 05b, 1/1 channel, and unknown archive delivery.

## IRIG and Genus

The synthetic AM IRIG-B recording yielded 1,018 strict frames. The real planning code ran with diagnostics disabled first. The census command skipped before coordinator entry. Two requested diagnostic runs preserved every production WAV and portable record hash. Development contained two 32,640,076-byte WAVs and one 471-byte checksum manifest. The second invocation verified the same three hashes.

The final remote fixture used `~/.local/share/airt/G8_T682993023828/census-1ff5377a7ab96d12`. The no-clock fixture went through the original scan, then the test called the real coordinator with one worker. The interruption was injected after SCP finished the partial upload and before SSH renamed it. Resume resent the partial. The worker reported host genus, SSD input and 384,000 audio bytes read. The dashboard saw one active Genus worker. A changed downloaded JSON file failed verification before publication. The retry reused the staged WAV and returned the worker block again. Subsequent local verification reused the published result without transfer. A change to that result was rejected too. The test used real transfers with injected failures. It did not disconnect the network or cut power.

All four test-owned remote run directories from development and regression checks were removed after verifying their resolved paths and synthetic WAV hashes. New live tests leave their unique scratch directories on Genus for inspection.

Full T121 transcription, whole-tape head rows, assignment and delivery remain outside these checks. The single CH16 interval supplies no whole-tape stagger.
