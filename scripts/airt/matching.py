"""Compare mono 8 kHz source and reference audio on a 25 ms grid."""

import numpy as np
from scipy import fft, ndimage


def features(x):
    # 25 ms hop. Suppress stationary line noise and gain differences.
    frames = np.lib.stride_tricks.sliding_window_view(x, 400)[::200]
    power = np.abs(fft.rfft(frames * np.hanning(400).astype("f"))) ** 2
    bands = np.add.reduceat(
        power[:, :145], [12, 19, 26, 34, 44, 55, 68, 83, 100, 120], axis=1
    )
    y = np.log(np.maximum(bands.T, 1e-10))
    return np.clip(y - ndimage.uniform_filter1d(y, 35, axis=1), -2.5, 3)


def match(x, y, step=4):
    width = 8 * 40
    n = fft.next_fast_len(y.shape[1] + width)
    ref = fft.rfft(y, n)
    energy = np.r_[0, np.cumsum((y**2).sum(axis=0), dtype=float)]
    norm = np.sqrt(np.maximum(energy[width:] - energy[:-width], 1e-6))
    for i in range(0, x.shape[1] - width, step * 40):
        q = x[:, i : i + width]
        cc = fft.irfft((fft.rfft(q[:, ::-1], n) * ref).sum(axis=0), n)[
            width - 1 : y.shape[1]
        ]
        cc /= norm * max(float(np.sqrt((q**2).sum())), 1e-6)
        j = cc.argmax()
        value = cc[j]
        cc[max(0, j - 80) : j + 81] = 0
        if value > 0.25 and value > cc.max() + 0.075:
            yield i / 40, j / 40, value
