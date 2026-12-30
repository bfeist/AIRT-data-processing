"""Fit camera poses to Falcon's measured ladder and strut geometry."""

import json

import cv2
import numpy as np
from object_control import model
from object_falcon import gear, rot
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
from tv_contrast import models
from tv_dvd_geometry import project
from tv_export import basis
from tv_fit import residual, sky
from tv_network import D
from tv_scan import OUT

att = rot(json.loads((OUT / "object_falcon.json").read_bytes())["trials"][0]["zxy_deg"])
orientation = att * Rotation.from_euler("y", -90, degrees=True)
points, faces = model("falcon")

# Ladder rail crossings measured at 640 by 480. The right rail is nearer.
LADDER = [
    (
        0,
        180,
        [[201, 309], [201, 207], [201, 101], [137, 302], [133, 200], [131, 102]],
        [[149, 345], [238, 401], [322, 457]],
    ),
    (
        3,
        520,
        [[35, 392], [69, 297], [109, 196], [143, 95], [37, 268], [61, 141], [94, 65]],
        [[132, 204], [191, 290], [288, 436]],
    ),
]


def ladder(index, reverse=False):
    i, _k, pick, edge = LADDER[index]
    x = np.array([-0.265, 0.206]) * (-1 if reverse else 1)
    h = np.arange(3 + index) * 0.22 + 0.817
    rungs = orientation.apply([[u, v, 4.02 - (v - 0.817) * 0.46] for u in x for v in h])
    if index:
        rungs = np.delete(rungs, 4, axis=0)
    guess = orientation.apply([-0.06, 1.16, 4.02]) + [0, 0, -1.98]
    p0 = [201, 11, 35, 879, *guess]

    def loss(p):
        dx = (project(rungs - p[4:], p) - pick).ravel()
        u, v = np.array(edge).T
        ridge = residual(p, u - 319.5, 239.5 - v, sky(0))
        return np.r_[dx, ridge * 0.56, (p[3] - 879) / 9, (p[4:] - guess) * 9]

    p = least_squares(loss, p0, loss="soft_l1", f_scale=8).x
    print(i, reverse, p.round(2), loss(p).round(1))
    return p


# North and west strut shoulders and feet on a wide view.
STRUTS = [
    (
        120,
        0,
        [[129, 270], [449, 272], [47, 462], [589, 450]],
        [[35, 224], [431, 191], [572, 238]],
    ),
    (
        121,
        350,
        [[83, 134], [438, 138], [15, 335], [572, 316]],
        [[433, 34], [519, 67], [588, 101]],
    ),
    (
        89,
        1470,
        [[56, 165], [385, 183], [0, 348], [499, 353]],
        [[387, 110], [440, 139], [486, 160]],
    ),
]


def struts(index):
    i, _k, pick, edge = STRUTS[index]
    site = 11 if i == 89 else 16
    r = att.apply([gear(t) for t in ("NK", "WK", "NF", "WF")])
    guess = [-5, 1.45, -10]
    p0 = [160, 4, 5, 879, *guess]

    def loss(p):
        dx = (project(r - p[4:], p) - pick).ravel()
        u, v = np.array(edge).T
        ridge = residual(p, u - 319.5, 239.5 - v, sky(site))
        return np.r_[
            dx,
            ridge * 2,
            (p[3] - 879) / 5,
            (p[6] + 10) * 3,
            (p[5] - 1.45) * 12,
            (p[2] - basis(p[0]) @ models[site]) * 10,
        ]

    p = least_squares(loss, p0, loss="soft_l1", f_scale=8).x
    print(i, p.round(2), loss(p).round(1))
    return p


def closeout():
    # Independent wide settings at successive stops on the same pillar.
    # Include a third view where only the north strut is in the picture.
    frames = [
        (
            119,
            3892,
            [[403, 207], [308, 406]],
            [[80, 214], [140, 206], [180, 200], [240, 184], [280, 178], [320, 174]],
        ),
        (
            120,
            0,
            [[129, 263], [47, 462], [449, 272], [589, 450]],
            [
                [40, 226],
                [60, 220],
                [440, 172],
                [480, 194],
                [520, 206],
                [560, 216],
                [600, 236],
            ],
        ),
        (
            121,
            350,
            [[83, 134], [15, 335], [438, 138], [572, 316]],
            [[420, 38], [460, 46], [500, 58], [540, 72], [580, 88]],
        ),
        (
            121,
            915,
            [[44, 159], [-24, 349], [279, 169], [406, 360]],
            [[300, 112], [340, 126], [380, 136], [420, 144], [460, 174]],
        ),
    ]
    world = att.apply([gear(t) for t in ("NK", "NF", "WK", "WF")])

    def loss(v, show=False):
        errors = []
        for idx, (i, k, pick, edge) in enumerate(frames[:3]):
            pose = v[3 + idx * 3 : 6 + idx * 3]
            p = [*pose, v[-1]]
            dx = (project(world[: len(pick)] - v[:3], p) - pick).ravel()
            u, w = np.array(edge).T
            ridge = residual(p, u - 319.5, 239.5 - w, sky(16))
            if show:
                print(i, np.round(p, 2), dx.round(1), ridge.round(2))
            errors.extend(
                np.r_[dx * 0.26, ridge, (p[2] - basis(p[0]) @ models[16]) * 3]
            )
        return np.r_[errors, (v[-1] - 879) * 0.12, (v[:3] - [-5, 1.5, -11]) * [1, 4, 1]]

    trials = []
    for yaw in [137, 148, 154, 160, 165, 175, 182]:
        p = least_squares(
            loss,
            [-5, 1.5, -11, yaw - 14, 7, 5, yaw, 8, 5, yaw + 2, 0, 5, 879],
            loss="soft_l1",
            f_scale=6,
        )
        trials.append(p)
        print("trial", yaw, p.cost, p.x[:3].round(2), p.x[6:9].round(2))
    v = min(trials, key=lambda x: x.cost).x
    loss(v, True)
    return v, frames[:3], trials


