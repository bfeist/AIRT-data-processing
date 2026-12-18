# Expert transcript editor

**Implementation plan · Apollo 15 pilot · 17 December 2026**

Give a small group of invited listeners one shared place to correct the transcript as they hear it. Let them place a line on the waveform, identify the speaker and fix the words without interrupting playback. Save each change immediately. The processing team pulls those edits back here and decides when to release a new edition.

Build and deploy the editor from this repository. AiRT2 continues to consume published files. It needs no editor code, accounts, write access or connection to the editing service. Track implementation in [SG-EDITOR](../MISSION_DATA/15/review/issues.tsv).

## A listening session

Open at the last reviewed position or enter a ground elapsed time (GET). Show the scheduled space-to-ground programme, including its CAPCOM fallback. Keep a 30-second waveform above the scrolling transcript. Show the recording name, playback speed and save status. Let the listener zoom around the pointer. Distinguish the line being heard from the line being edited.

| Action | Result |
| --- | --- |
| Click a line, then click the waveform | Place its start at that position. Keep playing. Drag the marker to refine it. |
| Click the time ruler | Seek without editing. Freeze the waveform coordinates while pointing or dragging. Let the playhead continue. |
| Turn on sequence mode | Each placement advances in transcript order, even if 20 lines share a timestamp. Enter marks the current audio position and advances. Skip a missing call without assigning it a time. |
| Press 1 through 7 | Assign CDR, CMP, LMP, CAPCOM, PAO, MCC or Unknown to the selected line. Show names beside the shortcuts. Click the speaker to search the [mission roster](../MISSION_DATA/15/review/speakers.tsv) for a specific person. |
| Press E | Edit words inline. Enter saves, Escape cancels. Suspend shortcuts while typing. |
| Press Space, R or A | Pause or resume, replay five seconds, or audition from two seconds before the marker. |
| Press left or right | Nudge the marker by 0.1 seconds. Hold Shift for one second. |
| Press F or Ctrl+Z | Flag an uncertain line for later or undo the last edit. No required comment. |

For example, select a line credited to Scott, click the start of the transmission, then press 3 for Irwin. Both edits survive a refresh. Correct lines take no action. Keep sequence mode optional so a speaker change always has an obvious target.

Start with exact placement. Then add optional snapping using existing word timings mapped into the audible cut. Look for a unique match to the selected line's opening near the click. Preview the proposed start and allow immediate audition. A repeated “Roger”, overlapping speech, static or a Quindar tone may leave no reliable match. Keep the manual point in that case. Alt bypasses snapping. Only offer reaction-time compensation for live taps, calibrated by the listener. Never apply it to mouse positions or snapped points. Preserve the raw input, suggestion and accepted point separately.

If experts frequently move entire passages, add Shift-click to select a range and drag it as one unit. Preview the new positions and block moves across gaps or cuts. Record a single undoable group and distinguish shifted lines from individually heard onsets in later timing analysis.

## Editing the conversation

Include these actions in the first pilot. Keep the selected utterance attached to its permanent ID through every move. Show independent marker handles for overlapping speakers.

| Situation | Editor action | What happens |
| --- | --- | --- |
| The reply appears before the question | Drag either start marker past the other | On release, sort by full-precision start. Keep the edited line selected and playback running. Leave every other start alone. |
| Two lines share an exact start | Drag the row handle or press Alt+Up or Alt+Down | Change reading order within that group. Preserve both times. For distinct starts, point to the waveform to retime instead. |
| The audio contains a missing line | Press Insert at the playhead or double-click empty space in the marker lane | Open a new line inline at that position. Type the words, press Enter and assign a speaker with the usual shortcuts. Escape cancels. |
| The words are known but the start is unclear | Click the plus between two rows | Keep an untimed draft beside its neighbor until placed. Show it in the working copy and the unresolved export report. Never invent a time. |
| A duplicate or spurious line appears | Press Delete outside text entry | Hide it from playback and the next preview. Offer immediate Undo and a Show removed view with Restore. A line missing only from this recording can be flagged instead. |
| Two speakers share a line | Place the text caret and press Split | Keep the first ID and start. Open the remaining words as a new line for speaker assignment and placement. |
| One utterance was broken into two | Select adjacent lines and press Merge | Preview the combined text and speaker. Retain the first start and ID and preserve the second record for restoration. |

