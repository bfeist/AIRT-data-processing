# Apollo 16 flight photo audit

16 December 2026 · [Work in progress](../TODO.md) · [Apollo 15 photo standard](../../15/A15_photos.md)

**All three existing sizes are on Britannia. The public site does not have the Apollo 16 directory.** The existing derivatives also differ from the names and dimensions the current player uses.

The [scan inventory](flight_photos.tsv) covers all 2,560 JPEG sources under `N:/Projects/Apollo/Mission Data/Apollo Images from flickr/AS16`. It contains 2,554 flight scans and six magazine charts. The [staging audit](flight_photo_staging.tsv) records bytes and derivative dimensions relative to `N:/Projects/Apollo/media.apolloinrealtime.org/A16/images/flight/`.

On 16 December 2026, the owner confirmed that A16 must follow the folder layout at `N:/Projects/Apollo/media.apolloinrealtime.org/A15/images/flight/`. A direct check of both staging directories confirmed the differences below. Renaming the two smaller folders alone would leave the images oversized.

| Current A16 folder | JPEGs | Current long edge | Required folder matching A15 |
| --- | ---: | --- | --- |
| full | 2,560 | Native, 4,044–4,600 px | 4175/ |
| medium | 2,560 | 1,280 px | 1024/ |
| thumbnail | 2,560 | 120 px | 100/ |

Every source name, including case, has three counterparts. All 10,240 headers opened as JPEGs. Every full image has its source dimensions. This establishes file presence and geometry. It does not certify every pixel, tonal adjustment, exposure ID or time. The player paths follow the flight branch in the sibling AiRT2 checkout at `src/components/photo/model.ts`. The [shared exporter](../../../scripts/flight_photos.py) preserves native size under 4175 and creates the two smaller sizes. Its special crescent treatment names Apollo 15 frames. Check Apollo 16 exposures against the originals before choosing a replacement batch. Keep the existing derivatives intact.

The public checks used the configured host [media.apolloinrealtime.org](https://media.apolloinrealtime.org/). Both the staged-style [full image](https://media.apolloinrealtime.org/A16/images/flight/full/AS16-105-17053.jpg) and the [player-size image](https://media.apolloinrealtime.org/A16/images/flight/1024/AS16-105-17053.jpg) returned HTTP 404. A read-only listing of `interserver:/var/www/html/media.apolloinrealtime.org/` showed A11, A13, A15 and A17. No files were deployed.

On 16 December 2026, the owner limited A16 image delivery to flight photos for now. Britannia's `rcapolloexcludes.txt`, shared by the media and video sites, now excludes `/A16/images/mapping/**` and `/A16/images/panoramic/**` in place of the old blanket `A16/**` rule. The existing filters for `Thumbs.db`, `.git/**` and `*DS_Store` remain in effect.

Before and after listings with `rclone lsf` against the staged A16 tree confirmed that all 7,680 flight JPEGs still pass. The filters excluded exactly 6,903 mapping and 3,174 panoramic JPEGs. Test paths under A15 for both image sets still passed. The flight files still use the legacy sizes and folders above.

Image delivery and the timeline index are separate. The [mission register](../review/issues.tsv) tracks the compatible export, the timed master, the 69 ambiguous surface frame IDs and public delivery. Keep charts out of the timed master. For the eventual export use the verified splashdown time as the flight cutoff and check the approved filenames against all three URL paths.
