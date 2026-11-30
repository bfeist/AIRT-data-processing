"""Weak-signal IRIG-B front end: the carrier as the clock.

IRIG-B's 1 kHz carrier is phase-locked to its code: a symbol is 10 carrier cycles, a frame 1000.
The carrier line on 796-AAA is narrow (most of its power within +/-0.25 Hz over a minute), so a
slow phase track holds through speech that buries the pulses. Each carrier cycle then gets one
coherent amplitude (in-phase mean over the cycle), and everything after that is bookkeeping in
cycle numbers: symbol phase (cycle mod 10) and frame phase (cycle mod 1000) are found by folding.
"""
import subprocess

import numpy as np
from scipy import signal

SR = 8000
CYCLES_PER_SYMBOL = 10
CYCLES_PER_FRAME = 1000


def read(path, start, dur, channel=0):
    cmd = ['ffmpeg', '-v', 'error', '-nostdin', '-ss', f'{start:.3f}', '-t', f'{dur:.3f}', '-i', str(path),
           '-af', f'pan=mono|c0=c{channel}', '-f', 'f32le', '-ac', '1', '-ar', str(SR), '-']
    return np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.float32).astype(float)


def coarse_carrier(x, block_s=4.0):
    n = int(block_s * SR)
    win = np.hanning(n)
    ts, fs = [], []
    for a in range(0, max(1, len(x) - n + 1), n // 2):
        seg = x[a:a + n]
        if len(seg) < n:
            break
        X = np.abs(np.fft.rfft(seg * win, 8 * n))
        f = np.fft.rfftfreq(8 * n, 1 / SR)
        b = (f > 960) & (f < 1060)
        fs.append(f[b][np.argmax(X[b])])
        ts.append((a + n / 2) / SR)
    fs = np.asarray(fs)
    if len(fs) >= 5:
        fs = signal.medfilt(fs, 5)
    return np.asarray(ts), fs


def phase_track(x, loop_hz=2.0):
    """Carrier phase (radians, unwrapped) and carrier magnitude at every sample."""
    ts, fs = coarse_carrier(x)
    t = np.arange(len(x)) / SR
    phi0 = 2 * np.pi * np.cumsum(np.interp(t, ts, fs)) / SR
    bb = x * np.exp(-1j * phi0)
    r = signal.sosfiltfilt(signal.butter(2, loop_hz, fs=SR, output='sos'), bb)
    return phi0 + np.unwrap(np.angle(r)), np.abs(r)


def cycle_amplitudes(x, phi, theta=0.0, lp_hz=600.0):
    """(first cycle number, in-phase amplitude per carrier cycle). Cycle k spans phase
    2*pi*(k + theta) .. 2*pi*(k + 1 + theta)."""
    i = signal.sosfiltfilt(signal.butter(4, lp_hz, fs=SR, output='sos'), x * np.exp(-1j * phi)).real
    c = phi / (2 * np.pi) - theta
    k = np.floor(c).astype(np.int64)
    k0 = k[0] + 1
    sel = (k >= k0) & (k < k[-1])
    idx = k[sel] - k0
    amp = np.bincount(idx, i[sel]) / np.maximum(np.bincount(idx), 1)
    return int(k0), amp


def fold(amp, k0, period):
    """Mean amplitude by cycle number modulo ``period`` (index 0 = cycle numbers == 0 mod period)."""
    ph = (k0 + np.arange(len(amp))) % period
    return np.bincount(ph, amp, period) / np.bincount(ph, None, period)


# ------------------------------------------------------------------ IRIG-B frame template
MARKS = np.r_[0, np.arange(9, 100, 10)]
ZEROS = np.array([5, 14, 18, 24, 27, 28, 34, 42, 43, 44, 45, 46, 47, 48, 98])  # unused positions, always 0
HIGH_CYCLES = {0: 2, 1: 5, 2: 8}


def template(reverse=False):
    """Expected per-cycle level (+1 high, -1 low, 0 unknown) over one frame, Pr at cycle 0."""
    t = np.zeros(CYCLES_PER_FRAME)
    for s in range(100):
        w = t[s * 10:(s + 1) * 10]
        if s in MARKS:
            w[:8], w[8:] = 1, -1
        elif s in ZEROS:
            w[:2], w[2:] = 1, -1
        else:
            w[:2], w[5:8], w[8:] = 1, 0, -1   # 0 or 1: cycles 2-4 unknown, 5-9 low
            w[2:5] = 0
    return t[::-1].copy() if reverse else t


def frame_phase(profile):
    """(offset, reverse, score, runner-up ratio): cycle offset of Pr's leading edge in ``profile``
    (the fold of cycle number mod 1000) by circular correlation with the template."""
    p = profile - profile.mean()
    best = []
    for rev in (False, True):
        t = template(rev)
        c = np.real(np.fft.ifft(np.fft.fft(p) * np.conj(np.fft.fft(t))))
        c /= np.linalg.norm(p) * np.linalg.norm(t) + 1e-12
        best.append((c, rev))
    out = []
    for c, rev in best:
        k = int(np.argmax(c))
        out.append((float(c[k]), k, rev, c))
    out.sort(key=lambda r: -r[0])
    score, k, rev, c = out[0]
    other = np.delete(c, np.r_[k - 5:k + 6] % len(c))
    return dict(offset=k, reverse=rev, score=score, other_direction=out[1][0],
                contrast=float(score / np.max(np.abs(other))))


# ------------------------------------------------------------------ symbols from cycles
SYMBOL_SHAPE = np.r_[1, 1, .6, .6, .6, .15, .15, .15, 0, 0]  # mean level of a typical symbol mix, by cycle


def symbol_phase(amp, k0):
    """Cycle number (mod 10) of a symbol's leading edge, from the fold of ``amp`` at 10 cycles."""
    p = fold(amp, k0, CYCLES_PER_SYMBOL)
    p = p - p.mean()
    s = SYMBOL_SHAPE - SYMBOL_SHAPE.mean()
    c = [float(np.dot(np.roll(p, -k), s)) for k in range(10)]
    k = int(np.argmax(c))
    return k, c[k] / (np.linalg.norm(p) * np.linalg.norm(s) + 1e-12)


def symbols_from_cycles(amp, k0, window_symbols=1000, level_symbols=100):
    """(symbol start cycle numbers, code 0/1/2, quality) along a cycle-amplitude stream.

    Symbol phase is fitted per window of ``window_symbols`` (re-fitted so a phase-track cycle slip
    costs one window at most). Levels: the local means of cycles 0-1 (always high) and 8-9
    (always low) over ``level_symbols`` symbols. A symbol is P when cycles 5-7 are above the
    midpoint, 1 when cycles 2-4 are, else 0; quality is the smaller distance from the midpoint
    (in units of the high-low span), as in ``nara_irig``.
    """
    starts, codes, quals = [], [], []
    n = len(amp)
    w = window_symbols * CYCLES_PER_SYMBOL
    for a in range(0, n - CYCLES_PER_SYMBOL, w):
        seg = amp[a:min(n, a + w + CYCLES_PER_SYMBOL)]
        ph, _ = symbol_phase(seg, k0 + a)
        first = (ph - (k0 + a)) % CYCLES_PER_SYMBOL
        m = (len(seg) - first) // CYCLES_PER_SYMBOL
        m = min(m, window_symbols)
        if m < 2:
            continue
        S = seg[first:first + m * CYCLES_PER_SYMBOL].reshape(m, CYCLES_PER_SYMBOL)
        k = np.ones(min(level_symbols, m)) / min(level_symbols, m)
        hi = np.convolve(S[:, :2].mean(1), k, mode='same')
        lo = np.convolve(S[:, 8:].mean(1), k, mode='same')
        span = np.where(np.abs(hi - lo) > 1e-12, hi - lo, 1e-12)
        u1 = (S[:, 2:5].mean(1) - lo) / span
        u2 = (S[:, 5:8].mean(1) - lo) / span
        code = np.where(u2 > .5, 2, np.where(u1 > .5, 1, 0)).astype(np.int8)
        q = np.where(code == 2, np.minimum(u1, u2) - .5, np.where(code == 1, np.minimum(u1 - .5, .5 - u2),
                                                                    np.minimum(.5 - u1, .5 - u2)))
        starts.append(k0 + a + first + CYCLES_PER_SYMBOL * np.arange(m))
        codes.append(code)
        quals.append(q)
    return np.concatenate(starts), np.concatenate(codes), np.concatenate(quals)
