"""Check low-contrast geology across zooms using stacks of stationary pictures."""

import json

import cv2
import numpy as np
from tv_network import D
from tv_scan import OUT


def stack(i, a, b):
    f = np.load(D / f"{i}.npy", "r")
    im = np.median(f[a : b : max(1, (b - a) // 36)], 0).astype("f4")
    return (im - cv2.GaussianBlur(im, (0, 0), 4)).clip(-13, 13)


def compare(left, right):
    x = stack(*left)
    y = stack(*right)
    picks = []
    for scale in np.arange(0.53, 1.66, 0.035):
        z = cv2.resize(x, None, fx=scale, fy=scale)
        for v in range(35, len(x) - 28, 22):
            for u in range(37, len(x[0]) - 36, 24):
                a, b = np.rint(np.array([u, v]) * scale).astype(int)
                r = round(17 * scale)
                score = cv2.matchTemplate(
                    y, z[b - r : b + r + 1, a - r : a + r + 1], cv2.TM_CCOEFF_NORMED
                )
                _, peak, _, (h, k) = cv2.minMaxLoc(score)
                if peak < 0.57:
                    continue
                picks.append([u, v, h + r, k + r, peak, scale])
    if len(picks) < 5:
        return []
    p = np.array(picks)
    m, k = cv2.estimateAffinePartial2D(
        p[:, :2].copy(), p[:, 2:4].copy(), ransacReprojThreshold=2.8, maxIters=5000
    )
    if m is None:
        return []
    a = p[k[:, 0] > 0]
    _, ix = np.unique(a[:, :2], axis=0, return_index=True)
    print(
        left,
        right,
        len(ix),
        m.round(3).ravel(),
        a[ix, :2].min(0),
        a[ix, :2].max(0),
        flush=True,
    )
    return a[ix]


if __name__ == "__main__":
    evidence = []
    for a in [(56, 2040, 2490), (56, 2570, 2850)]:
        for b in [(56, 1570, 1630), (58, 131, 150), (59, 250, 270), (56, 1400, 1440)]:
            evidence.append([a, b, np.asarray(compare(a, b)).round(5).tolist()])
    for b in [
        (29, 277, 306),
        (29, 693, 725),
        (30, 298, 330),
        (29, 430, 452),
        (29, 490, 511),
    ]:
        a = (29, 890, 1140)
        evidence.append([a, b, np.asarray(compare(a, b)).round(5).tolist()])
    (OUT / "tv_ground.json").write_bytes((json.dumps(evidence) + "\n").encode())
