# Apollo 8 channel review

The 11-22-68 recorder sheets identify recorded positions. Delivered WAV numbers
are separate. The head-row clock follows measured signals even if a label is
disputed. All assignments retain the original source channel in the filename.

## T199

[Reviewed map](maps/A8_T199.json), 23 December 2026. Keep all 29 channels.
The HR1U photograph and sustained flight, network, retro and procedures
traffic agree. Around tape second 3000, CH03 and CH04 both reproduce a
readout ending in the recorder 2 assignments for the conference loop, PAO
release and voice annotation. That isolated passage cannot establish which
channel is track 30, or identify the rest of this reel.

The independent speech assessments identify FIDO, RETRO, GNC, EECOM and INCO
on CH13 through CH17 in that order. These agree with recorded positions
20 through 16 and all 104 directly measured head-row intervals there.
The network traffic peaks on CH21 and CH22. CH23 carries flight activities.
CH27 has 259 occurrences of “procedures” in the original transcript.
The geometry changes by one position around the network pair. CH21 has
seven early and three late direct measurements and two competing positions.

Retain CH10–20 and CH22–27. Each has at least three direct measurements,
all agree with the proposed row, and each has a conditional probability
above 0.99. Only the five central confirmations retain medium confidence.
Preserve CH02–09, CH21 and CH28–30 as unmapped. The map retains proposed
labels for follow-up and binds the selected timing, row decisions, sheet,
distinctive speech and assessment hashes. No time code was detected.

## T194

The fixed clock is on CH30. The initial Qwen4 fit had six assessment
confirmations and row warnings on CH05, 07, 17, 20, 23 and 24.
CH05 is entirely inferred. Of the remaining channels, only CH07 has a
majority of directly observed intervals against its proposed parity, two
against and one for. CH17, 20, 23 and 24 have 32/33, 8/10, 15/18 and 7/11
direct windows in agreement. Use the measured shifts for every interval.
The selected HGX fit has 13 confirmations, with the conflicts on CH07, 17,
20, 23 and 24 still flagged. CH02 is unmapped.

## Reel crosswalk

The [photograph catalog](reel_label_candidates.tsv) binds the main photos.
T202's rotated start label reads 1718 and the pink transfer card agrees.
The first acquisition files start on day 358 at 17:18. The CH30 interval
begins on 23 December at 17:19:15 UTC. Of 294 timestamped calls within the
25-second search window, 288 agree within three seconds.

T205's HR1L filenames and the label indexed as 206 both give 24 December
at 17:34. The final handwritten digit is overwritten. Preserve 206 as a
photo alias. Keep T205 as the transfer ID. The recorded CH30 interval begins
at 17:31:44 UTC. Of 318 timestamped calls, 311 agree within three seconds.
Use the measured clock for placement and retain the exact acquisition names.

| Record | SHA-256 |
| --- | --- |
| A8_202_HR2L_note.JPG | 3249c4749454206a2f162ac81a2c516affa696e140a1711e3d734621200fecc2 |
| A8_T202 originals.tsv | 6fa644e87b350370ead147f4d1f76866f927c08bf433f198a2c9a42c3cec896a |
| A8_T205 originals.tsv | 8bcee815167bd623abaad95739df0d91697b55414c5358a1cf987e6d8e28f785 |

## Earlier deliveries

T196 CH26 and CH27 have strong DOD and recovery vocabulary. T205 CH20 and
CH21 have 788 and 1,025 occurrences of “network” respectively, while CH22
has 782 occurrences of “flight”. These support the loop families. They do
not distinguish every adjacent assignment. T196 and T211 CH02 remain
unmapped. Retain the original low-confidence flags and the archived WAVs.
