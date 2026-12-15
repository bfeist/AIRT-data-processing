# Apollo 15 video edit

[Progress tracker, source locations and next task](PROGRESS.md)

Use the mission clock to play independent clips. One row of [clips.tsv](clips.tsv) is one continuous, timed piece of picture. A cut that skips mission time starts a new row, even if the source file stays the same. Leave gaps open. Two simultaneous camera views have two IDs. Keep the [space-to-ground programme](../sg_web/README.md) playing through edits, gaps, layout changes and video buffering.

[Preview index](../../../../.local/video/preview.json) · [Source inventory](sources.tsv) · [Visual observations](observations.tsv) · [Processing and staging](../../../../scripts/video/README.md)

## Catalog scope

Keep source identities, visual observations, pilot timing inputs, DVD navigation, edit decisions and the compact [timed cut list](dvd_review.tsv) here. Survey results, diagnostics, generated previews and review media live under the ignored `.local/video/` directory. Links there require the local workspace. See the [processing guide](../../../../scripts/video/README.md) to rebuild outputs.

## Watch the pilot in VLC

Open the [local playlist](../../../../.local/video/review/Apollo%2015%20review.m3u8) or any of the MP4s below. Each movie shows the current GET at the top. The lower time is a reference cue from the mission transcript or table of contents. In VLC, use **Playback → Chapter** to start seven seconds before a call. The numbered launch tiles go dark whenever a camera is outside its selected interval.

| Review | Player position | What to compare |
| --- | --- | --- |
| [Launch](../../../../.local/video/review/01-launch.mp4) | 00:26 and 00:38 | Compare first motion and tower clearance across angles. A spoken report can follow the event. |
| [Rover traverse](../../../../.local/video/review/02-rover.mp4) | 01:16 | Watch for the landscape to settle around the report that the rover has stopped. |
| [Genesis Rock](../../../../.local/video/review/03-genesis.mp4) | 13:19 | Watch both astronauts around the dropped sample call. The camera shows terrain at 10:37, so the earlier pickup cannot be verified here. |

Inspect the first and last seconds for slates, frozen frames and abrupt cuts. At each identifiable event, note the clip or camera, the displayed GET of the visible action and what you saw. Use “unseen” for off-camera events. A consistent difference across several events suggests a shift. A growing difference suggests a rate change. A sudden change calls for a split. Mark timing uncertain if the picture lacks landmarks. A radio call alone cannot verify synchronization.

