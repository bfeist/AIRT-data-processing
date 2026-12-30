"""Cross-check 500 mm exposures with wide-angle photos of the same slopes."""

import json
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
from fit_survey import CACHE
from hatch_survey import grid, pose
from panorama import DESIGN, MEDIA, film, rays, rotation, separation, world

# Same general subject and observer. Only search the portion of the wide
# frame in the indicated sector.
FIELDS = [
    (11204, 11217, 330, 375, [0, 1]),
    (11235, 11237, 130, 205, [0]),
    (11238, 11238, 238, 290, [0, 1]),
    (11239, 11241, 286, 320, [0, 1]),
    (11242, 11243, 328, 365, [0, 1]),
    (11247, 11249, 0, 45, [0]),
    (11250, 11251, 130, 175, [0]),
    (11289, 11291, 130, 220, [19, 20]),
    (11318, 11330, 320, 400, [21, 22]),
    (11331, 11335, 290, 355, [21, 22]),
    (11336, 11349, 118, 235, [21, 22]),
    (12074, 12076, 237, 311, [29]),
    (12160, 12175, 130, 260, [30]),
    (12176, 12176, 50, 140, [30]),
    (12249, 12256, 325, 375, [0, 1]),
    (12257, 12261, 230, 320, [0, 1]),
    (12262, 12266, 135, 230, [0, 1]),
]


def features(k, size):
    if size > 1000:
        im = cv2.imdecode(
            np.frombuffer((MEDIA / "images/flight/4175" / (k + ".jpg")).read_bytes(), np.uint8), 0
        )
    else:
        im = np.load(CACHE / (k + ".npz"))["image"]
    im = cv2.resize(im, (size, size), interpolation=cv2.INTER_AREA)
    mask = np.zeros_like(im)
    mask[
        round(0.03 * size) : round((0.74 if size > 1000 else 0.96) * size),
        round(0.03 * size) : -round(0.03 * size),
    ] = 255
    for cx, cy in DESIGN @ grid(k):
        cv2.circle(mask, (round(cx * size / 4000), round(cy * size / 4000)), round(size * 0.019), 0, -1)
    im = cv2.createCLAHE(12.0, (size // 48,) * 2).apply(im)
    keys, desc = cv2.SIFT_create(
        nfeatures=32000 if size > 1000 else 1300, contrastThreshold=0.009
    ).detectAndCompute(im, mask)
    if len(keys) < 3:
        return
    xy = film(grid(k), (np.array([z.pt for z in keys]) + 0.5) * 4000 / size - 0.5)
    return xy, np.sqrt(desc / desc.sum(axis=1, keepdims=True))


def scale_match(fine, broad):
    xy, desc = fine
    vectors, features = broad
    matches = cv2.BFMatcher().knnMatch(desc, features, k=2)
    pairs = [(m.queryIdx, m.trainIdx) for m, n in matches if m.distance < 0.87 * n.distance]
    if len(pairs) < 10:
        return
    i, j = np.array(pairs).T
    a, b = rays(xy[i], 500.0), vectors[j]
    # Cluster votes for the centre, allowing for camera roll.
    yaw = np.degrees(np.arctan2(b[:, 0], b[:, 2]))
    el = np.degrees(np.arcsin(b[:, 1]))
    centres = np.column_stack([yaw, el]) - xy[i] * 180 / (500 * np.pi)
    dist = (centres[:, None] - centres[None] + 180) % 360 - 180
    keep = np.linalg.norm(dist, axis=2) < 1.55
    if max(keep.sum(axis=1)) < 7:
        return
    for row in np.argsort(-keep.sum(axis=1))[:3]:
        use = keep[row]
        for limit in [0.75, 0.3, 0.15, 0.08, 0.055]:
            if use.sum() < 5:
                break
            m = rotation(a[use], b[use])
            error = separation(a @ m, b)
            use = error < limit
        if use.sum() >= 8 and min(np.ptp(xy[i[use]], axis=0)) > 4:
            yield [
                np.round(pose(m)[:3] + [500.0], 6).tolist(),
                int(use.sum()),
                round(float(np.median(error[use])), 6),
            ]
            return


def run(chosen, trials):
    cv2.setNumThreads(1)
    pairs = {}
    for start, end, lo, hi, sites in FIELDS:
        targets = [k for k in trials if start <= int(k[8:].rstrip("a")) <= end and np.any(grid(k))]
        for ref, sol in chosen.items():
            if (
                trials[ref]["site"] in sites
                and sol["pose"][3] < 100
                and (sol["pose"][0] - lo + 26) % 360 < hi - lo + 52
            ):
                pairs.setdefault(ref, []).extend(targets)
    keys = sorted(set(k for ks in pairs.values() for k in ks))
    with ThreadPoolExecutor(6) as pool:
        tele = dict(zip(keys, pool.map(lambda k: features(k, 510), keys)))

        def compare(ref):
            xy, desc = features(ref, 3900)
            vectors = world(chosen[ref]["pose"], xy)
            return [
                (ref, k, row)
                for k in pairs[ref]
                if tele[k]
                for row in scale_match(tele[k], (vectors, desc))
            ]

        for results in pool.map(compare, sorted(pairs)):
            for row in results:
                print(json.dumps(row), flush=True)
