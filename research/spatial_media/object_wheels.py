"""Fit terrain-referenced attitude to LRV wheels. Predict independent equipment."""

import csv

from object_control import CAT, Photo, data, image, json, model, np, overlay, rows, save
from panorama import features, match, separation, transfer, world
from scan_survey import CACHE
from scipy.optimize import least_squares
from station7 import h as terrain
from tv_export import SITES, WORK, mount

# x,y and apparent tire height. Front/back, left/right from the driver.
# 0 for unseen tire height. Some rear or far hubs use the center of tread.
# Do not force one observer location across different panoramas.
PICKS = {
    "1": (
        439846,
        210,
        [(11411, 600, {"BL": (269, 411, 252)}), (11413, 600, {"BR": (361, 389, 256)})],
    ),
    "2 close": (
        441327,
        280,
        [
            (
                11422,
                600,
                {"BL": (40, 305, 134), "BR": (333, 308, 135), "FR": (296, 227, 0)},
            )
        ],
    ),
    "8 far": (
        530490,
        290,
        [(11852, 600, {"FR": (274, 283, 23), "FL": (328, 281, 23)})],
    ),
    "2 rear": (
        441327,
        279,
        [
            (
                11438,
                600,
                {"BL": (141, 295, 82), "BR": (334, 318, 86), "FR": (373, 287, 61)},
            )
        ],
    ),
    "2 side": (
        441327,
        267,
        [
            (
                11451,
                1000,
                {"FL": (234, 533, 44), "BL": (360, 525, 45), "BR": (404, 518, 0)},
            )
        ],
    ),
    "6": (
        518036,
        160,
        [
            (
                11618,
                600,
                {"FR": (430, 289, 43), "FL": (534, 302, 43), "BL": (553, 290, 36)},
            )
        ],
    ),
    "7": (
        523593,
        257,
        [(12217, 600, {"BR": (264, 285, 137)}), (12218, 600, {"FR": (420, 474, 174)})],
    ),
    "8 EVA2": (
        530490,
        270,
        [(12433, 600, {"BR": (298, 560, 0)}), (12437, 600, {"FR": (238, 534, 0)})],
    ),
    "8 EVA3": (
        590784,
        300,
        [(11062, 1000, {"BR": (133, 810, 210), "FR": (678, 704, 168)})],
    ),
    "9": (594119, 258, [(11108, 600, {"BL": (284, 123, 27), "BR": (352, 119, 27)})]),
    "9A": (
        595166,
        90,
        [
            (
                11120,
                600,
                {"BR": (285, 270, 52), "FR": (362, 292, 62), "FL": (504, 290, 60)},
            )
        ],
    ),
    "10": (
        598598,
        300,
        [
            (
                11168,
                600,
                {"FL": (264, 219, 39), "BL": (326, 230, 52), "BR": (427, 219, 44)},
            )
        ],
    ),
    "Falcon EVA1": (
        452556,
        0,
        [
            (
                11603,
                600,
                {"FL": (174, 286, 45), "BL": (237, 293, 51), "BR": (347, 278, 54)},
            )
        ],
    ),
    "Falcon EVA3": (
        588002,
        0,
        [
            (
                11866,
                600,
                {"FR": (438, 327, 47), "FL": (572, 338, 49), "BL": (555, 309, 38)},
            )
        ],
    ),
    "VIP": (603324, 275, [(11901, 800, {"FL": (410, 409, 95), "BL": (688, 386, 90)})]),
}
# Separate checks and predictions. No camera head used in the wheel fit.
# 'lens' denotes an aperture or, when the camera faces away, the body centre.
CHECKS = {
    "1": [(11414, 600, "BR", 94, 425)],
    "2 side": [
        (11450, 1000, "FL", 574, 495),
        (11450, 1000, "BL", 696, 493),
        (11452, 1000, "BL", 149, 575),
    ],
    "7": [(12219, 600, "FR", 130, 432)],
    "8 EVA2": [(12436, 600, "FR", 409, 548)],
    "8 EVA3": [(11061, 600, "BR", 356, 453), (11063, 600, "FR", 120, 420)],
    "9A": [(11121, 600, "BR", 69, 280), (11121, 600, "FR", 156, 300)],
    "VIP": [
        (11900, 600, "FL", 434, 284),
        (11902, 800, "FL", 176, 411),
        (11902, 800, "BL", 449, 381),
        (11903, 600, "BL", 110, 315),
    ],
}
HEADS = [
    (11062, 1000, 647, 524, "lens"),
    (11063, 600, 99, 314, "lens"),
    (11450, 1000, 584, 446, "bracket obscured"),
    (11451, 1000, 245, 487, "bracket obscured"),
    (11452, 1000, 31, 540, "bracket obscured"),
    (11493, 600, 470, 206, "lens"),
    (11494, 600, 191, 236, "lens"),
    (12218, 600, 481, 334, "lens"),
    (12219, 600, 189, 297, "lens"),
    (12436, 600, 448, 272, "lens"),
    (12437, 600, 265, 260, "lens"),
    (11901, 800, 323, 283, "body"),
    (11902, 800, 81, 283, "body"),
    (11120, 600, 438, 222, "body"),
    (11121, 600, 225, 227, "body"),
    (11618, 600, 459, 250, "body"),
    (11471, 600, 486, 244, "lens"),
    (11866, 600, 485, 254, "body"),
]
FIX = {
    int(r["get_seconds"]): np.array([float(r["x_m"]), 0.0, float(r["z_m"])])
    for r in csv.DictReader((CAT.parent / "surface/rover.tsv").open(), delimiter="\t")
}


