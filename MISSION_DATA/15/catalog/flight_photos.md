# Apollo 15 flight photographs

[Flight photo inventory](flight_photos.tsv) lists all 2,395 JPEGs in
`N:\Projects\Apollo\Mission Data\Apollo Images from flickr\AS15`.
For timing, filter to the 2,390 rows with `kind=flight`. Five calibration
charts are marked separately. A numbered frame can still be blank or
unusable. No GET or editorial inclusion has been inferred.

Use the entire case-sensitive `photo_id` as the filename stem. For example,
`AS15-82-11217` and `AS15-82-11217a` are separate scans. The source filename
is retained for lookup. Only the AS15 prefix of the chart names changes case.

The media root is
`N:\Projects\Apollo\media.apolloinrealtime.org\A15\images\flight`.
Each directory contains the same filenames.

| Directory | Purpose | Dimensions |
| --- | --- | --- |
| `100` | Gallery thumbnail | Long edge 100 px |
| `1024` | Browser preview | Long edge 1024 px |
| `4175` | Full image | Native width and height from the TSV |

The exporter retains all image edges and film markings. It estimates the
black point from each scan and applies a tone curve and local contrast.
Four crescent frames use the sky as the black reference. Calibration charts
bypass tonal adjustment. The JPEGs are display copies without source metadata.
Keep the Flickr files as originals.

To regenerate from a local copy, run the following from the repository root
with a fresh destination. The command writes an inventory to standard output.

```powershell
uv run python scripts/flight_photos.py .local/flight15/AS15 .local/flight15/rebuilt
```

