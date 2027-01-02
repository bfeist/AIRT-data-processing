# Apollo 17 trajectory and space photography sources

The [Apollo Image Archive](https://apollo.im-ldi.com/EPHEMERIS/) ties CSM state vectors
to exposures. Its [SPICE directory](https://apollo.im-ldi.com/EPHEMERIS/kernels/AS17/)
includes camera geometry and pointing. The [SPK listing](https://apollo.im-ldi.com/EPHEMERIS/kernels/AS17/spk/)
contains `AS17-M_v01.bsp` and `AS17-P_v01.bsp`. Compare them with the
[metric CSV](https://apollo.im-ldi.com/data/metric/AS17/state_vectors/AS17_Metric_SV.csv)
and [panoramic CSV](https://apollo.im-ldi.com/data/pancam/AS17/state_vectors/AS17_Pancam_SV.csv).
These are source listings. Binary intervals and CSV contents still need checking.

## Camera positions and pointing

Ernie Wright (note supplied by the project owner) credits Mark Robinson, LRO Camera PI,
with producing these photo-based kernels in 2012. The archive describes the paper records,
microfilm, OCR and manual corrections. Its directory dates are file timestamps.
Wright recommends these data as a starting point for geolocation. Accuracy remains unmeasured.

Pair the mapping (metric) M and panoramic P SPKs with their respective
[orientation files](https://apollo.im-ldi.com/EPHEMERIS/kernels/AS17/ck/), `AS17-M_v01.bc` and `AS17-P_v01.bc`.
The [frame kernel](https://apollo.im-ldi.com/EPHEMERIS/kernels/AS17/fk/apollo17.0001.tf)
diagram shows both cameras fixed to a platform. Its data section instead defines metric
frame `-917240` as CK-based and panoramic frame `-917230` as fixed to spacecraft
frame `-917000`. Inspect the actual CK object IDs and clock conversion for `-917`
before using the [instrument geometry](https://apollo.im-ldi.com/EPHEMERIS/kernels/AS17/ik/) on the examples below.

Wright reports linear SPK interpolation and suspects missing nightside samples.
Both need binary checks. Compare segment type, degree and actual sample epochs with
the exposure tables. Flag long gaps even when the kernel returns a position.
Check local illumination separately from near-side or far-side location.

Use these gallery entries to test the [frame and time matches](../../../docs/mission_exports.md#orbital-data-and-space-photography).
Times and altitudes below follow the archive labels.

| Frame | Revolution | Start as listed | Altitude |
| --- | --- | --- | --- |
| [AS17-M-1500](https://data.lroc.im-ldi.com/apollo/view?camera=M&image_name=AS17-M-1500) | 29 | 1972-12-13T03:28:07 | 110.44 km |
| [AS17-P-1596](https://data.lroc.im-ldi.com/apollo/view?camera=P&image_name=AS17-P-1596) | 1 | 1972-12-10T21:44:39 | 123.03 km |

## Coverage checks

The [JPL Apollo directory](https://naif.jpl.nasa.gov/pub/naif/APOLLO/kernels/spk/)
lists no Apollo 17 trajectory. Compare both archival camera series with the Lunar Photography
Index Maps on N. Check the metric frame against Littrow and the panoramic frame against
the region west of Galois. [AS17-M-1000](https://data.lroc.im-ldi.com/apollo/view?camera=M&image_name=AS17-M-1000)
is marked dark and has no listed start time. Check the vector table before counting that
frame as a timed observation.

## Crew photographs

Compare the [AFJ magazine list](https://apollojournals.org/afj/ap17fj/a17-photoindex.html)
with the legacy photo master and the [gallery's 70 mm and 35 mm collections](https://data.lroc.im-ldi.com/apollo/browse).
Preserve magazine and format when reconciling gaps in the journal sequence.
