# Apollo 11 surface

The [Tranquility Base terrain](https://data.lroc.im-ldi.com/lroc/view_rdr/NAC_DTM_APOLLO11) covers 3.072 km square with 2 m elevation posts and 0.5 m imagery. The single detail layer covers all 236 Armstrong and 220 Aldrin positions. [Preview](traverse.jpg) shows the central 135 by 100 m, north up. White marks the LROC reference origin.

The staged files are in `N:/Projects/Apollo/media.apolloinrealtime.org/A11/surface/`. Load map.json and crew.json. There is no rover. Use 392853 plus source seconds for GET. The [clock comparison](clocks.json) has 126 of 127 unique dialogue matches within five seconds. Armstrong’s first step line is three seconds earlier in LROC.

The [122 photo comparisons](photo_times.tsv) keep both raw 5966 entries. The second matches Armstrong’s 5966A activity at second 8407 and the separate frame in A11_photos.csv. The LM inspection sequence still needs review before any retiming. No master was changed.

## Coordinates and verification

[Source manifest](sources.json) · [Map](map.json) · [Crew](crew.json) · [Media hashes](media.sha256) · [Review register](../../review/issues.tsv)

Credit NASA/GSFC/Arizona State University, LROC. The [temporal traverse](https://lroc.im-ldi.com/featured_sites/apollo-11/temporal-traverse) provides reconstructed positions and EVA zeros. Group crew by EVA and person and retain the visible flag. The clock audit uses unique AiRT transcript matches of at least 18 letters after normalization. Photo differences are AiRT minus LROC in seconds.

Use the [Apollo 15 tile convention](../../../15/catalog/surface/README.md#threejs-input-contract) with this mission’s map.json. Subtract originLonLat and multiply by metresPerDegreeXZ for east X and south Z. Read little-endian unsigned 16-bit heights using heightBaseMetres + sample × heightScaleMetres. The overview and all tiles are north up. Keep original PDS images for measurement. Display textures have contrast adjustments.

From the repository root run `uv run python scripts/surface_catalog.py 11` to fetch missing pinned inputs into raw/ and rebuild under `.local/a11map/build`. The audit reads the sibling AiRT2 public indexes or `--indexes PATH`. Use `--offline` for cached inputs and `--check` for read-only verification. Use `--out PATH` to select a different build directory. The verifier checks source hashes, height samples, shared edges, JPEG decoding and media hashes.