These local files are 30 fps review copies with the retimed SG audio. The [cue sheet](../../review/video_cues.tsv) contains review prompts, not approved timing markers. The movies are excluded from Git. See [rendering instructions](../../../../scripts/video/README.md#render-review-movies).

## Pilot, 14 December 2026

All ten pilot source edits remain drafts. See [web.tsv](web.tsv) for separate local rendition approvals. GET is signed elapsed time from 1971-07-26 13:34:00 UTC. The table reports the largest disagreement between the fitted clock and the included audio markers. It cannot establish picture accuracy.

| Picture | GET range | Playback rate | Largest audio residual |
| --- | --- | ---: | ---: |
| D01-T04 cameras 1–8 | −00:00:26 to +00:01:24 across the set | 0.998033 | 32 ms |
| D04-T02-P01 rover TV | 144:59:54.739 to 145:02:41.475 | 1.007581 | 20 ms |
| D04-T02-P02 Genesis Rock rover TV | 145:31:43.642 to 145:47:50.187 | 0.998401 | 111 ms |

- **Launch.** The eight downmixed tracks have identical SHA-256 digests. All use the same 20 SG 540 matches and fit interval, even where an individual angle has a title card. GET zero falls at file second 36.552. All eight show picture then. Camera 4 ends first, about 19 s after zero. Angle 9 is a composite. Check first motion and tower clearance independently before confirming each angle. The shared DVD mix could have been dubbed over differently timed film.
- **EVA 2.** P01 includes title holds, stills and panoramas over continuing speech. Only a conservative interval of TV is selected. P02 shows a 5.175 s change in the audio offset between file seconds 980 and 988. The first clip ends at 980. The exact cut and later picture are pending review. No timeline fills the intervening seconds. Full picture scanning completed for the eight launch views and P01. The selected P02 interval also has a complete [DVD field comparison](dvd_pilot.tsv). The rest of P02 still needs a full scan.
- **Master 5.** All 28 files were sampled. The 13 silent MOVs are 2200 × 1700 ProRes at 24 fps. Samples include suit tests, capsule handling and recovery work. Reel 255_SE_66_148 contains a March 1966 slate. The 15 AS15 MP4s are 720 × 480 with two audio streams each. Samples include panel discussions, broadcast animation and launch footage. AS15-9 has [launch audio matches](../../../../.local/video/master5_launch.tsv) and multiple camera cuts awaiting review. Stream presence alone says nothing about usable sound. No Master 5 item has been assigned GET from its filename.

## What to edit

- [sources.tsv](sources.tsv) maps a stable ID to a filename within its collection. Times are seconds from container start. Audio stream numbers are zero-based in listed order. The 82 DVD MP4s total 27 h 27 min, including duplicates and slates. Fourteen have no audio stream. Master 5 adds 7 h 14 min. The durations include simultaneous material and have no direct relationship to mission coverage.
- [observations.tsv](observations.tsv) records sample times and what was visible in 45 DVD files and 28 Master 5 files. Absence means unreviewed. [events.tsv](../../../../.local/video/events.tsv) contains 5 fps dark intervals and scene changes for the nine complete scans. A dark sky can trigger a slate candidate. Inspect both sides before trimming.
- [phrases.tsv](../../../../.local/video/phrases.tsv) gives 390 search leads from two archived transcripts. [anchors.tsv](anchors.tsv) holds 690 measured eight-second audio matches, including repeated launch soundtracks. [breaks.tsv](../../../../.local/video/breaks.tsv) flags 46 possible discontinuities. Repeated audio, source edits and edits in the reference can all change the measured offset.
- [clips.tsv](clips.tsv) controls the edit. Set a stable unique ID, title, source, inclusive `in_s`, exclusive `out_s`, status and evidence. For audio timing set `stream`. Optional `fit_in_s` and `fit_out_s` extend the supporting audio interval across continuous sound outside a picture trim. For visual timing leave all three blank and supply `get_start_s` and `get_end_s` from documented evidence. Check film cadence and any speed changes. If the timing is unknown, keep the source in the inventory.
- [web.tsv](web.tsv) records local staging decisions. Each row binds a clip ID, source trim and GET range to a specific MP4, SHA-256 and file offset. The pilot keeps its original IDs. DVD chapter IDs use the lower-case chapter and angle code followed by the source in point in milliseconds. See [BBC coverage](BBC.md) for the broadcast exceptions, timing evidence, and simulation flags. Additional BBC IDs end with the source in point in PAL frames. Set a row to `draft` to withhold it from the web export. Recheck the source, picture and digest before approving a replacement. While this table exists it controls web export. The review tables continue to control source edits.
- Local approval covers the encode and transfer. Before publication, confirm rights and check picture timing against independent events wherever possible. Soundtrack matches alone cannot establish camera phase. Keep timing trials and unresolved footage outside the approved set.

## Player contract

The preview resolves `source` via the inventory. The web export resolves `file` against `baseUrl`. Never publish the preview as the web index.

For each clock update, seek or play-state change, select **every** clip with `start <= GET < end`. Key players by `id`, including when two clips use the same file. At mission time `g` the desired file position is `offset + (g - start) * rate`. The rate is source seconds per GET second, so multiply it by the mission playback speed. Set `duration = end - start` in GET seconds. Re-evaluate at every boundary, remove inactive players and resynchronize after stalls. Allow a viewer to choose a subset of active angles on constrained devices. Never let an individual video drive the mission clock.

Video is muted by default. Use the existing SG track and any independently timed onboard track as the listening sources. Preserve DVD sound for matching and review. Audition unique material such as pad sound separately before considering an optional audio selection. Avoid mixing duplicated communications or hum into the continuous programme.
