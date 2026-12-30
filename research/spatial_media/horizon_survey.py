"""Trace terrain against locally smooth sky, including bright and clipped skies."""
import json

import cv2
import numpy as np

from scipy.optimize import least_squares

from station7 import residual
from exposure_catalog import catalog, ROOT
from fit_survey import CACHE, fit, FOCAL
from panorama import DESIGN, angles, film
from sky_survey import nearest, profile


def trace(image, grid, top=42):
    """Find a coherent path. Only return columns with local edge evidence."""
    x = np.arange(20, 980, 4)
    a = cv2.GaussianBlur(image.astype(np.float32), (7, 3), 1.15)[:802, x]
    # A step of either sign against the surrounding gradient. Reduce the
    # advantage of very strong edges on rocks, suits and the spacecraft.
    grad = a[7:-1] - a[1:-7] - .4 * (a[8:] - a[7:-1] + a[1:-7] - a[:-8])
    w = np.abs(grad)
    detail = np.abs(a - cv2.blur(a, (1, 9)))
    rough = cv2.blur(np.minimum(detail, 5), (5, 24))
    row = np.arange(len(w))
    above = rough[np.maximum(row - 13, 0)]
    score = np.maximum(0, np.minimum(w, 40) + .1 * np.minimum(w, 100) - 22 * above)
    score[:top - 4] = 0
    if grid is not None:
        for cx, cy in (DESIGN @ grid - 1.5) / 4:
            score[max(0, int(cy) - 18):int(cy) + 12, abs(x - cx) < 17] = 0
    # Ignore film borders and reject persistent texture above the proposed
    # ridge. A smooth change in sky brightness, even to white, is allowed.
    rough[:max(24, top)] = 0
    clutter = np.cumsum(np.maximum(rough - 1.15, 0), axis=0)
    score[clutter[np.maximum(row - 10, 0)] > 22] = 0

    # Maximum score path with bounded slope and a cost for vertical travel.
    # Gaps bridge glare and crosses but contribute no points to the fit.
    value = np.zeros(len(w), np.float32)
    back = np.empty((len(x), len(w)), np.int8)
    for j, col in enumerate(score.T):
        padded = np.pad(value, 5, constant_values=-1e5)
        options = np.stack([padded[i:i + len(w)] - .55 * abs(i - 5) for i in range(11)])
        back[j] = options.argmax(axis=0) - 5
        value = options.max(axis=0) + np.maximum(0, col - 1.5)
    y = np.empty_like(x)
    i = value.argmax()
    for j in reversed(range(len(x))):
        y[j] = i
        i += back[j, i]
    ix = np.arange(len(y))
    keep = score[y, ix] > 2.2
    win = np.clip(y[:, None] + np.arange(-4, 5), 0, len(w) - 1)
    sub = np.average(win, axis=1, weights=w[win, ix[:, None]]**3 + .0001)
    return np.column_stack((x, sub + 4))[keep]


def observe(key, site, focal):
    with np.load(CACHE / (key + ".npz")) as scan:
        grid = scan["grid"] if scan["count"] >= 8 and scan["rms"] < 1.6 else None
        pixels = trace(scan["image"], grid)
        if site is not None and grid is not None:
            clipped = trace(scan["image"], grid, top=12)
        row = dict(id=key, sha256=str(scan["sha"]), site=site,
                   crosses=int(scan["count"]), count=len(pixels),
                   span=int(np.ptp(pixels[:, 0])) if len(pixels) else 0)
        if "retry" in scan and scan["retry"] < scan["count"]:
            row["initial_crosses"] = int(scan["retry"])
    if site is None or grid is None:
        return row
    for name, path in (("fit", pixels), ("upper", clipped)):
        # A film border can look like a smooth ridge, especially in glare.
        if len(path) < 45 or np.ptp(path[:, 0]) < 190 or np.median(path[:, 1]) < 32:
            continue
        if name == "upper" and np.array_equal(path, pixels):
            continue
        points = film(grid, path * 4 + 1.5)
        result = fit(points, profile(site), focal)
        if result:
            row[name] = result
    return row


def paths(row):
    return [(name, row[name]) for name in ("fit", "upper") if name in row]


