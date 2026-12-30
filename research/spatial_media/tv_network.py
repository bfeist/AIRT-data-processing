"""Measure background tracks and return features at twice the survey resolution."""

import json
from concurrent.futures import ThreadPoolExecutor

import av
import cv2
import numpy as np
from tv_scan import ROOT, WORK, source

D = ROOT / ".local/tv26"
ROWS = json.loads((WORK / "clips.json").read_bytes())
cv2.setNumThreads(1)


def measure(a, b):
    mask = cv2.dilate((a > 183).astype("uint8"), np.ones((11, 11), np.uint8))
    mask[:14] = mask[-15:] = mask[:, :17] = mask[:, -20:] = 1
    p = cv2.goodFeaturesToTrack(a, 175, 0.00065, 7, mask=1 - mask, blockSize=5)
    empty = np.zeros((50, 4), np.int16)
    if p is None or len(p) < 6:
        return empty
    flags = {"winSize": (19, 19), "maxLevel": 3, "criteria": (3, 16, 0.03)}
    q, k, e = cv2.calcOpticalFlowPyrLK(a, b, p, None, **flags)
    r, l, g = cv2.calcOpticalFlowPyrLK(b, a, q, None, **flags)
    ok = (k * l > 0) & (e < 14) & (g < 14) & (abs(r - p).max(2) < 0.65)
    u, v = p[ok], q[ok]
    if len(u) < 5:
        return empty
    m, j = cv2.estimateAffinePartial2D(u, v, ransacReprojThreshold=1.35, maxIters=140)
    if m is None:
        return empty
    hit = np.flatnonzero(j)
    # Preserve a spread of weaker features alongside high contrast ones.
    s = hit[np.linspace(0, len(hit) - 1, min(len(hit), 50)).astype(int)]
    empty[: len(s)] = np.rint(
        (np.c_[u[s], v[s]] * 2 - 319 + np.array([0, 80, 0, 80])) * 32
    )
    return empty


def scan(i):
    row = ROWS[i]
    if (D / f"{i}.npz").exists():
        return
    path = source(row)
    with np.load(WORK / (row["id"] + ".npz")) as d:
        times = d["times"]
    images = np.lib.format.open_memmap(
        D / f"{i}.npy", "w+", np.uint8, (len(times), 240, 320)
    )
    sift = cv2.SIFT_create(nfeatures=270, contrastThreshold=0.007)
    allpts = []
    tracks = [np.zeros((50, 4), np.int16)]
    with av.open(str(path)) as video:
        stream = video.streams.video[0]
        stream.thread_count = 2
        stream.thread_type = "FRAME"
        j = 0
        last = None
        for f in video.decode(stream):
            if f.time < times[j]:
                continue
            assert f.time == times[j]
            y = f.planes[0]
            a = cv2.resize(
                np.frombuffer(y, np.uint8).reshape(-1, y.line_size)[:480, :720],
                (320, 240),
                interpolation=cv2.INTER_AREA,
            )
            images[j] = a
            now = cv2.GaussianBlur(a, (5, 5), 0.85)
            if last is not None:
                tracks.append(measure(last, now))
            last = now
            if not j % 6 or j == len(times) - 1:
                mask = cv2.dilate(
                    (a > 194).astype("uint8"), np.ones((11, 11), np.uint8)
                )
                mask[:14] = mask[-15:] = mask[:, :17] = mask[:, -20:] = 1
                kp, desc = sift.detectAndCompute(a, 1 - mask)
                if kp and desc is not None:
                    xy = np.array([k.pt for k in kp]) * 2 - [319, 239]
                    allpts.append(np.c_[np.full(len(xy), j), xy, desc].astype("f4"))
            j += 1
            if j == len(times):
                break
    assert len(tracks) == len(times)
    p = np.vstack(allpts) if allpts else np.zeros((0, 131))
    np.savez(D / f"{i}.npz", tracks=tracks, xy=p[:, :3], desc=p[:, 3:].astype("uint8"))
    print(i, row["id"], len(times), len(p), flush=True)


if __name__ == "__main__":
    D.mkdir(exist_ok=True)
    with ThreadPoolExecutor(12) as pool:
        list(
            pool.map(scan, sorted(range(len(ROWS)), key=lambda i: -ROWS[i]["duration"]))
        )
