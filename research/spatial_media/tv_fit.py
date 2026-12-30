"""Search all bearings for TV ridge matches. Use alternate luma cuts and hold back columns."""

import json
from functools import lru_cache

import cv2
import numpy as np
from station7 import angles
from tv_scan import WORK
from tv_sites import positions, profile_at

X = np.arange(32, 608, 4) - 319
SITES = positions()
F = np.array([879, 1120, 1450, 1850, 2450, 3300, 4450])


@lru_cache(None)
def sky(site):
    return profile_at((*SITES[site][-2:], 1.6))


def residual(p, x, y, horizon):
    az, el = angles(p, x, y)
    u = (az % 360) * 4
    i = u.astype(int) % 1440
    return (
        np.radians(
            el - horizon[i] - (u - np.floor(u)) * (horizon[(i + 1) % 1440] - horizon[i])
        )
        * p[3]
    )


@lru_cache(2)
def templates(site):
    az = np.arange(0, 360, 0.5)
    a, f = np.meshgrid(az, F)
    a, f = a.ravel(), f.ravel()
    x = X[::3]
    scale = np.hypot(x, f[:, None])
    ray = a[:, None] + np.degrees(np.arctan(x / f[:, None]))
    pred = (
        np.radians(np.interp(ray, np.arange(1440) * 0.25, sky(site), period=360))
        * scale
    )
    return a, f, pred.astype("f4")


def candidates(site, edge):
    # Subsampled, detrended template error. Refit promising sectors using
    # the exact pinhole projection below. Never train on the test columns.
    a, f, pred = templates(site)
    k = (edge[::3] > 0) & (np.arange(0, len(X), 3) % 4 != 1)
    x, y = X[::3][k], 239 - edge[::3][k]
    if len(x) < 20 or np.ptp(x) < 330:
        return []
    # Reject suit, static and foreground spikes with no local continuity.
    design = np.column_stack((np.ones(len(x)), x))
    inv = np.linalg.pinv(design)
    trend = design @ (inv @ y)
    if np.median(abs(y - trend)) < 2.1:
        return []
    e = pred[:, k].T - y[:, None].astype("f4")
    lines = inv.astype("f4") @ e
    e -= design.astype("f4") @ lines
    score = np.mean(np.minimum(abs(e), 14), axis=0)
    score += np.maximum(0, abs(lines[1]) - 0.19) * 60 + 0.45 * np.log(f / 879)
    result = []
    for i in np.argsort(score)[:160]:
        if score[i] > 8:
            break
        if any(
            abs((p[0] - a[i] + 180) % 360 - 180) < 5 and abs(np.log(p[3] / f[i])) < 0.4
            for p in result
        ):
            continue
        result.append(
            [a[i], np.degrees(lines[0, i] / f[i]), np.degrees(lines[1, i]), f[i]]
        )
        if len(result) >= 5:
            break
    return result


def refine(site, seeds, edges):
    # One row per seed and cutoff. Constrain the full-wide mechanical stop
    # but allow a range of effective focal lengths on zoomed pictures.
    p = np.array(seeds, float)
    base = p.copy()
    e = np.array(edges)
    use = (e > 0) & (np.arange(len(X)) % 4 != 1)
    x, y = X, 239 - e

    def error(params):
        return residual(params.T[:, :, None], x, y, sky(site))

    for k in range(7):
        r = error(p)
        h = np.array([0.04, 0.02, 0.02, 2.0])
        j = np.stack([(error(p + d) - r) / s for d, s in zip(np.diag(h), h)], axis=2)
        w = use / (1 + (r / (7 if k < 3 else 3)) ** 2)
        lhs = j.transpose(0, 2, 1) * w[:, None, :]
        reg = np.tile([1.0, 0.2, 0.8, 0.0002], (len(p), 1))
        reg[base[:, 3] == 879, 3] = 0.12
        delta = np.linalg.solve(
            lhs @ j + reg[:, :, None] * np.eye(4),
            lhs @ r[:, :, None] + (reg * (p - base))[:, :, None],
        )[:, :, 0]
        p -= np.clip(delta, [-1, -1, -2, -200], [1, 1, 2, 200])
        p[:, 3] = p[:, 3].clip(864, 5300)
    err = abs(error(p))
    train = np.sum(np.minimum(err, 12) * use, axis=1) / np.maximum(1, use.sum(1))
    train += np.log(p[:, 3] / 879) * 0.45 + np.maximum(abs(p[:, 2]) - 10, 0) * 0.35
    i = train.argmin()
    test = err[i, (e[i] > 0) & ~use[i]]
    if len(test) < 15 or abs(p[i, 2]) > 14 or abs(p[i, 1]) > 34:
        return None
    alt = abs((p[:, 0] - p[i, 0] + 180) % 360 - 180) > 9
    gap = train[alt].min(initial=9) - train[i]
    return [*p[i], train[i], *np.percentile(test, [50, 80]), gap]


def clean(edges):
    # Work on contiguous ridge fragments. Discard steep jumps and clipped borders.
    e = edges.astype(float)
    diff = abs(np.diff(e, axis=-1))
    e[..., 1:-1][(diff[..., :-1] > 9) | (diff[..., 1:] > 9)] = -1
    return e


def adaptive(frame):
    v = cv2.medianBlur(frame, 3)[5:104, 8:152]
    cut = np.percentile(v[:4], 35) + 14
    y = (v > cut).argmax(0)
    # Bright astronaut helmets and highlights near the limb can bias the
    # global pitch. Reject columns with a saturated patch at the boundary.
    bright = np.max(
        v[(y[:, None] + np.arange(6)).clip(0, len(v) - 1), np.arange(len(y))[:, None]],
        axis=1,
    )
    return clean(np.where((y >= 2) & (bright < 190), y * 4 + 20, -1))


def solve(row):
    name = row["id"]
    file = WORK / (name + ".npz")
    if not file.exists():
        return
    with np.load(file) as data:
        assert data["sha256"] == row["sha256"]
        times = row["start"] + (data["times"] - row["offset"]) / row["rate"]
        edges = clean(data["edges"])
        frames = data["frames"]
    output = []
    for site, (a, b, *_) in enumerate(SITES):
        indices = np.flatnonzero((times >= a) & (times < b))
        for i in indices[::4]:
            seeds, samples = [], []
            for e in [*edges[i], adaptive(frames[i])]:
                if (e > 0).sum() < 75:
                    continue
                poses = candidates(site, e)
                seeds.extend(poses)
                samples.extend([e] * len(poses))
            if seeds:
                fit = refine(site, seeds, samples)
                if fit is not None:
                    output.append([i, site, *fit])
    (WORK / (name + ".fit.json")).write_bytes(
        json.dumps(np.round(output, 4).tolist()).encode()
    )
    print(name, len(output), flush=True)


if __name__ == "__main__":
    for row in json.loads((WORK / "clips.json").read_bytes()):
        if not (WORK / (row["id"] + ".fit.json")).exists():
            solve(row)
