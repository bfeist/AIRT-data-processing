"""Solve pointing against a fixed skyline with a continuous pan prior."""
import json

import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.optimize import least_squares

from motion import CACHE, FPS, START, STRIDE
from station7 import h, angles

# Unwrapped bearing seeds from the two sweeps, visible repeated terrain and
# measured stops. Negative angles are west of north. Never fit through glare.
HEAD = [
    (465,-96), (472,-75), (476.25,-75), (484.25,-51), (488.5,-51),
    (494,-34.3), (496.35,-27.4), (500.5,-27.4), (508.6,-2.8), (513,-2.8),
    (521,21.2), (525.2,21.2), (533.4,46.3), (538.1,46.3), (547.6,75), (559,75),
    (578,81), (584,62.5), (593,35.1), (605,-1.6), (615.65,-34), (621.5,-34),
    (622.7,-37.4), (683,-37.4), (695.75,-76), (750,-76)
]
# Zoom and tilt seeds from the repeated western ridge shape, lens transitions
# and the fixed marker on the surface. Treat horizon-free intervals as estimates.
ZOOM = [(465,1),(631.3,1),(634,1.62),(636.5,2.05),(639,2.6),(654.9,2.6),
        (655.6,2.85),(660.9,2.85),(662,2.1),(663.5,1.83),(669,1.83),
        (676,1),(701,1),(704,1.38),(708,2.02),(711,2.76),(715,5.15),
        (720,5.15),(723,3.57),(728,3.57),(729.6,2.62),(734,2.62),(735,2.35),(750,2.35)]
TILT = [(465,0),(554,0),(555,-3),(626,-3),(627.8,-9),(628.7,-6.65),
        (631.3,-6.65),(634,-6.65),(638,-5),(669,-5),(676,-.2),
        (678,-3),(683,-3),(695.5,-3),(711.6,-3),(712.8,-1.1),(750,-1.1)]


def interp(t, points):
    return np.interp(t, *np.array(points).T)


def prior(t):
    yaw = interp(t, HEAD)
    a = np.radians(yaw+24.8)
    return np.array([yaw, 6.25-8.25*np.cos(a)+interp(t, TILT), 8.3*np.sin(a),
                     879*interp(t, ZOOM)])


def solve():
    data = np.load(CACHE/"flow.npz")
    profile = np.array(h.read(CACHE/"mesh.json")["skyline"])
    axis = np.linspace(-178, 178, len(profile))
    times = START+np.arange(len(data["edges"]))*STRIDE/FPS
    measurements = []
    for t, edge, chroma in zip(times, data["edges"], data["bands"]):
        seed = prior(t)
        x = np.arange(32, 608, 4)-319.5
        keep = edge > 0
        y = 239.5-edge[keep]
        x = x[keep]
        train = abs(x) > 55
        def delta(p):
            az, el = angles(p, x, y)
            return np.radians(el-np.interp(az, axis, profile))*p[3]

        def score(p):
            return np.r_[delta(p)[train], (p-seed)/[.31,.15,.24,1 if seed[3] == 879 else 15]]
        fitted = seed
        if train.sum() > 44 and chroma < 84 and not (559 < t < 578 or 635 < t < 662 or t > 707):
            spread = np.array([2, 2.5, 1.25, 1 if seed[3] == 879 else seed[3]*.11])
            fitted = least_squares(score, seed, bounds=(seed-spread, seed+spread),
                                   loss="soft_l1", f_scale=1.7, max_nfev=20).x
        train_err = abs(delta(fitted)[train])
        valid = (fitted is not seed and train.sum() >= 55 and np.median(train_err) < 3.7
                 and np.mean(train_err < 10) >= .8)
        measurements.append([*fitted, int(valid)])
    samples = np.array(measurements)
    base = np.array([prior(t) for t in times])
    good = samples[:, 4] > 0
    result = base.copy()
    for start, end in [(465,559),(578,635),(662,707)]:
        use = (times >= start) & (times <= end)
        support = use & good
        if support.sum() < 3:
            continue
        for k in range(4):
            corr = (samples[:, :4]-base)[support, k]
            result[use, k] += gaussian_filter1d(np.interp(times[use], times[support], corr),
                                               [1.35,1.3,3,4][k])
    # Use the known pauses on the west side instead of following the crew.
    # These estimates use the same mount tilt curve in both directions.
    for a, b in [(472, 476.25), (484.25, 488.5), (696, 700)]:
        stop = (times >= a) & (times < b)
        result[stop] = np.median(result[stop], axis=0)

    # Apply background scale tracks only inside the visually identified zoom
    # transitions. Constrain each integral by its two focal-length endpoints.
    flow = data["flow"]
    for (a, f), (b, g) in zip(ZOOM, ZOOM[1:]):
        if f == g:
            continue
        index = np.flatnonzero((times >= a) & (times < b))
        steps = flow[index, 2]*np.sign(g-f)
        ok = (flow[index, 4] >= 6) & (flow[index, 5] > 110)
        w = np.where(ok, np.clip(steps, 0, .05), 0)
        if w.sum() < .025:
            continue
        w += w.mean()*.6
        portion = (np.cumsum(w)-w/2)/w.sum()
        result[index, 3] = np.exp(np.log(f)+np.log(g/f)*portion)*879
    # During the close-up do not chase suits. Hold the last supported pan.
    # The camera tilts while zooming. Close-up pitch remains provisional.
    fixed = np.searchsorted(times, 700)
    for k in [0, 2]:
        result[times > 700, k] = result[fixed, k]
    for k in range(4):
        result[:, k] = gaussian_filter1d(result[:, k], 1.1)
    status = np.where(good, 1, 2)
    status[(times > 559) & (times < 578)] = 0
    status[(times < 492) | ((times > 542) & (times <= 559)) | (times > 684)] = 2
    # A reprojected sample must still agree after smoothing. Keep the central
    # 110 pixels out of both the fit and this support check.
    x = np.arange(32, 608, 4)-319.5
    for i in np.flatnonzero(status == 1):
        edge = data["edges"][i]
        use = (edge > 0) & (abs(x) > 55)
        az, el = angles(result[i], x[use], 239.5-edge[use])
        err = np.radians(abs(el-np.interp(az, axis, profile)))*result[i, 3]
        if np.median(err) >= 3.7 or np.mean(err < 10) < .8:
            status[i] = 2
    return times, result, status, data


def export():
    times, poses, status, data = solve()
    rows = [[*p.round(4), int(state)] for p, state in zip(poses, status)]
    profile = np.array(h.read(CACHE/"mesh.json")["skyline"])
    x = np.arange(32, 608, 4)-319.5
    edges = data["edges"]
    az, el = angles(poses.T[:, :, None], x, 239.5-edges)
    err = abs(el-np.interp(az, np.linspace(-178,178,len(profile)), profile))
    error_px = np.radians(err)*poses[:, 3:4]
    for state in [1, 2]:
        select = (edges > 0) & (abs(x) <= 55) & (status[:, None] == state)
        print("Central edge", state, select.sum(), "median and p95", np.percentile(error_px[select], [50,95]))
    h.write_json(CACHE / "track.json", rows)
    print(np.unique(status, return_counts=True))


if __name__ == "__main__":
    export()
