# Apollo 16 lunar EVAs

[NASA/GSFC/Arizona State University, LROC](https://lroc.im-ldi.com/featured_sites/apollo-16/temporal-traverse) provides reconstructed traverses, transcripts and photo indexes. Run `uv run python scripts/lroc_eva.py 16` from the repository root to fetch the 24 files in sources.json into the ignored raw/ directory and regenerate the catalogs. Use `--offline` to rebuild from cache. Hashes cover LF-normalized downloads.

crew.json contains 1695 timed positions. Group by EVA and person and respect visible. Local metres are east X and south Z relative to originLonLat using the site latitude and lunar radius 1,737,400 m. Longitudes above 180 degrees in the site metadata wrap to negative longitudes in GeoJSON.

photo_times.tsv retains 1096 records. records_for_id counts occurrences across EVAs. GET uses the LROC EVA zero plus surface seconds without independent mission clock correction. Raw route files contain 1183 features.

rover.tsv retains all 4,478 fixes including two identical visible positions at EVA 1 second 1832. Duke EVA 2 route feature 118 is empty. Feature 123 carries the same route ID 405 and connects the corresponding points. The 69 repeated photo IDs have conflicting times. See [review](../../review/issues.tsv).
