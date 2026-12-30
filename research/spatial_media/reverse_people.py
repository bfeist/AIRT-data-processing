"""Separate TV angular size and first ground hits from the two walker tracks."""

import hashlib
import json
from functools import lru_cache
from itertools import product

import cv2
import numpy as np
from exposure_catalog import exposure_position
from reverse_sky import sessions
from station7 import angles, h
from tv_dvd_geometry import project
from tv_gaps import IDS, OUT, ROWS, TARGET, WORK, D, codes, table

mapping = json.loads((OUT.parent / "surface/map.json").read_bytes())
dems = [
    h.Raster(layer["dem"], mapping["originLonLat"], raw=OUT.parent / "surface/raw")
    for layer in mapping["layers"]
]
crew = json.loads((TARGET.parent / "surfaceCrew.json").read_bytes())
photos = {
    r["id"][-5:]: r
    for r in json.loads((TARGET.parent / "surfacePhotos.json").read_bytes())
}
sites = {IDS[sh["id"]]: (j, s, sh) for j, s in enumerate(sessions) for sh in s["shots"]}

# Cut, quarter-second index, ID hypothesis, boot midpoint/contact and highest
# solid suit or pack (ignore antenna). 320 x 240, origin upper left.
marks = [
    (30, 408, "Irwin", 302, 161, 126, "edge"),
    (30, 430, "Irwin", 301, 161, 127, "edge"),
    (30, 450, "Irwin", 293, 160, 129, "stand"),
    (30, 470, "Irwin", 229, 160, 128, "stand"),
    (30, 480, "Irwin", 165, 160, 127, "stand"),
    (30, 490, "Irwin", 101, 157, 124, "stand"),
    (35, 200, "?", 172, 211, 110, "step"),
    (35, 540, "?", 274, 198, 80, "step"),
    (42, 800, "?", 140, 184, 75, "bend"),
    (56, 1440, "Scott", 74, 161, 99, "stand"),
    (56, 1440, "Irwin", 142, 148, 96, "bend"),
    (56, 1502, "Scott", 229, 175, 69, "step"),
    (56, 1502, "Irwin", 178, 165, 70, "bend"),
    (56, 1530, "Irwin", 212, 172, 26, "bend"),
    (56, 2070, "Scott", 70, 171, 77, "bend"),
    (56, 2070, "Irwin", 191, 160, 68, "step"),
    (69, 940, "Irwin", 119, 183, 35, "stand"),
    (69, 940, "Scott", 200, 171, 34, "bend"),
    (69, 1125, "Irwin", 112, 177, 65, "stand"),
    (69, 1125, "Scott", 188, 167, 62, "bend"),
    (69, 2790, "Irwin", 135, 143, 79, "overlap"),
    (69, 2975, "Scott", 216, 182, 39, "bend"),
    (69, 3160, "Scott", 224, 184, 63, "bend"),
    (69, 3715, "Irwin", 129, 188, 64, "step"),
    (69, 3715, "Scott", 177, 155, 48, "bend"),
    (71, 1035, "Irwin", 206, 170, 46, "step"),
    (71, 1050, "Irwin", 233, 191, 52, "step"),
    (71, 1075, "Irwin", 286, 199, 55, "edge"),
    (71, 1080, "Scott", 182, 150, 74, "bend"),
    (71, 1080, "Irwin", 251, 191, 65, "step"),
    (71, 1085, "Irwin", 239, 189, 69, "step"),
    (71, 1090, "Irwin", 231, 181, 72, "step"),
    (71, 1095, "Scott", 148, 139, 91, "step"),
    (71, 1095, "Irwin", 225, 187, 74, "step"),
    (71, 1100, "Irwin", 238, 188, 69, "step"),
    (71, 1105, "Irwin", 242, 196, 59, "step"),
    (71, 1110, "Irwin", 251, 211, 55, "step"),
]
for cut, person, sequence in [
    (
        92,
        "Scott",
        [
            (290, 144, 163, 72),
            (295, 145, 163, 74),
            (300, 135, 161, 76),
            (305, 115, 160, 80),
            (310, 110, 159, 80),
            (312, 111, 159, 80),
            (320, 111, 159, 80),
            (332, 111, 159, 80),
            (346, 111, 159, 80),
            (354, 128, 160, 74),
            (364, 210, 169, 52),
        ],
    ),
    (
        95,
        "Irwin",
        [
            (455, 63, 183, 44),
            (465, 119, 184, 44),
            (475, 140, 184, 46),
            (485, 131, 186, 44),
            (495, 126, 188, 42),
            (505, 119, 188, 37),
            (515, 144, 188, 38),
            (525, 154, 185, 32),
            (550, 132, 179, 33),
            (590, 126, 175, 37),
            (620, 125, 173, 37),
            (630, 121, 173, 37),
            (638, 125, 173, 35),
            (646, 124, 173, 36),
            (650, 127, 176, 40),
            (654, 124, 166, 28),
            (658, 136, 162, 25),
            (662, 137, 162, 26),
            (666, 137, 162, 26),
            (670, 145, 163, 27),
            (676, 146, 162, 26),
        ],
    ),
]:
    for k, x, y, top in sequence:
        still = 305 <= k <= 346 if cut == 92 else k >= 525
        marks.append((cut, k, person, x, y, top, "stand" if still else "step"))


