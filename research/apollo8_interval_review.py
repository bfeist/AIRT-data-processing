"""Recheck T194's rejected clock ranges in five-minute windows without replacing its clock.

Run with uv run python research/apollo8_interval_review.py. Creates a candidate only.
The mission catalog records the separate review and selection.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
from _bootstrap import install

install()
import companion_fit
import interval_timing
import irig_rows
from tape_metadata import ROOT, Tape, check_timing, digest, encoded, put, read, validate_heads


def supplemental(tape, clock):
    zero = read(tape.base / "shared/range-zero.json")["range_zero_s"]
    frames = read(interval_timing.folder(tape) / "decode.json")["frames"]
    records = read(tape.path / "flutter/evidence.json")["intervals"]
    accepted, checks = [], []
    for report in clock["checks"]:
        if report.get("review") != "Corrected placement outside tolerance":
            continue
        first, last = report["first"], report["last"]
        rec, = [r for r in records if r["first_clock"] <= first and r["stop_clock"] >= last]
        for start in range(first, last, 300):
            end = min(start + 300, last)
            window = dict(first_clock=start, stop_clock=end,
                          clock_at_output_zero_s=rec["clock_at_output_zero_s"],
                          decoded_clocks=[x for x in rec["decoded_clocks"] if start <= x <= end])
            intervals, results = interval_timing.verify(frames, [window], zero)
            checks.extend(results)
            accepted.extend(intervals)
    return accepted, checks


def prepare():
    tape = Tape(ROOT, "A8_T194")
    previous = tape.processing / "interval_candidates" / tape.name / "f9e815a122f71358f50f"
    clock = interval_timing.reference(tape)
    original = read(previous / "review.json")["binding"]
    if (original["native"] != clock or original["rows"] != clock["rows"]
            or irig_rows.key(original)[:20] != previous.name
            or original["solver"] != digest(Path(interval_timing.__file__))
            or original["companions"] or original["sg"]):
        raise ValueError("Reassess the initial candidate")
    heads = interval_timing.folder(tape) / "head_rows.json"
    channels = []
    for ch in original["inputs"]["channels"]:
        receipt = tape.receipts("defluttered_shared") / f"CH{int(ch):02}/review.json"
        row = read(receipt)
        channels.append(dict(channel=int(ch), origin_s=row["start_seconds"], duration_s=row["duration_seconds"],
                             review_path=str(receipt), review_sha256=digest(receipt)))
    data = irig_rows.inventory(tape, channels, relative=True)
    if data != original["inputs"] or irig_rows.key(data) != clock["inputs"]:
        raise ValueError("Recheck the channel edition")
    extra, checks = supplemental(tape, clock)
    duration = data["duration"]
    groups, fit = interval_timing.joint_groups(tape.name, duration, clock["intervals"] + extra, None, {}, [])
    unsupported = list(interval_timing.gaps([(g[0][0], g[-1][0]) for g in groups], duration))
    binding = dict(original, supplemental_irig=dict(window_s=300, intervals=extra, checks=checks,
                                                   code=digest(Path(__file__)), prior=previous.name))
    review = dict(groups=groups, unsupported=unsupported, fit=fit, binding=binding)
    candidate = previous.parent / irig_rows.key(binding)[:20]
    put(candidate / "review.json", encoded(review))
    if not (candidate / "plan.json").exists():
        companion_fit.solution(tape, review, binding, heads, channels, candidate=candidate)
    check_timing(candidate, tape.name)
    plan = read(candidate / "plan.json")
    validate_heads(plan, read(heads))
    if plan["evidence"] != binding or digest(candidate / "head_rows.json") != clock["rows"]:
        raise ValueError("Changed candidate")
    print(candidate, len(groups), "spans", sum(b-a for a,b in unsupported), "unsupported seconds")


if __name__ == "__main__":
    prepare()
