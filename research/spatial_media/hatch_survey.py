"""Compare the two 60 mm stand-up panoramas from the LM hatch."""

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
from fit_survey import CACHE, FOCAL, fit
from horizon_survey import trace
from panorama import DESIGN, MEDIA, film, match, rays, rotation, separation, world
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
from sky_survey import profile

FIRST = [f"AS15-85-{i}" for i in range(11353, 11383)]
SECOND = [f"AS15-87-{i}" for i in range(11730, 11759)]
HATCH = FIRST + SECOND


def grid(key):
    if key in ("AS15-82-11047", "AS15-82-11048"):
        return grid("AS15-82-11049")
    if key in ("AS15-84-11235", "AS15-90-12249"):
        return grid(key[:8] + str(int(key[8:]) + 1))
    if key == "AS15-84-11289":
        return (grid("AS15-84-11288") + grid("AS15-84-11290")) / 2
    if key == SECOND[1]:
        # No measurable crosses in this copy. Interpolate the adjacent
        # transforms from the same magazine and retain the source flag.
        return (grid(SECOND[0]) + grid(SECOND[2])) / 2
    with np.load(CACHE / (key + ".npz")) as scan:
        return scan["grid"]


def features(key):
    raw = (MEDIA / "images/flight/4175" / (key + ".jpg")).read_bytes()
    with np.load(CACHE / (key + ".npz")) as scan:
        if hashlib.sha256(raw).hexdigest() != str(scan["sha"]):
            raise ValueError(key)
    image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_GRAYSCALE)
    image = cv2.resize(image, (1800, 1800), interpolation=cv2.INTER_AREA)
    affine = grid(key)
    mask = np.zeros_like(image)
    mask[32:1620, 25:-25] = 255
    for i, (x, y) in enumerate(DESIGN @ affine):
        u, v = round(x * 0.45), round(y * 0.45)
        r = 57 if i == 12 else 38
        mask[v - r : v + r + 1, u - r : u + r + 1] = 0
    image = cv2.createCLAHE(6.0, (18, 18)).apply(image)
    sift = cv2.SIFT_create(nfeatures=5000, contrastThreshold=0.007)
    keys, desc = sift.detectAndCompute(image, mask)
    xy = film(affine, (np.array([k.pt for k in keys]) + 0.5) / 0.45 - 0.5)
    return xy, np.sqrt(desc / desc.sum(axis=1, keepdims=True))


def collect():
    cv2.setNumThreads(1)
    pairs = [(a, b) for roll in (FIRST, SECOND) for i, a in enumerate(roll) for b in roll[i + 1 : i + 3]]
    pairs.extend((a, b) for i, a in enumerate(FIRST) for j, b in enumerate(SECOND) if abs(i - j) <= 2)
    with ThreadPoolExecutor(7) as pool:
        scans = dict(zip(HATCH, pool.map(features, HATCH)))

        def compare(pair):
            a, b = pair
            return a, b, match(scans[a], scans[b]).tolist()

        for row in pool.map(compare, pairs):
            print(json.dumps(row, separators=(",", ":")), flush=True)


def matrix(pose):
    xy = np.array([[0.0, 0.0], [15.0, 0.0], [0.0, 15.0]])
    return rotation(rays(xy, FOCAL), world(pose, xy))


def pose(m):
    return [
        np.degrees(np.arctan2(m[2, 0], m[2, 2])) % 360,
        np.degrees(np.arcsin(m[2, 1])),
        np.degrees(np.arctan2(m[0, 1], m[1, 1])),
        FOCAL,
    ]


def relative(matches):
    """Robust rotation on the upper ground. Reserve one in four matches."""
    if len(matches) < 40:
        return
    xy = np.array(matches)
    xy = xy[np.minimum(xy[:, 0, 1], xy[:, 1, 1]) > -18]
    if len(xy) < 40:
        return
    a, b = [rays(points, FOCAL) for points in xy.transpose(1, 0, 2)]
    train = np.arange(len(a)) % 4 != 1
    _, mask = cv2.findHomography(xy[train, 0], xy[train, 1], cv2.RANSAC, 0.15)
    if mask is None or mask.sum() < 24:
        return
    use = train.copy()
    use[train] = mask.ravel() > 0
    for tol in (0.22, 0.12, 0.09):
        m = rotation(a[use], b[use])
        diff = separation(a @ m, b)
        use = train & (diff < tol)
        if use.sum() < 22:
            return
    support = diff[~train] < 0.15
    if support.sum() < 7 or support.mean() < 0.48 or min(np.ptp(xy[use, 0], axis=0)) < 2:
        return
    return m, a, b, use, train