def controls():
    v, frames, trials = closeout()
    records = {
        "closeout_trials": [
            {"cost": float(p.cost), "parameters": p.x.round(5).tolist()} for p in trials
        ]
    }
    plates = []

    def plate(i, k, p, obs, world):
        fr = np.load(D / f"{i}.npy", "r")
        im = cv2.cvtColor(cv2.resize(fr[k], (640, 480)), cv2.COLOR_GRAY2BGR)
        uv = project(orientation.apply(points) - p[4:], p)
        pix = np.int32(uv[faces])
        visible = np.all((pix > [-60, -60]) & (pix < [700, 540]), axis=(1, 2))
        wire = im.copy()
        cv2.polylines(wire, pix[visible], True, (224, 163, 55), 1)
        im = cv2.addWeighted(wire, 0.38, im, 0.62, 0)
        pred = project(world - p[4:], p)
        for a, b in zip(obs, pred):
            cv2.circle(im, tuple(a), 5, (0, 214, 255), 2)
            cv2.arrowedLine(im, tuple(a), tuple(np.int32(b)), (30, 53, 255), 2)
        cv2.putText(
            im, f"{i} / {k}", (470, 460), 0, 0.62, (185, 240, 255), 1, cv2.LINE_AA
        )
        plates.append(im)
        return {
            "cut": i,
            "sample": k,
            "pose": p[:4].round(4).tolist(),
            "xyz": p[4:].round(3).tolist(),
            "picks": obs,
            "world": world.round(4).tolist(),
            "residual_px": (pred - obs).round(2).tolist(),
        }

    records["ladder"] = []
    for j, (i, k, pick, _) in enumerate(LADDER):
        p = ladder(j)
        h = np.arange(3 + j) * 0.22 + 0.817
        rungs = orientation.apply(
            [[u, t, 4.02 - (t - 0.817) * 0.46] for u in [-0.265, 0.206] for t in h]
        )
        if j:
            rungs = np.delete(rungs, 4, axis=0)
        rec = plate(i, k, p, pick, rungs)
        rec["reverse_trial"] = ladder(j, True).round(4).tolist()
        # Independent return checks of rail centres in another chapter/time.
        cut, time, xy = (
            (1, 240, [[202, 311], [202, 207], [202, 101]])
            if not j
            else (3, 1060, [[33, 392], [68, 297], [109, 196], [143, 95]])
        )
        rec["repeat"] = plate(cut, time, p, xy, rungs[: len(xy)])
        records["ladder"].append(rec)
    records["wide"] = []
    r = att.apply([gear(t) for t in ("NK", "NF", "WK", "WF")])
    for j, (i, k, pick, _) in enumerate(frames):
        p = np.r_[v[3 + 3 * j : 6 + 3 * j], v[-1], v[:3]]
        records["wide"].append(plate(i, k, p, pick, r[: len(pick)]))
    # Predict the west leg on the return using only the exposed ridge and
    # the same camera centre, zoom stop and tilted pan axis.
    x = np.array([340, 360, 380, 400, 420, 440, 460, 480])
    y = np.array([126, 130, 136, 134, 144, 162, 174, 182])

    def pose(w):
        return np.r_[w, basis(w[0]) @ models[16], v[-1], v[:3]]

    sol = least_squares(
        lambda w: residual(pose(w), x - 319.5, 239.5 - y, sky(16)),
        [186, 2],
        loss="soft_l1",
    )
    records["check"] = plate(121, 915, pose(sol.x), [[279, 169], [406, 360]], r[2:])
    records["check"]["ridge_px"] = sol.fun.round(2).tolist()
    records["independent_strut_trials"] = [
        struts(j).round(4).tolist() for j in range(3)
    ]
    (OUT / "tv_gear.json").write_bytes((json.dumps(records, indent=2) + "\n").encode())
    cv2.imwrite(
        str(OUT / "tv_gear.jpg"),
        np.vstack([np.hstack(plates[j : j + 2]) for j in range(0, 8, 2)]),
    )


if __name__ == "__main__":
    controls()