def basis(a, p, r):
    a, p, r = np.radians([a, p, r])
    side = np.array([np.cos(a), 0.0, np.sin(a)])
    forward = np.array([np.sin(a), 0.0, -np.cos(a)])
    up = np.array([0.0, 1.0, 0.0])
    vertical = up * np.cos(p) - forward * np.sin(p)
    return np.array(
        [
            side * np.cos(r) + vertical * np.sin(r),
            vertical * np.cos(r) - side * np.sin(r),
            forward * np.cos(p) + up * np.sin(p),
        ]
    )


def wheel(tag, track):
    return np.array(
        [
            track / 2 if tag[1] == "R" else -track / 2,
            0,
            1.143 if tag[0] == "F" else -1.143,
        ]
    )


def fit(label, track=1.8288, scale=1, direction=0, mount_prior=None):
    _get, a, picks = PICKS[label]
    items = []
    for k, n, group in picks:
        f = Photo(k, n)
        for tag, (x, y, h) in group.items():
            items.append((f, wheel(tag, track), np.array([x, y]), h * scale))
    v = np.array([f.rays(x)[0] for f, _, x, h in items])
    q = np.array([p for _, p, _, _ in items])
    d = np.linalg.norm(q - q.mean(0)) / np.linalg.norm(v - v.mean(0))

    def residual(t):
        b = basis(*t[:3])
        terms = []
        for f, w, x, h in items:
            dirs = t[3:] + w @ b + np.array([0, 0.39, -0.39])[:, None] * b[1]
            m, u, l = f.project(dirs)
            terms.extend((m - x) / max(3, h * 0.05))
            if h:
                terms.append((np.linalg.norm(u - l) - h) / max(3, h * 0.075))
        if mount_prior is not None:
            a = np.radians(t[0])
            north, east = mount_prior
            terms.extend(
                [
                    (t[1] - east * np.sin(a) + north * np.cos(a)) / 2,
                    (t[2] - east * np.cos(a) - north * np.sin(a)) / 2,
                ]
            )
        return [*terms, t[1] / 9, t[2] / 9]

    return least_squares(
        residual, [a + direction, 0, 0, *v.mean(0) * d], loss="soft_l1"
    ).x


def rack():
    a, b = [rows[str(k)]["id"] for k in (11411, 11412)]
    with np.load(CACHE / (a + ".npz")) as grid:
        data["grids"][a] = {"affine": grid["grid"]}
    x = match(
        *(
            features(image(k), np.array(data["grids"][rows[str(k)]["id"]]["affine"]))
            for k in (11411, 11412)
        )
    )
    ref = data["directions"][b]["pose"]
    train = np.arange(len(x)) % 3 != 1
    pose = transfer(ref, x[train])
    error = separation(world(pose, x[:, 0]), world(ref, x[:, 1]))
    data["directions"][a] = {"pose": pose}
    return {
        "pose": pose.round(5).tolist(),
        "pixels_mm": x.tolist(),
        "test_deg": np.percentile(error[~train], [50, 95]).round(4).tolist(),
    }


def controls():
    head = {}
    for k, n, x, y, kind in HEADS:
        ray = -Photo(k, n).rays([x, y])[0]
        a = np.degrees(np.arctan2(ray[0], -ray[2])) % 360
        p = np.degrees(np.arcsin(ray[1]))
        head[k] = {
            "side": n,
            "xy": [x, y],
            "kind": kind,
            "return_ray_deg": [round(a, 3), round(p, 3)],
        }
    return head


