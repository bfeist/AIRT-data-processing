# Apollo 15 landing site and rover

[Map preview](traverse.jpg) · [Rover positions](rover.tsv) · [Layer geometry](map.json) · [Clock checks](clocks.json) · [Source URLs and SHA-256](sources.json) · [Outstanding work](../../review/issues.tsv)

The renderer inputs are staged at `N:/Projects/Apollo/media.apolloinrealtime.org/A15/surface/`. The build keeps the source rasters and the 24 LROC traverse files locally in `raw/`, outside Git. No server or upload is needed to build them. The source manifest pins the binary PDS files and the JSON with LF endings. Keep the archived inputs for scientific work. The JPEGs have a contrast stretch and the heights are quantized.

| Layer | Extent | Elevation spacing | Texture sampling | Tiles | Rover points |
| --- | --- | --- | --- | --- | --- |
| [valley](https://data.lroc.im-ldi.com/lroc/view_rdr/NAC_DTM_APOLLO15_2) | 11.52 × 11.52 km | 5 m | 1.2 m | 12 × 12 | 5,098 of 5,098 |
| [detail](https://data.lroc.im-ldi.com/lroc/view_rdr/NAC_DTM_APOLLO15) | 3.584 × 7.168 km | 2 m | 0.5 m | 7 × 14 | 4,897 of 5,098 |

Use valley for continuous playback. Both layers use LROC Narrow Angle Camera stereo terrain and an orthophoto from the same product. The original fine terrain misses 54 rover positions. The hole-free rectangular crop leaves out 201, all on EVA 2. Use detail as a separate close view where available. The independent solutions differ in elevation by about 4 m near Falcon. Resample markers on the displayed terrain and avoid joining the models along a hard edge.

## Three.js input contract

1. Load `map.json`, `rover.json`, `valley/overview.u16` and `valley/overview.jpg`. The overview spans the whole layer. Sizes are [width, height]. Both grids run west to east, then north to south. Use `overviewHeightSize` for vertex counts, with one fewer segment per axis.
2. The origin is LROC's LM location, 3.63330° E, 26.13239° N. For lunar east longitude and planetocentric latitude in degrees, subtract `originLonLat` then multiply componentwise by `metresPerDegreeXZ`. This is the PDS equirectangular grid with a 26° standard parallel on a 1,737,400 m sphere. Use +X east, +Y up, +Z south. A local plane is suitable here. The projection does not model distant horizon curvature.
3. For more detail, fetch `{layer}/{column}_{row}.u16` and its matching `.jpg`, zero-based from the northwest. Add [column, row] × `tileMetres` to `northWestXZ`. Add [i, j] × `heightStepMetres` for vertex i across, j down. Read little-endian unsigned 16-bit samples in row-major order. Elevation in metres is `-2500 + sample * 0.05`. Adjacent tiles share one row or column of heights. No vertical exaggeration is applied.
4. For a standard Three.js TextureLoader texture use UV = [i / n, 1 − j / n] with n = heightSide − 1. The north edge has v = 1. The orthophoto includes sunlight and shadows. Start with an unlit sRGB material. For markers sample the same terrain triangle as the mesh.
5. Select the EVA and binary search its `points` by numeric GET. Each record is [GET seconds, x, z, visible]. Use the last visibility flag at or before playback. Hide the rover before deployment. Hold identical positions over stops, interpolate only within that EVA and hold the final parked point. Never interpolate across EVA boundaries. Use time and EVA as keys because the first ID repeats.

## Time and provenance

[Stooke map comparison](stooke.md) covers the source of the rover lines, missing walks, EVA 2 steering stops and [short intervals with high apparent speeds](rover_pace.tsv). These are review records. The staged playback tracks are unchanged.

The [LROC temporal traverse](https://lroc.im-ldi.com/featured_sites/apollo-15/temporal-traverse) gives the zero of each track, which differs from the mission report EVA start. Keep the source surface seconds. Add 430871, 512576 or 588002 seconds for EVA 1, 2 or 3. These are [reconstructed traverses](https://www.hou.usra.edu/meetings/lpsc2022/pdf/2672.pdf) with interpolated driving times. Coordinates and whole-second timestamps should not be interpreted as telemetry.

The [clock audit](clocks.json) compares long normalized lines with exactly one matching AiRT transcript entry. It also checks a parking or power-down call on each EVA. The EVA 3 dialogue needs 588722 as its zero. Using this for movement would put the last stop 12 minutes late. The [photo comparison](photo_times.tsv) compares the full LROC list against the current master, with the page zero used for LROC. The [photo timing review](photo_retime.tsv) records [which timings entered the master and why](../../A15_photos.md#lroc-surface-timing-15-december-2026).

[crew.json](crew.json) preserves 1,025 timed records and visibility flags for Scott on all EVAs and Irwin on 1 and 3. Scott's missing EVA 3 geometry at second 12536 is inferred from the common route vertex and corroborated by the same ID at 12537. Irwin's EVA 2 point file contains paths. Repairing a missing bracket per segment in the route file recovers [the same 200 paths](irwin_eva2_path.geojson). They have no times. Crew and image comparisons are research data separate from the rover delivery. Track their follow-up under MAP-IRWIN and MAP-PHOTO.

## Rebuild from repository root

```powershell
uv run python scripts/issues.py
uv run python scripts/airt15/surface_sources.py
uv run python scripts/airt15/surface_audit.py
uv run python scripts/airt15/surface.py --out .local/a15map/build
uv run python scripts/airt15/surface_check.py --out .local/a15map/build
uv run python scripts/airt15/surface_plot.py --out .local/a15map/build
uv run python scripts/issues.py --require-clear 15 surface
```

The downloader fills missing files and checks hashes. Use `--offline` to check only the local cache. The audit reads the sibling AiRT2 transcript or `--dialogue PATH`. The optional plot uses Windows Arial Bold. Without `--out` the builder, verifier and plot use the N: stage. The verifier reads every JPEG and compares all height posts with source samples, including shared edges. Compare [media.sha256](media.sha256) on the stage after copying. Use `--record` only to register a reviewed new build. Media publication is separate.

The archived map records NASA/GSFC/Arizona State University, LROC. For website
image credits see [the mission credits](../credits.md#hadley-terrain-and-imagery)
and the [current LROC citation policy](https://lroc.im-ldi.com/about/terms).