Order by signed fractional GET, then by an explicit sequence of IDs for exact ties. Initialize ties from source order. Preserve that order through whole-second export, even when distinct starts round down to the same second. For example, a reply at 12.8 seconds follows a question at 12.2 even if both export at second 12. Never use artificial millisecond offsets to express reading order.

In sequence mode, capture the pending IDs in reading order. Keep that queue separate from the live time sort so moving a marker past the next line cannot skip or repeat it. Skip removed IDs, expose new drafts beside their neighbors and allow restarting from any selected line. Manual tie moves update the remaining queue.

## Waveforms

**Generate small peak files once during packaging and draw them in the browser.** The editor needs the sound just ahead of the playhead, including immediately after a jump into a long reel. A [live Web Audio analyser](https://developer.mozilla.org/en-US/docs/Web/API/AnalyserNode/getFloatTimeDomainData) can show current samples. Browser generation also works for short, self-contained clips. The usual [decodeAudioData](https://developer.mozilla.org/en-US/docs/Web/API/BaseAudioContext/decodeAudioData) route requires complete audio files and resamples into a [floating-point buffer](https://developer.mozilla.org/en-US/docs/Web/API/AudioBuffer). A six-hour mono file at a 48 kHz context rate would require about 4.15 GB for the samples alone.

The [current schedule](../MISSION_DATA/15/catalog/sg_web/manifest.json) has 448 cuts referring to 69 SG and 19 CAPCOM MP3s. The staged files total 4.19 GB. Leave all 88 MP3s on the existing media host. Resolve each schedule file against `https://media.apolloinrealtime.org/A15/`, preserving path case. The browser streams it directly without editor credentials. No MP3 upload, container copy or audio proxy is needed. The [30-track exporter](../scripts/airt/mocr.py) already computes min/max pairs at 512 samples per bin, or 64 ms at 8 kHz. Leave those public files alone.

1. On the processing machine, stream each **delivered MP3** once through FFmpeg to 8 kHz mono signed PCM. Check the sample rate and decoded length against the edition. Preserve leftover samples between blocks and include the final partial bin.
2. Write one little-endian signed 16-bit minimum and maximum per 80 samples (10 ms). Key each file by MP3 SHA-256 and peak format version. Store sample count and format in the edition manifest. A schedule change can reuse the same peaks. A replacement encode gets new peaks.
3. Upload only missing peak files to the editor's separate read-only waveform mount. Reuse unchanged files across releases. Put the expected audio hash, public path, length and checked ETag alongside the peak key in the edition manifest.
4. Stream the public MP3 with HTML audio. Fetch nearby peak bytes by HTTP Range and draw them on Canvas. Bin `i` starts at byte `4*i`. Prefetch on either side, combine extrema when zoomed out and scale quiet passages visually. Split at schedule boundaries, shade gaps and never draw a continuous signal across a cut. Use the pointer position for placement without rounding to the bin.

The estimated full peak set is **838 MB** for about 582 hours of complete files including unused margins. A 30-second view costs **12 KB** before headers. In a local extraction of the first 30 seconds of SG 573 and T510073 CH15, both yielded 3,000 pairs. The quiet CH15 sample had 184 distinct extrema values at 16 bits and only four after reducing to 8 bits. This checks storage and precision. Browser seek accuracy still needs listening tests.

Before activating an edition, verify public audio against the staged SHA-256 hashes and bind the observed HTTP validators to that check. Recheck on opening each recording. A changed validator or length requires fresh verification. Suspend timing edits for an unavailable or mismatched recording and retain drafts. Coordinate audio replacement with editor refresh so open tabs cannot save against stale peaks.

On 17 December 2026, curl range requests with a test Origin returned HTTP 206 and allowed cross-origin reads on SG 611, SG 573 and T510075 CH15. Bytes 100000–100127 matched staging in all three. Python urllib requests returned 403. Test the actual editor origin in a browser before inviting listeners, including seeking into both kinds of recording.

## One small service

Put the Dockerfile, a minimal Compose example, a small Python Flask service with one production WSGI process, and plain HTML, JavaScript and CSS under `apps/transcript-editor/`. Keep the container dependencies separate from the processing environment. Serve the UI, peaks and edits from the editor origin. Allow audio only from the configured media host. No database, background jobs, build service or live collaboration server.

| Location | Contents |
| --- | --- |
| Processing machine | A proposed `scripts/airt15/` packager and importer. Archive immutable edition manifests, source hashes, maps and export inputs locally. |
| Read-only mount `/edition` | One active edition with identified transcript rows, speakers, schedule, public audio references, peak keys and optional word timings. |
| Read-only mount `/waveforms` | Separately uploaded peaks shared across editions. Serve listed files with byte-range support. |
| Persistent local mount `/data` | One append-only UTF-8 file, `15/edits.jsonl`, spanning editions. Each line is a complete edit. Rebuild current values in memory at startup. |

Host the container behind an HTTPS reverse proxy on the chosen private editing domain. Give each expert a separate login. For example, use [Caddy basic authentication](https://caddyserver.com/docs/caddyfile/directives/basic_auth) with hashed passwords and [replace the upstream identity header](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy#headers) with the authenticated username. Keep the app port private, keep credentials outside the image and repo, and reject missing identities, cross-origin writes, unrecognized fields and unknown target IDs. Only creation operations may introduce fresh IDs. Give only the operator access to the export. Serve transcript text as plain text.

### Flat-file saves

Load the shared working copy on open. Poll for newer revisions when returning to the tab and periodically while listening. Keep the last listening position locally per user and edition. A bookmark never counts as review evidence.

On a click, drag release or committed text edit, update the display immediately. Queue a request locally until acknowledged. Show **Saving**, **Saved** or **Unsynced**. Retry with the same edit ID after a dropped connection. Restore unsent changes after reload and never report them as saved.

The single writer locks the log, checks the edition and previous revision of that field, assigns the next sequence number, appends one line, flushes it to disk and acknowledges. A retry of the same edit returns its original receipt. Different fields can change independently. If two people change the same field, show both values and let the second editor keep or replace the current value. Undo appends a compensating edit under the same checks. Preserve any damaged trailing record and stop writes for recovery instead of dropping history.

Use the same log for insert, remove, restore, tie order, split and merge. Assign each new line a permanent UUID at creation and reuse it on retries. Store affected IDs, complete before and after rows, neighbor IDs and tie order in one record per action. Check all affected row revisions and group membership before applying the entire action or its inverse. Reject stale edits to removed lines. Keep parent IDs for split and merge so old evidence remains traceable. Removal never erases a historical reading or an observation.

Keep the record small. For illustration, this is a timing edit shown expanded. The server supplies the editor, time, previous value and validated media coordinates. File identities and maps live once in the archived edition manifest.

```json
{
  "v": 1,
  "seq": 42,
  "edit_id": "example-42",
  "edition": "a15-pilot-1",
  "editor": "reviewer-2",
  "utc": "2026-12-17T18:10:00Z",
  "event_id": "AS15_PAO-p0079-s72r01",
  "field": "start",
  "previous_field_seq": 0,
  "before_get_ms": 63855000,
  "after_get_ms": 63855044,
  "cut": "611-opening-1",
  "file_sample": 66444800,
  "method": "manual",
  "input_get_ms": 63855044
}
```

Speaker and text edits need only the common identification fields and old and new values. Preserve the distinction between role and named speaker. Back up the log off-host daily and retain every edition needed to replay it. Test recovery into an empty volume before inviting contributors.

## Bringing edits back into processing

1. **Package.** Extend the [SG exporter](../scripts/sg-audio/02_sg-transcript/export_sg.py) to emit an editor sidecar before it discards event IDs. Preserve the source readings, group membership, editorial wording, speaker and selected playback time. Give the separately assembled countdown lines durable keys. Check uniqueness and reproduce the public rows in order. Time, row number and wording alone are unsafe keys. In the local 23,878-row export, 115 lines share GET 295:11:53.
2. **Locate.** For a cut covering `start <= GET < end`, calculate `file_seconds = offset + GET - start`. For a live tap, read the active audio element's actual file position and apply the reverse relation. Store the cut ID and nearest decoded sample alongside GET. Disable taps during stalls and seeks. Reject placements outside the cut or beyond the decoded file. A playback gap still allows speaker and wording edits.
3. **Pull.** Provide an operator-only download of a consistent log snapshot through sequence N with a digest and edition IDs. The importer downloads to a temporary file, verifies the digest, contiguous sequence and unchanged prior prefix, then atomically retains the verified snapshot under the local archive. Import twice with no duplicate edits. Use pseudonymous contributor IDs and keep account details out of Git.
4. **Preview.** Replay all operations in sequence, including additions, removals and order changes, into a mission-owned overlay under `MISSION_DATA/15/review/`. Apply to an isolated export after [automatic alignment](../scripts/sg-audio/README.md). Keep fractional time internally and use the existing whole-second convention only at public export. Check ordering, overlapping lines, speakers, wording and downstream time-based links. Carry forward deliberate splits and merges by ID. Surface unresolved drafts and unexpected upstream ID changes for review before release. Keep source documents intact. Publishing remains a separate operator action.
5. **Change edition.** Briefly pause writes, take a final snapshot, import it and package the next baseline with its included sequence number. Replay only newer edits. Reject stale clients and retain their drafts. Check the old and new previews against the same utterances before reopening writes.

### What a correction proves

A marker identifies where a person heard a line on a particular copy. It can fix the listening experience without establishing historical GET. Resolve the decoded sample through the archived renderer and timing maps offline. Where a unique source position exists, retain the source hash, channel, original sample and map provenance. Test a forward round trip before projecting it through a later edition. Keep ambiguous mixes, changed sources, missing inverses and replay occurrences tied to their edition until independently matched.

Use only independently timed live references to test absolute drift. Compare other matches for relative sync and reserve calls outside the fit for validation. Never feed edited playback GET back as independent clock evidence. The [NARA hold](../MISSION_DATA/15/review/issues.tsv) governs the separate combined 30-track retiming pass. Editing can begin while that hold remains in force.

## Pilot and acceptance

| Build in this order | Demonstrate before expanding |
| --- | --- |
| One listening session | Use the [611 PAO opening](../MISSION_DATA/15/catalog/sg_web/nara_programme.json) at file second 8305.6, GET 017:44:15.044 on the rounded schedule. Check the marker against audible speech after a seek and across both edges of the cut. Stream public audio with separately uploaded peaks. Edit timing, speaker and text without pausing. Cross two starts, reorder ties, add, remove, restore, split and merge. Verify Undo, reload and preview order. |
| Two remote editors | Exercise separate logins, simultaneous edits including a removal during a text change, lost acknowledgement, offline reload, container replacement and backup restore. Check access to audio and export. Repeated pulls reproduce identical results. |
| Full Apollo 15 schedule | Check a changed MP3 validator, CAPCOM fallback, gaps, a replay, the splashdown block and repeated short replies. Verify the decoded position across a source switch. Measure manual corrections per minute and unexpected interruptions with the experts. |
| Later edition and optional assistance | Change a test map in isolation. Verify that a source-bound marker follows the same words and an ambiguous one stays flagged. Compare snapping with manual placement on held-out speech before enabling it by default. |
