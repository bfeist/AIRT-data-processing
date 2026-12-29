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
    import interval_timing

    attempts = []
    state = dict(alignments={}, holds={}, summary={})
    verified = []
    best = None
    status.stage("07 companion alignment")
    mixed = interval_timing.selected(tape)
    if mixed:
        clock = interval_timing.reference(tape)
        heads = read(interval_timing.folder(tape) / "head_rows.json")
        duration = max(row["knots"][-1][0] for row in heads["channels"].values())
        if interval_timing.short_edges(clock, duration) or (
                not request.get("sg_reference") and interval_timing.bounded_recovery(tape, clock, duration)):
            # The normal timing stage rechecks input identities and publishes the native map.
            state["summary"].update(authority="intervals", confidence="verified native span")
            return state
    for index, reference in enumerate(references):
        key = reference.name
        status.progress(index, len(references), key, unit="references")
        try:
            attempt = fit.align(tape, Path(request["work"]), reference,
                                Path(request["archive"]), request["workers"])
        except (OSError, KeyError, ValueError) as error:
            state["holds"][key] = str(error)
            continue
        attempts.append(attempt)
        result, binding, _, _ = attempt
        state["alignments"][key] = dict(result=result, binding=binding)
        if result["validated"]:
            verified.append(attempt)
        if not best or result["coverage_s"] > best[0]["coverage_s"]:
            best = attempt
    summary = state["summary"]
    if state["holds"]:
        summary["review"] = str(state["holds"])
    if mixed:
        channels = attempts[0][3] if attempts else list(one_tape.post_channels(tape, Path(request["work"])))
        try:
            if not verified and not request.get("sg_reference") and len(clock["intervals"]) >= 2:
                channel = next(c for c in channels if c["channel"] == heads["timecode_channel"])
                if interval_timing.bounded_recovery(tape, clock, duration, channel):
                    summary.update(authority="intervals", confidence="verified native recovery")
                    return state
            summary.update(reference=", ".join(state["alignments"]), confidence="review",
                           anchors=sum(v[0]["anchors"] for v in verified))
            state["hold"] = summary["review"] = interval_timing.propose(
                tape, channels, clock, request.get("sg_reference"), request.get("prior"),
                request["workers"], attempts)
        except (ValueError, OSError) as exc:
            state["hold"] = summary["review"] = str(exc)
        return state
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