def solve(poses, keys, links):
    """One simultaneous rotation fit with both ends tied to the terrain."""
    free = [k for k in keys if k not in poses]
    edge = {}
    for a, b, matches in links:
        if a in keys and b in keys and (a in free or b in free):
            if (pair := relative(matches)) is not None:
                edge[a, b] = pair
    base = {k: matrix(poses[k]["pose"]) for k in keys if k not in free}
    while len(base) < len(keys):
        known = len(base)
        for (a, b), (m, *_) in sorted(edge.items(), key=lambda e: -e[1][3].sum()):
            if a in base and b not in base:
                base[b] = m.T @ base[a]
            if b in base and a not in base:
                base[a] = m @ base[b]
        if len(base) == known:
            raise ValueError("Disconnected views", set(keys) - set(base))

    def rotations(delta):
        result = base.copy()
        for k, shift in zip(free, Rotation.from_rotvec(np.radians(delta.reshape(-1, 3))).as_matrix()):
            result[k] = base[k] @ shift
        return result

    # Compress each pair's angular constraints with QR so that the fit
    # weights the measured rays instead of the frame centre.
    factors = {}
    for pair, (_, u, v, use, _) in edge.items():
        factors[pair] = np.linalg.qr(np.column_stack([u[use], -v[use]]), mode="r")

    def loss(delta):
        mats = rotations(delta)
        return np.concatenate(
            [(r @ np.vstack([mats[a], mats[b]])).ravel() for (a, b), r in factors.items()]
        )

    solution = least_squares(loss, np.zeros(len(free) * 3), max_nfev=40)
    if not solution.success:
        raise ValueError(solution.message)
    mats = rotations(solution.x)
    checks = []
    for (a, b), (_, u, v, use, train) in edge.items():
        errors = separation(u[~train] @ mats[a], v[~train] @ mats[b])
        checks.append(
            [
                a,
                b,
                int(use.sum()),
                len(errors),
                int((errors < 0.25).sum()),
                round(float(np.median(errors)), 5),
            ]
        )
    return {k: np.round(pose(mats[k]), 6).tolist() for k in free}, checks


def hatch(chosen, trials):
    links = [json.loads(s) for s in (CACHE.parent / "hatch_ties.jsonl").read_text().splitlines()]
    # Exclude the antenna and structure of the LM, in 1000 px coordinates.
    for key, lo, hi in [
        (FIRST[0], 0, 730),
        (FIRST[1], 0, 535),
        (FIRST[2], 420, 1000),
        (SECOND[0], 0, 700),
        (SECOND[1], 818, 310),
    ]:
        affine = grid(key)
        with np.load(CACHE / (key + ".npz")) as scan:
            points = trace(scan["image"], affine)
        x = points[:, 0]
        use = (x > lo) & (x < hi) if lo < hi else (x > lo) | (x < hi)
        sol = fit(film(affine, points[use] * 4 + 1.5), profile(0))
        if not sol or sol["test"][1] > 0.06 or sol["count"] < 75 or not 260 < sol["pose"][0] < 302:
            raise ValueError(key)
        if key == SECOND[1]:
            trials[key].update(grid=affine.round(6).tolist(), grid_from=[SECOND[0], SECOND[2]])
        chosen[key] = dict(basis="hatch skyline", estimated=key == SECOND[1], **sol)
    for keys in [FIRST[7:19] + SECOND[6:19], FIRST[21:26] + SECOND[20:26]]:
        result, checks = solve(chosen, keys, links)
        for key, direction in result.items():
            support = [r for r in checks if key in r[:2]]
            error = np.median([r[-1] for r in support])
            if len(support) < 4 or error > 0.4:
                raise ValueError(key)
            chosen[key] = dict(
                basis="hatch overlap", pose=direction, checks=support, estimated=bool(error > 0.15)
            )


if __name__ == "__main__":
    collect()
