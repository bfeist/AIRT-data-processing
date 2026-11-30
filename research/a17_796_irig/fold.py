"""Read-only: is there IRIG-B under the speech? Narrowband envelope around the carrier, its symbol-rate
line, and the envelope folded at the measured symbol period (forward IRIG: a common rising edge at
phase 0 and falls at 2/5/8 ms; time-reversed audio shows the mirror image).

  uv run python research/a17_796_irig/fold.py FILE START_S DURATION_S
"""
import sys

import numpy as np
from scipy import signal

from spectrum import read

SR = 8000


def carrier(x):
    f, p = signal.welch(x, SR, nperseg=SR * 4)
    b = (f > 950) & (f < 1060)
    return float(f[b][np.argmax(p[b])])


def envelope(x, fc, bw=150.0):
    n = np.arange(len(x))
    bb = x * np.exp(-2j * np.pi * fc * n / SR)
    bb = signal.sosfiltfilt(signal.butter(4, bw, fs=SR, output='sos'), bb)
    return np.abs(bb)


def main():
    path, start, dur = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
    x = read(path, start, dur, 0).astype(float)
    fc = carrier(x)
    e = envelope(x, fc)
    ed = e - e.mean()
    f, p = signal.welch(ed, SR, nperseg=SR * 8)
    b = (f > 90) & (f < 110)
    fs_sym = float(f[b][np.argmax(p[b])])
    snr = 10 * np.log10(p[b].max() / np.median(p[b]))
    fb = (f > 0.5) & (f < 1.5)
    print(f'carrier {fc:.2f} Hz (x{fc / 1000:.4f}); envelope line {fs_sym:.3f} Hz +{snr:.1f} dB; '
          f'ratio {fc / fs_sym:.2f} (IRIG-B: 10.00)')
    # refine the symbol rate from carrier speed, fold
    P = SR / (fc / 10)
    ph = (np.arange(len(e)) % P) / P
    bins = np.minimum((ph * 80).astype(int), 79)
    prof = np.bincount(bins, e, 80) / np.bincount(bins, None, 80)
    prof = (prof - prof.min()) / (np.ptp(prof) + 1e-12)
    k0 = int(np.argmax(np.diff(np.r_[prof, prof[0]])))  # sharpest rise
    prof = np.roll(prof, -k0 - 1)
    print('folded symbol profile (0.125 ms bins, starting after the sharpest rise):')
    print(''.join(' .:-=+*#%@'[min(9, int(v * 9.99))] for v in prof))


if __name__ == '__main__':
    main()
