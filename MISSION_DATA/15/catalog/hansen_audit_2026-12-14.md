# Apollo 15 Hansen source audit Â· 14 December 2026

**Recover delivered CH11 on two reels.** The 12 WAVs in the [replacement manifest](hansen_replacements_2026-12-14.tsv) restore 2 h 09 min 34.238 s of zero-filled source intervals. This measures recording time, including background and pauses. Both source collections and all processed audio were left unchanged.

| Tape | Delivered CH11 fragment numbers | Zero-filled time on D | Effect |
| --- | --- | ---: | --- |
| T510082 HR1U | 23â€“31 | 1:15:36.665 | Nine files have zero-filled ends. D's final delivery includes this channel as CH22 GUIDO_RT. Rebuild from corrected sources to recover those intervals. |
| T510084 HR1L | 0â€“2 | 0:53:57.574 | Fragments 0 and 2 have zero-filled ends. Fragment 1 is entirely zero, including its WAV header. Repair makes all 33 fragments usable for a channel missing from D's final delivery. |

Use the delivered channel and exact ZIP member names in the manifest. Fragment numbers are zero-based. Keep the original edition and build a separate corrected edition with the same acquisition names and clocks. For T510084, the complete raw channel runs 16:13:57.368 (467,498,944 frames at 8 kHz). Confirm its channel assignment during processing. The historical inventory in [Â§9.4](../README.md#94-inventory-of-missing-channels) describes a missing channel, while the fragmented source on D contains damaged files.

## Coverage and limits

D contains 39,065 fragmented WAVs. All 29,586 Hansen WAVs (839,046,934,134 bytes uncompressed) have same-size counterparts on D. Of those, 29,574 matched CRC-32 and 12 differed. The other 9,479 WAVs on D have no Hansen counterpart.

- The [reel inventory](hansen_audit_2026-12-14.tsv) covers T510073 through T510112. The Hansen folder has 30 A15 audio ZIPs. T510074 remains absent from both sources. T510081, 086, 092, 095, 098, 101, 106, 111 and 112 are on D without corresponding Hansen audio ZIPs.
- T510096 still has only one distinct sequence across the 29 supplied channels. Each of the 35 fragment positions repeats the same checksum across all 29. There is no recovery of independent HR2 audio.
- Keep D's additional files. Of the 30 shared tapes, only T510076 includes delivered CH1 in Hansen. D also has an unnamed group on T510078. No Hansen WAV adds a new filename. The T510087 filenames retain the same dating problem.

## Verification

Compared `D:/Apollo_15_30-Track/orig_delivery` with `M:/stephen/Hansen Drive - Delivered Dec 10th 2026`. Matched the basenames of fragmented WAVs across the different directory layouts. Compared full D file sizes and CRC-32 values with ZIP directory metadata. Matching CRCs indicate likely identical content. They do not test compressed data integrity on M.

For both affected channels, extracted all 66 members in memory, verified ZIP CRCs, decoded mono 8 kHz 16-bit PCM and compared SHA-256 and individual samples with D. All 54 unaffected files matched byte for byte. Every changed sample was zero on D. From the first differing frame to the end of each affected file, D contains only zeros. Hansen has signal throughout the affected files at one-second resolution. The manifest gives half-open frame ranges relative to each file's PCM payload, treating the destroyed header as 44 bytes. Counts of changed samples exclude coincident zeros.

As a cross-check, combined Hansen fragment CRCs in index order, removing the expected 44-byte PCM headers and adding one full-length header. Compared the resulting 871 channel checksums against ZIP directories in `O:/30-track-audio/Apollo_15_30-Track/originals`. There were 869 matches. T510082 CH11 differed and T510084 CH11 was absent.

## Transcript supplement

[Transcript counts by reel](hansen_transcripts_2026-12-14.tsv) compare `Hansen-Transcripts-A15.zip` with D's `Apollo15_trs` folder. All 37,605 Hansen TRS files passed ZIP reads and XML parsing. They include all 22,806 local basenames plus 14,799 additional names. All 22,806 shared filenames differ by CRC-32. Of the additions, 14,747 have some text after removing literal `[UNK]` and whitespace. This does not establish accuracy or speech coverage. All Hansen files identify the scribe as automatic and none contains a Speaker element. Preserve the local speaker-labelled work and keep these as a separate source.
