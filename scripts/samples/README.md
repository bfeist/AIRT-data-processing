# Apollo 17 sample and paper refresh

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

## Review and apply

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
