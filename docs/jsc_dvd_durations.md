# Which JSC downlinks would add coverage?

17 December 2026 · Spacecraft Films DVD editions on V: and the supplied JSC VDRS cut list

**Ask the lab first for the start and end events, mission times and recording format of the Apollo 15 and 17 liftoff cuts.** Together those four entries run **3:36:29**. For trans-Earth coverage, start with Apollo 15 and 16. If preservation of IRIG is the objective, even an exact running-time match leaves the original soundtracks worth requesting.

## Lunar surface comparison

Each mission link gives the NASA tape and cut numbers, disc selections and differences. The last column compares like activities separately. Extra DVD minutes on one EVA cannot fill a gap on another. The supplied 47 cuts sum to 45:46:52.

| Mission | JSC | DVD programs counted | Where JSC runs longer |
| --- | ---: | ---: | --- |
| [14](../MISSION_DATA/14/catalog/video/jsc_durations.tsv) | 8:31:14 | 9:12:44 | EVA 2 by 2:05 through closeout. Separate equipment jettison adds 25:21. |
| [15](../MISSION_DATA/15/catalog/video/jsc_durations.tsv) | 11:55:30 | 11:42:02 | Liftoff and later TV by 35:16, or 11:47 if the rendezvous block belongs. Possible site survey difference of 1:50. |
| [16](../MISSION_DATA/16/catalog/video/jsc_durations.tsv) | 11:53:31 | 13:10:47 | EVA 1 by 2:14 and EVA 3 with liftoff by 0:50. Separate rover sun-angle program adds 42:43. |
| [17](../MISSION_DATA/17/catalog/video/jsc_durations.tsv) | 13:26:37 | 13:44:34 | EVA 2 by 1:22, EVA 3 by 5:13 and liftoff with later TV by 42:35. |

**Apollo 15.** The liftoff block runs 1:04:20 against 1:14:54 on 718270 cut 1. The last rover panorama runs 11:19. Disc 6 also carries 23:29 of orbital window, rendezvous and docking material. Its inclusion would bring the DVD comparison to 1:39:08 against 1:50:55. Ask which camera supplied 718320 cut 1 and whether it overlaps 718270. The 14:10 window program is only a candidate for the 16-minute survey on 718317 cut 2. The earlier [review](../MISSION_DATA/15/catalog/video/dvd_review.tsv) places its sound near GET 095 hours. Confirm whether the JSC description refers to that transmission.

**Apollo 17.** The 1:02:59 DVD block includes just 10:33 in the liftoff chapter. The rest covers LM impact and rover sun angles. NASA 718271 cut 1 runs 1:02:00 and 718321 cut 2 runs 43:34. If the shorter cut lies within the longer one, the apparent 42:35 deficit disappears. If both cover distinct time, the full difference merits investigation. Request both sets of endpoints.

**Check the index in the other direction too.** Apollo 14 EVA 1 runs 43:35 longer on DVD, Apollo 16 EVA 2 runs 1:20:20 longer and Apollo 17 EVA 1 runs 1:07:06 longer. These are leads for additional source reels, alternate edits or repeated material. Ask whether 718322 and 718319 are converted counterparts of 609997 and 601825 respectively.

## Trans-Earth programs

| Mission | JSC cuts | JSC | DVD | JSC excess |
| --- | --- | ---: | ---: | ---: |
| 15 | 718384/1 and 718295/1 | 3:06:30 | 1:29:04 | 1:37:26 |
| 16 | 718323/1 | 0:49:01 | 0:29:57 | 0:19:04 |
| 17 | 718325/1 | 0:52:52 | 0:52:45 | 0:00:07 |

Apollo 15 includes the DVD's 43:49 EVA and 45:14 press conference. Ask how much of each tape is live TV, waiting time, replay and press coverage. Apollo 16's trans-Earth menu plays two titles before the separate rover sun-angle program. Apollo 17's whole title includes mixed views. Differences of seconds are below the precision of this comparison.

## Earlier missions

- [Apollo 11](../MISSION_DATA/11/catalog/video/jsc_durations.tsv) has 2:24:04 across both parts of the full-screen TV angle. Set A totals 3:08:00 and set B totals 3:36:00. The respective 43:56 and 1:11:56 differences cannot establish missing EVA time. Ask for the restoration source logs, common intervals, leaders and original timing tracks. Compare each set separately.
- [Apollo 12](../MISSION_DATA/12/catalog/video/jsc_durations.tsv) has 53:36 before the “TV Gone” section. That includes time when the camera may have been inactive. The two masters total 54:38 before deduplication. Ask where the camera failure occurs in 725252 cut 2 and 743570 cut 5. The one-minute difference carries little weight.

## Measurement

The comparison uses the supplied cut descriptions and durations. The underlying spreadsheet and master recordings were unavailable for independent verification. The DVD source is the six landing-mission folders under `V:/Documentaries - Movies/! Spaceflight/Spacecraft Films - Apollo …`. All 29 discs were inventoried. D, T and C in the linked tables mean disc, logical title and chapter. Positive differences mean longer JSC running time. Totals are rounded from the underlying times, so displayed rows can differ by a second when added.

Read title pointers from VIDEO_TS.IFO and follow the chapter and program chain tables in the corresponding VTS files. Count a whole program chain once or sum the selected playback cells, taking one branch at multi-angle blocks. Use the nominal DVD time fields. Ignore menus, standalone galleries, separately identified 16 mm traverses and audio-only programs. Small NTSC timing differences, cards, fades, stills, signal losses and repeated footage remain possible. These are program durations. A shortfall can arise from overlapping JSC cuts, and a longer DVD can still lack unique TV.

For Apollo 15, count each full EVA chapter represented in the [review selections](../MISSION_DATA/15/catalog/video/dvd_review.tsv), adding D4 T2 C2–5 from the [Genesis pilot](../MISSION_DATA/15/catalog/video/dvd_pilot.tsv) and counting C6 once. D4 T2 C1 is a mixed traverse, excluded from this estimate. A short TV insert in D3 T2 C2 and other unselected intervals remain unmeasured. Using only the review chapters without the additional pilot chapters reduces the estimate by 16:16. Apollo 16 uses the [title inventory](../MISSION_DATA/16/catalog/video/dvd_titles.tsv) and menu navigation. Removing the 2:19 Grand Prix segment would increase the EVA 1 difference to 4:33. Apollo 17 uses the TV blocks within the EVA programs, excluding the intervening photo and audio traverses. No frame-by-frame matching, audio alignment or IRIG verification was performed for this comparison.
