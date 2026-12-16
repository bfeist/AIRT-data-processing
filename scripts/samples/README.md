# Lunar sample refresh

## Apollo 15 and later mission imports

From this checkout with AiRT2 alongside it, run a fresh lookup with

```powershell
uv run python scripts/samples/refresh.py 15
```

The command prints a run name. A new name fetches current values from the
[NASA Lunar API](https://curator.jsc.nasa.gov/lunar/api/index.cfm), checks
mission search membership, reads specimen pages and verifies the PDF and first
thumbnail URLs. It rebuilds the timed collections against the actual AiRT2
transcript, then retrieves NASA reference workbooks and searches ADS when
`ADS_API_TOKEN` is in the environment or ignored root `.env`. Without a token,
the bibliography still includes NASA, previous publications and explicit sample
mentions in archived Apollo 11 and 17 ADS abstracts. Check `live_ads_rows` in
`publications.tsv`. A pending query has no live result yet. Zero means a
successful query returned no papers. No token or abstract belongs in the output.

Review `.local/samples/15/catalog/<run>/sample_changes.json`, the staged
`catalog/` and `indexes/` directories beside it and the bibliography under
`.local/samples/15/papers/<run>/`. For example, use the original run name below
to replay the December snapshot on the machine with its source cache.

```powershell
uv run python scripts/samples/refresh.py 15 --run 20261216 --offline
uv run python scripts/samples/refresh.py 15 --run 20261216 --offline --publish
```

Use the new run name when applying a refresh. Omit `--offline` to resume
missing requests, including the live ADS searches after configuring a token.
Reusing a name reuses downloaded responses. `--publish` writes changed
files only to `MISSION_DATA/15/catalog/samples/` and the local AiRT2
`public/15/indexes/`. No deployment is involved. A second offline pass
should report zero changes. Verify the app with `npm run check`,
`npm run build` and `npx playwright test geosamples15.spec.ts geosamples.spec.ts`.

The [curation evidence](../../MISSION_DATA/15/catalog/samples/curation.md)
explains how an API entry can have photographs without a usable specimen
page. The [timing guide](../../MISSION_DATA/15/catalog/samples/timing.md)
explains the bag crosswalk, one transcript phrase per call, activity-only
jumps and untimed returns. `guide.json` supplies station order, search aliases
and display notes for disputed catalog values. Keep source labels and
editorial decisions separate.

### Starting another mission

The catalog and paper commands accept 11, 12, 14, 15, 16 and 17.
For a new mission, stage its catalog first. For example,

```powershell
uv run --script scripts/samples/refresh_catalog.py 16 --run .local/samples/16/catalog/first --check-links
uv run --script scripts/samples/refresh_papers.py 16 --run .local/samples/16/papers/first --specimens .local/samples/16/catalog/first/catalog/specimens.tsv
```

Use that mission's field notes and transcripts to create `events.tsv`
and `guide.json` in its own catalog directory before the combined refresh.
Supply `document_overrides.tsv` and `bag_corrections.tsv` only for reviewed
exceptions. The generator stops on missing IDs, duplicate assignments,
unexpected bag numbers or ambiguous transcript matches. Review any new
container conventions and document paths against that mission's sources.
Enable `samples: "traverse"` and `sampleMetadata: true` when the mission is
available in AiRT2. Apollo 17 retains its existing editorial indexes and
dedicated refresh below.

## Apollo 17 sample and paper refresh

Run from the processing repository with AiRT2 beside it. Use `--indexes PATH`
to select another local Apollo 17 indexes directory. The script uses inline
uv dependencies, so the audio pipeline environment stays unchanged.

```powershell
uv run --script scripts/samples/refresh_apollo17.py
```

The command prints a new run directory under `.local/samples/17/`. It
downloads NASA's [Lunar Sample and Photo Catalog](https://curator.jsc.nasa.gov/lunar/samplecatalog/)
mission results, checks each specimen page for photo IDs and references,
and retrieves [NASA reference workbooks](https://curator.jsc.nasa.gov/lunar/references/)
where available. The local cache holds the source responses. Start a new run
to check for changes. Resume an interrupted download with `--run` and its path.

For a live [ADS](https://ui.adsabs.harvard.edu/) search, set `ADS_API_TOKEN`
in the environment or the repository's ignored `.env` before running. The
script queries abstracts by sample number with the Apollo keyword. Without a
token it still merges archived ADS records, cached searches and the existing
bibliography. A failed authenticated search stops the run. Resume with a valid
token or use `--offline` to process completed NASA downloads without further
requests. Never commit credentials or the response cache.

### Review and apply

Review `changes.json` in the run directory. Compare the files under its
`indexes/` with `../AiRT2/public/17/indexes/`. For example, replace the
run directory below with the printed value.

```powershell
$run = '.local/samples/17/20261213T120000Z'
Get-Content "$run/changes.json"
git diff --no-index -- ../AiRT2/public/17/indexes/paperData.csv "$run/indexes/paperData.csv"
uv run --script scripts/samples/refresh_apollo17.py --run $run --offline --publish
```

`--publish` updates only changed files in the local checkout. It does not
deploy. Rerunning against the same inputs should yield an empty change list.

- `geoSampleInventory.csv` contains sample number, site, material and subtype,
  mass in grams, and first photo ID. The union includes mission-only numbers
  with empty catalog fields and NASA-only numbers without synthetic bag times.
- `geosampledetails/<number>.csv` keeps prior photo IDs and adds new ones.
- `paperData.csv` keeps the app's pipe-delimited format. Each publication
  links to all matching sample IDs, separated by semicolons. Published rows
  are retained. Incoming references match by bibcode or year and normalized
  title. The per-sample ADS archive is under
  `MISSION_DATA/17/Processing_Scripts/papers/ads_papers/`.
- `geoData.csv` supplies the original bags and mission times.
  `geoCompendiumData.csv` supplies the separate PDF mappings. Neither is
  rewritten. Live NASA specimen metadata remains available through the app.

Run the offline adapter tests with
`uv run --script scripts/samples/test_refresh_apollo17.py`. After applying
changes, run `npm run check`, `npm run build` and
`npx playwright test geosamples.spec.ts` in AiRT2. Review any changes to
inventory totals against the mission and NASA sources before updating tests.
