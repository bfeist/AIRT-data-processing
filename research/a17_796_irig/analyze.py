"""Read-only: consistency of the decoded 796-AAA frames, with the stage-07i time-code curve.

Strict frames are put on a forward timeline (forward seconds = file duration - file seconds for a
time-reversed file) and given to ``irig_timing.IrigCurve``: rate trend removed, NARA chains and
recorder-stop segments, 10 s binned smoothing spline. Prints the segments, coverage, speed and
frame residuals, and the GMT span on the 1972 calendar.

  uv run python research/a17_796_irig/analyze.py research/a17_796_irig/out/796-AAA_reversed.json
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
for p in ('scripts/00_common', 'scripts/30-track/07_retime', 'scripts/sg-audio/01_sg-nara', 'scripts'):
    sys.path.insert(0, str(REPO / p))
import irig_timing  # noqa: E402

YEAR0 = datetime(1972, 1, 1, tzinfo=timezone.utc)  # IRIG day 1 = Jan 1; 1972 is a leap year


def gmt(clock_s):
    return (YEAR0 + timedelta(seconds=float(clock_s))).strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]


def main():
    path = Path(sys.argv[1])
    rec = json.loads(path.read_text(encoding='utf-8'))
    cols = rec['columns']
    F = [dict(zip(cols, r)) for r in rec['frames']]
    strict = [f for f in F if f['strict']]
    dur = rec['duration_s']
    t = np.array([dur - f['t_file_s'] if rec['reverse'] else f['t_file_s'] for f in strict])
    clock = np.array([(f['day'] - 1) * 86400 + f['hours'] * 3600 + f['minutes'] * 60 + f['seconds'] for f in strict], float)
    o = np.argsort(t)
    t, clock = t[o], clock[o]
    print(f'{path.name}: {len(F)} candidates, {len(strict)} strict frames over {dur:.0f} s '
          f'({"time-reversed file, forward seconds" if rec["reverse"] else "forward file"})')
    days = np.bincount([f['day'] for f in strict])
    print('day-of-year votes:', {d: int(n) for d, n in enumerate(days) if n})
    curve = irig_timing.IrigCurve(t, clock)
    used = sum(s['frames'] for s in curve.segments)
    print(f'IrigCurve: {len(curve.segments)} segment(s), {used} frames used, {curve.rejected} rejected; '
          f'median rate trend {curve.r0 * 1e6:+.0f} ppm (clock seconds per tape second - 1)')
    for k, s in enumerate(curve.segments):
        cov = sum(b - a for a, b in s['covered'])
        idx = s['idx']
        res = clock[idx] - curve.gmt(k, t[idx])
        print(f'  segment {k}: forward {s["first_t"]:8.1f}-{s["last_t"]:8.1f} s, {s["frames"]} frames, '
              f'covered {cov:.0f} s in {len(s["covered"])} span(s); GMT {gmt(curve.gmt(k, s["first_t"]))} .. '
              f'{gmt(curve.gmt(k, s["last_t"]))}; residual rms {s["residual_rms_ms"]} ms, p99 {s["residual_p99_ms"]} ms')
        g = np.arange(s['first_t'], s['last_t'], 600.0)
        if len(g):
            print('    speed (clock s per file s) every 10 min:', ' '.join(f'{v:.4f}' for v in curve.rate(k, g)))
    for d in curve.dropped_segments:
        print('  dropped (misreads):', d)


if __name__ == '__main__':
    main()
