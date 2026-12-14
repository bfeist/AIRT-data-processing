# Prompt for the AiRT2 repository

Implement Apollo 15’s background space-to-ground audio and file-based video playback in AiRT2. Limit the change to mission 15. Preserve Apollo 11, 13 and 17 playback.

Use the existing `MissionPlayback` in `src/app/playback.ts` and the mission store as the only transport. The Apollo 15 configuration in `src/missions/15.config.ts` already has `mediaRoot` and the GET bounds. Keep YouTube disabled for 15. Use signed fractional seconds from 1971-07-26T13:34:00Z, including negative countdown values. No additional UTC offset or countdown adjustment is needed.

## Load the audio edit once

Fetch `${mediaRoot}/SG_audio/manifest.json`. Media root is `https://media.apolloinrealtime.org/A15`. The staged mirror is `N:\Projects\Apollo\media.apolloinrealtime.org\A15`. The data-processing repository includes the identical manifest in `MISSION_DATA/15/catalog/sg_web/manifest.json`. For local development use the existing media override or a same-origin fixture if the media sync is pending. Check JSON CORS and MP3 byte-range seeking against the deployed host before release. Do not upload or deploy as part of the implementation.

The version 1 manifest includes `getZeroUtc`, mission bounds `start` and `end`, and sorted, disjoint `segments`. All time values are seconds. Use binary search for the last start at or before GET, then require GET < end. A segment is a virtual edit of a longer MP3. The same file can recur with different offsets, even in reverse source order.

```ts
const segment = findActiveSegment(manifest.segments, get);
if (segment) {
  const url = mission.mediaRoot + "/" + segment.file;
  const fileSeconds = segment.offset + (get - segment.start);
}
```

Resolve paths from the mission root, including the case-sensitive `SG_audio/` or `MOCR_audio/` prefix already in each filename. Do not infer timing from filenames, MP3 duration, transcript timestamps, or the previous segment. All editing is in the manifest. Do not apply a second rate correction or play the whole reel through its end.

- Play exactly one background source. Show “Space-to-ground” for `kind === "sg"` (includes historical PAO commentary). For `kind === "capcom"`, clearly display “CAPCOM fallback · CH15” or CH14 from `channel`. These are headset recordings and may contain other loops. `timing` is provenance only. A `replay` row already sits at the original call time.
- At the segment end, re-evaluate GET even when the next URL is unchanged. Stop the previous audio immediately. In gaps, buffering or failures, let the mission clock and videos continue and retry or resume at current GET. Show an appropriate status. Keep playback accessible through a user gesture, handle autoplay rejection and guard stale async loads after a seek. Preload just the imminent successor. Keep a single audio output active, with short gain ramps at cuts where feasible.
- Respect play, pause, seek, mute, volume, existing speed controls, return from background and mission end. Resync from current GET after loading, on a seek or row change, and when measured drift exceeds a tolerance such as 250 ms. Avoid seeking every tick. When MOCR listening takes audio focus, silence the bed and restore it at current GET on return. Avoid doubled audio if a selected MOCR recording is also the fallback.

## Video

Use a separate per-file video index with a stable ID, URL, inclusive GET start, exclusive GET end and optional file offset in seconds. Follow existing project conventions. Render **all** entries active at GET with one independent video element per ID. Each video seeks to its own offset plus GET minus its own start. Mute video sound by default. Switching videos or changing their layout must leave the SG bed running. Remove inactive players. Handle no active video and no video index yet. Use test fixtures for overlaps until real video files are supplied.

## Verify

Test countdown, GET zero, a mid-file seek, a same-URL edit, a jump backward, a long pause, no audio coverage, a missing MP3, CAPCOM labeling, MOCR focus and two overlapping videos. At GET 055:47:11 the UV experiment call is an edited SG replay from reel 551. Seek across 192:53:27 and 192:56:34. They use nearby offsets in reel 582 with a restored pause between calls. Check that the later broadcast at 193:26:40 uses labeled CAPCOM fallback. Check 104:42:28 for landing and 295:11:53 for splashdown. Test through a segment boundary with both videos playing. Run the project’s checks and report anything still pending on media publication.
