# Apollo 13 reel identification

31 December 2026

[Recorder and tape crosswalk](reel_crosswalk.tsv) lists each tape once in GET start order from [earlier processing](earlier_processing.tsv). All 22 digital keys and recorder codes match directory names under `O:/30-track-audio/Apollo_13_30-Track/44.1/original`. The five 7xx folders already exist separately from T911 through T927. No additional recordings follow from the numbering gaps.

## Photo readings

The 18 files in `O:/30-track-audio/Tape images/A13` cover five reels. The December 10 Hansen drive's Tape images.zip has the same five groups. The two A13_HR images in PICS - Track Sheets identify channel assignments only. Its A11 subfolder belongs to Apollo 11.

| NASA REEL | Recorder | April 1970 UTC from label | Archive ID | Archive evidence |
| --- | --- | --- | --- | --- |
| 708 | HR1L | 13 18:58 to 14 11:42 | 929 AAB | A13_708_HR1L_temoc.jpg, reel sticker |
| 709 | HR2L | 13 19:33 to 14 11:42 | 930 AAB | A13_709_HR2L_note.JPG, transfer note and slip |
| 716 | HR1L | 16 13:30 to 17 06:12 | 932 AAB | A13_716_HR1L_temoc.jpg and A13_716_HR1L_box.jpg, reel sticker |
| 717 | HR2L | 16 13:40 to 17 06:25 | 931 AAB | A13_717_HR2L_note.JPG, transfer note |
| 719 | HR2U | 17 06:18 to 17 19:12 | 928 AAB | A13_719_HR2U_note.JPG, transfer note and slip |

[Label records](reel_label_candidates.tsv) preserve the original image filenames and SHA-256 values. The stop on A13_716_HR1L.JPG reads 0612 and A13_717_HR2L.JPG reads 0625. Their handwritten transfer notes agree. Previous catalog readings were 06:18 and 06:15 respectively. These corrections affect label times only. A13_716_HR1L_note.JPG shows the conflicting printed 931-AAB slip beneath the handwritten 932-AAB note. Retain 932 for 716 based on the sticker. Check both pull records before resolving the discrepancy.

## Search leads

The NARA links come from `mission_data/nara_30_track/airt-reel-reconciliation.tsv` in `N:/Projects/Apollo/Mission Data/Apollo 13/Processing records/Mission research.zip`. For 911 through 927, the archive candidate uses the legacy number and mission alone. The corresponding NASA REEL field remains unknown.

The two photographed HR1L and HR2L pairs, 708/709 and 716/717, bracket three pairs of recorded intervals. If numbers ran consecutively in HR1 then HR2 order, the intervening pairs could be 710/711, 712/713 and 714/715. T927 is the HR1U counterpart to 719 and could be 718. These values are shelf search terms only. Neither the sequence nor the assignment of recorders to odd and even numbers is established. No earlier pair is bracketed by two photographed pairs.

For each candidate, obtain a photo showing both markings or a transfer record linking them. Check the recorder and date against the recording before updating [tape identities](tape_identities.tsv). See REEL-IDS in the [issue register](../review/issues.tsv).
