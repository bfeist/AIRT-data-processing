"""Run the normal one-tape CLI with coarse process and phase accounting."""
import json
import sys
import time
from pathlib import Path

import psutil

root = Path(__file__).resolve().parents[1]/"scripts"
sys.path[:0] = [str(root/"30-track"), str(root)]
import one_tape


def measure(module, name):
    original = getattr(module, name)

    def call(*args, **kwargs):
        proc = psutil.Process()
        io = proc.io_counters()
        cpu = time.process_time()
        start = time.perf_counter()
        try:
            return original(*args, **kwargs)
        finally:
            end = proc.io_counters()
            print(json.dumps(dict(phase=module.__name__+"."+name, wall=time.perf_counter()-start,
                                  cpu=time.process_time()-cpu, read=end.read_bytes-io.read_bytes,
                                  written=end.write_bytes-io.write_bytes,
                                  peak=proc.memory_info().peak_wset)), flush=True)
    setattr(module, name, call)


if __name__ == "__main__":
    import irig_diagnostics
    measure(irig_diagnostics, 'generate')
    import irig_motion
    import irig_waveform
    for module, names in [(one_tape, ["main", "original_irig", "flutter"]),
                          (irig_motion, ["build"]), (irig_waveform, ["build", "compile_map"])]:
        for name in names:
            measure(module, name)
    one_tape.main()
