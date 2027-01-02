# Apollo 15 trajectory and orbital photography

[Restore the ignored files](#restore-the-ignored-files) · [Download original inputs](#download-original-inputs) · [Rebuild](#rebuild)

## First reconstruction

[Coverage chart](trajectory/coverage.png) · [All 74 revolutions](trajectory/revolutions.tsv) · [GET gaps](trajectory/gaps.tsv) · [Intervals by source](trajectory/intervals.tsv) · [Camera audit](trajectory/frames.tsv)

The command module has usable position intervals on **72 of 74 indexed revolutions**.
The start of each strip comes from [orbitData.csv](../indexes/orbitData.csv).
The intermediate starts are approximate. A complete strip measures time coverage only.
Different solutions disagree by kilometres even where both are continuous.

| Inputs | Full | Partial | Empty | Hours out of 145.283 | Time covered |
| --- | ---: | ---: | ---: | ---: | ---: |
| JPL | 29 | 3 | 42 | 61.00 | 42.0% |
| Cameras alone | 0 | 19 | 55 | 13.98 | 9.6% |
| JPL and cameras | 29 | 14 | 31 | 69.72 | 48.0% |
| Including provisional gamma-ray spectrometer positions | 36 | 36 | 2 | 120.58 | 83.0% |

The camera tables contain spacecraft solutions associated with exposures. The timing
association does not establish that the photographs alone determined the orbit.
JPL ends on revolution 34, well before rendezvous. Camera passes add 8.72 hours
outside JPL. The spectrometer adds another 50.86 hours. The three sources together
leave 51 gaps totaling 24.70 hours. These include the entire revolutions **45 and 47**,
the plane change in 45, all but 9.75 seconds of 48 and the shaping burn in 73.
Revolution 13 still lacks GET 102:26:00.493 through 102:56:00.493. The last
positions stop at 223:02:09.750. The [gap file](trajectory/gaps.tsv) gives both
source combinations. Do not add those two lists.

[Lunar states](trajectory/lunar.tsv) are Moon-centred J2000 km and km/s at up to
30-second spacing, with both endpoints of each source arc. Group by source and
arc before drawing lines. Overlaps remain separate. There is no interpolation
between arcs, no forced source switch and no inferred Falcon path. After the
100:39:16.2 separation these samples follow Endeavour. The LM's descent, surface
stay and ascent require separate records. Individual GRS velocities interpolated
between rounded epochs are particularly sensitive to clock quantization.

## Sources and clocks

[Mission downloads](trajectory/sources.tsv) are beside their manifest.
[Large files](trajectory/archive.tsv) are in
`N:/Projects/Apollo/Mission Data/Apollo 15/Processing records/Trajectory/`.
[Preview files](trajectory/previews.tsv) are in its `previews/` directory.
The manifests record URLs, bytes and SHA-256. The 49 SPDF tar files also matched
the published SHA1SUM lists. The two X-ray archives await independent decoding.

Use [NASA SP-4029](https://www.nasa.gov/wp-content/uploads/2023/04/sp-4029.pdf#page=214),
Apollo 15 range zero, 1971-07-26 13:34:00 UTC. Elapsed times for the kernels
are differences from the corresponding CSPICE ET using naif0012.tls. Original
ET and UTC remain in the binaries and CSVs. Pre-1972 UTC is conventional in
[SPICE](https://naif.jpl.nasa.gov/pub/naif/toolkit_docs/C/cspice/utc2et_c.html).
The printed onboard times can differ by about 0.8 seconds, e.g. M-1000 at
130:21:34.922 by UTC versus 130:21:34.127 in the table. Milliseconds in the
audit preserve arithmetic precision. They do not certify historical clock accuracy.
M-1429 is labeled 35 but falls in indexed 34. Retain both fields.

### JPL and cameras

The [JPL SPK](https://naif.jpl.nasa.gov/pub/naif/APOLLO/kernels/spk/apollo15-1.bsp)
has seven type 1 segments, target −915 relative to 301 in J2000. Their union in
GET is 083:26:00.490–102:26:00.493 and 102:56:00.493–144:56:00.497.
CSPICE selects the segment in overlap. The [Apollo Image Archive](https://apollo.im-ldi.com/EPHEMERIS/)
[SPKs](https://apollo.im-ldi.com/EPHEMERIS/kernels/AS15/spk/) are both type 9,
degree 1, same bodies in B1950. Positions and velocities are km and km/s.
The [mapping CSV](https://apollo.im-ldi.com/data/metric/AS15/state_vectors/AS15_Metric_SV.csv)
has 2,072 epochs and the [panoramic CSV](https://apollo.im-ldi.com/data/pancam/AS15/state_vectors/AS15_Pancam_SV.csv)
has 1,357. All 2,072 and 1,355 nonzero inertial states respectively match SPK
epochs to 1 ms. Linear interpolation would span gaps up to 76,358 and 84,950 seconds.

Use the CSV states once, rotated to J2000. Accept adjacent pairs within the same
camera up to 60 s apart, with radii 1,750–1,900 km, speeds within 0.06 km/s
of 1.63 and displacement within 0.5 km of mean endpoint velocity times elapsed
time. These are pilot screens chosen for the sample cadence, including occasional
missing frames. Use cubic Hermite interpolation only inside those links.
[frames.tsv](trajectory/frames.tsv) identifies 3,280 passing links, 102 suspect
links and 45 long gaps. 2,025 M and 1,344 P rows participate. Only 11 M and
5 P used positions have the subspacecraft point on the night hemisphere from
the DE440s Sun direction. This test is distinct from Earth visibility and
illumination at the camera footprint. Median separation from JPL at overlapping
accepted epochs is 5.17 km for 785 M and 4.89 km for 584 P epochs.

- P-9479 has a sub-surface SPK radius. Its kernel Z equals X velocity numerically.
  The CSV Z of 935.558 km passes the local check. The original kernel is unchanged.
- P-9738 has a missing-page notice on panoramic scan PDF page 2897. P-0128 has a
  distorted inertial row and readable selenographic data on page 4458. Neither
  contributes an inertial knot. M-0476 on metric PDF page 691 illustrates a
  20 km discrepancy in the CSV Z component. Keep the suspect links out pending review.
- P-9738 can still be previewed using adjacent P-9737 and P-9739 positions
  and headings with its surviving look direction. M-2538 has conflicting clocks
  and a poor match. Its nadir-based preview is especially uncertain.

### Gamma-ray spectrometer

[Adamo's return study, p. 6](https://www.aiaahouston.org/Horizons/A15postTEIreconstructionR1.pdf#page=6)
led to the [NASA SPDF merge tapes](https://spdf.gsfc.nasa.gov/pub/data/apollo/apollo15_csm/gamma-ray_spectrometer/gamma-ray_spectrometer_merge_data/).
The [47-tape audit](trajectory/grs_tapes.tsv) is in delivery order.
Use the decoded time, since filenames can disagree. The working interpretation
uses two-byte big-endian block lengths, 192-byte headers, six six-bit bytes
per IBM 36-bit float, sign, excess-128 exponent and 27 fraction bits. Word 1
counts seconds from January 1. Subtract 17,847,240 for GET. Headers end in one
invalid time per tape. Skip the one-byte block in DD019721 at offset 2239676.
DD019702 repeats 3,200 epochs. Require identical first 19 words before deduplication.
Sort by time to obtain 144,130 distinct valid epochs.

Use words 14–19 in feet and ft/s relative to the Moon before TEI. After TEI
use words 3–5 in feet relative to Earth. Both assume B1972 mean axes precessed
to J2000. Check the field definitions and frame against the original format
documentation before adoption. Near GET 200:38 the positions reverse for one
minute, then run 120 s late until accelerated motion near 202:33. In a derived
copy retain raw GET through 722278.5 s, shift [722399,729177) s earlier by
120 s and resume unshifted at 729240.75 s. This trims duplicated time and
leaves both transitions open. Median separations against M and P in the shifted
section decrease from 194.04 and 193.80 km to 0.63 and 0.67 km. Epochs in each
comparison depend on overlap. Cross-check the shift independently.

Require adjacent samples within 60 s, inferred motion closure below 1 km and
radius agreement with word 5 within 2 km. The combined clock and position
screen gives median separations of 4.36 km against JPL, 0.67 km against M
and 0.64 km against P. Similar historical solutions may share inputs.

## Outbound and return coasts

[Coast states](trajectory/coasts.tsv) give Earth-centred J2000 spacecraft position,
velocity and Moon position every 120 s plus endpoints, in km and km/s.
[Event inputs](trajectory/events.tsv) combine [SP-4029, PDF pages 212–213](https://www.nasa.gov/wp-content/uploads/2023/04/sp-4029.pdf#page=212),
the Translunar Injection table on PDF p. 301 and Earth Entry on p. 315 with
[mission report tables 3-III through 3-V](https://ntrs.nasa.gov/api/citations/19720021182/downloads/19720021182.pdf#page=19).
Use SP-4029 for overlapping facts. The mission report supplies geographic
positions and the SIM door check. TLI uses 24.8341° geocentric direction
and 24.9700° geodetic latitude for radius. The report scan is preserved on N
under Transcripts/original_docs/19720021182.pdf.

Five free-flight solutions cover GET 002:56:03.61 to 078:31:46.70 and
223:51:06.74 to 294:58:54.70, split at the three midcourse corrections.
Start the outbound fit at the published injection state ten seconds after
S-IVB cutoff. The return starts after TEI. Do not connect different
`from_event` values through burns. These are model estimates. They omit small
impulses, thrust integration, lunar gravity harmonics, and pre-TLI and
atmospheric flight. Approximate UT1 with UTC, rotate geodetic Earth coordinates
with GMST and precession, and use IAU_MOON with a 1,737.53 km reference radius
for historical lunar event states. Differentially correct initial velocity to
meet each terminal position with Earth gravity including J2 and Sun and Moon
third-body acceleration from DE440s. See also [Adamo on the lunar approach](https://www.aiaahouston.org/Horizons/ApolloMaxH.pdf#page=8).

[Withheld events](trajectory/events_check.tsv) differ by 36 km at S-IVB
separation, **848 km at docking**, 91 km at ejection, 18 km at SIM door release
and 27 km at SM separation. Check the report's 12.22° N docking latitude
against postflight tracking before refining the first arc. Fitted endpoints
cannot validate the interior. [GRS comparisons](trajectory/coast_grs.tsv)
give median differences of 10.55 km for 2,485 approach positions (GET 075:06–077:23)
and 139 km for 40,557 return positions (GET 224:46–288:00 with gaps). The
maximum return difference is 202.5 km. Neither coast is a verified ephemeris.

## Orbital photo viewer

Open `Orbital photos/Apollo 15.html` under the N archive in Chrome with WebGL 2.
Keep the sibling images folder. Search M-1000 or P-0008, change revolution,
step with the arrow keys, drag, zoom and hold Space to compare the surface.
Track joins nearby exposure positions only. Scan shows the unprojected preview.
This is a local research mode. No AiRT2 app or public media changes.

[Overlay records](trajectory/overlays.json) cover the 3,429 table frames.
1,932 pass the automated terrain screen (1,246 mapping and 686 panoramic).
The other 1,497 have tentative projections. The 89 recovered placements carry
a separate recovery description. These display estimates do not repair the
flight series. [1,476 other preview names](trajectory/outside_tables.tsv)
come from the [mapping](https://apollo.im-ldi.com/data/metric/AS15/png/) and
[panoramic](https://apollo.im-ldi.com/data/pancam/AS15/png/) directories.
Check for blanks, calibration and other subjects before counting these as
lunar exposures. Handheld photography needs a separate camera solution.

The viewer uses the [NASA CGI Moon Kit](https://svs.gsfc.nasa.gov/4720/)
LROC colour mosaic and LOLA elevation, with a 1,737.4 km reference sphere.
Use the selenographic position, look direction and heading for the camera basis.
For missing geometry try the rotated inertial state, short bracketing estimates,
JPL, nadir or axis intercept as recorded. Project a perspective mapping frame
or approximate a 108° panoramic sweep. Correlate high-pass previews against
the 64 pixel/degree terrain shaded from the Sun at exposure UTC. Search integer
translations up to ±10 pixels on a 220 × 220 or 480 × 56 grid. The Align toggle
applies an interior peak of at least 0.35. A peak is only a screening result.
M-1000 scores 0.827 and P-0008 scores 0.861. Check independent landmarks,
scan motion, film borders and CK calibration before making accuracy claims.
The display uses coarser 8K relief and illustrative lighting. The owner reviewed
the standalone file in Chrome. The integrated viewer was checked separately.

## Space Photos in AiRT2

The right tab uses [mission settings](trajectory/viewer.json), the flight
photo master, the surface exposure IDs, [revolutions](trajectory/revolutions.tsv)
and the trajectory products above. The [exporter](../../../research/orbital_media/export_app.py)
is the Apollo 15 source reader. Other missions can provide their own reader
for the same versioned flight index. See the AiRT2 `src/README.md` contract.

After restoring and rebuilding the ignored products below, run from the
processing root with the [crew scans](flight_photos.md) staged on Britannia.

```text
uv run python research/orbital_media/disk_fit.py
uv run --with numcodecs python research/orbital_media/earth_weather.py
uv run --with spiceypy python research/orbital_media/export_app.py
uv run --with spiceypy python -m pytest -q tests/test_space_photos_export.py tests/test_trajectory15.py
```

The destination is `N:/Projects/Apollo/media.apolloinrealtime.org/A15/spacePhotos/`.
The 3,745 files include 3,429 JPEGs unpacked from the offline viewer, two
lunar maps, `earth.jpg`, 312 weather fields and `flight.json`. After verifying
the photos and lunar maps, `--index-only` stages the index, Earth and weather.
For a disposable local development copy, add
`--dest ../AiRT2/.local/spacePhotos` and set
`VITE_SPACE_PHOTOS_ROOT_15=/.local/spacePhotos` in AiRT2's ignored
`.env.development.local`. The staged and production media deployments are separate.

The mission clock drives the gold marker. The white ring identifies the selected
photo's time on the CSM path when supported. This gives context for crew images,
including shots from the LM. It does not establish their camera pose. The dashed
line shows DE440 Moon motion. The 3D view draws separate JPL, mapping, panoramic and
provisional GRS arcs in that priority order. The export checks all 51 gaps.
Eight timed crew photos predate TLI cutoff, 52 are outbound, 900 are during
lunar orbit (73 in track gaps) and 106 are on the return. The final timed
outbound stills are at 055:48:22. The [flight journal at 074:09:18](https://apollojournals.org/afj/ap15fj/09day4_lunar_encounter.html)
identifies the SIM door imagery as 16 mm DAC film. The first timed lunar
stills are at 079:22:07. Leave that interval visible.

The tab also shows 168 untimed crew photos, 159 with bounds, and separately
links 1,476 unreviewed archive previews. Three documented blanks are excluded.
Chrome checks covered desktop, tablet and phone layouts, M-1000 and P-0008,
opacity, alignment controls, same-time crew photos, a shared link, Rev 45's
gap, an archive preview and previewing a disk-fit time. No public upload.

### Spacecraft views and illumination

Follow looks along the CSM track at an angle and Frame follows from overhead.
The dashed lines join the photograph centers to the CSM position sampled at
each shutter GET. The flight solution and the camera position in the archive
can differ by kilometres. The archive pose determines projection only.
There is no need to infer stereo pairs from the film order. The trail uses up
to three earlier exposures on the same revolution with at most 60 seconds
between successive shots. The camera filter also applies to the trail.

In both views, the projected line origin, CSM and trajectory marker agreed
at all 3,427 supported shutter times in the staged index. P-9657 and M-1662
fall in gaps and have no line. This verifies internal consistency only.
Chrome checks included M-0999 at 130:21:34, M-1000 at 130:21:34.922 and
130:21:40, camera rotation through M-1001, P-0008, an outbound marker seek
to 012:56:00, the Rev 45 gap, phone and tablet controls.

The `sky` series spans −13 to 297 h GET hourly. Each row gives GET seconds,
geometric Moon-to-Sun J2000 km and the J2000 to IAU_MOON quaternion in xyzw
order. The Earth–Moon series covers −13 to 297 h at 15-minute intervals.
At the 310 hourly midpoints and 3,429 exposures, linear vector interpolation
and quaternion slerp agreed with direct SPICE to within 0.0000016° in the
Moon-fixed Sun direction and 0.00000014° in orientation. These compare
against the same kernels. The renderer uses local relief and a dim ambient
floor. It omits cast shadows.

Hovering on the main navigator keeps the live GET, camera and film strip fixed.
A cyan ring marks the CSM at the preview GET wherever tracking exists.
One exposed orbital frame from the selected collection projects directly on
the Moon with a cyan outline. Checked in Chrome around M-1000 in Follow and
Frame, including overlap and mouse leave. The green lunar markers use the
Lunar Surface landing interval, crew status and traverse coordinates. In
between EVAs the crew are shown at Falcon. A hidden walker has no individual
fix. When both are hidden during an EVA, a Rover or Falcon label gives a
reference without inferring occupants. See MAP-ALSEP-WALK and MAP-RETURN-WALKS.

### Earth and weather

The [archive](trajectory/archive.tsv) includes the NAIF terrestrial binary
kernel and the NASA July 2004 base map. Each `earthRotation` entry shares the
corresponding `sky` time and rotates J2000 into ITRF93. The shader uses the
ellipsoid normal for geographic latitude and sunlight. Earth-to-Sun is
Earth-to-Moon plus Moon-to-Sun. At all 310 midpoints the SPICE regression
checks Earth orientation within 0.000001° and sunlight direction within
0.000002°. This checks interpolation in the adopted time convention.

The ISS viewer’s GIBS cloud layers do not reach 1971. Instead the
[weather reader](../../../research/orbital_media/earth_weather.py) saves
[ERA5 total cloud cover](https://doi.org/10.24381/cds.adbb2d47) in the archive
under `era5/`. It checks time and both axes in the Google ARCO-ERA5 store.
Append `<utc_hour>.0.0` to the [array URL](https://storage.googleapis.com/gcp-public-data-arco-era5/ar/full_37-1h-0p25deg-chunk-1.zarr-v3/total_cloud_cover/)
using the [source and packed SHA-256 records](trajectory/earth_weather.tsv).
Hours 627312–627623 since 1900 cover 26 July 00 UTC through 7 August 23 UTC
1971. The first hour is GET −48,840 s. The reader averages quarter-degree
samples into half-degree cells with separable 1:2:1 weights, Greenwich in the
middle, north at the top. Each 720 × 360 field stores cloud fractions as
bytes 0–255. AiRT2 blends adjacent hours at GET. These are weather estimates,
not photographs of cloud structure. The base geography is modern. Compare
against the independent flight photos with those limitations in mind.

### Display position checks

The [AiRT2 display corrections](trajectory/camera_display.json) leave the
source CSV, [offline overlay records](trajectory/overlays.json), shutters
and trajectory unchanged. Compare the mapping CSV selenographic Y with
B1950 rotated into IAU_MOON at the same UTC. The archived nadir longitudes
169.281° and 159.210° also require positive Y. Negate only the CSV Y,
recompute `build.pose` and the center ray intersection at 1,737.4 km,
then run `build.align` on the hash-checked previews with the same LOLA
grid and SPICE Sun. The heading and camera direction are unchanged inputs.

| Frame | CSV Y km | Rotated Y km | Original score | Revised score | Grid shift |
| --- | ---: | ---: | ---: | ---: | --- |
| M-0079 | −312.412 | 312.349 | 0.0498 | 0.748 | 4, 1 |
| M-0459 | −597.786 | 597.707 | 0.0348 | 0.579 | −2, 0 |

The staged viewer now has 1,934 terrain matches and 1,495 tentative poses.
The 91 recovered placements include these two estimates. Check both page
originals. At M-1429 and M-2744, archive positions still differ from the
flight track by about 3,643 and 388 km. The latter scores 0.461 against
terrain even with that disagreement. Both may be outside the tracking
views. The panel flags the conflict and retains Scan. Resolve the clocks
and states under TRAJ-CAMERA before revising either one.

### High-resolution camera scans

The [3,429 camera previews](trajectory/previews.tsv) and
[1,476 other archive entries](trajectory/outside_tables.tsv) link to small PNGs.
The Apollo Image Archive offers larger downloads on each frame page. For
TRAJ-HIRES, match the full mission, camera and frame ID in the archive.
Two sample PNG headers checked with HTTP byte ranges returned these sizes.

| Camera and archive record | Large PNG | Pixels |
| --- | --- | --- |
| [Mapping AS15-M-1000](https://data.lroc.im-ldi.com/apollo/view?camera=M&image_name=AS15-M-1000) | [Whole frame](https://data.lroc.im-ldi.com/data/metric/AS15/png/AS15-M-1000_LRG.png) | 16,193 × 16,193 |
| [Panoramic AS15-P-0008](https://data.lroc.im-ldi.com/apollo/view?camera=P&image_name=AS15-P-0008) | [Whole sweep](https://data.lroc.im-ldi.com/data/pancam/AS15/png/AS15-P-0008_FULL_LRG.png) | 59,843 × 6,467 |

For panoramic photos, distinguish the whole sweep from the center crop and
individual raw scan tiles. Keep the preview for display and offer the larger
file on demand. Record missing links and verify each URL before publication.

### Timing from apparent diameter

[Measured limbs](trajectory/disk_fit.tsv) preserve the source hashes, controls,
residuals and scale tests. In **Fit disk**, place the circle on the outside
limb, excluding the day/night boundary. For a spherical body of radius R at
center distance D, the angular diameter is twice asin(R/D). With a centered
rectilinear lens, the disk fraction of the scan is
`2 f tan(asin(R/D)) / W`. Use the film width represented in the scan for W.
The nominal film stock width includes margins. A nearby control can constrain
f/W even when the scan crop is unknown. Changing scale tests sensitivity only.
Candidate ranges are restricted to continuous coast arcs and any catalog bounds.

The [NASA index](https://apollojournals.org/alsj/a15/a15.photidx.pdf#page=116)
lists 80 mm for 12344–47. The control scales disagree. However, 12345 and
12346 share 1,003 cloud features within a pixel with a fitted scale of 1.00016.
Group 12346 near 012:56 provisionally. The time relies on
[Paul White's orientation estimate](https://onebigmonkey.com/apollo/CATM2/A15/02/a15_day02.html).
For [13129–36](https://apollojournals.org/alsj/a15/a15.photidx.pdf#page=171)
the index lists 105 mm. With 13136 as control, the seven preceding photos
cluster near 283:31. Varying scale by 5% gives 282:35–284:35 across the group.
An 80 mm alternative moves the group to around 287:23–287:32. The individual
estimates reverse film order. Keep the existing bounds and check the lens,
orientation and duty timeline independently before retiming.

## Restore the ignored files

Britannia holds a copy of the ten files excluded from the Git catalog. Both
paths below point to the same folder on the same server.

```text
N:\Projects\Apollo\Mission Data\Apollo 15\Processing records\Trajectory\Catalog files
\\192.168.0.6\Misc\Projects\Apollo\Mission Data\Apollo 15\Processing records\Trajectory\Catalog files
```

From the repository root, run the following to recover the catalog in a fresh checkout.

```text
uv run python scripts/restore_trajectory15.py
uv run python -m pytest -q tests/test_trajectory15.py
```

The [restore script](../../../scripts/restore_trajectory15.py) copies missing files
into `MISSION_DATA/15/catalog/trajectory/`. It verifies all ten against the byte
counts and SHA-256 values kept in Git. It stops on a mismatch and leaves existing
files untouched. Preserve any differing edition before moving it aside and retrying.

| What the folder contains | Verification record |
| --- | --- |
| JPL orbit kernel, two camera position kernels, two pointing kernels and two state-vector CSVs | [sources.tsv](trajectory/sources.tsv) also lists four small files kept in Git |
| Generated lunar and coast states plus the orbital photo placements | [generated.tsv](trajectory/generated.tsv) records the archived versions of `lunar.tsv`, `coasts.tsv` and `overlays.json` |

The parent `Trajectory` folder holds the scan PDFs, spectrometer tapes, DE440s
and Moon maps. Its `previews` folder contains the camera PNGs. Open
`Orbital photos/Apollo 15.html` beside its `images` folder for the existing viewer.
These larger assets stay on Britannia during a normal catalog restore.

If the drive letter is unavailable, set the archive root for this PowerShell
session before running the commands. Use the parent of `Catalog files`.

```powershell
$env:AIRT15_TRAJECTORY_ARCHIVE = '\\192.168.0.6\Misc\Projects\Apollo\Mission Data\Apollo 15\Processing records\Trajectory'
```

## Download original inputs

If Britannia is unavailable, use the source URLs and hashes in
[sources.tsv](trajectory/sources.tsv), [archive.tsv](trajectory/archive.tsv)
and [previews.tsv](trajectory/previews.tsv). Choose one download scope.
For example, these commands use a separate archive under the current user's
home directory and retrieve the inputs for the full rebuild.

```powershell
$env:AIRT15_TRAJECTORY_ARCHIVE = Join-Path $HOME 'Apollo 15 Trajectory'
uv run python scripts/restore_trajectory15.py --download all
```

| Scope | What is retrieved |
| --- | --- |
| `--download sources` | Only the seven original kernel and CSV files missing from Git |
| `--download flight` | Those seven plus DE440s and 47 gamma-ray tapes for the trajectory calculation, about 550 MB total |
| `--download all` | The seven originals, all 58 archive inputs and 3,429 previews, about 7 GB before viewer generation. The separate weather reader restores the ERA5 fields. |

Rerun the same download command after an interrupted transfer. Completed files
are checked and reused. Public sources supply the inputs. To recreate the three
generated files, follow the rebuild steps. For the exact archived versions use
the Britannia restore above.

## Rebuild

Keep the same archive root in the current session. Run the first two commands
for a flight-only rebuild. The third command also requires the maps and previews
and writes the viewer under `Orbital photos`. Rebuilding replaces the corresponding
local outputs. Run the tests after the rebuild.

```text
uv run --with spiceypy --with pyerfa python scripts/trajectory15.py
uv run python research/orbital_media/coverage.py
uv run --with spiceypy python research/orbital_media/build.py --frames --maps
uv run python -m pytest -q tests/test_trajectory15.py
```

## Camera positions and pointing

Ernie Wright (note supplied by the project owner) credits Mark Robinson, LRO Camera PI,
with producing these photo-based kernels in 2012. The archive describes the paper records,
microfilm, OCR and manual corrections. Its directory dates are file timestamps.
Wright recommends these data as a starting point for geolocation. Accuracy remains unmeasured.

Pair the mapping (metric) M and panoramic P SPKs with their respective
[orientation files](https://apollo.im-ldi.com/EPHEMERIS/kernels/AS15/ck/), `AS15-M_v01.bc` and `AS15-P_v01.bc`.
The [frame kernel](https://apollo.im-ldi.com/EPHEMERIS/kernels/AS15/fk/apollo15.0001.tf)
diagram shows both cameras fixed to a platform. Its data section instead defines metric
frame `-915240` as CK-based and panoramic frame `-915230` as fixed to spacecraft
frame `-915000`. The CK files contain eight and three type 3 segments for these two IDs respectively, relative to 1400015. Check the clock conversion for `-915`
before using the [instrument geometry](https://apollo.im-ldi.com/EPHEMERIS/kernels/AS15/ik/) on the examples below.

Wright’s warning about linear interpolation was confirmed in the binaries.

Use these gallery entries to test the [frame and time matches](../../../docs/mission_exports.md#orbital-data-and-space-photography).
Times and altitudes below follow the archive labels.

| Frame | Revolution | Start as listed | Altitude |
| --- | --- | --- | --- |
| [AS15-M-1000](https://data.lroc.im-ldi.com/apollo/view?camera=M&image_name=AS15-M-1000) | 27 | 1971-07-31T23:55:34 | 100.99 km |
| [AS15-P-0008](https://data.lroc.im-ldi.com/apollo/view?camera=P&image_name=AS15-P-0008) | 63 | 1971-08-03T22:14:49 | 118.91 km |

## Command module coverage

The [JPL comments for apollo15-1.bsp](https://naif.jpl.nasa.gov/pub/naif/APOLLO/kernels/spk/apollo15-1.cmt)
identify target `-915` and frame J2000. The summary gives two intervals in **ET**.

| Start | End |
| --- | --- |
| 1971-07-30 01:00:41.673 | 1971-07-30 20:00:41.675 |
| 1971-07-30 20:30:41.675 | 1971-08-01 14:30:41.680 |

Together these intervals span about 61 hours of the 145 h 17 min from insertion to TEI.
They overlap **32 of 74** [indexed revolutions](../indexes/orbitData.csv), 3–34.
They cover 29 in full, 4–12 and 14–33. Revolutions 3 and 34 have partial coverage
and the gap falls in 13. This supports Wright’s estimate of less than half the orbits.

The 1996 JPL comments attribute the solution to Alex Konopliv’s lunar gravity work.
He expected little change from the panoramic photo estimates. Compare residuals at
common epochs against independent landmarks before favoring either solution.
Wright suggests Clementine data may have contributed and points to GRAIL for later
gravity models. The comments do not establish that lineage or quantify the error.

The two camera example epochs agree with the indexed revolutions. Check the frame listings against `ap15_sim_index.pdf` on N.

## Crew photographs

### Robinson timing cross-check

The [archive](https://apollo.im-ldi.com/EPHEMERIS/) ties each state to a
mapping or panoramic frame. Both SPKs identify Mark Robinson as producer.
Comparing the full `image_name` in the two state tables with `photo_id` in
[A15_photos.csv](../A15_photos.csv) gave **zero shared IDs** across 3,429
camera records and 2,390 crew records. All 2,219 existing crew estimates
match the corresponding GET in AiRT2's `photoData.csv`. The
[surface traverse times](../A15_photos.md#lroc-surface-timing-15-december-2026)
are separate evidence.

The [frame audit](trajectory/frames.tsv), overlays and staged `flight.json`
preserve every camera UTC and its GET from range zero. All 2,072 metric and
1,355 panoramic SPK epochs match the associated CSV UTC converted with
CSPICE. P-9738 and P-0128 have CSV times but no SPK knot. Agreement within
this archive does not independently confirm the clock. For example, P-9561's
CTE reads 4-21:47:41.676 while its UTC gives GET 141:59:44.491.

Of 1,066 timed crew photos from space, 413 at 28 distinct GETs fall inside
accepted [camera intervals](trajectory/intervals.tsv). Exclude surface IDs
using `spatial_media/exposures.tsv` and count the union of metric and panoramic
intervals. This only places the CSM at an estimated time. For example, 55
photos share 215:00:39, including AS15-92-12452 (La Hire C) and AS15-93-12612
(Aristarchus). Use the crater patterns, lens, film sequence, illumination and
vehicle track to test each exposure independently. Keep alternate passes and
time bounds when multiple solutions fit. See TRAJ-CRATERS.

### Newcomb and the first lunar photographs

AS15-91-12351 through 12360 share **079:22:07** in the crew catalog. All ten
are estimates with empty time bounds. The [flight journal](https://apollojournals.org/afj/ap15fj/10a-day4_lunar_orbit1-2.html#0792207)
places them after Scott's radio call at that time. It identifies a 250 mm
Hasselblad lens, Newcomb in AS15-91-12353 and Kirchhoff in AS15-91-12357.
The call supplies the catalog time. It does not time an exposure.

On [revolution 1](trajectory/revolutions.tsv) the only track at that GET is
the provisional gamma-ray spectrometer arc from 079:10:59 to 081:06:27.
The [JPL and camera gap](trajectory/gaps.tsv) lasts until 083:26:00.490.
Test Newcomb and neighboring crater positions and apparent sizes against
candidate viewing directions along the arc. Check the sequence against
Kirchhoff and film order. Include the track clock uncertainty when reporting
a time range, and keep the journal estimate if the geometry is inconclusive.

### Magazine evidence

The [AFJ index](https://apollojournals.org/afj/ap15fj/a15-photoindex.html) includes both
space and surface exposures. Compare [magazine 84](https://apollojournals.org/afj/ap15fj/photos/84-mm.html)
with [the master](../A15_photos.csv). AS15-84-11350 through 11352 show Langrenus after
the surface sequence. Test the later camera ground tracks and illumination before assigning a pass.
For [magazine 95](https://apollojournals.org/afj/ap15fj/photos/95-rr.html) start with
12870–12979 and the [existing bounds](../A15_photos.md). Keep the orbital and trans-Earth
sequences separate. [Magazine 99 in the index](https://apollojournals.org/afj/ap15fj/a15-photoindex.html)
also covers Earth orbit and both coasts in UV.
