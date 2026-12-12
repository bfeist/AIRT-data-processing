"""Profile full stage-04 channel renders, including file verification."""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psutil
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import _bootstrap

_bootstrap.install()
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
import shared_render
from shared_render import render_shared_channel
from shared_tape import load_tape_plan


def profile(work, plan, output, workers, count, seconds=5):
    # Worker wall and CPU sums include overlap. File SHA calls are a subset.
    totals = {}
    lock = threading.Lock()

    def stamp():
        return time.perf_counter(), time.thread_time()

    def record(key, before):
        now = stamp()
        with lock:
            prev = totals.get(key, (0., 0.))
            totals[key] = [x+y-z for x,y,z in zip(prev, now, before)]

    original = shared_render.sha256

    def measured(path):
        before = stamp()
        result = original(path)
        record("file_sha", before)
        return result

    shared_render.sha256 = measured
    proc = psutil.Process()
    start = time.perf_counter()
    cpu = time.process_time()
    io = proc.io_counters()
    loaded = load_tape_plan(plan)
    tape = loaded[1]["inventory"]["tape"]

    def render(row):
        key = f"CH{row['channel']:02}"
        before = stamp()
        stage = "input"

        def progress(message):
            nonlocal before, stage
            if message == "Verifying output":
                record(stage, before)
                stage = "verify"
                before = stamp()
            elif stage == "input" and message.startswith("CH"):
                record(stage, before)
                stage = "render"
                before = stamp()

        result = render_shared_channel(plan, row["channel"], work/"crosstalk_removed"/tape/key,
                                     output/key, loaded_plan=loaded, progress=progress, block_seconds=seconds)
        record(stage, before)
        return result

    with ThreadPoolExecutor(workers) as pool:
        results = list(pool.map(render, loaded[1]["inventory"]["channels"][:count]))
    after = proc.io_counters()
    report = dict(worker_wall_cpu=totals, workers=workers, channels=len(results), wall=time.perf_counter()-start,
                  cpu=time.process_time()-cpu, peak=proc.memory_info().peak_wset,
                  read=after.read_bytes-io.read_bytes, written=after.write_bytes-io.write_bytes,
                  scratch=sum(f.stat().st_size for f in output.glob("*/*.wav")))
    if "irig_first_tick" in results[0]:
        for item in results:
            review = work/"defluttered_shared"/tape/f"CH{item['channel']:02}"/"review.json"
            if review.exists():
                expected = json.loads(review.read_text())["audio"]["deflutter"]
                assert item["audio"]["deflutter"]["decoded_float32_sha256"] == expected["decoded_float32_sha256"]
    print(json.dumps(report))
    (output/"profile.json").write_text(json.dumps(report, indent=2)+"\n", newline="\n")


if __name__ == "__main__":
    profile(*map(Path, sys.argv[1:4]), *map(int, sys.argv[4:]))