def ground(x, z, layer=0):
    d = dems[layer]
    a, b = np.broadcast_arrays(x, z)
    heights = h.sample(
        d.pixels, a.ravel() / d.step + d.lm[0], b.ravel() / d.step + d.lm[1]
    )
    return np.where(heights < -10000, np.nan, heights).reshape(a.shape)


def get(i, k):
    return ROWS[i]["start"] + k / (4 * ROWS[i]["rate"])


def track(person, t):
    eva = 1 if t < 500000 else 2 if t < 580000 else 3
    ll = exposure_position(
        [r for r in crew if r["person"] == person and r["eva"] == eva], t
    )
    if ll is None:
        raise ValueError((person, t))
    x, z = (ll - mapping["originLonLat"]) * mapping["metresPerDegreeXZ"]
    return np.array([x, ground(x, z).item(), z])


@lru_cache(None)
def poses(i):
    s = sites[i][2]
    return codes(s, len(np.load(D / f"{i}.npy", "r")))


def pivot(i):
    s = sites[i][1]
    x, z = s["x"], s["z"]
    return np.array([x, ground(x, z).item() + s.get("height", 1.6), z])


def ray(p, x, y):
    a, b = np.radians(angles(p, 2 * x - 319, 239 - 2 * y))
    return np.array([np.sin(a), np.tan(b), -np.cos(a)])


def body(p, x, y, top, height=1.85):
    # Reproject the top vertically above the boot centre, allowing for roll.
    r = ray(p, x, y)
    a, b, c = np.radians(p[:3])
    z = np.cos(a) * -r[2] + np.sin(a) * r[0]
    depth = np.cos(b) * z + np.sin(b) * r[1]
    d = (
        height
        * (p[3] * np.cos(c) * np.cos(b) - (239 - 2 * top) * np.sin(b))
        / (2 * (y - top) * depth)
    )
    return d * r


def hit(i, p, x, y, layer=0):
    s = sites[i][1]
    a, b = np.radians(angles(p, 2 * x - 319, 239 - 2 * y))
    u, v, w = np.array(list(product([-1, 0, 1], [-1, 0, 1], [-0.3, 0, 0.3]))).T
    distances = np.arange(0.025, 80.01, 0.025)
    az = (a + np.radians(u))[:, None]
    g = ground(s["x"] + distances * np.sin(az), s["z"] - distances * np.cos(az), layer)
    eye = ground(s["x"], s["z"], layer) + s.get("height", 1.6)
    dif = g - eye - w[:, None] - distances * np.tan((b + np.radians(v))[:, None])
    crossed = dif >= 0
    ids = crossed.argmax(1)
    valid = (
        crossed.any(1)
        & (
            np.logical_and.accumulate(np.isfinite(dif), axis=1)[
                np.arange(len(ids)), ids
            ]
        )
    )
    return np.where(valid, distances[ids], np.nan)


def span(p, x, y, top, pose):
    low = {"stand": 1.70, "bend": 1.25, "overlap": 1.25, "step": 1.50, "edge": 1.45}[
        pose
    ]
    trials = []
    for H, scale, dy, dt in product([low, 2.0], [0.9, 1.1], [-4, 4], [-4, 4]):
        r = body(p * [1, 1, 1, scale, 1], x, y + dy, top + dt, H)
        trials.append(np.hypot(r[0], r[2]))
    return min(trials), max(trials)


def pixel(q, p):
    if q @ ray(p, 159.5, 119.5) <= 0:
        return np.full(2, np.nan)
    return (project(q[None], p)[0] - 0.5) / 2


