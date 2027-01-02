# Apollo 16 trajectory and space photography sources

The [Apollo Image Archive](https://apollo.im-ldi.com/EPHEMERIS/) ties CSM state vectors
to exposures. Its [SPICE directory](https://apollo.im-ldi.com/EPHEMERIS/kernels/AS16/)
includes camera geometry and pointing. The [SPK listing](https://apollo.im-ldi.com/EPHEMERIS/kernels/AS16/spk/)
contains `AS16-M_v01.bsp` and `AS16-P_v01.bsp`. Compare them with the
[metric CSV](https://apollo.im-ldi.com/data/metric/AS16/state_vectors/AS16_Metric_SV.csv)
and [panoramic CSV](https://apollo.im-ldi.com/data/pancam/AS16/state_vectors/AS16_Pancam_SV.csv).
These are source listings. Binary intervals and CSV contents still need checking.

## Camera positions and pointing

Ernie Wright (note supplied by the project owner) credits Mark Robinson, LRO Camera PI,
with producing these photo-based kernels in 2012. The archive describes the paper records,
microfilm, OCR and manual corrections. Its directory dates are file timestamps.
Wright recommends these data as a starting point for geolocation. Accuracy remains unmeasured.

Pair the mapping (metric) M and panoramic P SPKs with their respective
[orientation files](https://apollo.im-ldi.com/EPHEMERIS/kernels/AS16/ck/), `AS16-M_v01.bc` and `AS16-P_v01.bc`.
The [frame kernel](https://apollo.im-ldi.com/EPHEMERIS/kernels/AS16/fk/apollo16.0001.tf)
diagram shows both cameras fixed to a platform. Its data section instead defines metric
frame `-916240` as CK-based and panoramic frame `-916230` as fixed to spacecraft
frame `-916000`. Inspect the actual CK object IDs and clock conversion for `-916`
before using the [instrument geometry](https://apollo.im-ldi.com/EPHEMERIS/kernels/AS16/ik/) on the examples below.

Wright reports linear SPK interpolation and suspects missing nightside samples.
Both need binary checks. Compare segment type, degree and actual sample epochs with
the exposure tables. Flag long gaps even when the kernel returns a position.
Check local illumination separately from near-side or far-side location.

Use these gallery entries to test the [frame and time matches](../../../docs/mission_exports.md#orbital-data-and-space-photography).
Times and altitudes below follow the archive labels.

| Frame | Revolution | Start as listed | Altitude |
| --- | --- | --- | --- |
| [AS16-M-1372](https://data.lroc.im-ldi.com/apollo/view?camera=M&image_name=AS16-M-1372) | 37 | 1972-04-22T19:38:06 | 118.48 km |
| [AS16-P-5000](https://data.lroc.im-ldi.com/apollo/view?camera=P&image_name=AS16-P-5000) | 47 | 1972-04-23T14:59:05 | 108.11 km |

## Vehicle and scan checks

[JPL's a16_subsat_ssd_lp150q.bsp](https://naif.jpl.nasa.gov/pub/naif/APOLLO/kernels/spk/a16_subsat_ssd_lp150q.cmt)
follows the subsatellite, target `-916300`, relative to the Moon in J2000.
Keep it separate from the crew vehicles. Look for CSM states in the camera records.

Compared case-sensitive JPEG names under `N:/Projects/Apollo/media.apolloinrealtime.org/A16/images/`.
The two sizes refer to the same frames.

| Folder | Thumbnail IDs | Browse IDs | Difference |
| --- | --- | --- | --- |
| mapping | 3,452 (0001–3452) | 3,451 | Only AS16-M-1372 lacks a browse copy |
| panoramic | 1,587 (4091–5677) | 1,587 | Identical ID sets |

The archive offers scans for AS16-M-1372. Check Messier and adjacent landmarks before
using its footprint. Two corner pairs read 0°, 0°. The [gallery](https://data.lroc.im-ldi.com/apollo/browse?camera=M&mission=16&per_page=3480)
also lists [3453](https://data.lroc.im-ldi.com/apollo/view?camera=M&image_name=AS16-M-3453)
through [3480](https://data.lroc.im-ldi.com/apollo/view?camera=M&image_name=AS16-M-3480).
All 28 individual records mark the frames as having no imagery. Preserve the IDs in the
comparison. A count of 3,480 does not imply 3,480 usable positions.

## Crew photographs

The [AFJ index](https://apollojournals.org/afj/ap16fj/a16-photoindex.html) includes groups
absent from the [Flickr inventory](flight_photos.tsv). The existing audit covers the files on hand.

- [124](https://apollojournals.org/afj/ap16fj/photos/124-ss.html) includes lunar orbit.
  [131](https://apollojournals.org/afj/ap16fj/photos/131-oo.html) includes UV images of Earth.
- [125](https://apollojournals.org/afj/ap16fj/photos/125.html) lists 19926–19932 and a chart.
  Its heading ends at 20026, which conflicts with the individual entries. Check each ID.
- [127](https://apollojournals.org/afj/ap16fj/photos/127.html) and
  [129](https://apollojournals.org/afj/ap16fj/photos/129.html) include dark frames.
  Check the 35 mm scans separately and preserve the original credits.
