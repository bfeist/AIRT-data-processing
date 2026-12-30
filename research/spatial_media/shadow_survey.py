"""Infer a down-Sun attitude from the photographer's helmet shadow."""

import cv2
import numpy as np
from fit_survey import CACHE, FOCAL
from hatch_survey import grid
from panorama import angles, film
from ridge_survey import band, boundary
from scipy.optimize import least_squares
from sky_survey import profile
from station7 import residual

# Reviewed self-shadows. Reject other astronauts, tools and rover shadows.
# Frame, approximate x at the crown, as a percent of scan width.
GROUPS = [
    ({11398: 49, 11422: 42}, {11439: 61}),
    (
        {
            11500: 80,
            11505: 60,
            11507: 49,
            11508: 18,
            11523: 37,
            11525: 55,
            11527: 24,
            11528: 25,
            11529: 63,
        },
        {11498: 61, 11501: 70, 11502: 84, 11503: 71, 11504: 82, 11524: 44},
    ),
    (
        {12199: 14, 12200: 18, 12224: 15, 12237: 39, 12414: 33},
        {
            12223: 31,
            12225: 30,
            12226: 21,
            12227: 66,
            12228: 77,
            12229: 70,
            12230: 46,
            12231: 18,
            12232: 79,
            11761: 84,
            11767: 31,
            12419: 25,
            12441: 83,
            12442: 72,
        },
    ),
    (
        {11165: 64, 11166: 24, 11879: 27},
        {11133: 82, 11134: 56, 11136: 66, 11153: 61, 11158: 78, 11872: 31, 11873: 38, 11886: 62},
    ),
]


def crown(key, percent):
    with np.load(CACHE / (key + ".npz")) as q:
        im = q["image"]
    # A helmet shadow has a rounded crown leading into a continuous
    # silhouette. Ignore thin tool shadows that extend above the head.
    mask = cv2.medianBlur(im, 11) < 60
    mask[:205] = False
    mask[:, :40] = mask[:, 960:] = False
    core = cv2.distanceTransform(mask.astype(np.uint8), cv2.DIST_L2, 5) >= 37
    x = percent * 10
    v, u = np.where(core[:, max(x - 85, 0) : x + 85])
    if not len(u):
        return
    u = u[v < v.min() + 6] + max(x - 85, 0)
    return int(np.median(u)), int(v.min() - 37)


def ray(key, xy):
    return film(grid(key), np.asarray(xy) * 4 + 1.5)


def refine_shadow(k, sol, site):
    if k.endswith("11503"):
        xy = band(k, 730, 905, 7, 32, 1)
    elif k.endswith("11439"):
        xy = band(k, 58, 165, 6, 30, 1)
    else:
        xy = boundary(k, right=735 if k.endswith("12230") else 970)
    if len(xy) < 15:
        return
    initial = np.array(sol["pose"][:3])
    tip = ray(k, sol["crown"])
    test = np.arange(len(xy)) % 4 == 1

    def loss(p):
        ridge = residual([*p, FOCAL], *xy[~test].T, profile(site))
        az, el = angles([*p, FOCAL], *tip)
        # Correlated columns, a few degrees of slope and roll uncertainty.
        return np.r_[
            ridge / np.sqrt(len(ridge)) / 0.2,
            (az - sol["direction"][0]) / 1.5,
            (el - sol["direction"][1]) / 2.5,
            (p[2] - initial[2]) / 4,
        ]

    fit = least_squares(loss, initial, bounds=(initial - [5, 5, 8], initial + [5, 5, 8]), loss="soft_l1")
    new = [*fit.x, FOCAL]
    before, after = [
        np.percentile(abs(residual(p, *xy[test].T, profile(site))), [50, 85]) for p in (sol["pose"], new)
    ]
    return new, before, after


def shadows(chosen, trials):
    keys = {int(k[8:]): k for k in trials if k[8:].isdigit()}
    for refs, targets in GROUPS:
        samples = {}
        for n, percent in refs.items():
            key = keys[n]
            xy = crown(key, percent)
            p = chosen[key]["pose"]
            samples[key] = [*angles(p, *ray(key, xy)), p[2]]
        az, el, roll = np.median(list(samples.values()), axis=0)
        for n, percent in targets.items():
            key = keys[n]
            xy = crown(key, percent)
            if xy is None or abs(xy[0] - percent * 10) > 80:
                continue
            # One direction cannot constrain roll. Use the median camera
            # roll of the reference group and preserve this as an estimate.
            p = np.array([az, el, roll, FOCAL])
            for _ in range(6):
                p[:2] += np.array([az, el]) - angles(p, *ray(key, xy))
            trials[key]["shadow"] = dict(
                crown=xy,
                controls=list(samples),
                direction=[float(az), float(el)],
                pose=p.round(6).tolist(),
            )
            if key not in chosen:
                chosen[key] = dict(basis="helmet shadow", estimated=True, **trials[key]["shadow"])
                if n in (11439, 11502, 11503, 12230, 12232):
                    # A narrow sliver alone cannot distinguish similar ridges.
                    # Constrain it with the independently measured shadow.
                    result = refine_shadow(key, chosen[key], trials[key]["site"])
                    if result is not None:
                        new, before, after = result
                        if after[1] < min(0.6, before[1]) and after[0] < before[0]:
                            chosen[key].update(
                                pose=np.round(new, 6).tolist(),
                                ridge_before=before.round(6).tolist(),
                                ridge_after=after.round(6).tolist(),
                            )
