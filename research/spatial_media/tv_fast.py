"""Remeasure weak quarter-second edges using intermediate decoded 640-wide pictures."""

from concurrent.futures import ThreadPoolExecutor

import av
import cv2
import numpy as np
from tv_network import ROWS, WORK, D
from tv_solve import similarity


def fast(frames):
    a = frames[0]
    mask = cv2.dilate((a > 185).astype("uint8"), np.ones((15, 15), np.uint8))
    mask[:30] = mask[-32:] = mask[:, :35] = mask[:, -45:] = 1
    p = cv2.goodFeaturesToTrack(a, 280, 0.0006, 12, mask=1 - mask, blockSize=7)
    if p is None or len(p) < 9:
        return
    start = p.copy()
    for b in frames[1:]:
        args = {"winSize": (33, 33), "maxLevel": 2}
        q, k, e = cv2.calcOpticalFlowPyrLK(a, b, p, None, **args)
        back, l, g = cv2.calcOpticalFlowPyrLK(b, a, q, None, **args)
        ok = (k * l > 0) & (e < 18) & (g < 18) & (abs(back - p).max(2) < 1.1)
        start, p = start[ok].reshape(-1, 1, 2), q[ok].reshape(-1, 1, 2)
        if len(p) < 9:
            return
        a = b
    m, k = cv2.estimateAffinePartial2D(start, p, ransacReprojThreshold=3)
    if m is None or k.sum() < 9:
        return
    ix = np.flatnonzero(k)
    ix = ix[np.linspace(0, len(ix) - 1, min(50, len(ix))).astype(int)]
    xy = np.c_[start[ix, 0], p[ix, 0]] - [319.5, 239.5] * 2
    if np.ptp(xy, axis=0).min() < 60 or np.ptp(xy, axis=0).max() < 158:
        return
    return np.rint(xy * 32).astype("i2")


def analyze(i):
    r = ROWS[i]
    with np.load(D / f"{i}.npz") as d:
        raw = d["tracks"]
    m, n, span, _e = similarity(raw / 32.0)
    weak = (
        (n < 10)
        | (span.max(1) < 160)
        | (span.min(1) < 65)
        | (abs(m[:, 3]) > 0.019)
        | (abs(m[:, 2]) > 0.12)
    )
    weak[0] = False
    if not weak.any():
        return
    with np.load(WORK / (r["id"] + ".npz")) as d:
        times = d["times"]
    result = np.zeros_like(raw)
    with av.open(str(WORK / r["file"])) as video:
        stream = video.streams.video[0]
        stream.thread_count = 2
        stream.thread_type = "FRAME"
        j = 0
        frames = []
        for f in video.decode(stream):
            if f.time < times[0]:
                continue
            end = f.time == times[j]
            if weak[j] or (end and j + 1 < len(times) and weak[j + 1]):
                y = f.planes[0]
                img = cv2.resize(
                    np.frombuffer(y, np.uint8).reshape(-1, y.line_size)[:480, :720],
                    (640, 480),
                    interpolation=cv2.INTER_AREA,
                )
                frames.append(cv2.GaussianBlur(img, (7, 7), 1.8))
            if end:
                if weak[j]:
                    pts = fast(
                        frames[::2] + ([frames[-1]] if len(frames) % 2 == 0 else [])
                    )
                    if pts is not None:
                        result[j, : len(pts)] = pts
                frames = frames[-1:]
                j += 1
                if j == len(times):
                    break
    np.savez_compressed(D / f"fast{i}.npz", tracks=result)
    print(i, weak.sum(), np.any(result, axis=(1, 2)).sum(), flush=True)


if __name__ == "__main__":
    with ThreadPoolExecutor(10) as pool:
        list(pool.map(analyze, [i for i in range(13, 122) if i != 68]))
