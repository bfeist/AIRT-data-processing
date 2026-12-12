"""Sample-domain IRIG inverse map and fractional-delay renderer."""
from functools import lru_cache

import numpy as np
from numba import njit
from scipy import signal
from scipy.interpolate import CubicSpline

METHOD = "irig-b-waveform-v3"
SR = 8000
WIDTH = 64
PACKED = np.dtype([("base", "<f8"), ("step", "<f8"), ("unit", "<f8"),
                   ("residual", "<i2", WIDTH)])
PHASES = 8192
RADIUS = 16


@lru_cache(maxsize=1)
def weights():
    """Tabulate the existing 8x Kaiser FIR + cubic spline impulse response."""
    impulse = np.zeros(65)
    impulse[32] = 1
    wave = signal.resample_poly(impulse, 8, 1, window=("kaiser", 8.6))
    spline = CubicSpline(np.arange(len(wave))/8 - 32, wave)
    offsets = np.arange(1-RADIUS, RADIUS+1)
    return spline(np.arange(PHASES+1)[:, None]/PHASES - offsets)


@njit(cache=True, nogil=True)
def _filter(x, positions, table):
    y = np.empty(len(positions))
    for i, p in enumerate(positions):
        center = int(np.floor(p))
        phase = (p-center)*PHASES
        k = int(phase)
        f = phase-k
        a = b = 0.
        for j in range(2*RADIUS):
            sample = x[center+j+1]
            a += sample * table[k, j]
            b += sample * table[k+1, j]
        y[i] = a + f*(b-a)
    return y


def resample(x, positions):
    if not np.isfinite(positions).all() or positions.min() < -1e-6 or positions.max() > len(x)-1+1e-6:
        raise ValueError("Unavailable IRIG source samples")
    return _filter(np.pad(x, RADIUS), positions, weights())


def pack(samples):
    """Store a line and quantized residuals per 64 native output ticks."""
    tail = -len(samples) % WIDTH
    if tail:
        samples = np.r_[samples, samples[-1]+np.arange(1, tail+1)*np.diff(samples[-2:])[0]]
    values = samples.reshape(-1, WIDTH)
    result = np.empty(len(values), PACKED)
    result["base"] = values[:, 0]
    result["step"] = (values[:, -1]-values[:, 0])/(WIDTH-1)
    residual = values-values[:, :1]-result["step"][:, None]*np.arange(WIDTH)
    result["unit"] = np.maximum(1e-15, np.max(abs(residual), axis=1)/32767)
    result["residual"] = np.rint(residual/result["unit"][:, None])
    return result


def unpack(data, start, stop):
    block = data[start//WIDTH:(stop+WIDTH-1)//WIDTH]
    values = (block["base"][:, None] + block["step"][:, None]*np.arange(WIDTH)
              + block["unit"][:, None]*block["residual"])
    return values.ravel()[start % WIDTH:start % WIDTH+stop-start]


def validate(data, plan):
    spec = plan["map"]
    count = spec["ticks"]
    if (data.dtype != PACKED or data.shape != ((count+WIDTH-1)//WIDTH,)
            or count != int(spec["output_duration_seconds"]*SR)+1
            or not spec["frame_anchored"] or spec["duration_anchored"]):
        raise ValueError("Invalid waveform map layout")
    for a in range(0, count, 500000):
        x = unpack(data, max(0, a-1), min(count, a+500000))
        d = np.diff(x)
        if not np.isfinite(x).all() or np.any((d < .88) | (d > 1.12)) or (not a and x[0] != 0):
            raise ValueError("Invalid inverse IRIG map")
    tail = plan["end_seconds"]*SR-x[-1]
    if not -1e-5 <= tail <= 1.13:
        raise ValueError("Invalid waveform endpoint")


def interval(data, spec, row):
    """Find whole canonical output ticks whose source lies inside this capture."""
    origin = row["start_seconds"]*SR
    if row["sample_rate"] != SR or origin < 0:
        raise ValueError("Waveform edition requires 8 kHz captures with nonnegative origins")

    def bound(target, inclusive):
        left, right = 0, spec["ticks"]
        while left < right:
            mid = (left+right)//2
            value = unpack(data, mid, mid+1)[0]
            if value < target or (inclusive and value == target):
                left = mid+1
            else:
                right = mid
        return left

    first = bound(origin-1e-7, False)
    end = bound(origin+row["frames"]-1+1e-7, True)
    if end-first < 2:
        raise ValueError("Empty IRIG channel interval")
    return first, end
