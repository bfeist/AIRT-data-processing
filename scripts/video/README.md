# Apollo 15 video processing

[Progress tracker and original DVD title map](../../MISSION_DATA/15/catalog/video/PROGRESS.md)

[Mission edit and player contract](../../MISSION_DATA/15/catalog/video/README.md) · [Transcription guide](../../docs/15_2026-11-22_transcription_runbook.md)

## Review the saved edit

Run from the repository root. These commands use the checked-in measurements and local test fixtures. They require no media drives.

```powershell
uv run python scripts/video/video_timeline.py
uv run python scripts/video/video_timeline.py --check --at 0
uv run python scripts/video/video_timeline.py --at 522000
uv run python -m pytest -q scripts/video/
```

To regenerate the local review index at `.local/video/preview.json` after changing the edit, run `uv run python scripts/video/video_timeline.py`. To regenerate the timing flags, add `--breaks .local/video/breaks.tsv` in a separate invocation.

## Render review movies

The local [VLC playlist](../../.local/video/review/Apollo%2015%20review.m3u8) covers all ten pilot clips. Run `uv run python scripts/video/video_review.py` to rebuild it or add `--only launch`, `--only rover` or `--only genesis` to render one MP4. Output goes to `.local/video/review`. The command uses Windows fonts, FFmpeg, the retimed SG cache with its gain receipts and [editorial prompts](../../MISSION_DATA/15/review/video_cues.tsv). It applies the source trims and rates before compositing. The original DVD soundtrack is excluded.

The input cache under `.local/video/input` contains picture-only stream copies named by source ID, with the original zero-based file clock and at least the entire required range. The renderer reads this cache on F: by default. On another machine use `--inputs` with an equivalent directory. For each source, copy from the beginning through at least the largest selected source out point, with a margin for frame reordering. For example, from a verified copy of camera 1, run

```powershell
ffmpeg -v error -xerror -i "$dvd/Apollo 15 - Disc 01 - Title 04 - Angle 01.mp4" -t 77.3 -map 0:v:0 -c:v copy .local/video/input/D01-T04-A01.mp4
```

The launch grid is a review aid. Keep the individual camera files separate for web delivery. The local playlist and overlays stay out of the public edit.

## Source review

The original working directories were `D:/! Media Files/A15/Spacecraft Films` and `O:/Master 5/Apollo 15`. The December 14 scan stopped after Windows recorded bad blocks on Disk 4 in the D: volume. Use a verified copy for additional reads. The examples use `$dvd` for the directory with the converted MP4s. The commands accept `--masters` for an alternative Master 5 folder.

```powershell
uv run python scripts/video/video_sources.py --dvd "$dvd" --out .local/video/sources.tsv
uv run python scripts/video/video_scan.py master5 --sample
uv run python scripts/video/video_scan.py D04-T02-P02 --dvd "$dvd" --frames 980 982 984 986 988 990
uv run python scripts/video/video_scan.py D04-T02-P02 --dvd "$dvd"
```

Compare the inventory before replacing the catalog. File size catches some substitutions. Verify the underlying transfer separately. The scanner writes local JPEG samples or a table per ID under `.local/video`. For completed scans, prepend the source ID column to each event and retain the extent row in the mission table. The scan flags scene scores of at least 8 and frames with at least 90% of luma values below 40. Review fades, holds, dark scenes, numbered stills and transitions at full frame rate. Camera cuts and jumps in time are separate decisions.

## Find the mission time

1. Use the archived DVD transcripts first. `video_phrases.py` defaults to `F:/30-track-processing-metadata/Apollo_15/shared/other-transcripts/dvd` and the sibling AiRT2 utterance index. It matches unique six-word sequences. The times refer to segment and utterance starts. Use several consistent hits to select a search region. For new transcripts, use the existing DVD recognizer on selected titles, then pass the relevant settings directory's `sources/dvd` as `--dvd` to the phrase search.
2. Search the scheduled SG audio for the same sound. The matcher uses the [SG export cache](../airt15/README.md), sampled at 8 kHz. It follows scheduled offsets, skips CAPCOM-only gaps and rejects windows straddling edit boundaries. The existing SG replay matcher suppresses steady lines and gain differences in log spectral bands. It searches eight-second windows on a 25 ms grid. Matching doesn't change the original sound.
3. Check the results against the image, other recordings and independent events. If a clip contains a jump, split it and fit each piece independently. Use manual visual timing for silent material. Do not interpolate across unexplained breaks.

```powershell
uv run python scripts/video/video_phrases.py --out .local/video/phrases.tsv
# For a title without a saved transcript
uv run python scripts/run.py dvd_transcribe.py run --dvd-root "$dvd" --dvd '^D04-T02-P03$'

# Pilot audio measurements
uv run python scripts/video/video_sync.py D01-T04-A01 D01-T04-A02 D01-T04-A03 D01-T04-A04 D01-T04-A05 D01-T04-A06 D01-T04-A07 D01-T04-A08 --dvd "$dvd" --get -100 200 --out .local/video/launch.tsv
uv run python scripts/video/video_sync.py D04-T02-P01 D04-T02-P02 --dvd "$dvd" --get 521600 526800 --step 8 --out .local/video/eva.tsv
```

