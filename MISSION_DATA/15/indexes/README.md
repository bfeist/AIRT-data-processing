# Apollo 15 mission milestones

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
