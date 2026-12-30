"""Audit the Station 7 turn at common bearings and compare observer sites."""
import hashlib
import json

import cv2
import numpy as np

from exposure_catalog import EVIDENCE
from fit_survey import CACHE, fit
from horizon_survey import trace
from panorama import DESIGN, MEDIA, angles, film, match, separation, world
from review_survey import write_tsv
from sky_survey import PAN_SITE, SITES, profile_at

TURN = [f"AS15-90-{i}" for i in range(12201, 12223)]


def contour(key, solution):
    top = solution.get("top", 12 if solution.get("path") == "upper" else 42)
    with np.load(CACHE / (key + ".npz")) as scan:
        return film(scan["grid"], trace(scan["image"], scan["grid"], top) * 4 + 1.5)


def seams(poses, points):
    """Compare measured elevations without bridging missing sky or a reticle."""
    for a, b in zip(TURN, TURN[1:] + TURN[:1]):
        first, second = poses[a]["pose"], poses[b]["pose"]
        step = (second[0] - first[0]) % 360
        x, y = angles(first, *points[a].T)
        u, v = angles(second, *points[b].T)
        u += 360 * round((first[0] - second[0]) / 360)
        idx = np.argsort(u)
        u, v = u[idx], v[idx]
        right = np.searchsorted(u, x).clip(1, len(u) - 1)
        use = (x >= u[0]) & (x <= u[-1]) & (u[right] - u[right - 1] < .6)
        delta = abs(y[use] - np.interp(x[use], u, v))
        errors = np.percentile(delta, [50, 85]).round(5) if len(delta) else ["", ""]
        yield [a, b, round(step, 5), len(delta), *errors]


def compare(points):
    # Original rounded track point, wheel-based estimate, north offsets
    # and the existing 20 m cardinal sensitivity sites.
    sites = [SITES[4], (916, 4523, 1.4), (916, 4520, 1.4),
             SITES[PAN_SITE], (916, 4518, 1.4), *SITES[33:37]]
    for site in sites:
        sky = profile_at(site)
        for k in (TURN[0], TURN[1], TURN[2], TURN[-2], TURN[-1]):
            sol = fit(points[k], sky)
            yield [k, *site, sol["pose"][0], sol["train"], *sol["test"][:2]]


def detail(key, grid):
    """Independent, higher-resolution features for the clipped seam."""
    source = (MEDIA / "images/flight/4175" / (key + ".jpg")).read_bytes()
    if hashlib.sha256(source).hexdigest() != grid["sha256"]:
        raise ValueError("Check scan edition " + key)
    raw = cv2.imdecode(np.frombuffer(source, np.uint8), cv2.IMREAD_GRAYSCALE)
    image = cv2.resize(raw, (1800, 1800), interpolation=cv2.INTER_AREA)
    mask = np.zeros_like(image)
    mask[20:1450, 25:-25] = 255
    affine = np.load(CACHE / (key + ".npz"))["grid"]
    if not np.allclose(affine, grid["affine"], rtol=0, atol=1e-6):
        raise ValueError("Check grid " + key)
    for i, (x, y) in enumerate(DESIGN @ affine):
        u, v = round(x * .45), round(y * .45)
        r = 57 if i == 12 else 38
        mask[v-r:v+r+1, u-r:u+r+1] = 0
    image = cv2.createCLAHE(5., (18, 18)).apply(image)
    sift = cv2.SIFT_create(nfeatures=7500, contrastThreshold=.009)
    keys, desc = sift.detectAndCompute(image, mask)
    xy = film(affine, (np.array([k.pt for k in keys]) + .5) / .45 - .5)
    return xy, np.sqrt(desc / desc.sum(axis=1, keepdims=True))


def clipped_pair(data):
    a, b = TURN[16:18]
    pairs = match(detail(a, data["grids"][a]), detail(b, data["grids"][b]))
    left = world(data["directions"][a]["pose"], pairs[:, 0])
    right = world(data["directions"][b]["pose"], pairs[:, 1])
    for pair, elevation, degrees in zip(pairs, np.minimum(left[:, 1], right[:, 1]),
                                        separation(left, right)):
        yield [*pair.ravel(), round(float(np.degrees(np.arcsin(elevation))), 5),
               round(float(degrees), 5)]


def run(folder=EVIDENCE):
    cv2.setNumThreads(1)
    data = json.loads((folder / "directions.json").read_bytes())
    poses = data["directions"]
    write_tsv(folder / "station7_clipped.tsv",
              "x17_mm y17_mm x18_mm y18_mm min_elevation_deg separation_deg", clipped_pair(data))
    points = {k: contour(k, poses[k]) for k in TURN}
    write_tsv(folder / "station7_seams.tsv", "first second turn_deg samples median_deg p85_deg",
              seams(poses, points))
    write_tsv(folder / "station7_sites.tsv",
              "frame east_m south_m height_m bearing_deg train_deg median_deg p85_deg", compare(points))


if __name__ == "__main__":
    run()
