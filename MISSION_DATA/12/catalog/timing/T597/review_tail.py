"""Build a separate reviewed T597 timing candidate from the slow CH30 ending.

Run from the processing repository via uv run python. Never selects a plan.
The two carrier passes aid strict symbol decoding only. The measured frame
times stay on the original 05b grid. No carrier phase is integrated into GET.
"""
from pathlib import Path
import io
import sys

import numpy as np
import soundfile as sf
from scipy import ndimage, signal
from scipy.interpolate import CubicHermiteSpline, PchipInterpolator

sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "scripts"))
from _bootstrap import install
install()
import interval_timing
import irig_timing
from tape_metadata import Tape, check_timing, digest, encoded, put, read

BASE = "43d79fb188fece99fc6cbd188805d8755feaed1a768e71a40d925fa3cff7dcc3"
START, FIRST, LAST = 57980.83603, 168316, 170464


def decode(wav, zero, center, start, step):
    decoder, _ = irig_timing._nara()
    sr = 8000
    lowpass = signal.butter(4, 110, fs=sr, output="sos")
    mixer = np.exp(-2j * np.pi * center * np.arange(160) / sr)
    frames = []
    with sf.SoundFile(wav) as source:
        for left in range(start, 60240, step):
            begin = left - 2
            source.seek(begin * sr)
            pcm = source.read((step + 4) * sr)
            carrier = signal.sosfiltfilt(lowpass, pcm * np.resize(mixer, len(pcm)))[::8]
            t = np.arange(len(carrier)) / 1000
            phase = np.unwrap(np.angle(carrier)) / (2 * np.pi * 1000)
            grid = center / 1000 * t + ndimage.gaussian_filter1d(phase, 10)
            if not np.all(np.diff(grid) > 0):
                raise ValueError("Ambiguous carrier")
            rt = np.interp(np.arange(0, grid[-1] - grid[0], 1/sr), grid - grid[0], t)
            audio = np.interp(rt * sr, np.arange(len(pcm)), pcm)
            symbols = decoder.symbols(*decoder.Envelope(sr)(audio, 0.))
            for frame in decoder.frames_from_symbols(*symbols):
                time = float(np.interp(frame.t + grid[0], grid, t) + begin)
                if frame.strict and left <= time < left + step:
                    frames.append([time, frame.clock - zero, frame.quality])
    return frames


def readings(frames):
    # The three isolated day errors retain the correct second of day.
    bad = [i for i, (_, label, _) in enumerate(frames) if label < 0]
    if len(bad) != 3 or any(not (frames[i-1][1] + 1 == frames[i][1] + 300*86400
                                  == frames[i+1][1] - 1) for i in bad):
        raise ValueError("Unexpected day conflict")
    data = {k: t for t, k, _ in frames if t >= START - .001 and k >= 0}
    if (list(data) != [k for t, k, _ in frames if t >= START - .001 and k >= 0]
            or min(data) != FIRST or max(data) != LAST or abs(data[FIRST] - START) > .001):
        raise ValueError("Changed clock coverage")
    return data


