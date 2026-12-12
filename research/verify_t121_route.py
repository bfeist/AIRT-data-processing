"""Read-only audit of T121. Re-decode corrected IRIG in an empty temporary store."""
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
import one_tape as ot
from mission_sources import tape_sources

work = Path("F:/Apollo_7_30-Track")
live = ot.Tape(ot.ROOT, "A7_T121")
reviews = live.processing / "receipts/defluttered_shared"
sources = tape_sources(work, [live.name], review_root=reviews)
assert len(sources) == 29
key = ot.read(live.path / "flutter/plan.json")["map"]["sha256"]
donors = {str(s.channel): ot.read(live.path / f"channels/CH{s.channel:02}/denoised.json")["audio"]["sha256"]
          for s in sources}
for s in sources:
    folder = live.path / f"channels/CH{s.channel:02}"
    assert ot.read(folder / "repeat-windows.json")["audio"] == donors
    cross = ot.read(folder / "crosstalk.json")
    review = ot.read(reviews / live.name / folder.name / "review.json")
    assert review["crosstalk_removed"] and review["map_sha256"] == key
    assert review["source_audio_sha256"] == cross["audio"]["sha256"]
    assert s.content_sha256 == review["audio"]["deflutter"]["sha256"]
    assert Path(s.path) == work / "defluttered_shared" / live.name / folder.name / "deflutter.wav"
print("Verified 29 complete donor sets and 29 corrected stage 06 inputs", key, flush=True)

with tempfile.TemporaryDirectory() as tmp:
    tape = ot.Tape(Path(tmp), live.name)
    for src in [live.path / "originals.tsv", *(live.path / "flutter").glob("*")]:
        if src.is_file():
            ot.put(tape.path / src.relative_to(live.path), src.read_bytes())
    for src in (reviews / live.name).glob("CH*/review.json"):
        ot.put(tape.processing / "receipts/defluttered_shared" / src.relative_to(reviews), src.read_bytes())
    ot.timing(tape, work, SimpleNamespace(calibration=live.base / "shared/range-zero.json",
                                         head_rows=None, stage="timing"))
    plan, (x, y, rate) = tape.timing()
    assert np.array_equal(x, y) and np.all(rate == 1)
    assert plan["get_placement"] == live.timing()[0]["get_placement"]
    assert not (tape.path / "timing/anchors").exists()
    print("Independent identity-rate GET", plan["get_placement"]["segments"][0]["get_equals_output_plus_s"])
