# Apollo 15 website credits

Working copy for the Apollo 15 credits page. [How to maintain it](../../../docs/mission_exports.md#website-credits) · [Mission checklist](../../CHECKLIST.md#apollo-15) · [Review register](../review/issues.tsv)

**Draft** identifies material in the current local edition. **Research** covers
work being evaluated. **Lead** means the name, role or use still needs evidence.
The record links and review notes are for editors. Keep credits attached to
individual photos, passages and clips when assembling the page.

## Crew and rover positions

**Draft · Original rover maps.** Phil Stooke of the University of Western Ontario
reconstructed the drives at Hadley using orbital images, surface photographs and
crew accounts. His [2018 LPSC poster, Apollo 15 Traverse Mapping](https://www.hou.usra.edu/meetings/lpsc2018/eposter/1007.pdf)
shows how he traced the route. The [LROC team](https://lroc.im-ldi.com/images/1198)
used his annotated map for the rover tracks.

**Draft · Timed walks and drives.** [Nicole R. Gonzales](https://search.asu.edu/profile/2061121)
and the Lunar Reconnaissance Orbiter Camera (LROC) team at Arizona State
University reconstructed the [three moonwalks](https://lroc.im-ldi.com/featured_sites/apollo-15/temporal-traverse).
They digitized Stooke’s tracks, aligned them with rover parking places and
estimated travel times between known events. The crew positions are reconstructions.

Gonzales was first author of [*Pedal to the Metal*, LPSC 2022, no. 2672](https://www.hou.usra.edu/meetings/lpsc2022/pdf/2672.pdf)
with J. A. Schulte, V. Tewary, A. R. Schoonover, T. A. Roseborough,
M. R. Henriksen and M. S. Robinson. The [conference program](https://www.hou.usra.edu/meetings/lpsc2022/pdf/lpsc2022_program.htm)
lists the poster. The methods describe digitization as team work.

**Draft · Playback timing.** Apollo in Real Time aligned the tracks to mission
time and estimated Jim Irwin’s EVA 2 timing from the surviving paths, crew calls,
photos and television. See the [input files](surface/sources.json),
[rover fixes](surface/rover.tsv), [crew fixes](surface/crew.json) and
[Irwin timing decisions](surface/irwin_eva2.tsv).

**Research · Phil Stooke’s correction to Irwin’s EVA 1 walk.** In a
[28 July 2024 Mastodon post](https://mastodon.social/@PhilStooke/112862759282483283),
Stooke showed that Irwin’s footprints passed north of the crater marked C
while he carried the experiment package. The LROC walking line passes south.
His [projected photographs](https://mastodon.social/@PhilStooke/112845779928327779)
show the evidence. His [account of sharing the maps](https://mastodon.social/@PhilStooke/112856924942602994)
also helps distinguish his rover routes from LROC’s work around Falcon and the stations.

> **Editor’s check** · Credit the correction separately from the 2018 maps.
> The [comparison and measurements](surface/stooke.md) constrain the middle of the walk.
> The timed file hides Irwin from 124:22:50 until 124:31:23. The correction has
> not been applied. See `MAP-ALSEP-WALK` for the remaining endpoint and timing checks.

## Hadley terrain and imagery

**Draft · Surface map.** NASA/GSFC/Intuitive Machines. The LROC team produced
the stereo elevations and orthophotos of the [landing site](https://data.lroc.im-ldi.com/lroc/view_rdr/NAC_DTM_APOLLO15)
and [surrounding valley](https://data.lroc.im-ldi.com/lroc/view_rdr/NAC_DTM_APOLLO15_2).
See [M. R. Henriksen and colleagues on LROC stereo mapping](https://doi.org/10.1016/j.icarus.2016.05.012).

> **Image wording** · The [current LROC policy, sections 1 and 2](https://lroc.im-ldi.com/about/terms)
> gives `NASA/GSFC/Intuitive Machines` for news or educational images, or
> `NASA/GSFC/IM` in small spaces. It lists separate research citations for PDS data.
> [Our rasters](surface/sources.json) come from the PDS archive, including
> M111571816 and M1121209902. The [saved map](surface/map.json) and preview
> retain the earlier NASA/GSFC/Arizona State University wording. Preserve ASU
> as the researchers’ affiliation. See `CREDITS-LROC` for the display check.

**Research · Distant horizons.** M. K. Barker, E. Mazarico, G. A. Neumann,
M. T. Zuber, J. Haruyama and D. E. Smith combined NASA’s LOLA laser altimetry
and JAXA’s Kaguya Terrain Camera data in [SLDEM2015](https://pgda.gsfc.nasa.gov/products/54).
The [terrain comparison](spatial_media/terrain.md) also uses LROC’s Mons Hadley
model and [JAXA’s SLDEM2013](https://darts.isas.jaxa.jp/datasets/sln-l-tc-5-sldem2013-v1.0).

## Orbital photography and trajectory

**Research · Global lunar map.** Ernie Wright (USRA), visualizer, and
Noah Petro (NASA Goddard), scientist, are credited for NASA’s
[CGI Moon Kit](https://science.nasa.gov/svs/cgi-moon-kit/). Its color map
uses the ASU LROC wide-angle mosaic and its elevations come from LOLA.
The [trajectory archive](trajectory/archive.tsv) records the selected files
`lroc_color_poles_16k.tif` and `ldem_64_uint.tif`.

**Research · Positions at the time of each photograph.** Mark Robinson of
Arizona State University produced the two spacecraft position files for the
metric and panoramic cameras. Adam Licht and Mark Robinson are credited in
the camera pointing files. Jacob Danton defined the camera and spacecraft
reference frames. Ernie Wright directed the project to this material and
explained how to check its coverage.

NASA Johnson Space Center and Arizona State University created the
[Apollo Image Archive](https://apollo.im-ldi.com/). NASA’s National Space
Science Data Center scanned the microfilm records. ASU converted them into
[per-exposure state vectors](https://apollo.im-ldi.com/EPHEMERIS/) using
optical character recognition and manual review.

**Draft · Display corrections.** Apollo in Real Time corrected the sign of
one coordinate for AS15-M-0079 and AS15-M-0459 in the viewer. See the
[comparison with the archive positions and terrain](trajectory.md#display-position-checks)
and the [original mapping camera table](https://apollo.im-ldi.com/data/metric/AS15/state_vectors/AS15_Metric_SV.csv).

> **File evidence** · Both [position kernels](https://apollo.im-ldi.com/EPHEMERIS/kernels/AS15/spk/)
> (`AS15-M_v01.bsp` and `AS15-P_v01.bsp`) name Robinson in `PRODUCER_ID`
> and date the run to 25 May 2012. Both [pointing kernels](https://apollo.im-ldi.com/EPHEMERIS/kernels/AS15/ck/)
> contain producer records for Licht and Robinson. [Frame file](trajectory/apollo15.0001.tf),
> [file hashes](trajectory/sources.tsv), [preview frames](trajectory/previews.tsv)
> and [Wright’s guidance](trajectory.md#camera-positions-and-pointing).
> These positions cover individual photographic observations.

**Research · Independent orbit solution.** Alex Konopliv of NASA JPL computed
the command module orbits. Chuck Acton of JPL’s Navigation and Ancillary
Information Facility documented the [1996 SPICE file](https://naif.jpl.nasa.gov/pub/naif/APOLLO/kernels/spk/apollo15-1.cmt)
prepared for Mert Davies of RAND. See the [coverage intervals](trajectory/intervals.tsv).

**Draft · Sunlight and lunar motion.** The Space Photos viewer uses JPL’s
[DE440s ephemeris](https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/de440s.bsp)
for the positions of the Sun, Earth and Moon. R. S. Park, W. M. Folkner,
J. G. Williams and D. H. Boggs describe the [DE440 solution](https://doi.org/10.3847/1538-3881/abd414).
Nat Bachman of JPL’s Navigation and Ancillary Information Facility prepared
the [SPICE orientation file](https://naif.jpl.nasa.gov/pub/naif/generic_kernels/pck/pck00011.tpc)
used to turn the Moon with mission time. See the [clock and orientation files](trajectory/sources.tsv)
and [Apollo 15 range zero](range-zero.json).

**Earth in Space Photos.** JPL’s NAIF team supplied the
[Earth orientation kernel](https://naif.jpl.nasa.gov/pub/naif/generic_kernels/pck/earth_620120_260806.cmt).
Reto Stöckli of NASA Earth Observatory, Goddard Space Flight Center, produced
[Blue Marble Next Generation](https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/).
The [July 2004 base map](https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/base-map/)
provides the geography. Modified Copernicus Climate Change Service information
from Hans Hersbach and colleagues at ECMWF, [ERA5 hourly data on single levels](https://doi.org/10.24381/cds.adbb2d47),
provides estimated 1971 cloud cover via [Google Research’s ARCO-ERA5](https://github.com/google-research/arco-era5).
AiRT averaged the grid, quantized the fractions and interpolates between hours.
See [weather inputs and processing](trajectory.md#earth-and-weather).
Neither the European Commission nor ECMWF is responsible for use of this information.

**Research · Science tapes and coast calculations.** NASA Goddard’s
[Space Physics Data Facility](https://spdf.gsfc.nasa.gov/pub/data/apollo/apollo15_csm/)
archives the gamma-ray spectrometer and X-ray fluorescence records.
The [trajectory study](trajectory/lunar.tsv) draws positions from the
[gamma-ray tape headers](trajectory/grs_tapes.tsv). Daniel R. Adamo’s
[Apollo 15 return trajectory](https://www.aiaahouston.org/Horizons/A15postTEIreconstructionR1.pdf)
and study of maximum Apollo altitude are references for the coast calculations.
See the [archive manifest](trajectory/archive.tsv) and `TRAJ-GRS`, `TRAJ-CAMERA`,
`TRAJ-COAST` and `TRAJ-OVERLAY` before describing coverage.

**Research · Communications windows.** Javier Anderson compiled the acquisition
and loss of signal times. His 21 December 2022 delivery (UTC) includes
`aos_los_times_from_javier/A15_LOS_AOS.csv`, matching the archive name and
size of 3,085 bytes. Check planned times against actual calls under `DATA-ORBIT`
before attributing any displayed times to this table.

## Mission clock, flight plan and dashboard

**Draft · Mission timeline.** Richard W. Orloff’s [*Apollo by the Numbers*](https://ntrs.nasa.gov/citations/20010008244),
NASA SP-4029, supplies the [launch reference](range-zero.json) and event chronology (Apollo 15
timeline, pp. 204–209). Crew calls and public affairs commentary refine the
[playback markers and displayed readings](../indexes/README.md).

**Draft · Flight dynamics.** NASA’s [Apollo 15 Mission Report, table 3-III](https://ntrs.nasa.gov/citations/19720021182)
and [AS-510 flight evaluation, section 4](https://www.ibiblio.org/apollo/Documents/lvfea-AS510-Apollo15.pdf#page=47)
anchor the speed and distance display. D. A. Hilton, H. R. Henderson and
R. McKinney of NASA Langley published the [entry profile, figure 7b](https://ntrs.nasa.gov/citations/19720023246).
Apollo in Real Time estimated intermediate values and revolution boundaries.

**Draft · Flight plan.** W. David Woods and Frank O’Brien provided the Apollo
Flight Journal scan, with handwritten additions by Woods. O’Brien scanned the
Lunar Surface Journal copy. Preserve the [scan credits](../flight_plan/fp_credits.tsv)
and [page comparisons](../flight_plan/fp_witnesses.tsv).

## Transcripts and commentary

**Draft · Journal editors.** W. David Woods and Frank O’Brien edited the
[Apollo 15 Flight Journal](https://apollojournals.org/afj/ap15fj/index.html).
Eric M. Jones edited the [Apollo 15 Lunar Surface Journal](https://apollojournals.org/alsj/a15/a15.html).
Keep the journals’ copyright notices, individual contributors, source anchors
and inline links with the [13,150 commentary entries](commentary.md).

**Draft · Original records.** NASA’s technical air-to-ground, public affairs,
command module and lunar module transcripts underpin the dialogue review.
The [source manifest](../raw_manifest.tsv) also identifies the press kit,
logs, procedures, photo indexes and [Internet Archive OCR](https://archive.org/details/Apollo15).
The [additional documents](source_additions_2026-12-13.tsv) include NASA
Technical Reports Server and journal copies.

**Research · Crew debriefs.** David Scott, Alfred Worden and James Irwin
discussed the flight in NASA’s [technical debrief](https://apollojournals.org/alsj/a15/a15-techdebrief.pdf)
and [systems debriefing](https://apollojournals.org/afj/ap15fj/pdf/AS15-systems-debriefing.pdf).
Independent excerpts remain under review in [TXT-COMMENTARY](commentary.md#historical-debriefs).

## Mission Control and spacecraft audio

**Draft · Mission Control.** NASA recorded the original 30-track tapes.
John H. L. Hansen, Abhijeet Sangwan and the University of Texas at Dallas
team developed the
[parallel tape recovery system](https://utdesign.utdallas.edu/2026/08/18/behind-the-heroes-recovering-audio-from-the-apollo-moon-missions/)
with National Science Foundation support. Apollo in Real Time restored and
synchronized the recordings. The [source inventory](source_inventory.tsv),
[Hansen transfer audit](hansen_audit_2026-12-14.md) and [restoration record](../README.md)
distinguish the collections, repairs and delivered channels.

**Lead · Tape recovery and student credits.** Stephen Slater coordinated
the December 2026 handoff with Hansen. The Fearless Steps project provided
[transcripts](hansen_transcripts_2026-12-14.tsv) as well as audio.
Credit the students and staff who operated the SoundScriber and processed
the transfers by name once their roles are confirmed. The [label dates](digitization.tsv)
span multiple recording sessions. The public account of the earlier recovery
project does not identify the operators for these Apollo 15 reels.
See `CREDITS-UTD` for the digitization feature and supporting photographs.

**Draft · Mission Control transcripts.** Apollo in Real Time used
[Distil-Whisper](https://huggingface.co/distil-whisper/distil-large-v3.5)
for speech recognition and aligned the words to the recordings. AiRT2’s
`MocrvizAbout.tsx` describes this step and displays tape, box and track
sheet photographs. Keep the Hansen transcript delivery distinct from the
transcripts generated for playback.

**Draft · Air-to-ground and public affairs.** NASA’s mission audio survives
in [Internet Archive reels](https://archive.org/details/601-AAA_Apollo15_Mission_Audio.wav)
and U.S. National Archives and Records Administration transfers, including
GOSS network recordings. See the [reel index](../sg_reels.tsv),
[NARA identifiers and overlaps](nara_overlap.tsv) and [playback edits](sg_web/manifest.json).
The final combined retiming remains on hold under `SG-NARA-RETIME`.

## Photographs and mission artwork

**Draft · Flight photographs.** NASA and the Apollo 15 crew. The
[flight scan inventory](flight_photos.md) records the Flickr originals.
Credit Kipp Teague’s [Project Apollo Archive](https://www.flickr.com/photos/projectapolloarchive/albums)
for the archive collection and opening photograph.
Preserve NASA on each of the [2,390 flight frames](../A15_photos.csv).
The [journal photo index](https://apollojournals.org/afj/ap15fj/a15-photoindex.html),
LROC and the [mission photo review](../A15_photos.md) inform timing and captions.

**Draft · Crew, launch and recovery.** NASA, NASA Kennedy Space Center and
the [Surface Journal image library](https://apollojournals.org/alsj/a15/images15.html#Support).
J. L. Pickering contributed research and scans. Ed Hengeveld, Kipp Teague and
Ulli Lotzmann contributed scans. One scan is courtesy of Connie Moore, NASA
Headquarters. Use the exact credit on each of the [71 images](supporting_photos.tsv),
including joint credits.

**Draft · Opening artwork.** NASA photograph AS15-88-11866 via Project Apollo
Archive and the [NASA mission insignia](https://commons.wikimedia.org/wiki/File:Apollo_15-insignia.png).
These are the existing Apollo 15 credits in AiRT2’s `MissionAboutContent.tsx`.

## Television, broadcasts and film

**Draft · Moving images.** NASA mission footage from Spacecraft Films’
[*Apollo 15 – Man Must Explore* DVD set](video/PROGRESS.md) and
[BBC television coverage](video/BBC.md). The [local cut list](video/web.tsv)
contains 163 DVD cuts and 131 BBC cuts. Keep simulation labels and check
the selection against the edition shown. Collection credits do not establish
permission to publish footage.

**Lead · Other film and television.** NASA Johnson Space Center
[restoration transfers](video/jsc_durations.tsv), FR masters, Master 5 and
Stephen Slater’s synchronized material need individual cut matches.
See `VID-5` and `DATA-FILM`. Do not assign Slater’s credit to an unidentified transfer.

## Lunar samples and geology

**Draft · Specimens and photographs.** NASA Johnson Space Center’s lunar
curation team maintains the [sample inventory](https://curator.jsc.nasa.gov/lunar/api/index.cfm)
and [Lunar Sample and Photo Catalog](https://curator.jsc.nasa.gov/lunar/samplecatalog/).
The [curation audit](samples/curation.md) covers all 480 records and links
photos to their individual NASA pages.

**Draft · Sample histories and identification.** Graham Ryder’s
[*Catalog of Apollo 15 Rocks*](https://apollojournals.org/alsj/a15/a15sampcat.html)
and Charles Meyer’s [*Lunar Sample Compendium*](https://curator.jsc.nasa.gov/lunar/lsc/index.cfm)
document the specimens. N. G. Bailey and G. E. Ulrich of the USGS indexed
the [geology transcript](https://apollojournals.org/alsj/a15/Apollo15VoiceTranscript-Geology.pdf).
NASA’s [sample information catalog](https://apollojournals.org/alsj/a15/A15_LUNAR_SAMPLE_INFO_CAT.pdf)
and [Preliminary Science Report](https://www.lpi.usra.edu/lunar/documents/NASA%20SP%20289.pdf)
support the [bag and collection time review](samples/timing.md).

**Draft · Research literature.** [NASA’s lunar references](https://curator.jsc.nasa.gov/lunar/references/)
and archived [NASA Astrophysics Data System](https://ui.adsabs.harvard.edu/)
records supply the [publication matches](samples/publications.tsv).
Retain each paper’s own authors and link. The live refresh remains open under `SAMPLE-ADS`.
