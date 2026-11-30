"""Read-only: decode a faint IRIG-B track with the carrier-clock front end and the NARA frame check.

Blocks of the MP3 are phase-tracked (``carrier_clock``), cut into per-cycle amplitudes, turned into
symbols, and framed and validated by ``nara_irig.frames_from_symbols`` (strict: all 11 markers,
no stray marker, fields in range, SBS equal to h:m:s). ``--reverse`` decodes a time-reversed
file: cycle amplitudes are reversed before symbol slicing, and frame times are reported both in
file seconds and as forward seconds (file duration minus file seconds).

  uv run python research/a17_796_irig/decode.py FILE --reverse --start 3600 --seconds 600 --out x.json
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

import carrier_clock as cc

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/sg-audio/01_sg-nara'))
import nara_irig  # noqa: E402


def duration_of(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(out)


THETAS = tuple(np.arange(8) / 8)  # cycle-boundary alignments tried per block (union of frames)


def decode_block(path, start, seconds, reverse, thetas=THETAS):
    """Frames of one block, every cycle alignment in ``thetas`` tried; the best frame per second kept."""
    x = cc.read(path, start, seconds)
    if len(x) < 4 * cc.SR:
        return [], None
    phi, mag = cc.phase_track(x)
    best, stats = {}, None
    for th in thetas:
        frames, st = _decode_aligned(x, phi, start, reverse, th)
        stats = stats or st
        for f in frames:
            key = int(round(f.t * 2))
            if key not in best or (f.strict, f.quality) > (best[key].strict, best[key].quality):
                best[key] = f
    return sorted(best.values(), key=lambda f: f.t), stats


def _decode_aligned(x, phi, start, reverse, theta):
    k0, amp = cc.cycle_amplitudes(x, phi, theta)
    # sample time of each cycle start (phase = 2*pi*(k + theta))
    cyc_phase = 2 * np.pi * (k0 + np.arange(len(amp) + 1) + theta)
    t_cyc = start + np.interp(cyc_phase, phi, np.arange(len(x)) / cc.SR)
    if reverse:
        # a reversed file: forward cycle j is file cycle (N-1-j); its leading edge is the file
        # cycle's end
        amp = amp[::-1]
        t_cyc = t_cyc[::-1]
        k0 = 0
    sc, code, qual = cc.symbols_from_cycles(amp, k0 if not reverse else 0)
    idx = sc - (k0 if not reverse else 0)
    t_sym = t_cyc[idx]
    if reverse:
        # frames_from_symbols checks 10 ms spacing on increasing times: use forward time
        t_sym = -t_sym
    frames = nara_irig.frames_from_symbols(t_sym, code, qual)
    fc = float(np.diff(phi[[0, -1]])[0] / 2 / np.pi / (len(x) / cc.SR))
    stats = dict(start=start, seconds=round(len(x) / cc.SR, 3), carrier_hz=round(fc, 3),
                 symbols=int(len(code)), codes=np.bincount(code, minlength=3).tolist(),
                 median_quality=round(float(np.median(qual)), 3))
    return frames, stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('file')
    ap.add_argument('--reverse', action='store_true')
    ap.add_argument('--start', type=float, default=0.0)
    ap.add_argument('--seconds', type=float)
    ap.add_argument('--block', type=float, default=60.0)
    ap.add_argument('--out', type=Path)
    args = ap.parse_args()
    dur = duration_of(args.file)
    end = dur if args.seconds is None else min(dur, args.start + args.seconds)
    frames, blocks = {}, []
    a = args.start
    while a < end - 2:
        fr, st = decode_block(args.file, a, min(args.block + 2.0, end - a), args.reverse)
        if st is None:
            break
        st['candidates'] = len(fr)
        st['strict'] = sum(f.strict for f in fr)
        blocks.append(st)
        for f in fr:
            t_file = -f.t if args.reverse else f.t
            key = int(round(t_file * 2))
            if key not in frames or (f.strict, f.quality) > (frames[key][0].strict, frames[key][0].quality):
                frames[key] = (f, t_file)
        print(f"{a:8.0f}s carrier {st['carrier_hz']:.2f} Hz  codes {st['codes']}  q {st['median_quality']:+.2f}  "
              f"candidates {st['candidates']:3d}  strict {st['strict']:3d}", flush=True)
        a += args.block
    rows = sorted(frames.values(), key=lambda r: r[1] if not args.reverse else -r[1])
    strict = [r for r in rows if r[0].strict]
    print(f'total: {len(rows)} candidates, {len(strict)} strict')
    for f, t in strict[:6] + strict[-3:]:
        print(f'  file {t:10.3f} s  day {f.day:3d} {f.hours:02d}:{f.minutes:02d}:{f.seconds:02d}  q {f.quality:.2f}')
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        rec = dict(file=args.file, reverse=args.reverse, duration_s=dur, start=args.start, end=end, blocks=blocks,
                   columns=['t_file_s', 'day', 'hours', 'minutes', 'seconds', 'sbs', 'quality', 'strict', 'marks'],
                   frames=[[round(t, 5), f.day, f.hours, f.minutes, f.seconds, f.sbs, round(f.quality, 3), f.strict,
                            f.marks] for f, t in rows])
        args.out.write_text(json.dumps(rec, separators=(',', ':')) + '\n', encoding='utf-8', newline='\n')


if __name__ == '__main__':
    main()
