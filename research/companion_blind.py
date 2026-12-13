"""Blind fragment comparison. T306 native measurements are read only after the fit."""

from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict, Counter
from companion_excerpt import BASE, runner
import numpy as np
import companion_fit as fit
import irig_rows
import irig_samples


def audio(root):
    return {int(p.stem[2:]): p for p in root.glob("CH*.wav") if p.stem != "CH30"}


def measure(root):
    paths = audio(root)
    rows = [dict(channel=k, wav=str(p), origin_s=0.0) for k, p in paths.items()]

    def block(i):
        path = root / f"gcc/{i}.json"
        if not path.exists():
            runner.put(path, runner.encoded(irig_rows.scan_block(rows, 1800, i)))
        return runner.read(path)

    with ThreadPoolExecutor(4) as pool:
        peaks = [e for group in pool.map(block, range(6)) for e in group]
    votes = defaultdict(list)
    for at, a, b, lag, score, db, rival, _ in peaks:
        if not 3 < at % 60 < 49 or at // 60 % 5 == 2:
            continue
        if 1.2 < abs(lag) < 1.6 and abs(score) > 0.09 and abs(score) > 1.6 * rival:
            votes[a].append((at, lag))
            votes[b].append((at, -lag))
    counts = Counter(round(abs(v), 2) for group in votes.values() for _, v in group)
    print(root.name, counts.most_common(5), flush=True)
    if not counts:
        return {}
    mode = counts.most_common(1)[0][0]
    shifts = {}
    for ch, events in votes.items():
        good = [(at, v) for at, v in events if abs(abs(v) - mode) < 0.02]
        if (
            len({at for at, v in good}) >= 3
            and abs(np.mean([np.sign(v) for _, v in good])) > 0.7
        ):
            shifts[ch] = max(0.0, -float(np.median([v for _, v in good])))
    print(shifts, flush=True)
    return shifts


def transcripts(root):
    return {
        i: runner.read(p.with_suffix(".words.json"))
        for i, p in audio(root).items()
        if p.with_suffix(".words.json").exists()
    }


def placement(root):
    report = runner.read(root / "clock-v2/verified.json")
    data = np.load(root / "clock-v2/waveform/tape_map.npy", mmap_mode="r")
    # Convert raw sample positions to verified output time using the native inverse.
    plan = runner.read(root / "clock-v2/waveform/plan.json")
    ticks = np.arange(0, int(plan["map"]["output_duration_seconds"] * 8000) - 80, 80)
    raw = irig_samples.unpack(data, 0, int(ticks[-1]) + 1)[::80] / 8000
    return lambda t: np.interp(t, raw, ticks / 8000) + report["clock_zero_s"]


def run():
    left, right = BASE / "A9_T306", BASE / "A9_T307"
    x, y = audio(left), audio(right)
    sx, sy = measure(left), measure(right)
    if any(len(transcripts(r)) != len(audio(r)) for r in (left, right)):
        raise ValueError("Pending transcript channels")
    anchors = [
        e
        for e in fit.leads(transcripts(left), transcripts(right))
        if e[2] in sx and e[3] in sy
    ]
    print(
        "leads",
        len(anchors),
        Counter((i, j) for _, _, i, j in anchors).most_common(12),
        flush=True,
    )
    ref = placement(right)

    def find(row):
        u, v, i, j = row
        a, b = fit.clip(x[i], u - 0.1, 1600), fit.clip(y[j], v - 1.6, 25600)
        if a is None or b is None:
            return
        hits = [
            r
            for rate in np.arange(0.98, 1.021, 0.004)
            if (r := fit.correlate(a, b, rate))
        ]
        if hits:
            lag, score = max(hits, key=lambda t: t[1])
            return [u, v + lag, score, i, j]

    with ThreadPoolExecutor(6) as pool:
        hits = [r for r in pool.map(find, anchors) if r]
    print(
        "matched",
        len(hits),
        Counter((i, j) for _, _, _, i, j in hits).most_common(16),
        flush=True,
    )
    events = [
        [u - sx[i], float(ref(v - sy[j])), score, i, j]
        for u, v, score, i, j in hits
        if i in sx and j in sy
    ]
    print("resolved", len(events), events[:5], flush=True)
    runner.put(
        BASE / "blind_matches_all.json",
        runner.encoded(dict(hits=hits, events=events, sx=sx, sy=sy)),
        replace=True,
    )
    return events


def compare(events):
    from scipy.interpolate import CubicHermiteSpline, PchipInterpolator

    result = fit.solve(events, 1800, raw=True)
    runner.put(BASE / "blind_fit_all.json", runner.encoded(result), replace=True)
    # Unseal only after the trained curve is frozen.
    truth = placement(BASE / "A9_T306")
    errors = []
    for group in result["groups"]:
        a, b = np.asarray(group).T
        slope = PchipInterpolator(a, b).derivative()(a)
        slope[[0, -1]] = result["nominal"]
        grid = np.arange(a[0], a[-1], 0.1)
        errors.extend(CubicHermiteSpline(a, b, slope)(grid) - truth(grid))
    report = dict(
        native_ms=fit.stats(errors),
        held_ms=result["residual_ms"],
        coverage_s=result["coverage_s"],
        discontinuities=result["discontinuities"],
        unsupported=result["unsupported"],
        anchors=result["anchors"],
    )
    print(report)
    runner.put(BASE / "blind_report_all.json", runner.encoded(report), replace=True)


if __name__ == "__main__":
    compare(run())
