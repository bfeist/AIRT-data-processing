"""Snapshot Hansen ZIP directories and legacy archive filenames without decoding audio."""
from collections import defaultdict
import re
import zipfile

import one_tape
import master_catalog
from tape_metadata import put, table


def transcript_tapes(names, mission):
    # Some ZIP writers omit explicit directory entries.
    prefix = f"Transcripts/A{mission}/"
    tapes = {name[len(prefix):].split("/")[0] for name in names if name.startswith(prefix)}
    tapes.discard("")
    if not tapes or any(not re.fullmatch(rf"A{mission}_T\d+", t) for t in tapes):
        raise ValueError(f"Check transcript directories for Apollo {mission}: {tapes}")
    return tapes


def wav_tapes(folders, mission):
    result = set()
    for folder in folders:
        if not folder.is_dir():
            raise FileNotFoundError(folder)
        for path in folder.rglob("*.wav"):
            match = re.search(rf"(A{mission}_T\d+)_HR[12][UL]_CH(\d+)(?!\d)", path.stem)
            if match:
                tape = match[1]
                # The legacy T973 files are the first part of T873 (A11 earlier_processing.tsv).
                result.add("A11_T873" if tape == "A11_T973" else tape)
    if not result:
        raise ValueError(f"No legacy tapes for Apollo {mission}")
    return result


def inventory(mission, incoming, archive):
    name = f"Hansen-Transcripts-A{mission}.zip"
    transcripts = set()
    for path in (archive / "hansen_transcripts" / name, incoming / name):
        if path.is_file():
            with zipfile.ZipFile(path) as book:
                transcripts.update(transcript_tapes(book.namelist(), mission))
    if not transcripts:
        raise FileNotFoundError(name)
    sources = defaultdict(list)
    base = archive / f"Apollo_{mission:02}_30-Track"
    for folder, prefix, label in ((incoming, "Hansen-Audio-", "Hansen"),
                                  (base / "originals", "Hansen-Audio-", "Hansen"),
                                  (base / "originals", "", "Archive"),
                                  (base / "original_fragmented", "", "Archive")):
        for path in folder.glob(f"{prefix}A{mission}_T*"):
            if re.fullmatch(rf"{prefix}A{mission}_T\d+\.(zip|rar)", path.name, re.I):
                formats = sources[path.stem[len(prefix):].upper()]
                source = f"{label} {path.suffix[1:].upper()}"
                if source not in formats:
                    formats.append(source)
    folders = {
        11: ["44.1", "concatenated_wav_files/original"],
        13: ["44.1/original", "44.1_redacted"],
    }
    if mission in folders:
        for tape in wav_tapes([base / name for name in folders[mission]], mission):
            sources[tape].append("Legacy WAV")
    for tape in sorted(transcripts | sources.keys()):
        yield [tape, "Yes" if tape in transcripts else "", ", ".join(sources[tape])]


if __name__ == "__main__":
    if not master_catalog.ARCHIVE.is_dir():
        raise FileNotFoundError(master_catalog.ARCHIVE)
    for number in range(7, 16):
        records = list(inventory(number, one_tape.INCOMING, master_catalog.ARCHIVE))
        path = one_tape.MISSIONS / str(number) / "catalog/source_inventory.tsv"
        put(path, table("tape transcript audio", records), replace=True)
        print(number, len(records))