The pilot anchor table concatenates the launch and EVA results with one header. Replace a source/stream's rows together when measuring again. The digest is of decoded mono 8 kHz signed 16-bit PCM. The SG manifest SHA-256 for these matches was `91a03408fa673c4bb0611557f1b658c5fd4de5d4be7a355824ccd96cfd1352f2`. Recheck placements if reference timing changes.

The timing report flags gaps over 20 s and changes of GET minus file time greater than 125 ms plus 1% of the marker spacing. A fit requires at least three markers and no such break, with gaps to the interval ends also limited to 20 s. The least-squares GET slope must be within 5% of unity and the largest residual at most 125 ms. These are pilot review thresholds. A good fit only establishes correspondence to the reference sound.

## Verify the original DVD pilot

Run from the repository root with the pilot picture cache and SG cache available. Skip the stream copy loop when the ten local copies are present. The loop uses DVD navigation, keeps the selected video and first audio stream and refuses to overwrite files.

```powershell
$root = 'V:\Documentaries - Movies\! Spaceflight\Spacecraft Films - Apollo 15 - Man Must Explore'
$dir = '.local/video/direct'
New-Item -ItemType Directory -Force $dir | Out-Null
foreach ($n in 1..10) {
    $d, $t, $angle, $first, $last, $seconds = 1, 4, $n, 1, 1, 125
    if ($n -eq 9) { $d, $t, $angle, $seconds = 4, 2, 1, 350 }
    if ($n -eq 10) { $d, $t, $angle, $first, $last, $seconds = 4, 2, 1, 2, 6, 1020 }
    $disc = (Join-Path $root "APOLLO 15 D$d.dvdmedia").Replace('\','/')
    ffmpeg -n -nostdin -v error -xerror -f dvdvideo -title $t -angle $angle -chapter_start $first -chapter_end $last -i "$disc" -t $seconds -map 0:v:0 -map 0:a:0 -c copy "$dir/$n.mkv"
    if ($LASTEXITCODE) { throw "DVD copy $n failed" }
}
uv run python scripts/video/video_verify_pilot.py
```

Compare local `dvd_pilot.tsv` with the mission catalog. Keep `dvd_audio.tsv` local. Field numbers are zero-based at 60000/1001 Hz from the selected chapter start. The end is exclusive. MAE is mean absolute error across 96 × 72 grayscale pixels per field. Endpoint differences are DVD fit minus pilot fit. The script retains the 116 s fade candidate in the measurements and excludes it from launch fits. See the progress tracker for visual checks and limitations.

For the additional launch programme run `uv run python scripts/video/video_sync.py M5-AS15-9 --get -750 500 --step 4 --stream 0 --out .local/video/direct/m5-0.tsv`. Repeat with stream 1 and a separate output.

## Original DVD batches

Use the six original disc folders from the progress tracker. The local disc cache contains unchanged VIDEO_TS directories under numbered folders. Allow about 100 GB for disc copies, chapter streams, samples and renders. The matcher needs CUDA PyTorch and the renderer uses NVENC. The local review playlist is separate from the pilot. No overlays or DVD audio are mixed in.

```powershell
$root = 'V:\Documentaries - Movies\! Spaceflight\Spacecraft Films - Apollo 15 - Man Must Explore'
foreach ($n in 4,5,6,3,2,1) {
    robocopy "$root\APOLLO 15 D$n.dvdmedia\VIDEO_TS" ".local\video\discs\$n\VIDEO_TS" /R:1 /W:1 /MT:4
    if ($LASTEXITCODE -gt 7) { throw "Disc $n failed" }
    uv run python scripts/video/video_dvd.py $n
}
uv run python scripts/video/video_dvd_sync.py 42 43 52
uv run python scripts/video/video_dvd_sync.py 62 63 64
uv run python scripts/video/video_dvd_sync.py 32 33 22 23 13 15
uv run python scripts/video/video_dvd_fits.py
uv run python scripts/video/video_dvd_review.py
uv run python scripts/video/video_dvd_check.py
```

Each two-digit search argument selects disc and logical title. Skip opening sequences, training and assembly, the existing launch pilot and silent D5 T3. D4T2C06A1 means disc 4, title 2, chapter 6, angle 1. Use local chapter seconds throughout. Inspect navigation exceptions and compare the chapter inventory before accepting results. The 128 × 96 gray files contain one sample per second. Equal hashes indicate identical samples only.

The search uses the pilot SG manifest above, 8 s windows, 4 s steps, 25 ms grid and half-precision normalized dot products. Require correlation above 0.25 and margin above 0.075 over the next peak outside ±2 s in the tile and all competing tiles. Reject windows crossing an SG edit. Search bounds and decoded PCM hashes accompany each stream. An advertised stream may contain no packets. Split at pilot gap and jump thresholds. Bisect fits exceeding rate or residual limits and discard groups below three anchors. A subdivision is a fit boundary, not evidence of a physical splice.

