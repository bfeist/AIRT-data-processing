# Apollo 15 sampling times

[events.tsv](events.tsv) groups the sample IDs from [specimens.tsv](specimens.tsv)
by collection. The IDs are explicit because there are gaps in the numbering,
and filling every range from an early report would create spurious samples.
Keep NASA fields intact. [bag_corrections.tsv](bag_corrections.tsv) records
two cases where the source disagrees with both the 1971 inventory and Ryder
and three historic fragment numbers.

## Reading the evidence

The outer sample collection bag (SCB) can hold several documented bags (DBs).
For example, SCB 3 / 196 identifies DB 196 and its contents, Genesis Rock 15415
and residue 15924. Scott says the number 196 at GET 145:43:37. An SCB number by
itself cannot identify the contents of one of its DBs. Only specific stowage
calls for individual loose rocks link directly to an SCB.

- **call** links one literal phrase in the AiRT2 transcript to a collection.
  Prefer the crew's own announcement over a readback or later summary.
  Of 43 DBs, 42 have an announcement. Seven further links identify core tubes,
  special environmental sample containers (SESCs) or loose rocks being stowed.
- **activity** allows a jump from the samples panel. The evidence phrase
  verifies the utterance but the transcript stays unlinked. For example, Scott
  describes glass and scoops soil for DB 159 without calling its number.
- **residue** records mixed material from outer bags. The **uncertain** rows
  retain loose rocks 15498 and 15558 with the arguments against a time.
  **unassigned** records remain visible through the sample inventory.

All times identify utterances. A core retrieval, a station report and a bag
announcement can each occur later than extraction. Mission times are taken
directly from AiRT2's utteranceData.csv. Small differences from journal
times are expected when several spoken phrases share one transcript row.

## Historic fragment numbers

[Ryder's entry for 15465, PDF page 14](https://curator.jsc.nasa.gov/lunar/catalogs/apollo15/part2/15465.pdf#page=14)
identifies 15469 as fragment 15465,1, which broke off in transit.
[The entry for 15475, PDF page 10](https://curator.jsc.nasa.gov/lunar/catalogs/apollo15/part3/15475.pdf#page=10)
identifies 15477 and 15478 as 15475,1 and 15475,2. NASA's orthogonal
photograph captions also associate each fragment with its parent. Their
historic IDs therefore open under DB 199 and 203 respectively. The generator
requires zero additional mass and the parent in the same collection.

The photographs listed for [15566](https://curator.jsc.nasa.gov/lunar/samplecatalog/sampleinfo.cfm?sample=15566),
[15567](https://curator.jsc.nasa.gov/lunar/samplecatalog/sampleinfo.cfm?sample=15567)
and [15587](https://curator.jsc.nasa.gov/lunar/samplecatalog/sampleinfo.cfm?sample=15587)
show splits of 15565. This mixed SCB 2 residue has no confirmed sampling
time. The three IDs remain searchable in the unassigned inventory.

## Sources

- The [Lunar Sample Information Catalog, MSC 03209](https://apollojournals.org/alsj/a15/A15_LUNAR_SAMPLE_INFO_CAT.pdf#page=32)
  lists the containers and their contents in table IV, printed pages 30–32.
  Prefix the three-digit sample suffixes with 15. Table I, beginning on printed
  page 5, resolves ranges such as 15090–95 where 15094 has no individual row.
- [Ryder's Catalog of Apollo 15 Rocks, Part 1](https://apollojournals.org/alsj/a15/A15SampleCat_1.pdf#page=17)
  gives the bag and collection bag together. Its inventory places 15259 in
  DB 192 with the inner bench fragments. The API reports 190. Both references
  give SCB 6 for 15445, while the API reports 5. All agree on DB 171.
- [Bailey and Ulrich's USGS geology transcript](https://apollojournals.org/alsj/a15/Apollo15VoiceTranscript-Geology.pdf#page=230)
  has a sample index in table 1, printed pages 227–231. The evidence uses
  printed page numbers unless marked PDF. See also the correction to the two
  SESC numbers in the [compendium entry for 15013](https://www.lpi.usra.edu/lunar/samples/atlas/compendium/15013.pdf#page=3).
- ALSJ references name the [Apollo 15 Lunar Surface Journal](https://apollojournals.org/alsj/a15/a15.html)
  chapter by the middle part of its file name. For example,
  [spur](https://apollojournals.org/alsj/a15/a15.spur.html#1454337) documents
  the call for DB 196. [Dune Crater](https://apollojournals.org/alsj/a15/a15.trvsta4.html#1463916)
  questions the proposed identification of 15498. Ryder's [15498](https://curator.jsc.nasa.gov/lunar/catalogs/apollo15/part3/15498.pdf)
  supports the location but does not establish a unique transcript time.
- For 15558 compare [Station 9](https://apollojournals.org/alsj/a15/a15.sta9.html#1651027)
  and [Ryder](https://curator.jsc.nasa.gov/lunar/catalogs/apollo15/part3/15558.pdf)
  with [SP-289, p. 5-70](https://www.lpi.usra.edu/lunar/documents/NASA%20SP%20289.pdf).
  [Ryder's entry for 15565](https://curator.jsc.nasa.gov/lunar/catalogs/apollo15/part3/15565.pdf)
  discusses fragments mixed during transport.

## Rebuild and verify

From the processing repository with AiRT2 beside it, run

```powershell
uv run python scripts/samples/bags.py 15
uv run python scripts/samples/test_bags.py
git diff --no-index -- ../AiRT2/public/15/indexes/geoData.csv .local/samples/15/geoData.csv
```

After review, `uv run python scripts/samples/bags.py 15 --publish` writes the
local application index. To inspect a candidate refresh first, pass
`--samples PATH` for the new specimens.tsv and `--output PATH` for a staged
geoData.csv. A separate transcript is accepted with `--transcript PATH`.

The generator checks every specimen assignment and the exact case, GET and
speaker of each phrase. It sums the original masses of the listed IDs,
including separately cataloged residue. Each new mission supplies its own
events.tsv and specimens.tsv and, if needed, bag_corrections.tsv. A changed
bag, new ID, or ambiguous phrase needs editorial review before publication.
