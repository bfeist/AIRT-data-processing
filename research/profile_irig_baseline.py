"""Instrument the unchanged full experiment at phase boundaries."""
import sys
import time
import json
from pathlib import Path
from collections import defaultdict

import psutil
import irig_waveform_fit as fit

process = psutil.Process()
totals = defaultdict(lambda: [0.] * 4)
stage = "startup"
previous = None


def mark(name):
    global previous, stage
    io = process.io_counters()
    now = time.perf_counter(), time.process_time(), io.read_bytes, io.write_bytes
    if previous:
        totals[stage] = [a+b-c for a,b,c in zip(totals[stage], now, previous)]
    previous, stage = now, name


if __name__ == "__main__":
    output = Path(sys.argv[2])
    source = Path(fit.__file__).read_text()
    for token, label in [
        ("for path, expected", "hash"), ("survey = json", "setup"),
        ("code = symbols", "symbols"), ("output.mkdir", "setup"),
        ("phase, coherence = calibrate", "seed"), ("samples = seed_samples(src", "seed"),
        ("delay, _, trust", "fit"), ("high = np.tile", "reference"),
        ("phase_error = np", "fit"), ("local = (k-lo)", "join"),
        ("residual.flush()", "map"), ("grid = np.arange(a, b)", "map"),
        ("y = read_positions", "render"), ("ia, ib = max", "diagnostic_reference"),
        ("inverse.flush()", "map"), ("decoded, duration =", "decode"),
        ("start_clock, stop_clock =", "verify"), ("reference_frames, _", "decode_reference"),
        ("reference_strict = sum", "verify"), ("report = dict", "hash"),
    ]:
        assert source.count(token) == 1, token
        indent = source.split(token)[0].split("\n")[-1]
        source = source.replace(token, f"mark('{label}')\n{indent}{token}")
    scope = dict(vars(fit), mark=mark)
    exec(compile(source, fit.__file__, "exec"), scope)
    mark("setup")
    scope["run"](Path(sys.argv[1]), output)
    mark("done")
    print(json.dumps(dict(wall_cpu_read_write=totals, peak=process.memory_info().peak_wset), indent=2))
