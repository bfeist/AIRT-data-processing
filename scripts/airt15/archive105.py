"""Prepare the six companions per corrected T510105 WAV and optionally package a new ZIP."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
import wave
from zipfile import ZipFile, ZIP_DEFLATED

import numpy as np

from tail105 import Clock, FINAL, RATE, ROOT, TABLE, TAPE, ZERO, delivery

sys.path.extend(str(ROOT/"scripts"/folder) for folder in (
    "00_common", "30-track/07_retime", "sg-audio/02_sg-transcript"))
import transcript_times as tt


def corrected_transcript(src, dest, origin, clock):
    lines = src.read_text(encoding="utf8").splitlines()
    header = lines[0].split("\t")
    data = [line.split("\t") for line in lines[1:]]
    for side in ("start", "end"):
        indices = [header.index(f"{prefix}{side}_s") for prefix in ("", "tape_", "get_")]
        for i, offset in zip(indices, (origin, 0., -ZERO)):
            changed = [r for r in data if r[i] and float(r[i])+offset > clock.first]
            old = np.array([float(r[i]) for r in changed])
            for r, value in zip(changed, clock.convert(old+offset)-offset):
                r[i] = f"{value:.4f}"
    with dest.open("w", encoding="utf8", newline="\n") as f:
        print(lines[0], file=f)
        for r in data:
            print("\t".join(r), file=f)


def companions(path, folder, clock, events):
    corrected = delivery(path)
    receipt = json.loads(corrected.with_suffix(".json").read_bytes())
    src = path.parent
    folder.mkdir(exist_ok=True, parents=True)
    # Preserve the historical 07b render receipt. The normalized delivery
    # records the additional map and its own PCM hash separately.
    shutil.copyfile(src/"source_retime.json", folder/"source_retime.json")
    corrected_transcript(src/"timed_transcript.tsv", folder/"timed_transcript.tsv",
                         receipt["origin"], clock)
    timed = json.loads((src/"timed_transcript.json").read_bytes())
    timed["inputs"]["tail_table_sha256"] = receipt["table"]
    timed["time_basis"]["start_s"] = "seconds in corrected delivery WAV after 07b and T510105 tail correction"
    timed["tsv_sha256"] = tt._sha(folder/"timed_transcript.tsv")
    tt.write_json(folder/"timed_transcript.json", timed)

    # Re-run word matching as the original search was limited to +/-90 s.
    tok, get, _, prob = tt._words_from_tsv(folder/"timed_transcript.tsv")
    rows = tt.match(tok, get, np.full(len(tok), "sg_fit", dtype=object), events, folder.name, prob)
    rows.sort(key=lambda r: (r["get_s"], r["source"], r["event_id"]))
    tt.write_tsv(folder/"transcript_times.tsv", tt.FIELDS, rows)
    check = json.loads((src/"transcript_times.json").read_bytes())
    check["inputs"].update(timed_transcript_sha256=timed["tsv_sha256"],
                           implementation_sha256=tt._sha(tt.__file__), mission=tt.mission_state())
    check.update(words=len(tok), summary=tt.summarize(rows),
                 tsv_sha256=tt._sha(folder/"transcript_times.tsv"))
    tt.write_json(folder/"transcript_times.json", check)

    norm = json.loads((src/"normalization.json").read_bytes())
    if norm["output"]["decoded_int16_sha256"] != receipt["source_pcm"]:
        raise ValueError(f"Unrecognized source {path}")
    for key in norm["source_metadata"]:
        norm["source_metadata"][key] = tt._sha(folder/("source_retime.json" if key=="retime.json" else key))
    with wave.open(str(corrected)) as audio:
        peak = 0
        digest = sha256()
        while chunk := audio.readframes(2000000):
            digest.update(chunk)
            x = np.frombuffer(chunk, dtype="<i2")
            peak = max(peak, int(x.max()), -int(x.min()))
    if digest.hexdigest() != receipt["pcm"]:
        raise ValueError(f"PCM mismatch {corrected}")
    peak /= 32768
    if peak > 10**(-1/20) + 1.5/32768:
        raise ValueError(f"Exceeded delivery ceiling for {path}")
    norm["output"].update(frames=receipt["frames"], peak=peak,
                          peak_dbfs=float(20*np.log10(peak)) if peak else None,
                          decoded_int16_sha256=receipt["pcm"])
    norm.update(duration_and_offsets_preserved=False, listening_approved=False,
                resampling=dict(applied=True, method="shared PCHIP tail, 96-tap sinc", sample_rate=RATE),
                tail_correction=dict(receipt=receipt, map_tsv=TABLE.read_text(encoding="utf8"),
                                     base="source_retime.json describes the prior 07b stage",
                                     implementation_sha256=tt._sha(Path(__file__).with_name("tail105.py"))))
    tt.write_json(folder/"normalization.json", norm)
    print(folder.name, len(rows), peak, flush=True)


def package(paths, destination):
    """Create a new archive only. Keep the historical seven members per channel."""
    if len(paths) != 30:
        raise ValueError("Incomplete tape")
    with ZipFile(destination, "x", compression=ZIP_DEFLATED, compresslevel=1) as archive:
        for path in paths:
            for name in (path.name, "normalization.json", "source_retime.json",
                         "timed_transcript.tsv", "timed_transcript.json",
                         "transcript_times.tsv", "transcript_times.json"):
                member = delivery(path).with_name(name)
                archive.write(member, path.with_name(name).relative_to(FINAL).as_posix())
    with ZipFile(destination) as archive:
        if len(set(archive.namelist())) != 210 or archive.testzip() is not None:
            raise ValueError("Invalid delivery ZIP")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, help="New output ZIP, must not exist")
    args = parser.parse_args()
    clock = Clock()
    events = tt.load_events()
    paths = sorted((FINAL/TAPE).glob("CH*/*.wav"))
    for path in paths:
        companions(path, delivery(path).parent, clock, events)
    if args.zip:
        package(paths, args.zip)
