"""Resume the isolated Apollo 7 experiment. Never select timing or deliver."""

import subprocess
import sys
import time

from companion_pilot_asr import ROOT, runner
import companion_fit
import master_catalog
import mission_queue
from flutter_plan_store import planning_lock

tape = runner.Tape(ROOT / "meta", "A7_T120")
reference = runner.Tape(runner.ROOT, "A7_T121")
work = ROOT / "work"


def run():
    # An active pilot stage owns the writer lock. Wait for this edition only.
    path = tape.processing / "jobs" / tape.name / "status.json"
    if path.exists():
        job = runner.read(path)
        while job["status"] == "running" and job["stage"] == "03 denoise":
            if time.time() - job["updated"] > 180:
                raise ValueError("Stale pilot denoise job")
            time.sleep(20)
            job = runner.read(path)
    complete = (
        path.exists() and job["stage"] == "03 denoise" and job["status"] == "complete"
    )
    if mission_queue.inspect(tape, True)["survey"] != "missing":
        raise ValueError("Recheck original survey")
    stages = ("denoise", "crosstalk", "flutter", "transcribe")
    if path.exists() and (job["stage"].startswith("06 ") or
                          (job["stage"] == "05b render" and job["status"] == "complete")):
        stages = ("transcribe",)
    for command in stages:
        if complete and command == "denoise":
            continue
        print(command, flush=True)
        subprocess.run(
            [
                sys.executable,
                str(runner.Path(runner.__file__)),
                command,
                tape.name,
                "--work",
                str(work),
                "--metadata-root",
                str(ROOT / "meta"),
                "--workers",
                "8",
                "--backend",
                "numba",
            ],
            check=True,
        )
    with planning_lock(tape.processing / "jobs" / tape.name):
        result, binding, _, _ = companion_fit.align(
            tape, work, reference, master_catalog.ARCHIVE, 8
        )
        runner.put(
            ROOT / "experimental-fit.json",
            runner.encoded(dict(result=result, binding=binding)),
        )


if __name__ == "__main__":
    with planning_lock(tape.processing / "jobs" / "pilot-continuation"):
        try:
            runner.put(
                ROOT / "progress.json",
                runner.encoded(dict(status="running")),
                replace=True,
            )
            run()
        except (
            OSError,
            KeyError,
            RuntimeError,
            ValueError,
            subprocess.CalledProcessError,
        ) as exc:
            runner.put(
                ROOT / "progress.json",
                runner.encoded(dict(status="held", reason=str(exc))),
                replace=True,
            )
            raise
        runner.put(
            ROOT / "progress.json", runner.encoded(dict(status="review")), replace=True
        )
