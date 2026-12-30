"""Station 2 cut 25. Register both pans on the return to the wide skyline."""

import json

import cv2
import numpy as np
from scipy.optimize import least_squares
from station7 import angles
from tv_scan import OUT, WORK

NAME = "d2t3c24a1-6000"


def match(a, b, dx):
    p = cv2.goodFeaturesToTrack(a, 350, 0.00025, 14, blockSize=9)[:, 0]
    p = p[(abs(p - [320, 240]) < [280, 210]).all(1)]
    q, ok, _ = cv2.calcOpticalFlowPyrLK(
        a,
        b,
        p,
        p.copy() + np.float32([dx, 0]),
        winSize=(39, 39),
        maxLevel=2,
        flags=cv2.OPTFLOW_USE_INITIAL_FLOW,
    )
    good = (
        (ok.ravel() > 0)
        & (abs(q[:, 0] - p[:, 0] - dx) < 27)
        & (abs(q[:, 1] - p[:, 1]) < 30)
        & (abs(q - [320, 240]) < [280, 210]).all(1)
    )
    x, y = p[good] - [320, 240], q[good] - [320, 240]
    m, k = cv2.estimateAffinePartial2D(x, y, ransacReprojThreshold=3)
    return np.c_[x, y][k.ravel() > 0], m


def rays(p, x):
    return np.array(angles(p, x[:, 0], -x[:, 1])).T


def step(p, xy, z, fit=True):
    a = rays(p, xy[:, :2])

    def pose(v):
        yaw, pitch, log_zoom = v
        roll = p[2] + 10.9 * (
            np.sin(np.radians(yaw + 21)) - np.sin(np.radians(p[0] + 21))
        )
        return np.array([yaw, pitch, roll, p[3] * np.exp(log_zoom)])

    def residual(v):
        q = pose(v)
        return np.r_[
            ((rays(q, xy[:, 2:]) - a) * q[3] * np.pi / 180).ravel(),
            np.full(25, (v[2] - z) * (200 if fit else 1e5)),
        ]

    return pose(least_squares(residual, [*p[:2], z], loss="soft_l1").x)


def solve(pairs):
    p = {462: np.array([-5.165, -3.563, 3.052, 879.012])}
    for i in range(462, 399, -1):
        z = np.interp(
            i,
            [400, 405, 406, 410, 416, 422, 436, 444, 455, 459, 460, 461],
            [0, 0, 0.028, 0.042, 0.03, 0.025, 0.022, 0.02, 0.019, 0.016, 0.012, 0],
        )
        p[i - 1] = step(p[i], pairs[str(i)][:, [2, 3, 0, 1]], z, i > 405 and i < 461)
    return p


def outward(p, pairs):
    # SIFT ties from the first frame to even samples 434 through 452.
    p[0] = np.array([10.09, 0.89, 5.71, 837.7])
    for i in range(1, 25):
        p[i] = step(p[i - 1], pairs[str(i)], 0, False)
    # The flare moves independently. Follow the ridge through the pan stop.
    for i in range(25, 45):
        yaw = p[24][0] + 0.77 * min(i - 24, 19.4)
        roll = 10.9 * np.sin(np.radians(yaw + 21))
        pitch = p[24][1] + (yaw - p[24][0]) * np.tan(np.radians((p[24][2] + roll) / 2))
        p[i] = np.array(
            [
                yaw,
                pitch,
                p[24][2] + roll - 10.9 * np.sin(np.radians(p[24][0] + 21)),
                837.7,
            ]
        )
    # Reverse the measured zoom ramp as a scale estimate. Track the ridge
    # vertically at x=300 then x=500 when the crest leaves the top.
    # fmt: off
    knots = [54, 56, 58, 60, 62, 64, 66, 68, 70, 72, 74, 76, 77, 78, 79, 80, 81, 82, 84, 86, 88, 90, 92, 94, 96, 98, 100, 102, 104, 106, 108, 110, 111, 132, 134, 136, 138, 140,]
    height = [171, 169, 163, 159, 152, 149, 142, 137, 131, 122, 115, 107, 103, 119, 132, 152, 172, 165, 158, 151, 144, 135, 127, 117, 107, 97, 82, 67, 49, 26, -2, -29, -32, -31, -4, 22, 47, 66,]
    # fmt: on
    for i in range(45, 141):
        k = np.interp(i, [54, 111, 132, 140], [462, 405, 405, 413])
        f = (
            np.interp(k, range(405, 463), [p[j][3] for j in range(405, 463)])
            * 837.7
            / 879.012
        )
        scale = f / 837.7
        x = 300 - 15 * (scale - 1)
        y = np.interp(i, knots, height) + 0.26 * (x - 300)
        q = p[44].copy()
        q[3] = f
        for _ in range(4):
            q[:2] += (
                rays(p[44], np.array([[-20, -69]]))[0]
                - rays(q, np.array([[x - 320, y - 240]]))[0]
            )
        p[i] = q


