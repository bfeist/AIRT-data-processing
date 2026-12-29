"""Recheck sparse T598 timecode against the measured CH30 carrier.

Build a separate stage 07 candidate. Retain the base strict-label fits
everywhere, adding knots only where the second decode passes both tests.
"""
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "scripts"))
from _bootstrap import install
install()
import companion_fit as fit
import interval_timing as it
import irig_rows
import irig_timing
from tape_metadata import Tape, check_timing, digest, encoded, put, read

BASE = "11c09144139fcb3282547094960d7cb7f9a84a642a2b14f943eda99ab3a675e6"


def supplement(group, channel, zero):
    result, checks, held = [], [], []
    for left, right in zip(group, group[1:]):
        result.append(left)
        lo, first = left
        hi, last = right
        if hi - lo <= 10:
            continue
        frames, check = it.carrier_frames(channel, lo, hi, last - first)
        check.update(start=lo, stop=hi, frames=frames)
        checks.append(check)
        if len(frames) < 12:
            check.setdefault("review", "Insufficient additional strict labels")
            continue
        times, clocks, _ = np.asarray(frames).T
        labels = clocks - zero
        steps = np.diff(np.r_[first, labels, last])
        elapsed = np.diff(np.r_[lo, times, hi])
        if np.any(abs(steps - elapsed) > .05 * elapsed) or np.max(elapsed) > 10:
            raise ValueError("Inconsistent additional clock labels")
        extra = np.column_stack((times, labels)).tolist()
        result.extend(extra[::2])
        held.extend(extra[1::2])
    return result + [group[-1]], checks, held


def main():
    tape = Tape(Path("F:/30-track-processing-metadata"), "A12_T598")
    root = tape.processing / "interval_candidates" / tape.name
    base = root / "55c0155ffce26ea64ba5"
    plan, _ = check_timing(base, tape.name)
    review = read(base / "review.json")
    binding = review["binding"]
    identity = binding["inputs"]["channels"]["30"]["identity"]
    wav = tape.default_work(Path("F:/")) / identity["relpath"]
    if (digest(base / "plan.json") != BASE or binding != plan["evidence"]
            or review != read(base / "curve.json")["validation"]
            or binding["solver"] != digest(Path(it.__file__))
            or binding["recovery_code"] != dict(interpolation=digest(Path(fit.__file__)),
                                                 decoder=irig_timing.code_sha())
            or it.reference(tape) != binding["native"]
            or digest(wav) != identity["content_sha256"]):
        raise ValueError("Different T598 inputs")
    zero = read(tape.base / "shared/range-zero.json")["range_zero_s"]
    channel = dict(wav=wav, origin_s=identity["canonical_origin_s"])
    group, checks, held = supplement(review["groups"][1], channel, zero)
    review["groups"][1] = group
    x, y, _, segments = fit.map_arrays(review, binding["inputs"]["duration"], review=True)
    if segments != plan["get_placement"]["segments"] or len(held) < 100:
        raise ValueError("Different placement or insufficient independent labels")
    times, labels = np.asarray(held).T
    errors = np.interp(times, x, y) + segments[1]["get_equals_output_plus_s"] - labels
    stats = fit.stats(errors)
    if stats["p99"] > 25 or stats["max"] > 50:
        raise ValueError("Held-out timing disagreement")
    review["fit"]["sparse_review"] = dict(checks=checks, held_out_ms=stats)
    binding["sparse_review"] = dict(base=BASE, script=digest(Path(__file__)))
    dest = root / irig_rows.key(binding)[:20]
    channels = []
    for row in plan["targets"]:
        path = tape.receipts("defluttered_shared") / f"CH{row['channel']:02}/review.json"
        if digest(path) != binding["inputs"]["channels"][str(row["channel"])]["identity"]["review_sha256"]:
            raise ValueError("Different stage 05b receipt")
        channels.append(dict(review_path=str(path)))
    put(dest / "review.json", encoded(review))
    fit.solution(tape, review, binding, base / "head_rows.json", channels, candidate=dest)
    saved, _ = check_timing(dest, tape.name)
    if saved["targets"] != plan["targets"]:
        raise ValueError("Changed channel inventory")
    print(dest, digest(dest / "plan.json"), stats)


if __name__ == "__main__":
    main()