Inspect picture before adding chapter ranges to the mission's dvd_ranges.tsv. Include only moving camera footage. Keep the pilot trims separate. Each review uses a single fit within its outer marker centres, intersected with the selected picture range. Skip intersections shorter than 12 s for this review pass. The source playback rate is file seconds per GET second. The check compares the playlist order, format, start, duration and one-second samples against a known audio-only card. Manually examine other graphics, photographic pans, holds, cuts and ambiguous shots. After verification compare only `.local/video/chapters/dvd_review.tsv` with the mission cut list. Keep the survey and diagnostic files local. The DVD integration test uses this cache when available. Preserve prior results if changing the media, SG timing or renderer. Use a fresh local cache in that case.

## Web renditions and staging

Prefer the original DVD titles on V: for new processing and production encodes. Reuse the interim MP4 edits as timing references after checking corresponding frames. The MP4 commands above use the pilot file layout. Direct DVD reads require the title and angle selection in the progress tracker. Check field order, duplicated frames, aspect ratio, black levels and fine detail. Test aggregate bandwidth and seek latency with simultaneous angles.

When picture and bitrate are suitable, remux with fast start and omit the redundant soundtrack. Stream copying needs a suitable random access point. For precise trims, start decoding at a preceding keyframe and encode the required frames. Prefer the original DVD or better transfer for that encode after verifying the source frames correspond. Keep the 4:3 display, use H.264 yuv420p, set the first picture to file time zero, and preserve native elapsed duration. Avoid applying the timing correction twice. Keep an approved web derivative separate from its archival source. Check start, middle and end against the edit.

The same build includes the [131 broadcast selections](../../MISSION_DATA/15/catalog/video/BBC.md) from the original BBC masters. It validates their SG markers and DVD exclusions, preserves the full MOV raster and removes the 32 extra MXF lines. PAL output is 720 × 576 at 50 fps with a 4:3 display.

Use the temporary root `F:\tempf\Apollo15-web` for the 14 December batch. The network destination is `N:/Projects/Apollo/media.apolloinrealtime.org/A15/video`. Keep that transfer separate. The commands below use the local pilot and chapter stream copies described above. The encoder uses H.264 NVENC and requires the reviewed trims to stay fixed when reusing finished files. For a revised edit, keep the previous encode and use a fresh output directory or filename.

```powershell
$stage = 'F:\tempf\Apollo15-web'
uv run python scripts/video/video_encode.py
uv run python scripts/video/video_web_check.py
# Inspect .local/video/web-check and record each approved rendition in web.tsv.
uv run python scripts/video/video_stage.py --from .local/video/finished --root "$stage/A15/video"
uv run python scripts/video/video_stage.py --from .local/video/finished --root "$stage/A15/video" --check
uv run python scripts/video/video_timeline.py --web --relative --out "$stage/A15/video/videoClips.json"
uv run python scripts/video/video_timeline.py --web --relative --exclude-simulations --out "$stage/A15/video/videoClips-no-simulations.json"
```

The checker decodes all output frames with PyAV. It checks frame count, timestamps, progressive scan, keyframe spacing and display aspect. It saves three pictures and their closest mean absolute differences from nearby source fields. Compare the contact sheets before recording approval. The encoder rounds duration up to the next field to cover each exclusive out point. The player stops at the catalog end. The web compiler checks the selected source and GET ranges against the current pilot fits and DVD edit. The staging command checks the header, video format, origin, duration and approved SHA-256 before copying. It verifies the destination digest and refuses conflicting files. The `--root` argument names the directory that directly contains the MP4s. Omit it to stage on the network. Keep both indexes beside the MP4s and use `--relative` for AiRT2. Without that flag the index uses `https://media.apolloinrealtime.org/A15/video/` as its base URL.

The web index is a handoff for AiRT2. No command here deploys the site, starts a server or uploads media. Video shares the media host with SG audio and images. Verify public byte-range requests, seek behavior, MIME type and caching after deployment.


### DVD cut review

After the DVD review and check commands, run the following from the repository root.

```powershell
uv run python scripts/video/video_dvd_edges.py
uv run python scripts/video/video_dvd_trials.py
```

Inspect `.local/video/chapters/dvd_edges.tsv` locally. The edge check uses half-second source windows and compares each rendered endpoint to individual fields. Inspect high differences and scene changes visually. The first-pass snapshot predates the explicit rawvideo encoder time base, so boundary field counts can differ by one. The trials command reads dvd_picture_trials.tsv and builds a separate local playlist with SG audio at the proposed picture times. Keep trials outside dvd_review.tsv and the pilot edit.

### Simulation flags

Use the simulation column in web.tsv to identify the nine simulation files, including the staged lunar rover demonstration. The full index displays a SIMULATION title prefix and carries simulation=true on these clips. The second index omits them. To copy only the filtered set, pass --exclude-simulations to video_stage.py with a fresh local root and export the filtered index there. The staging command never removes existing MP4s. The full archive analysis and regeneration steps are in [BBC.md](../../MISSION_DATA/15/catalog/video/BBC.md).
