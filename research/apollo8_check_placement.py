"""Verify Apollo 8 interval renders before cleanup, or the archived transcripts afterward."""
import csv
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts/30-track"))
from _bootstrap import install

install()
from tape_metadata import ROOT, Tape, digest, read
import batch_scratch


def audit(tape):
    plan, _ = tape.timing()
    heads = read(tape.path/"timing/head_rows.json")
    folder = Path("F:/Apollo_8_30-Track/retimed")/tape.name
    destination = Path("O:/30-track-audio/Apollo_08_30-Track")
    saved = Tape(destination/"metadata", tape.name)
    archive = destination/"final"/tape.name
    if (saved.path/"final_zip.json").is_file():
        from final_storage import delivered
        archive = delivered(destination, saved, read(saved.path/"archive.json"))
    segments = plan["get_placement"]["segments"]
    left = np.array([s["tape_start_s"] for s in segments])
    right = np.array([s["tape_end_s"] for s in segments])
    offset = np.array([s["get_equals_output_plus_s"] for s in segments])
    with np.load(tape.path/"timing/timing_map.npz") as arrays:
        x, y, dy = (arrays[k] for k in ("input_seconds", "output_seconds", "recorded_speed_ratio"))
    if not np.all(left[1:] >= right[:-1]):
        raise ValueError("Overlapping GET support")
    for start, end in plan["support"]["unsupported"]:
        mask = (start < x) & (x < end)
        if np.any(mask) and (np.max(abs(dy[mask]-1)) > 1e-8 or np.ptp(y[mask]-x[mask]) > 1e-7):
            raise ValueError("Rate applied inside an unsupported range")
    counts = np.zeros(len(segments), int)
    blank = 0
    peak = 0
    for row in plan["targets"]:
        ch = str(row["channel"])
        label = f"CH{int(ch):02}"
        audio = folder/label/"retimed.wav"
        if not audio.exists() and not (archive/label/"timed_transcript.tsv").exists():
            key = f"retimed/{label}/retimed.wav"
            audio = batch_scratch.STORE/tape.name/key
            receipt = read(batch_scratch.marker(tape, "retime"))["files"][key]
            batch_scratch.verify(audio, receipt)
        local = audio.parent
        if audio.exists() and not (local/"timed_transcript.tsv").exists():
            local = tape.receipts("retimed")/label
        path = local/"timed_transcript.tsv"
        if audio.exists():
            meta = read(local/"timed_transcript.json")
            wav = sf.info(audio)
            if not meta["aligned"] or wav.samplerate != 8000 or wav.channels != 1:
                raise ValueError(label)
            with np.load(local/"timing_map.npz") as m:
                if abs(m["output_seconds"][-1]*8000 - wav.frames) > .51:
                    raise ValueError("Incorrect frame count")
        else:
            path = archive/label/"timed_transcript.tsv"
            meta = read(saved.path/"delivery"/label/"timed_transcript.json")
        if digest(path) != meta["tsv_sha256"]:
            raise ValueError(f"Changed transcript {path}")
        origin = meta["time_basis"]["canonical_origin_s"]
        knots = np.array(heads["channels"][ch]["knots"])
        with path.open(encoding="utf8", newline="") as stream:
            rows = csv.reader(stream, delimiter="\t", quoting=csv.QUOTE_NONE)
            columns = next(rows)
            if columns[6:12] != ["tape_start_s","tape_end_s","get_start_s","get_end_s","source_start_s","source_end_s"]:
                raise ValueError(columns)
            samples = np.array([[r[i+side] or np.nan for i in (10, 6, 8)]
                                for r in rows for side in (0, 1) if r[10+side]], float)
        if not samples.size:
            continue
        raw, on_tape, get = samples.T
        # Recover the source frame before classifying exact segment endpoints.
        t = np.rint(raw*8000)/8000 + origin
        t -= np.interp(t, *knots.T)
        placed = np.interp(t, x, y)
        placed[t < 0] = y[0]+t[t < 0]*dy[0]
        delta = abs(placed-on_tape)
        peak = max(peak, float(delta.max()))
        ids = np.maximum(0, np.searchsorted(left, t, "right")-1)
        inside = (left[ids] <= t) & (t <= right[ids])
        if not np.array_equal(inside, np.isfinite(get)):
            raise ValueError(f"GET availability mismatch {path} at {t[inside != np.isfinite(get)][:5]}")
        if np.any(abs(get[inside]-on_tape[inside]-offset[ids[inside]]) > .00011):
            raise ValueError(f"Incorrect GET {path}")
        if peak > .002:
            raise ValueError(f"Channel clock deviates from shared map {label} {peak}")
        blank += int(sum(~inside))
        counts += np.bincount(ids[inside], minlength=len(counts))
    print(tape.name, len(plan["targets"]), "channels", len(counts), "spans",
          int(counts.sum()), "placed endpoints", blank, "blank", "max error ms", round(peak*1000, 4),
          "empty spans", np.flatnonzero(counts == 0).tolist(), flush=True)


if __name__ == "__main__":
    for name in sys.argv[1:]:
        audit(Tape(ROOT, name))
