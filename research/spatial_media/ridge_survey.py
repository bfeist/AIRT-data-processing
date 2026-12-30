"""Fit observed ridge fragments in captioned target sectors."""

import cv2
import numpy as np
from fit_survey import CACHE, FOCAL
from ground_survey import matrix, pose
from hatch_survey import grid
from horizon_survey import trace
from panorama import angles, film, rays
from scipy.optimize import least_squares
from sky_survey import profile


def boundary(key, mode="dark", left=30, right=970):
    with np.load(CACHE / (key + ".npz")) as q:
        im = q["image"]
    affine = grid(key)
    if mode == "dark":
        # A cut-off ridge can occupy only a small corner. Require sky
        # below the film border, not just the black edge of the scan.
        x = np.arange(25, 975, 3)
        v = cv2.medianBlur(im, 7)[18:910, x]
        y = (v > 48).argmax(axis=0) + 18
        use = (y > 28) & (v[3] < 45)
        x, y = x[use], y[use] - 0.5
    else:
        x, y = trace(im, affine, top=12).T
    use = (x >= left) & (x <= right)
    return film(affine, np.column_stack((x[use], y[use])) * 4 + 1.5)


def sector(points, site, f, lo, hi):
    """Search a bearing interval, fitting pitch and roll on training columns."""
    sky = profile(site)
    test = np.arange(len(points)) % 4 == 1
    x, y = points[~test].T
    xp = np.linspace(0, 360, len(sky) + 1)
    fp = np.r_[sky, sky[0]]

    def err(p, u=x, v=y):
        az, el = angles([*p, f], u, v)
        return el - np.interp(az % 360, xp, fp)

    step = max(1, len(x) // 130)
    u, v = x[::step], y[::step]
    inv = np.linalg.pinv(np.column_stack((np.ones_like(u), u / f)))
    az = np.linspace(lo, hi, int(hi - lo) * (10 if f == 500 else 3) + 1)
    seeds = np.array([az, np.zeros(len(az)), np.zeros(len(az))])
    for _ in range(5):
        delta = err(seeds[:, :, None], u, v)
        if _ >= 2:
            delta = np.clip(delta, -0.3, 0.3)
        seeds[1:] -= (np.clip(delta, -30, 30) @ inv.T).T
    scores = np.mean(np.minimum(abs(err(seeds[:, :, None], u, v)), 0.5), axis=1)
    samples = []
    for i in np.argsort(scores):
        if any(abs(az[i] - s[1][0]) < 2.5 for s in samples) or abs(seeds[2, i]) > 26:
            continue
        r = least_squares(
            err,
            seeds[:, i],
            bounds=([lo, -55, -30], [hi, 55, 30]),
            loss="soft_l1",
            f_scale=0.025 if f == 500 else 0.08,
            max_nfev=40,
        )
        delta = np.abs(err(r.x))
        hold = np.abs(err(r.x, *points[test].T))
        quality = np.mean(np.minimum(delta, 0.5))
        samples.append((quality, r.x, hold))
        if len(samples) >= 5:
            break
    if not samples:
        return
    samples.sort(key=lambda a: a[0])
    score, p, hold = samples[0]
    p[0] %= 360
    return dict(
        pose=np.r_[p, f].round(6).tolist(),
        count=len(points),
        train=round(float(score), 5),
        test=np.percentile(hold, [50, 85, 95]).round(5).tolist(),
        alternatives=[[round(float(a[0]) % 360, 2), round(float(q), 5)] for q, a, _ in samples[1:]],
    )


def relative(keys, graph):
    offsets = {keys[0]: np.eye(3)}
    while len(offsets) < len(keys):
        options = [
            (v["inliers"], a, b)
            for a in keys
            if a not in offsets
            for b, v in graph[a].items()
            if b in offsets and not v["ground"]
        ]
        if not options:
            break
        _, a, b = max(options)
        offsets[a] = graph[a][b]["r"].T @ offsets[b]
    return offsets


def bundle(keys, graph, trials, lo, hi, mode="dark"):
    offsets = relative(keys, graph)
    samples = []
    for k, m in offsets.items():
        vec = rays(boundary(k, mode), 500.0) @ m
        samples.append(500 * vec[:, :2] / vec[:, 2:])
    points = np.concatenate(samples)
    if len(points) < 12:
        return {}, {}
    sol = sector(points, trials[keys[0]]["site"], 500.0, lo, hi)
    if not sol:
        return {}, {}
    base = matrix(sol["pose"])
    return sol, {k: np.round(pose(m @ base)[:3] + [500.0], 6).tolist() for k, m in offsets.items()}


def band(key, x0, x1, y0, y1, sign):
    with np.load(CACHE / (key + ".npz")) as q:
        im = q["image"].astype(np.float32)
    x = np.arange(x0, x1, 3)
    v = cv2.GaussianBlur(im, (7, 5), 1.3)[:, x]
    grad = sign * (v[y0 + 3 : y1 + 3] - v[y0 - 3 : y1 - 3])
    y = grad.argmax(axis=0) + y0
    use = grad.max(axis=0) > 3
    return film(grid(key), np.column_stack((x[use], y[use])) * 4 + 1.5)


# Reviewed unobstructed scan columns. Search globally where the shape
# is distinct, otherwise bound azimuth by the ALSJ target or adjacent frames.
FRAGMENTS = {
    11047: (295, 330),
    11048: (320, 350),
    11051: (18, 40),
    11064: (265, 294),
    11138: (245, 312),
    11147: (130, 214),
    11156: (310, 388, 47, 494),
    11189: (330, 385),
    11190: (337, 380),
    11417: (226, 310),
    11421: (248, 310),
    11470: (0, 360, 30, 264, 300, 350, 550, 622, 673, 815),
    11471: (0, 360, 30, 230, 265, 305, 540, 691, 840, 970),
    11499: (252, 299),
    11504: (245, 303),
    11506: (267, 296, 567, 810),
    11518: (162, 198),
    11524: (250, 310, 390, 840),
    11599: (155, 208, 712, 960),
    11928: (244, 303),
    12408: (143, 216, 640, 953),
    12412: (255, 290, 60, 480),
    12413: (258, 301, 40, 402),
    12415: (325, 380),
}
BANDS = {
    11201: (0, 360, 345, 715, 23, 59),
    11478: (90, 132, 550, 960, 445, 528),
    11603: (20, 73, 326, 863, 86, 231),
    11859: (0, 360, 73, 930, 30, 107),
    11930: (51, 143, 30, 431, 192, 280),
}


def fragments(chosen, trials, keys):
    for n, (lo, hi, *crop) in {**FRAGMENTS, **BANDS}.items():
        key = keys[n]
        if n in BANDS:
            points = band(key, *crop, 1)
        elif crop:
            points = np.vstack([boundary(key, left=l, right=r) for l, r in zip(crop[::2], crop[1::2])])
        else:
            points = boundary(key, "contrast" if n in [11047, 11048, 11051] else "dark")
        sol = sector(points, trials[key]["site"], FOCAL, lo, hi)
        if sol is None or sol["test"][0] > 0.25 or sol["test"][1] > 0.4:
            raise ValueError(key)
        weak = len(points) < 110 or sol["test"][1] > 0.1 or trials[key]["crosses"] < 8
        chosen[key] = dict(
            basis="ridge fragment", estimated=weak or bool(crop), sector=[lo, hi], crop=crop, **sol
        )
    for n, lo, hi in [(11204, 330, 340), (11479, 70, 95), (11780, 290, 326)]:
        key = keys[n]
        trial = trials[key]
        options = trial["candidates"] + [
            trial["contrast"][k] for k in ("fit", "upper") if k in trial["contrast"]
        ]
        sol = min((s for s in options if lo < s["pose"][0] < hi), key=lambda s: s["train"])
        chosen[key] = dict(basis="target skyline", estimated=True, sector=[lo, hi], **sol)


# First frame's search sector for each connected group. Compute angles
# of subsequent frames from measured offsets, never uniform pan steps.
STRIPS = [
    (11205, 11213, 335, 344),
    (11238, 11238, 245, 278),
    (11239, 11241, 293, 309),
    (11289, 11289, 145, 205),
    (11291, 11291, 145, 205),
    (11323, 11323, 325, 360),
    (11324, 11325, 333, 360),
    (11331, 11332, 325, 336),
    (11334, 11334, 315, 338),
    (11336, 11346, 168, 229),
    (11347, 11349, 130, 150),
    (12168, 12169, 152, 185),
    (12173, 12173, 140, 200),
    (12174, 12174, 154, 169),
    (12175, 12175, 132, 200),
    (12176, 12176, 64, 114),
    (12249, 12254, 330, 350),
    (12255, 12255, 355, 360),
    (12257, 12257, 248, 300),
    (12258, 12258, 248, 300),
    (12259, 12261, 246, 310),
    (12262, 12266, 151, 222),
]


def strips(chosen, trials, keys, graph):
    for start, end, lo, hi in STRIPS:
        group = [keys[n] for n in range(start, end + 1)]
        sol, poses = bundle(group, graph, trials, lo, hi)
        if len(poses) != len(group) or sol["test"][1] > 0.16:
            raise ValueError(start)
        for key, p in poses.items():
            chosen[key] = dict(
                basis="telephoto strip", pose=p, group=group, sector=[lo, hi], fit=sol, estimated=True
            )
