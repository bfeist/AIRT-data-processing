# Apollo 15 curation evidence

The 16 December 2026 snapshot joins [NASA's mission API](https://curator.jsc.nasa.gov/rest/lunarapi/samples/samplesbymission/Apollo%2015)
to the [Lunar Sample and Photo Catalog](https://curator.jsc.nasa.gov/lunar/samplecatalog/)
by five-digit sample number. See the [API reference](https://curator.jsc.nasa.gov/lunar/api/index.cfm)
and [refresh instructions](../../../../scripts/samples/README.md).

## Reconciling the two inventories

[mission.json](mission.json) preserves the mission API response with an LF
terminator. [specimens.tsv](specimens.tsv) selects the fields needed for
[timing](timing.md), keeping NASA's original bag and station labels. For
example, 15415 has `SCB 3 196`. The documented bag is 196 and its outer
sample collection bag is 3. Editorial corrections stay separate.

[curation_pages.tsv](curation_pages.tsv) records the result of a second
lookup by mission in the web catalog and the SHA-256 of each sample page.
To reproduce the page lookup, substitute the sample number into the
[15415 sample URL](https://curator.jsc.nasa.gov/lunar/samplecatalog/sampleinfo.cfm?sample=15415).

| API records | In mission search | Named specimen page | With photographs |
| --- | ---: | ---: | ---: |
| 414 records in the search | 414 | 414 | 326 |
| 42 residue records | 0 | 0 | 3 |
| 24 unclassified records | 0 | 24 | 6 |

All 480 records remain in the inventory and metadata snapshot. The unclassified
entries include 23 zero-mass records and 15959 at 5.8 g. The [15901 detail API](https://curator.jsc.nasa.gov/rest/lunarapi/samples/sampledetails/15901)
returned an empty array. Residue pages have a blank specimen heading.
The pages for 15284, 15564 and 15933 still supplied photos. The independent
`HASPAGE` and `HASPHOTOS` fields preserve this distinction.

## Photographs and reading

The pages supplied 10,736 sample-to-photo associations covering 10,682
distinct photo IDs on 335 samples. The app reads the photo IDs locally and
requests the images directly from NASA. [link_checks.tsv](link_checks.tsv)
records HTTP HEAD results for all 334 unique first thumbnails and the 339
linked PDFs. Further photos were indexed from the specimen pages. They
were not all downloaded.

The [Lunar Sample Compendium](https://curator.jsc.nasa.gov/lunar/lsc/index.cfm)
has 128 linked documents covering 285 specimens, including all 135 soils
and all 11 cores. The [Apollo 15 deep drill core](https://curator.jsc.nasa.gov/lunar/lsc/A15drill.pdf)
lists each of the six sections 15001–15006 in Table A on page 3.
Another 211 documents from the [rock catalog](https://apollojournals.org/alsj/a15/a15sampcat.html)
bring the combined coverage to 375 distinct specimen numbers.
[document_checks.tsv](document_checks.tsv) records full PDF hashes and pages
where the listed IDs were checked. [document_overrides.tsv](document_overrides.tsv)
records the evidence for grouped soil fractions and corrected files.
The source paths in `curation_pages.tsv` are relative to NASA's
`/lunar/` directory, with the final `.pdf` removed.

- Ten source paths had spaces before the file extension. Trimming the spaces
  gave working PDFs with the expected sample numbers.
- Four rocks linked from Part 2 belong to Part 3. The first pages of 15475,
  15476, 15485 and 15486 confirmed their identities.
- The [15465 catalog entry](https://curator.jsc.nasa.gov/lunar/catalogs/apollo15/part2/15465.pdf#page=14)
  identifies 15469 as fragment 15465,1. The [15475 entry](https://curator.jsc.nasa.gov/lunar/catalogs/apollo15/part3/15475.pdf#page=10)
  identifies 15477 and 15478 as 15475,1 and 15475,2. These former numbers
  retain their own photo lists and link to the parent documents.
- NASA's Part 1 link for 15294 returned 404. The [15291 compendium](https://curator.jsc.nasa.gov/lunar/lsc/15291.pdf)
  describes this soil fraction on pages 1–4.
- The compendium lists 15420 separately from NASA's current API. The
  [15410 processing diagram](https://curator.jsc.nasa.gov/lunar/lsc/15410.pdf#page=4)
  shows zero grams left under the parent number after subdivision into
  15421–15424. All four fractions link to this document. Counting the
  parent again would duplicate their mass.
