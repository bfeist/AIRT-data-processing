# Apollo 15 mission indexes

The [commentary export](../catalog/commentary.md#airt2-journal-edition) supplies
`commentaryData.csv` for the shared Commentary panel. The static index exporter
copies the reviewed edition unchanged. Multiple comments can share a GET.

Edit TOCData.csv here. The airt15 indexes exporter copies it to
AiRT2/public/15/indexes/TOCData.csv. Each row holds a signed GET identifier,
a level (1 for a main event or 2 for a detail), and a label, separated by pipes.
Keep times unique, chronological and inside the recording bounds.

The opening summary paraphrases the Apollo 15 introduction in Richard W.
Orloff’s [Apollo by the Numbers, NASA SP-2000-4029](https://ntrs.nasa.gov/citations/20010008244).
The Apollo 15 timeline (printed pages 204–209) supplies countdown, flight,
science, EVA and recovery events. Use elapsed time from launch throughout.
During the countdown the holds make the displayed T count differ from GET.
For example, the 09:04 UTC hold starts 4 h 30 min before the 13:34 UTC launch.
Times published only to the minute use zero seconds.

For surface stops, compare the timeline with the crew calls in the reconciled
air-to-ground transcript and the stationary intervals in [the rover track](../catalog/surface/rover.tsv).
Use a crew call when it establishes a better seek point. At Elbow the crew
are still sampling at the book’s departure time. Scott calls the roll at
122:28:35, matching the track. The planned Station 3 was skipped. The later
[Seatbelt Basalt stop](https://www.lpi.usra.edu/lunar/missions/apollo/apollo_15/index.shtml)
was unscheduled. Station 7 arrival and the Genesis Rock discovery have separate
entries, as do departure for Dune and arrival at Station 4. The hammer and
feather demonstration starts with Scott’s introduction at 167:22:06.

The optional third field of crewStatusData.csv identifies a numbered lunar
surface EVA. Its interval ends at the next status change. The navigator uses
those bounds for the overview bars. Leave the field empty for the stand-up
and trans-Earth EVAs.

## Dashboard

Edit `telemetryData.csv` and `orbitData.csv` here. The same exporter copies
both to AiRT2. Telemetry follows Apollo 17's pipe format, with GET, Earth
speed (ft/s), Earth distance (nmi), Moon distance (nmi) and Moon speed (ft/s).
Blank fields let the dashboard interpolate each quantity independently.

These are approximate playback values. Use the GET spoken in a PAO update
where possible. Printed page times and inherited journal times can cover
several calls. Reconcile duplicates against the Flight Journal and check
uncertain times and readings against the coast curve on each side of a burn.
Use altitude above the reference surface. Downrange distance, predicted
apogee and burn delta-V describe different quantities.

The [mission report, table 3-III](https://ntrs.nasa.gov/api/citations/19720021182/downloads/19720021182.pdf#page=19)
anchors the trajectory. Rounded estimates from two-body coasts fill gaps
where speed changes rapidly. Ascent also uses the
[AS-510 flight evaluation, section 4](https://www.ibiblio.org/apollo/Documents/lvfea-AS510-Apollo15.pdf#page=47).
Speeds start relative to the pad and follow the inertial flight data in space.
After entry the [atmospheric profile, figure 7b](https://ntrs.nasa.gov/api/citations/19720023246/downloads/19720023246.pdf#page=28)
uses air-relative speed. Crew altitude calls and parachute descent rates
carry the display to splashdown.

The Moon interval starts at the PAO crossing time 063:55:20 and ends at
Allen's mark at 238:14:54, as in the milestones. From LOI to TEI, show
Endeavour's revolution number even while Falcon is on the surface.
`orbitData.csv` starts each revolution at its GET and ends with a TEI marker.
Intermediate starts are approximate. Use the Flight Journal revolution
notes, crew map updates and flight plan REV marks, interpolating missing
passes within the same orbit configuration.
