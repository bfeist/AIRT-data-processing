"""Can the existing local DTMs scale and predict the Station 7 ground tracks?"""

import argparse
import csv
from pathlib import Path
import numpy as np

from hadley_scene import CAT, EVIDENCE, OUT, digest, h
from panorama import separation, triangulate, world


def crossing(grid, south, height, u):
    # Use panorama.py coordinates (east, up, north). Local planar trial over 30 m.
    distance = np.linspace(0, 30, 1501)

    def surface(east, z):
        return h.sample(grid.pixels, east/grid.step + grid.lm[0], z/grid.step + grid.lm[1])

    x, y, n = u.T[:, :, None]*distance
    delta = surface(np.array([916]), np.array([south])) + height + y - surface(916+x, south-n)
    if not np.isfinite(delta).all() or np.abs(delta).max() > 100:
        raise ValueError("Recheck terrain coverage")
    hit = (delta <= 0).argmax(1)
    if np.any(hit == 0):
        raise ValueError("No ground intersection within 30 m")
    rows = np.arange(len(u))
    a, b = delta[rows, hit-1], delta[rows, hit]
    return distance[hit-1] + .02*a/(a-b)


def trial(out):
    pano = h.read(EVIDENCE / "panorama.json")
    tracks = np.loadtxt(EVIDENCE / "photo_tracks.tsv", skiprows=1)
    train, test = tracks[:, 6:8].astype(bool).T
    u, v, w = (world(pano["directions"][str(12206+i)]["pose"], tracks[:, 2*i:2*i+2])
               for i in range(3))
    _, direction, depth = triangulate(u, v, np.array(pano["motion"]["12206-12207"]["axis"]), train)
    if not np.allclose(depth[:, 0], tracks[:, 9], atol=.01):
        raise ValueError("Check relative camera axes and depth units")
    offset = direction + pano["three_view"]["ratio"]*np.array(pano["motion"]["12207-12208"]["axis"])
    pred = u[test]*depth[test, :1] - offset
    pred /= np.linalg.norm(pred, axis=1, keepdims=True)
    print("Relative depth on first ray, median and p95 (deg)", np.percentile(separation(pred, w[test]), [50, 95]))
    flat = -1.4 / u[:, 1]
    flat_pred = u[test]*flat[test, None] - np.median(flat[train]/depth[train, 0])*offset
    flat_pred /= np.linalg.norm(flat_pred, axis=1, keepdims=True)
    print("Level ground, median and p95 (deg)", np.percentile(separation(flat_pred, w[test]), [50, 95]))
    raw = CAT / "surface/raw"
    origin = h.read(CAT / "horizon/results.json")["origin"]
    sources = h.read(CAT / "surface/sources.json")["files"]
    out.mkdir(exist_ok=True, parents=True)
    with (out / "foreground.tsv").open("w", newline="", encoding="utf8") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow("step_m south_m lens_m fit_count test_count baseline_m test_range_m median_deg p95_deg".split())
        for name in ("NAC_DTM_APOLLO15_E261N0036.IMG", "NAC_DTM_APOLLO15_2_E260N0036.IMG"):
            digest(raw / name, sources[name]["sha256"])
            grid = h.Raster(name, origin, raw=raw)
            for south in (4519, 4526):
                for height in (1.2, 1.4, 1.6):
                    d = crossing(grid, south, height, u[train])
                    scale = np.median(d/depth[train, 0])
                    ranges = crossing(grid, south, height, u[test])
                    predicted = u[test]*ranges[:, None] - scale*offset
                    predicted /= np.linalg.norm(predicted, axis=1, keepdims=True)
                    err = separation(predicted, w[test])
                    writer.writerow([grid.step, south, height, train.sum(), test.sum(), round(scale, 5),
                                     round(np.median(ranges), 4), *np.percentile(err, [50, 95]).round(5)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    trial(parser.parse_args().out)
