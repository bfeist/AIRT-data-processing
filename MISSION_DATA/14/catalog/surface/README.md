# Apollo 14 lunar EVAs

[NASA/GSFC/Arizona State University, LROC](https://lroc.im-ldi.com/featured_sites/apollo-14/temporal-traverse) provides reconstructed traverses, transcripts and photo indexes. Run `uv run python scripts/lroc_eva.py 14` from the repository root to fetch the 12 files in sources.json into the ignored raw/ directory and regenerate the catalogs. Use `--offline` to rebuild from cache. Hashes cover LF-normalized downloads.

crew.json contains 824 timed positions. Group by EVA and person and respect visible. Local metres are east X and south Z relative to originLonLat using the site latitude and lunar radius 1,737,400 m. Longitudes above 180 degrees in the site metadata wrap to negative longitudes in GeoJSON.

photo_times.tsv retains 377 records. records_for_id counts occurrences across EVAs. GET uses the LROC EVA zero plus surface seconds without independent mission clock correction. Raw route files contain 819 features.
