"""Search independent image skylines, reserve interleaved columns and retain alternatives."""
import json
from concurrent.futures import ThreadPoolExecutor
import cv2
import numpy as np
from scipy.optimize import least_squares

from exposure_catalog import catalog, ROOT
from panorama import film, angles
from scan_survey import CACHE
from sky_survey import nearest, profile

FOCAL = 61.471155


def edges(image, grid):
    x = np.arange(55, 946, 5)
    v = cv2.medianBlur(image, 5)
    stripe = cv2.blur(v, (5, 1))[:, x].astype(float)
    grad = stripe[43:710]-stripe[37:704]
    # First upper transition out of black sky. Reject borders and foreground
    # features that never rise out of a dark region.
    for level in (55, 105, None):
        if level:
            mask = stripe[40:707] >= level
            y = mask.argmax(axis=0)
            good = (y > 7) & (y < 645)
        else:
            y = grad.argmax(axis=0)
            good = (grad.max(axis=0) >= 24) & (y > 7) & (y < 645)
            good &= (stripe[60:80].mean(axis=0) < 110)
        if good.sum() < 56:
            continue
        # Snap to the actual limb and remove isolated tall excursions.
        offsets = np.arange(-6, 7)[:, None]
        ix = np.arange(len(x))
        refined = np.clip(y + offsets, 0, len(grad)-1)
        y = refined[grad[refined, ix].argmax(axis=0), ix]
        good &= grad[y, ix] > 17
        mid = np.median(np.array([np.roll(y, i) for i in range(-4, 5)]), axis=0)
        good &= abs(y-mid) < 4
        if good.sum() < 55 or np.ptp(x[good]) < 450:
            continue
        xy = film(grid, np.column_stack((x, y+40))[good]*4+1.5)
        yield level or 0, xy


def upper_limb(image, grid, level):
    """Find a clipped ridge above the first row of réseau marks."""
    x = np.arange(20, 980, 4)
    stripe = cv2.blur(image.astype(float), (3, 1))[:111, x]
    y = (stripe >= level).argmax(axis=0)
    # Require visible sky below the film border. Columns where the mountain
    # runs off the scan cannot supply an elevation.
    ix, = np.nonzero((y > 6) & (y < 105) & (stripe[4:7].mean(axis=0) < 45))
    v = stripe[y[ix], ix]
    rise = v - stripe[y[ix] - 1, ix]
    subpixel = y[ix] + (level - v) / rise
    return film(grid, np.column_stack((x[ix], subpixel)) * 4 + 1.5)


def fit(points, sky, focal=FOCAL):
    test = np.arange(len(points)) % 4 == 1
    x, y = points[~test].T
    def error(p, x=x, y=y):
        az, el = angles([*p, focal], x, y)
        return el - np.interp(az % 360, xp, fp)
    xp = np.arange(len(sky)+1)*360/len(sky)
    fp = np.r_[sky,sky[0]]
    # Subsample to seed, then solve full-resolution robust rotation.
    u,v = x[::3],y[::3]
    inv = np.linalg.pinv(np.column_stack((np.ones_like(u), u/focal)))
    a = np.arange(360)
    seeds = np.array([a, np.zeros(len(a)), np.zeros(len(a))])
    for _ in range(4):
        e = error(seeds[:, :, None], u, v)
        seeds[1:] -= (np.clip(e, -22, 22) @ inv.T).T
    loss = np.median(abs(error(seeds[:, :, None], u,v)),axis=1)
    results = []
    for i in np.argsort(loss):
        if loss[i] > 1 or len(results) >= 4:
            break
        if any(abs((i-p[0]+180)%360-180)<7 for p, *_ in results):
            continue
        seed = seeds[:,i]
        r = least_squares(error, seed, bounds=(seed-[4,10,10],seed+[4,10,10]),
                          loss="soft_l1",f_scale=.055, max_nfev=24)
        p = r.x
        p[0] %= 360
        diff = abs(error(p))
        hold = abs(error(p, *points[test].T))
        quality = np.mean(np.minimum(diff,.4))
        results.append((p,quality,hold))
    if not results:
        return
    results.sort(key=lambda a:a[1])
    p, score, hold = results[0]
    if abs(p[1])>45 or abs(p[2])>40:
        return
    return dict(pose=np.r_[p,focal].round(6).tolist(),
                train=round(float(score),5), test=np.percentile(hold,[50,85,95]).round(5).tolist(),
                count=len(points), alternatives=[[round(float(a[0]),2),round(float(q),5)] for a,q,_ in results[1:]])


def survey(p):
    q = np.load(CACHE / (p['id'] + ".npz"))
    i = nearest(p)
    grid = q["grid"]
    out = dict(id=p["id"], site=i, sha256=str(q["sha"]), crosses=int(q["count"]),
               rms=round(float(q["rms"]),4), grid=grid.round(6).tolist(), candidates=[])
    if out["crosses"] >= 8 and out["rms"] < 1.6:
        image = q["image"]
        for method, points in edges(image,grid):
            solution = fit(points,profile(i))
            if solution:
                out["candidates"].append(dict(method=method,**solution))
    return out


def run():
    cv2.setNumThreads(1)
    rows, _, audit = catalog(ROOT.parent/"AiRT2/public/15/indexes")
    wide = {r["id"] for r in audit if r["lens"]==60}
    with ThreadPoolExecutor(4) as pool:
        for p in pool.map(survey,[p for p in rows if p["id"] in wide]):
            print(json.dumps(p), flush=True)


if __name__=="__main__":
    run()
