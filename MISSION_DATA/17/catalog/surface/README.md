# Apollo 17 surface

**Local research only.** Keep this build off the media stage until the general mission clock has been corrected with 30-track audio. The [clock audit](clocks.json) finds median AiRT minus LROC differences of +1, −65 and −18 seconds. These vary within each EVA. No offsets have been applied. Preserve the original [rover seconds](rover.tsv) and crew surfaceSeconds for realignment.

The [valley mosaic](https://data.lroc.im-ldi.com/lroc/view_rdr/NAC_DTM_APOLLO17) spans 11.52 by 7.68 km with 5 m elevation posts and 1.2 m imagery. It covers 4,110 rover and 1,605 crew points. The [preview](traverse.jpg) plots visible rover points, north up. The white dot is the reference origin. The [fine mosaic](https://data.lroc.im-ldi.com/lroc/view_rdr/NAC_DTM_APOLLO17_2M) has gaps at 74 EVA 2 rover samples. Use its 2.16 by 2.64 km detail crop near the LM independently, with 2 m posts and 0.6 m imagery. Avoid joining different terrain solutions along a hard edge.

The [1,092 photo comparisons](photo_times.tsv) retain repeated IDs and blank matches. The published index omits 135-20679, marked skip in photos.csv. No master was changed. The separate EVA 2 route files have 25 null geometries. All timed point records have coordinates. Do not infer precise paths from missing linework.

Local rover.json uses [GET seconds, x, z, visible] within each EVA. Retain stops and visibility flags. Never interpolate between EVAs.

## Coordinates and verification

[Source manifest](sources.json) · [Map](map.json) · [Crew](crew.json) · [Media hashes](media.sha256) · [Review register](../../review/issues.tsv)

Credit NASA/GSFC/Arizona State University, LROC. The [temporal traverse](https://lroc.im-ldi.com/featured_sites/apollo-17/temporal-traverse) provides reconstructed positions and EVA zeros. Group crew by EVA and person and retain the visible flag. The clock audit uses unique AiRT transcript matches of at least 18 letters after normalization. Photo differences are AiRT minus LROC in seconds.

Use the [Apollo 15 tile convention](../../../15/catalog/surface/README.md#threejs-input-contract) with this mission’s map.json. Subtract originLonLat and multiply by metresPerDegreeXZ for east X and south Z. Read little-endian unsigned 16-bit heights using heightBaseMetres + sample × heightScaleMetres. The overview and all tiles are north up. Keep original PDS images for measurement. Display textures have contrast adjustments.

From the repository root run `uv run python scripts/surface_catalog.py 17` to fetch missing pinned inputs into raw/ and rebuild under `.local/a17map/build`. The audit reads the sibling AiRT2 public indexes or `--indexes PATH`. Use `--offline` for cached inputs and `--check` for read-only verification. Use `--out PATH` to select a different build directory. The verifier checks source hashes, height samples, shared edges, JPEG decoding and media hashes.