def extend(arrays, offset, passes):
    a, b = map(readings, passes)
    labels = np.array(sorted(a.keys() & b.keys()))
    times = np.array([a[k] for k in labels])
    disagreement = max(abs(a[k] - b[k]) for k in labels)
    if len(labels) < 2000 or disagreement > .001 or np.max(np.diff(times)) > 6:
        raise ValueError("Unconfirmed strict labels")
    times[0] = START
    # Retain the transition and both endpoints. Test alternating seconds
    # and all single-pass labels against the actual serialized grid.
    train = np.arange(len(times)) % 2 == 0
    train[[0, 1, 2, -1]] = True
    tx, ty = times[train], labels[train]
    slopes = PchipInterpolator(tx, ty).derivative()(tx)
    slopes[[0, -1]] = 1.
    curve = CubicHermiteSpline(tx, ty, slopes)
    x, y, rate = arrays
    stop = tx[-1]
    grid = np.unique(np.r_[x, tx])
    out = np.interp(grid, x, y)
    speed = np.interp(grid, x, rate)
    middle = (grid > START) & (grid <= stop)
    out[middle] = curve(grid[middle]) - offset
    speed[middle] = curve.derivative()(grid[middle])
    out[grid > stop] = grid[grid > stop] - stop + LAST - offset
    held = sorted((a.keys() | b.keys()) - set(ty))
    errors = [max(abs(np.interp(d[k], grid, out) + offset - k)
                  for d in (a, b) if k in d) * 1000 for k in held]
    # This measured slowdown exceeds the automatic 5 percent speech-fit
    # limit. Require direct label support and check the local rate throughout.
    if (not np.all(np.diff(out) > 0) or not np.all((speed > .90) & (speed < 1.02))
            or len(held) < 1000 or np.percentile(errors, 99) > 25 or max(errors) > 50
            or np.max(abs(np.interp(tx, grid, out) + offset - ty)) > 1e-7):
        raise ValueError("Failed slow-tail clock check")
    audit = dict(matched=len(labels), max_difference_ms=1000*disagreement,
                 held_out_ms=dict(count=len(held), p99=float(np.percentile(errors, 99)), max=max(errors)),
                 min_rate=float(min(speed)), max_rate=float(max(speed)))
    return (grid, out, speed), np.column_stack((tx, ty)).tolist(), audit


def main():
    tape = Tape(Path("F:/30-track-processing-metadata"), "A12_T597")
    root = tape.processing / "interval_candidates" / tape.name
    base = root / "9e0ef6908a5637e0c477"
    plan, arrays = check_timing(base, tape.name)
    model = read(base / "curve.json")
    review = model["validation"]
    binding = review["binding"]
    identity = binding["inputs"]["channels"]["30"]["identity"]
    wav = tape.default_work(Path("F:/")) / identity["relpath"]
    if (digest(base / "plan.json") != BASE or binding != plan["evidence"]
            or digest(base / "head_rows.json") != binding["rows"]
            or interval_timing.reference(tape) != binding["native"]
            or digest(wav) != identity["content_sha256"] or identity["canonical_origin_s"] != 0
            or binding["recovery_code"]["decoder"] != irig_timing.code_sha()):
        raise ValueError("Different T597 inputs")
    zero = read(tape.base / "shared/range-zero.json")["range_zero_s"]
    passes = [decode(wav, zero, 950, 57960, 100), decode(wav, zero, 1000, 57945, 80)]
    segments = plan["get_placement"]["segments"]
    offset = segments[-1]["get_equals_output_plus_s"]
    (x, y, rate), group, audit = extend(arrays, offset, passes)
    stop = group[-1][0]
    binding["tail_review"] = dict(base=BASE, script=digest(Path(__file__)), **audit)
    plan["evidence"] = model["binding"] = binding
    review["groups"].append(group)
    review["unsupported"][-1][0] = stop
    plan["review_flags"]["unsupported"] = review["unsupported"]
    review["fit"]["slow_tail"] = dict(strict_950=passes[0], strict_1000=passes[1], **audit)
    model["chosen_validation"] = review["fit"]
    model["anchors"].extend(dict(input_seconds=t, get_s=k) for t, k in group)
    model["output_duration_seconds"] = float(y[-1])
    plan["support"]["covered_intervals_s"].append([START, stop])
    plan["support"]["unsupported"] = review["unsupported"]
    model["support"] = plan["support"]
    segments.append(dict(segment=len(segments), tape_start_s=START, tape_end_s=stop,
                         get_equals_output_plus_s=offset, first_get_s=FIRST, last_get_s=LAST))
    dest = root / interval_timing.irig_rows.key(binding)[:20]
    data = io.BytesIO()
    np.savez_compressed(data, input_seconds=x, output_seconds=y, recorded_speed_ratio=rate)
    put(dest / "timing_map.npz", data.getvalue())
    put(dest / "head_rows.json", (base / "head_rows.json").read_bytes())
    put(dest / "review.json", encoded(review))
    put(dest / "curve.json", encoded(model))
    plan["artifacts"] = {k: digest(dest / k) for k in plan["artifacts"]}
    put(dest / "plan.json", encoded(plan))
    check_timing(dest, tape.name)
    print(dest, digest(dest / "plan.json"), audit)


if __name__ == "__main__":
    main()
