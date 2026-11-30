"""Read-only: NARA IRIG-B decoder with a weak-signal front end, for a faint time code under speech.

The symbol tracker, slicer and strict frame check are the project's (``nara_irig.symbols`` and
``nara_irig.frames_from_symbols``). Only the envelope differs: the carrier is located per block
(it runs ~1 % fast and drifts on these transfers), demodulated at that frequency and low-passed
narrowly (``--lp``), so far less speech reaches the slicer than through the stock 600-1500 Hz /
400 Hz front end. Optional ``--coherent``: a slow phase track of the carrier and the in-phase
component instead of the magnitude (no noise rectification).

  uv run python research/a17_796_irig/weak_decode.py FILE --start 3600 --seconds 600 --out frames.json
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy import signal

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/sg-audio/01_sg-nara'))
import nara_irig  # noqa: E402

SR = 8000  # nara_irig.ENV_RATE: the envelope is produced directly at the tracker's rate


def carrier_track(x, block_s=2.0):
    """Peak frequency near 1 kHz per block (interpolated FFT peak), smoothed."""
    n = int(block_s * SR)
    win = np.hanning(n)
    fs, ts = [], []
    for a in range(0, len(x) - n + 1, n // 2):
        X = np.abs(np.fft.rfft(x[a:a + n] * win, 8 * n))
        f = np.fft.rfftfreq(8 * n, 1 / SR)
        b = (f > 960) & (f < 1060)
        fs.append(f[b][np.argmax(X[b])])
        ts.append((a + n / 2) / SR)
    fs = signal.medfilt(np.asarray(fs), 5) if len(fs) >= 5 else np.asarray(fs)
    return np.asarray(ts), fs


def envelope(x, lp, coherent):
    ts, fs = carrier_track(x)
    t = np.arange(len(x)) / SR
    finst = np.interp(t, ts, fs)
    phase = 2 * np.pi * np.cumsum(finst) / SR
    bb = x * np.exp(-1j * phase)
    bb = signal.sosfiltfilt(signal.butter(4, lp, fs=SR, output='sos'), bb)
    if not coherent:
        return np.abs(bb), fs
    # slow phase track: residual carrier phase from a heavily smoothed bb (flutter passes, symbols do not)
    ref = signal.sosfiltfilt(signal.butter(2, 8, fs=SR, output='sos'), bb)
    return np.real(bb * np.exp(-1j * np.angle(ref))), fs


def decode(path, start, seconds, lp, coherent, block_s=60.0, channel=0):
    frames = {}
    fc_all = []
    ov = 3.0
    a = start
    end = start + seconds
    import subprocess
    while a < end:
        d = min(block_s + ov, end - a)
        cmd = ['ffmpeg', '-v', 'error', '-nostdin', '-ss', f'{a:.3f}', '-t', f'{d:.3f}', '-i', path,
               '-af', f'pan=mono|c0=c{channel}', '-f', 'f32le', '-ac', '1', '-ar', str(SR), '-']
        x = np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.float32).astype(float)
        if len(x) < 2 * SR:
            break
        env, fs = envelope(x, lp, coherent)
        fc_all.append(float(np.median(fs)))
        times = a + np.arange(len(env)) / SR
        tr, code, qual = nara_irig.symbols(times, env)
        for f in nara_irig.frames_from_symbols(tr, code, qual):
            if (a == start or f.t >= a + 0.5) and f.t < a + block_s + 0.5:
                key = int(round(f.t * 2))
                if key not in frames or (f.strict, f.quality) > (frames[key].strict, frames[key].quality):
                    frames[key] = f
        a += block_s
    return sorted(frames.values(), key=lambda f: f.t), fc_all


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('file')
    ap.add_argument('--start', type=float, default=0.0)
    ap.add_argument('--seconds', type=float, default=600.0)
    ap.add_argument('--lp', type=float, default=150.0)
    ap.add_argument('--coherent', action='store_true')
    ap.add_argument('--out', type=Path)
    args = ap.parse_args()
    frames, fc = decode(args.file, args.start, args.seconds, args.lp, args.coherent)
    strict = [f for f in frames if f.strict]
    print(f'lp {args.lp:g} Hz coherent={args.coherent}: {len(frames)} candidates, {len(strict)} strict '
          f'in {args.seconds:.0f} s; carrier {min(fc):.2f}-{max(fc):.2f} Hz')
    for f in strict[:5] + strict[-3:]:
        print(f'  t={f.t:10.3f}  day {f.day:3d} {f.hours:02d}:{f.minutes:02d}:{f.seconds:02d}  q={f.quality:.2f}')
    if args.out:
        args.out.write_text(json.dumps(dict(file=args.file, start=args.start, seconds=args.seconds, lp=args.lp,
                                            coherent=args.coherent, carrier_hz=fc,
                                            frames=[f.row() for f in frames]), indent=1) + '\n',
                            encoding='utf-8', newline='\n')


if __name__ == '__main__':
    main()
