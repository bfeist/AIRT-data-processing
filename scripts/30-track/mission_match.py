"""Run one companion fit or delivered-clock cross-check in a supervised process."""

from pathlib import Path
import sys

from _bootstrap import install

install()
import companion_fit as fit
from flutter_plan_store import planning_lock
from pipeline_status import Job
from tape_metadata import Tape, put, read
from mission_queue import local_json


def solve(request, tape, references, status):
    import one_tape

    state = dict(alignments={}, holds={}, summary={})
    verified = []
    best = None
    status.stage("07 companion alignment")
    for index, reference in enumerate(references):
        key = reference.name
        status.progress(index, len(references), key, unit="references")
        try:
            attempt = fit.align(tape, Path(request["work"]), reference,
                                Path(request["archive"]), request["workers"])
        except (OSError, KeyError, ValueError) as error:
            state["holds"][key] = str(error)
            continue
        result, binding, _, _ = attempt
        state["alignments"][key] = dict(result=result, binding=binding)
        if result["validated"]:
            verified.append(attempt)
        if not best or result["coverage_s"] > best[0]["coverage_s"]:
            best = attempt
    summary = state["summary"]
    if state["holds"]:
        summary["review"] = str(state["holds"])
    if verified:
        best = fit.combine(verified)
    if best:
        result, binding, _, _ = best
        key = binding["clock"]["tape"]
        summary.update(reference=", ".join(v[1]["clock"]["tape"] for v in verified) or key,
                       confidence="validated" if result["validated"] else "review",
                       anchors=result["anchors"], residual=str(result["residual_ms"]),
                       measured=result["coverage_s"])
        if result["validated"]:
            summary["confirmed"] = summary["reference"]
            if not request["select"]:
                summary["review"] = "Experimental solution retained for validation"
                state["hold"] = summary["review"]
                return state
            peer = next(r for r in references if r.name == key)
            one_tape.mission_reference(tape, peer.base / "shared/range-zero.json")
            fit.solution(tape, *best)
            summary["authority"] = "companion"
    return state


def main(request_path):
    request = read(request_path)
    tape = Tape(Path(request["metadata"]), request["tape"])
    references = [Tape(Path(root), name) for name, root in request["roots"].items()]
    stage = request["stage"]
    processing = Path(request["processing"])
    status = Job(processing, tape.name, stage)
    with planning_lock(processing / "jobs" / tape.name), status.monitor(stage):
        if stage == "cross-check":
            status.stage("07 native cross-check")
            check = fit.cross_check(tape, references[0], Path(request["archive"]))
            output = dict(check=check, agreement=[fit.agreement(check, side) for side in (0, 1)])
        else:
            output = solve(request, tape, references, status)
        put(request_path.with_suffix(".result"), local_json(output))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
