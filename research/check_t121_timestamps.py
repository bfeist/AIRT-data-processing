"""Test the interleaved record-head stagger on one interval of common speech.

The signed lag is local row evidence only. Never select tape-wide rows, change
capture alignment, attribute the lag to crosstalk or publish audio here.
"""
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
import one_tape as ot
from quindar_tape import target_map
from timed_transcript import write_timed_transcript
from shutil import copyfile

work = Path("F:/Apollo_7_30-Track")
name = "A7_T121"
folder = work / "defluttered_shared" / name
tape = ot.Tape(ot.ROOT, name)
reviews = tape.processing / "receipts/defluttered_shared" / name
selected, (x, y, rate) = tape.timing()
assert np.array_equal(x, y) and np.all(rate == 1)
offset = selected["get_placement"]["segments"][0]["get_equals_output_plus_s"]
assert not (tape.path / "timing/anchors").exists()



def speech(channel):
    audio = folder / f"CH{channel:02}/deflutter.wav"
    assert ot.read(reviews / audio.parent.name / "review.json")["start_seconds"] == 0
    samples, sr = sf.read(audio, start=2500*8000, frames=40*8000)
    return signal.sosfilt(signal.butter(4, [350, 2550], fs=sr, btype="bandpass", output="sos"), samples)


target = speech(16)
lags = []
for channel in (9, 15, 23, 28):
    ref = speech(channel)
    score = signal.correlate(target, ref) / np.linalg.norm(target) / np.linalg.norm(ref)
    peak = np.argmax(abs(score))
    assert abs(score[peak]) > .35
    lags.append(float(peak - len(ref) + 1) / 8000)
assert np.ptp(lags) < .005 and min(lags) > 0
shift = float(np.median(lags))
print("CH16 local lags", lags, "median", shift)
source = folder / "CH16/deflutter.wav"
# Synthetic ASR boundaries exercise the real measured interval without publishing a transcript.
with tempfile.TemporaryDirectory() as tmp:
    dest = Path(tmp)
    source = Path(copyfile(source, dest / source.name))
    review = ot.read(Path(copyfile(reviews / "CH16/review.json", dest / "review.json")))
    record = dict(key=f"tape/{name}/CH16", content_sha256=ot.digest(source),
                  canonical_origin_s=review["start_seconds"], sample_rate=8000, map_sha256=review["map_sha256"])
    segments = [dict(text="fixture", sf=2510*8000, ef=2512*8000,
                     words=[dict(w="fixture", sf=2511*8000, ef=2512*8000)])]
    for filename in selected["artifacts"]:
        copyfile(tape.path / "timing" / filename, dest / filename)
    selected.update(references=[], clock_anchor_source=None)
    row = next(r for r in selected["targets"] if r["channel"] == 16)
    row.update({k: review["source"][k] for k in ("path", "bytes", "mtime_ns")})
    plan = dest / "plan.json"
    ot.put(plan, ot.json.dumps(selected).encode())
    _, local, output, _, shared = target_map(plan, source, [[2500., shift], [2540., shift]])
    np.savez(dest / "timing_map.npz", input_seconds=local, output_seconds=output)
    ot.put(dest / "retime.json", ot.json.dumps(dict(status="complete", shared_plan=shared)).encode())
    transcript = dest / "sample.json"
    ot.put(transcript, ot.encoded(dict(identity=record, state=dict(chunks=1, aligned_chunks=1), segments=segments)))
    write_timed_transcript(dest, source, selected=transcript, compare=False)
    rows = ot.rows(dest / "timed_transcript.tsv")
    assert any(row["kind"] == "word" for row in rows)
    for row in rows:
        for end in ("start", "end"):
            expected = float(row[f"source_{end}_s"]) - shift
            assert abs(float(row[f"tape_{end}_s"]) - expected) < .00011
            assert abs(float(row[f"get_{end}_s"]) - expected - offset) < .00011
    print("GET offset", offset, "verified boundaries", 2*len(rows))