def refine(key, site, seed):
    """A rotation from another frame limits the search on a short ridge."""
    with np.load(CACHE / (key + ".npz")) as scan:
        image, grid = scan["image"], scan["grid"]
    center = np.array(seed[:3])
    sky = profile(site)
    fits = []
    for top in (42, 12):
        pixels = trace(image, grid, top)
        if len(pixels) < 45 or np.ptp(pixels[:, 0]) < 190 or np.median(pixels[:, 1]) < 32:
            continue
        xy = film(grid, pixels * 4 + 1.5)
        hold = np.arange(len(xy)) % 4 == 1

        def error(p, points=xy[~hold]):
            return residual([*p, FOCAL], *points.T, sky)

        r = least_squares(error, center, bounds=(center - 1, center + 1),
                          loss="soft_l1", f_scale=.02)
        train = np.mean(np.minimum(abs(r.fun), .4))
        test = np.percentile(abs(error(r.x, xy[hold])), [50, 85, 95])
        if (r.success and not r.active_mask.any() and train < .06
                and test[0] < .045 and test[1] < .1):
            pose = np.r_[r.x, FOCAL]
            pose[0] %= 360
            fits.append(dict(pose=pose.round(6).tolist(), top=top, count=len(xy),
                             train=round(float(train), 5), test=test.round(5).tolist()))
    return min(fits, key=lambda f: f["train"], default=None)


def partial(xy, sky):
    """Fit a ridge interrupted by foreground objects or deep shadow."""
    if len(xy) < 60 or np.ptp(xy[:, 0]) < 14:
        return []
    hold = np.arange(len(xy)) % 4 == 1
    x, y = xy[~hold].T
    xp = np.linspace(0, 360, len(sky) + 1)
    fp = np.r_[sky, sky[0]]

    def error(p, x=x, y=y):
        az, el = angles([*p, FOCAL], x, y)
        return el - np.interp(az % 360, xp, fp)

    u, v = x[::2], y[::2]
    inverse = np.linalg.pinv(np.column_stack((np.ones_like(u), u / FOCAL)))
    yaw = np.arange(0, 360, .5)
    seeds = np.array([yaw, np.zeros(len(yaw)), np.zeros(len(yaw))])
    for _ in range(6):
        e = error(seeds[:, :, None], u, v)
        seeds[1:] -= (np.clip(e, -22, 22) @ inverse.T).T

    # Sample widely separated training columns. Each pair proposes a
    # correction to pitch and roll independent of the intervening skyline.
    i, j = np.where(u[None, :] - u[:, None] > 8)
    if not len(i):
        return []
    sample = np.random.default_rng(15).integers(len(i), size=45)
    i, j = i[sample], j[sample]
    e = error(seeds[:, :, None], u, v)
    slope = (e[:, i] - e[:, j]) / (u[i] - u[j])
    pitch = seeds[1, :, None] - (e[:, i] - slope * u[i])
    roll = seeds[2, :, None] - slope * FOCAL
    seeds = np.array([np.repeat(yaw, len(i)), pitch.ravel(), roll.ravel()])
    costs = np.minimum(abs(error(seeds[:, :, None], u, v)), .15).mean(axis=1)
    trials = []
    tried = []
    for k in costs.argsort():
        seed = seeds[:, k]
        if abs(seed[2]) > 25 or abs(seed[1]) > 42:
            continue
        if any(abs((seed[0] - az + 180) % 360 - 180) < 4 for az in tried):
            continue
        if len(tried) >= 10:
            break
        tried.append(seed[0])
        r = least_squares(error, seed, bounds=(seed - [2, 3, 3], seed + [2, 3, 3]),
                          loss="cauchy", f_scale=.045)
        train = abs(r.fun)
        test = abs(error(r.x, *xy[hold].T))
        use = test < .105
        if not use.any():
            continue
        pose = np.r_[r.x, FOCAL]
        pose[0] %= 360
        trials.append(dict(pose=pose.round(6).tolist(), count=len(xy),
                           score=round(float(np.minimum(train, .105).mean()), 5),
                           train_inliers=round(float((train < .105).mean()), 4),
                           test_inliers=round(float(use.mean()), 4),
                           median=round(float(np.median(test[use])), 5),
                           span_mm=round(float(np.ptp(xy[hold][use, 0])), 3)))
        if len(trials) == 6:
            break
    return sorted(trials, key=lambda t: t["score"])


def arcs(key, row):
    # Search both high and normal paths only where there is a measured arc.
    if not paths(row):
        return []
    with np.load(CACHE / (key + ".npz")) as scan:
        image, grid = scan["image"], scan["grid"]
    results = []
    for name, _ in paths(row):
        top = 42 if name == "fit" else 12
        xy = film(grid, trace(image, grid, top) * 4 + 1.5)
        for trial in partial(xy, profile(row["site"])):
            results.append(dict(path=name, **trial))
    return sorted(results, key=lambda t: t["score"])


def run():
    cv2.setNumThreads(1)
    photos, _, audit = catalog(ROOT.parent / "AiRT2/public/15/indexes")
    sites = {p["id"]: nearest(p) for p in photos}
    for r in audit:
        key = r["id"]
        row = observe(key, sites.get(key), FOCAL if r["lens"] == 60 else 500.)
        print(json.dumps(row, separators=(",", ":"), allow_nan=False), flush=True)


if __name__ == "__main__":
    run()