def overlay(i, k, x, y, top, p, v, base, person):
    im = cv2.cvtColor(np.load(D / f"{i}.npy", "r")[k], cv2.COLOR_GRAY2BGR)

    def draw(q, c):
        a, b = [pixel(q + [0, hgt, 0], p) for hgt in (0, 1.85)]
        if max(abs(a).max(), abs(b).max()) < 4000:
            cv2.line(
                im, tuple(np.rint(a).astype(int)), tuple(np.rint(b).astype(int)), c, 2
            )
            cv2.circle(im, tuple(np.rint(a).astype(int)), 6, c, 2)

    draw(base, (20, 100, 255))
    draw(v, (255, 240, 10))
    for t in (top, y):
        cv2.line(im, (x - 7, t), (x + 7, t), (0, 255, 0), 2)
    cv2.putText(im, f"{i}/{k} {person}", (6, 229), 0, 0.52, (255, 255, 255))
    return im


def run():
    rows, tiles = [], []
    for i, k, who, x, y, top, posture in marks:
        p = poses(i)[k]
        assert p[4]
        v = body(p, x, y, top)
        o = pivot(i)
        pred = o + v
        d = np.hypot(v[0], v[2])
        hits = hit(i, p, x, y)
        ranges = hits[np.isfinite(hits)]
        for name in ["Scott", "Irwin"] if who == "?" else [who]:
            ref = track(name, get(i, k))
            err = pred - ref
            offset = pixel(ref - o, p) - [x, y]
            vals = [
                get(i, k),
                *ref,
                *pred,
                np.hypot(err[0], err[2]),
                err[1],
                d,
                *span(p, x, y, top, posture),
                hits[13],
                hit(i, p, x, y, 1)[13],
                len(ranges),
                min(ranges, default=np.nan),
                max(ranges, default=np.nan),
                pred[1] - ground(pred[0], pred[2]),
                *offset,
                np.linalg.norm(offset),
            ]
            rows.append(
                [
                    i,
                    k,
                    name,
                    who,
                    posture,
                    x,
                    y,
                    top,
                    *[round(float(t), 3) if np.isfinite(t) else "-" for t in vals],
                ]
            )
            if (i, k) in [
                (30, 408),
                (30, 480),
                (35, 540),
                (56, 1502),
                (56, 2070),
                (69, 940),
                (69, 2975),
                (71, 1080),
                (71, 1105),
                (92, 290),
                (92, 332),
                (92, 364),
                (95, 465),
                (95, 658),
            ]:
                tiles.append(overlay(i, k, x, y, top, p, v, ref - o, name))
    table(
        "reverse_people",
        "cut sample person hypothesis posture boot_x boot_y top get old_x old_y old_z x y z delta_plan delta_y size_range low high valley detail hits27 min max above_valley dx_px dy_px error_px",
        rows,
    )
    while len(tiles) % 3:
        tiles.append(tiles[0] * 0)
    cv2.imwrite(
        str(OUT / "reverse_people.jpg"),
        np.vstack([np.hstack(tiles[k : k + 3]) for k in range(0, len(tiles), 3)]),
    )
    src = {
        name: hashlib.sha256((TARGET.parent / name).read_bytes()).hexdigest()
        for name in [
            "surfaceCrew.json",
            "surfacePhotos.json",
            "surfaceTv.json",
            "utteranceData.csv",
            "commentaryData.csv",
        ]
    }
    assert (
        src["surfaceTv.json"]
        == json.loads((OUT / "tv_audit.json").read_bytes())["sha256"]
    )
    for path in [
        OUT.parent / "surface/rover.tsv",
        OUT / "object_falcon.json",
        OUT / "object_wheels.json",
        OUT / "directions.json",
        OUT / "tv_gear.json",
        OUT / "exposures.tsv",
        OUT / "tv_trials.jsonl",
    ]:
        src[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    for i in {m[0] for m in marks} | {89, 44, 48, 84, 94}:
        with np.load(WORK / (ROWS[i]["id"] + ".npz")) as data:
            assert data["sha256"].item() == ROWS[i]["sha256"]
            src[str(i)] = [
                ROWS[i]["id"],
                ROWS[i]["sha256"],
                hashlib.sha256((D / f"{i}.npy").read_bytes()).hexdigest(),
            ]
    (OUT / "reverse_inputs.json").write_bytes(
        (json.dumps(src, indent=2, sort_keys=True) + "\n").encode()
    )


if __name__ == "__main__":
    run()
