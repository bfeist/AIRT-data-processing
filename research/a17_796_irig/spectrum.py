"""Read-only: PSD near the IRIG-B carrier (600-1500 Hz) in excerpts of an MP3, per stereo channel.

  uv run python research/a17_796_irig/spectrum.py FILE [starts_s] [seconds]
"""
import subprocess
import sys

import numpy as np
from scipy import signal

SR = 8000


def read(path, start, dur, ch):
    cmd = ['ffmpeg', '-v', 'error', '-nostdin', '-ss', str(start), '-t', str(dur), '-i', path,
           '-af', f'pan=mono|c0=c{ch}', '-f', 'f32le', '-ac', '1', '-ar', str(SR), '-']
    return np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.float32)


def main():
    path = sys.argv[1]
    starts = [float(s) for s in (sys.argv[2] if len(sys.argv) > 2 else '600,3600,7200').split(',')]
    dur = float(sys.argv[3]) if len(sys.argv) > 3 else 60
    for start in starts:
        for ch in (0, 1):
            x = read(path, start, dur, ch).astype(float)
            f, p = signal.welch(x, SR, nperseg=SR * 2)
            band = (f > 600) & (f < 1500)
            db = 10 * np.log10(p + 1e-20)
            floor = np.median(db[band])
            k = np.argsort(db[band])[::-1][:6]
            peaks = ', '.join(f'{f[band][i]:.1f} Hz +{db[band][i] - floor:.1f} dB' for i in sorted(k))
            rms = 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-12)
            print(f'{start:7.0f}s c{ch} rms {rms:6.1f} dBFS | {peaks}')


if __name__ == '__main__':
    main()