def solve():
    transfer_result = rack()
    meta = terrain.read(CAT.parent / "horizon/results.json")
    dem = terrain.Raster(meta["dem"], meta["origin"], raw=CAT.parent / "surface/raw")
    head = controls()
    tiles = []
    records = {}
    verts, faces = model("rover")
    # Model has +X left, and axle midpoint 98 mm behind its mesh centre.
    local = verts * [-1, 1, 1] + [0, -0.39, 0.098425]
    fits = np.vstack(
        [
            np.array(
                json.loads((WORK / (row["id"] + ".fit.json")).read_bytes())
            ).reshape(-1, 10)
            for row in json.loads((WORK / "clips.json").read_bytes())
        ]
    )
    mounts = {get: mount(fits[fits[:, 1] == i]) for i, (get, *_) in enumerate(SITES)}
    for label, (get, _, picks) in PICKS.items():
        t = fit(label)
        t[0] %= 360
        b = basis(*t[:3])
        o = FIX[get] + 0.39 * b[1]
        camera = o - t[3:]
        m = mounts.get(get)
        a = np.radians(t[0])
        slopes = (
            None
            if m is None
            else np.round(
                [
                    m[1] * np.sin(a) - m[0] * np.cos(a),
                    m[1] * np.cos(a) + m[0] * np.sin(a),
                ],
                3,
            ).tolist()
        )
        trials = []
        for track, scale, direction in [
            (1.60, 1, 0),
            (1.8288, 0.95, 0),
            (1.8288, 1.05, 0),
            (1.8288, 1, -45),
            (1.8288, 1, 45),
        ]:
            q = fit(label, track, scale, direction)
            q[0] %= 360
            trials.append([track, scale, direction, *q.round(3)])
        test = {
            (k, n): [(tag, x, y, False) for tag, (x, y, h) in group.items()]
            for k, n, group in picks
        }
        for k, n, tag, x, y in CHECKS.get(label, []):
            test.setdefault((k, n), []).append((tag, x, y, True))
        marks = {}
        points = {tag: wheel(tag, 1.8288) for tag in ["FL", "FR", "BL", "BR"]}
        points.update(
            {k + "ground": p - [0, 0.39, 0] for k, p in points.copy().items()}
        )
        points["GCTA"] = np.array([0.431, 0.710, 1.394])
        for (k, n), observed in test.items():
            f = Photo(k, n)
            pairs = []
            marks[k] = {}
            if k in head:
                assert n == head[k]["side"]
                observed.append(("GCTA", *head[k]["xy"], True))
            for tag, x, y, check in observed:
                xy = f.project((points[tag] @ b + t[3:])[None])[0]
                pairs.append(((x, y), xy, check))
                marks[k][tag] = {
                    "check": check,
                    "delta_px": (xy - [x, y]).round(2).tolist(),
                    "observed": [x, y],
                    "side": n,
                }
            if k in [k for k, n, g in picks] + [11061, 12219, 11902]:
                tiles.append(overlay(f, local @ b + t[3:], faces, pairs))
        records[label] = {
            "hold": get,
            "heading_pitch_roll": t[:3].round(3).tolist(),
            "tv_pitch_roll": slopes,
            "photo": camera.round(3).tolist(),
            "axle_delta": t[3:].round(4).tolist(),
            "wheel_picks": picks,
            "sensitivity": trials,
            "measurements": marks,
            "landmarks": {k: (o + p @ b).round(3).tolist() for k, p in points.items()},
        }
        names = ["FLground", "FRground", "BLground", "BRground", "GCTA", "photo"]
        positions = np.array(
            [FIX[get], *[o + points[k] @ b for k in names[:-1]], camera]
        )
        heights = terrain.sample(
            dem.pixels,
            positions[:, 0] / dem.step + dem.lm[0],
            positions[:, 2] / dem.step + dem.lm[1],
        )
        clearance = positions[1:, 1] + heights[0] - heights[1:]
        records[label]["valley_clearance_m"] = dict(
            zip(names, clearance.round(3).tolist())
        )
        print(label, clearance.round(2))
        if m is not None:
            revised = fit(label, mount_prior=m)
            revised[0] %= 360
            records[label]["joint"] = revised.round(4).tolist()
    # Back-project head sightings into wheel coordinates. Estimate one
    # effective point shared across the high-quality views and test the rest.
    lines = {}
    for label, site in records.items():
        for key, record in site["measurements"].items():
            if "GCTA" not in record:
                continue
            b = basis(*site["heading_pitch_roll"])
            obs = head[key]
            d = Photo(key, obs["side"]).rays(obs["xy"])[0] @ b.T
            lines[key] = (
                np.array(site["axle_delta"]) @ b.T,
                np.eye(3) - np.outer(d, d),
            )
    train = [11062, 12218, 11618, 11120]

    def residual(q, used):
        return np.concatenate([m @ (t + q) for k, (t, m) in lines.items() if k in used])

    def point(used):
        return least_squares(
            residual, [0.431, 0.71, 1.394], args=(used,), loss="soft_l1", f_scale=0.08
        ).x

    p = point(train)
    camera = {
        "train": train,
        "point": p.round(4).tolist(),
        "omitted": {
            k: point([i for i in train if i != k]).round(4).tolist() for k in train
        },
        "miss_m": {
            k: round(float(np.linalg.norm(m @ (t + p))), 3)
            for k, (t, m) in lines.items()
        },
    }
    print(camera)
    save(
        {
            "camera": camera,
            "rack_transfer": transfer_result,
            "heads": head,
            "sites": records,
        },
        "wheels",
        tiles,
        4,
    )


if __name__ == "__main__":
    solve()
