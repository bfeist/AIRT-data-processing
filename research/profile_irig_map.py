"""Time the same full map at different worker counts and check reproducibility."""
from pathlib import Path
import argparse

import profile_irig_runner as profiler
import irig_waveform as fit
from tape_metadata import read

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("work", type=Path)
parser.add_argument("workers", type=int, nargs="+")
parser.add_argument("--output", type=Path)
args = parser.parse_args()
work = args.work
seed = work/"irig_frame_maps_v2/A7_T121"
expected = read(work/"irig_waveform_v3/A7_T121/plan.json")
profiler.measure(fit, "build")
profiler.measure(fit, "compile_map")
for value in args.workers:
    dest = (args.output or work/"irig_waveform_experiment")/f"fit-{value}"
    if dest.exists():
        raise FileExistsError(dest)
    print("workers", value, flush=True)
    fit.build(seed, dest, int(value))
    plan = read(dest/"plan.json")
    assert plan["map"] == expected["map"] and plan["evidence"] == expected["evidence"]
