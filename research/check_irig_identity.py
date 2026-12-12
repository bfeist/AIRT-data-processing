"""Verify stage 07 placement on the completed edition without selecting head rows."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts/30-track"))
import one_tape
import irig_timing

work = Path(sys.argv[1])
tape = one_tape.Tape(Path(sys.argv[2]), "A7_T121")
root = work/"jobs"/tape.name/"waveform-placement"
rows = list(one_tape.post_channels(tape, work))
one_tape._decode(next(row for row in rows if row["channel"] == 30), tape.name, root/"irig")
launch = one_tape.read(Path("MISSION_DATA/7/catalog/range-zero.json"))["range_zero_s"]
plan = irig_timing.fit_tape(tape.name, root, use_sg=False, channels=rows, launch=launch)
with np.load(plan.parent/"timing_map.npz") as timing:
    assert np.array_equal(timing["input_seconds"], timing["output_seconds"])
    assert (timing["recorded_speed_ratio"] == 1).all()
print("Identity verified", plan)
