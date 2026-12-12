# Prompt for finishing 30-track storage and recovery

Work in `F:\_repos\AIRT-data-processing`. Read `AGENTS.md`, [the operator guide](../scripts/30-track/README.md) and [the verified Apollo 7 migration report](33_apollo7_storage_verification.md). Inspect current changes and preserve unrelated work. Use `uv run python` and LF line endings. Implement and test the following four outstanding items.

The Apollo 7 migration is complete. Do not repeat it. Leave the live audio, selections, incoming Hansen files, historical Apollo 15 data, frozen and hash-bound code, and `_to_delete` alone. Do not publish to O: or start a full production run. Use isolated fixtures for all write tests.

## 1. Resolve storage consistently

Consolidate path decisions in a shared resolver used by `one_tape.py`, individual stages, `processing_files.py`, the dashboard and workers. Start with `Tape` in `tape_metadata.py`. Preserve explicit overrides, alternate drives and separate editions. Operators should still need only a mission-qualified tape ID for normal processing.

```powershell
uv run python scripts/30-track/one_tape.py run A7_T121
uv run python scripts/30-track/one_tape.py resume A7_T121
```

These are interface examples. Exercise them with fixture IDs and isolated roots. Validate protected and overlapping paths before writing. Estimate additional space for unfinished outputs and temporary files on each affected volume. Count shared volumes once and reuse completed work. Test low space, unavailable storage, long paths and a resume that needs little space. A hold should identify the stage, location, required space and available space.

## 2. Keep diagnostic files outside production

Trace `--irig-diagnostics` and other optional outputs. The runner currently calls `generate` under `work/irig_diagnostics_v3`. Send diagnostic audio and experiments to a separate development location. Keep any evidence needed for production resume in metadata. Verify running diagnostics twice leaves the production audio tree and selected records unchanged. Preserve normal IRIG verification when diagnostics are disabled.

The Apollo 7 audio root should contain only produced WAV generations and final deliverables. Final timed text and the channel key may accompany final audio. Portable decisions belong under `F:\30-track-processing-metadata\Apollo_07` and working state under `F:\30-track-processing-metadata\_processing\Apollo_07`. Keep partial WAV staging on the output volume for atomic publication.

## 3. Prove recovery after a hard stop

Launch the real CLI in a child process on a small isolated tape. Force an abrupt exit during denoise checkpointing and again while temporary adjacent receipts exist. Terminate only test-owned processes. Resume through the normal CLI. Compare audio hashes and decisions against a clean run. Verify completed channels are reused, partial outputs cannot be mistaken for completed work, stale locks and marker leases recover, and temporary receipts are collected. Preserve conflicting or unrelated files. Run two test tapes concurrently and verify one job cannot remove the other’s marker or overwrite its index entry.

## 4. Verify the remote worker

Trace the Genus census coordinator, transfer, worker staging, result verification and dashboard reporting. Use a small no-IRIG fixture and a unique isolated remote directory on the configured worker. Check interrupted transfer, resume, rejection of changed results and reuse of verified results. Confirm a verified IRIG tape skips remote census before any transfer. If the worker is unavailable, run local integration tests and report the exact live check still outstanding. Distinguish simulated transfer from a real remote run.

## Acceptance and reporting

Keep the existing IRIG and fallback routes intact, including complete denoised donors for stage 04 and one shared timing map. The 1.3775-second CH16 observation applies to one interval only. Full T121 transcription, head-row assignment and delivery are outside this task.

Run the regression suite listed in [document 33](33_apollo7_storage_verification.md) plus the new tests. Check the dashboard with audio offline. Inspect both fixture roots recursively after success, hold and recovery. Update the operator and storage guides where behavior changed. Report the exact commands, pass counts, before and after file inventories, observed recovery behavior and any remaining unverified items.
