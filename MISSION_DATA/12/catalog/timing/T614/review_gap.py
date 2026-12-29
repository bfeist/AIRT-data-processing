"""Recheck the weak T614 interval using two-symbol level windows on CH30."""
from pathlib import Path
import sys

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "scripts"))
from _bootstrap import install
install()
import companion_fit as fit
import interval_timing as it
import irig_rows
import irig_timing
from tape_metadata import Tape, check_timing, digest, encoded, put, read

BASE = "1c6cdba1cce7fd116372ef34f9c972b9bb31d4678fd064d2114c5b9b2a0add29"


def decode(pcm, rate, zero):
    # Resampling for the second decode only. Return both to the measured grid.
    decoder, _ = irig_timing._nara()
    previous = decoder.LEVEL_WINDOW_S
    try:
        decoder.LEVEL_WINDOW_S = .020
        audio = resample_poly(pcm, rate, 1000)
        symbols = decoder.symbols(*decoder.Envelope(8000)(audio, 0.))
        return [[41037 + f.t*1000/rate, f.clock-zero, f.quality]
                for f in decoder.frames_from_symbols(*symbols) if f.strict]
    finally:
        decoder.LEVEL_WINDOW_S = previous


def main():
    tape = Tape(Path("F:/30-track-processing-metadata"), "A12_T614")
    root = tape.processing / "interval_candidates" / tape.name
    base = root / "bc78b1b0b41a35712d39"
    plan, _ = check_timing(base, tape.name)
    review = read(base / "review.json")
    binding = review["binding"]
    identity = binding["inputs"]["channels"]["30"]["identity"]
    wav = tape.default_work(Path("F:/")) / identity["relpath"]
    if (digest(base / "plan.json") != BASE or binding != plan["evidence"]
            or binding["solver"] != digest(Path(it.__file__))
            or binding["recovery_code"] != dict(interpolation=digest(Path(fit.__file__)),
                                                 decoder=irig_timing.code_sha())
            or it.reference(tape) != binding["native"] or identity["canonical_origin_s"] != 0
            or digest(wav) != identity["content_sha256"]):
        raise ValueError("Changed T614 timing inputs")
    zero = read(tape.base / "shared/range-zero.json")["range_zero_s"]
    with sf.SoundFile(wav) as src:
        src.seek(41037*8000)
        pcm = src.read(96*8000)
    left, right = review["groups"]
    lo, first = left[-1]
    hi, last = right[0]
    raw = [decode(pcm, rate, zero) for rate in (1000, 990)]
    passes = []
    for frames in raw:
        slots = {}
        for time, label, _ in frames:
            if lo+.5 < time < hi-.5:
                slot = np.interp(time, [lo, hi], [first, last])
                # Preserve isolated wrong days in the evidence. They cannot vote.
                error = label-slot
                if abs(error-round(error/86400)*86400) > .05 or label in slots:
                    raise ValueError("Conflicting T614 second or duplicate")
                if abs(error) < .05:
                    slots[label] = time
        passes.append(slots)
    a, b = passes
    common = sorted(a.keys() & b.keys())
    if len(common) < 40 or max(abs(a[k]-b[k]) for k in common) > .001:
        raise ValueError("Insufficient agreement between CH30 decodes")
    train = set(common[::2])
    knots = [left[-1], *[[a[k], k] for k in sorted(train)], right[0]]
    if np.diff(np.asarray(knots)[:, 0]).max() > 10:
        raise ValueError("Sparse T614 training markers")
    review["groups"] = [left, knots, right]
    duration = binding["inputs"]["duration"]
    review["unsupported"] = list(it.gaps([(g[0][0], g[-1][0]) for g in review["groups"]], duration))
    x, y, _, segments = fit.map_arrays(review, duration, review=True)
    held = [[b[k], k] for k in common if k not in train]
    checks = {}
    for name, points in [("held_out", held), ("original", review["fit"]["corrected_frames"][0]["slots"])]:
        times, labels = np.asarray(points).T
        residual = np.interp(times, x, y) + segments[0]["get_equals_output_plus_s"] - labels
        checks[name] = fit.stats(residual)
        if checks[name]["p99"] > 25 or checks[name]["max"] > 50:
            raise ValueError("T614 timing disagreement")
    review["fit"]["level_review"] = dict(raw=raw, common=len(common), checks_ms=checks)
    # No speech anchors used. Preserve the failed comparison in the base record.
    if any(c["validation"]["validated"] for c in binding["companions"]):
        raise ValueError("Unexpected companion evidence")
    binding.update(companions=[], level_review=dict(base=BASE, script=digest(Path(__file__))))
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
        raise ValueError("Different targets")
    print(dest, digest(dest / "plan.json"), len(common), checks, review["unsupported"])


if __name__ == "__main__":
    main()