def verify(images):
    import gzip

    from tv_scan import ROOT

    def poses(t):
        return {
            k + i: np.array(v[:4])
            for k, r in zip([0, 399], t["runs"], strict=True)
            for i, v in enumerate(r["poses"])
        }

    old = poses(
        json.loads(gzip.decompress((OUT / "tv_station2_previous.json.gz").read_bytes()))
    )
    index = json.loads(
        (ROOT.parent / "AiRT2/public/15/indexes/surfaceTv.json").read_bytes()
    )
    now = poses(next(t for a in index for t in a["shots"] if t["id"] == NAME))
    s = cv2.SIFT_create(contrastThreshold=0.014)

    def points(i):
        a, b = s.detectAndCompute(cv2.GaussianBlur(images[i], (7, 7), 1.4), None)
        return np.array([x.pt for x in a]) - [320, 240], b

    def check(i, j):
        x, f = points(i)
        y, g = points(j)
        xy = np.array(
            [
                np.r_[x[m.queryIdx], y[m.trainIdx]]
                for m, n in cv2.BFMatcher().knnMatch(f, g, k=2)
                if m.distance < 0.76 * n.distance
            ]
        )
        if len(xy) < 4:
            return
        _, k = cv2.estimateAffinePartial2D(
            xy[:, :2].copy(), xy[:, 2:].copy(), ransacReprojThreshold=4
        )
        xy = xy[k.ravel() > 0]
        if len(xy) < 4:
            return
        out = []
        for p in [old, now]:
            d = (rays(p[i], xy[:, :2]) - rays(p[j], xy[:, 2:]) + 180) % 360 - 180
            out.append(np.linalg.norm(np.radians(d) * p[j][3], axis=1))
        print(
            i, j, len(xy), np.round(np.percentile(out, [50, 95], axis=1).T.ravel(), 2)
        )
        return out

    for pairs in [
        [(11, j) for j in range(429, 442, 2)],
        [(i, i + 4) for i in range(399, 434, 3)],
    ]:
        a = np.hstack([v for i, j in pairs if (v := check(i, j)) is not None])
        print(a.shape[1], np.percentile(a, [50, 95], axis=1))
        assert np.percentile(a[1], 95) < np.percentile(a[0], 95)


def generate(check=False):
    import av
    from tv_scan import source

    cv2.setNumThreads(1)
    clip = json.loads((OUT / "tv_trials.jsonl").read_bytes().splitlines()[25])["clip"]
    assert clip["id"] == NAME
    scan = np.load(WORK / (NAME + ".npz"))
    assert str(scan["sha256"]) == clip["sha256"]
    images = {}
    last = None
    pairs = {}
    with av.open(str(source(clip))) as video:
        i = 0
        for frame in video.decode(video=0):
            if frame.time < scan["times"][i] - 0.0001:
                continue
            if i <= 24 or i >= 399:
                gray = cv2.resize(
                    frame.to_ndarray(format="gray"),
                    (640, 480),
                    interpolation=cv2.INTER_AREA,
                )
                if check:
                    images[i] = gray
                now = cv2.GaussianBlur(gray, (11, 11), 2.5)
                if i not in (0, 399):
                    dx = scan["flow"][i, 0]
                    if 400 <= i < 416:
                        dx = max(dx, 58 - max(0, i - 406) * 2)
                    pairs[str(i)], _ = match(last, now, dx)
                last = now
            if i == 462:
                break
            i += 1
    if check:
        verify(images)
    p = solve(pairs)
    outward(p, pairs)
    return {
        str(k): np.round([v[0] % 360, *v[1:]], 3).tolist()
        for k, v in sorted(p.items())
        if k < 459
    }


if __name__ == "__main__":
    import sys

    path = OUT / "tv_station2.json"
    if "--verify" in sys.argv:
        assert generate(True) == json.loads(path.read_bytes())
    else:
        path.write_bytes((json.dumps(generate(), indent=1) + "\n").encode())
