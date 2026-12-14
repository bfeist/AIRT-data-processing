# AiRT2 implementation request — Apollo 15 space-to-ground audio

Implement and test continuous space-to-ground (SG) audio as the default soundtrack for Apollo 15. Work in the AiRT2 repository. Keep Apollo 11, 13 and 17 unchanged. Keep YouTube disabled for 15 and leave the video player for a separate task. SG should work with no video present and continue uninterrupted when future videos appear, disappear or overlap.

## What listeners should hear

On an ordinary Apollo 15 visit, pressing Play starts the SG programme at the current mission time. It includes crew communications and historical PAO commentary. Show a compact, accessible source indicator near the transport. Display “Space-to-ground” for SG and “CAPCOM fallback · CH15” or “CAPCOM fallback · CH14” when the schedule uses a headset recording.

Give users an obvious way to switch between the mission soundtrack and an individual Mission Control channel, and to return to SG at the current GET. Only one source should be audible. Preserve explicit channel deep links such as `?t=104:42:20&ch=15` and intentional channel selections, including selecting the already highlighted channel. Returning to SG should also work when the schedule points to that same MOCR file.

Apollo 15 currently opens the MOCR panel and preselects a channel. Track listening intent explicitly. Neither an open panel nor a preselected channel establishes that the user chose MOCR audio. Preserve MOCR waveforms, transcripts, channel navigation and global mute. Automatic CAPCOM fallback is part of the SG programme and should revert to SG as scheduled without changing the user's selected channel.

## Use the existing mission clock

Start with `src/pages/MissionPage.tsx`, `src/store/missionStore.ts`, `src/app/playback.ts`, `src/missions/15.config.ts` and the existing MOCR audio integration. Keep the player mounted at mission level, independent of panel visibility. Preserve the existing `audioOnly` behavior for unrelated features.

Use the store's fractional `seconds` as Ground Elapsed Time (GET). Follow `playing`, `muted`, `seekRevision`, realtime jumps, pause/resume, tab restoration and mission end. The mission clock owns time. Loading or buffering audio must never pause or reset it. Do not add another mission clock, countdown adjustment or UTC conversion.

## Read the prepared edit

Fetch and validate `${config.mediaRoot}/SG_audio/manifest.json` once per mission load. Production media root is `https://media.apolloinrealtime.org/A15`. The same manifest is in the sibling processing checkout at `MISSION_DATA/15/catalog/sg_web/manifest.json`. Use the actual manifest for development and tests. Do not hardcode its rows or counts.

Version 1 has `getZeroUtc`, mission bounds `start` and `end`, and sorted, non-overlapping `segments`. Times are signed seconds, including negative countdown GET. Locate the last segment whose start is at or before GET with a binary search. Require an exclusive end.

```ts
const row = findActiveSegment(manifest.segments, get);
if (row && row.start <= get && get < row.end) {
  const url = config.mediaRoot + "/" + row.file;
  const fileSeconds = row.offset + (get - row.start);
}
```

Each `file` already includes its case-sensitive `SG_audio/` or `MOCR_audio/` prefix. Use `kind` (`sg` or `capcom`) and optional `channel` for the indicator. The `timing` field records provenance. PAO replays have already been moved to the original transmission times, with removed pauses restored through separate cuts. Apply no further edits, speed corrections or T510105 offsets.

Treat every row boundary as an edit, even if the URL stays the same. Stop the old interval at its scheduled end and re-evaluate GET. File offsets may jump forward or backward. Never wait for the MP3 to finish. Preload only the next needed interval where practical. Avoid double playback, clicks and repeated seeks on every tick.

On seek, source change or delayed load, resolve the target again against current GET. Ignore stale fetches, media events and play promises. Correct sustained drift above a small tolerance such as 250 ms. Clean up media elements, timers and listeners on navigation. Handle autoplay rejection with an accessible user action. In gaps or on failure, silence stale audio, show a clear status, keep the mission running and recover at current GET when possible. Only use fallback where the manifest schedules it.

## Preview and verify

Extend `npm run dev:staged` to serve the SG manifest and MP3s from `N:/Projects/Apollo/media.apolloinrealtime.org/A15/SG_audio` alongside the existing MOCR preview. Preserve `AIRT_A15_AUDIO`, support byte-range seeking, and keep the preview restricted to intended media files. Document the preview setup. The new files are staged locally and public availability is unconfirmed. Do not upload or deploy.

Add automated tests for the lookup and playback transitions. Exercise the staged media in a browser. Include explicit channel links, a normal visit without `ch`, switching back to SG, rapid seeks, pause/resume, mute, gaps, a failed load and realtime mode. Use these checks from the current edit.

| GET or signed GET seconds | Expected result |
|---|---|
| −60 then 0 | Reel 540 at file seconds 1803.974 then 1863.974 |
| 387069.050 | Same reel 561, but seek to file second 1289.403 at the cut |
| 192:53:27 then 192:56:34 | Reel 582 at 5879.050 then 5888.900. Respect the intervening schedule despite the short distance in the file. |
| 193:26:40 | Labeled CH15 fallback from T510099 |
| 247:04:56 | NARA 649, “Go ahead, Karl.” Keep the scheduled SG source here. |
| 295:11:53 | Reel 600 at splashdown |

Run the repository's relevant checks and report the changes, test results and any remaining browser or public-host verification. If production media is unavailable, distinguish that from the local playback results.
