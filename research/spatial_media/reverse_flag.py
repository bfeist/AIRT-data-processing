"""EVA 2 flag exchange. Test photo centres without using the depicted gear."""

import cv2
import numpy as np
from reverse_people import (
    OUT,
    ROWS,
    WORK,
    D,
    body,
    get,
    ground,
    photos,
    pivot,
    poses,
    table,
    track,
)
from reverse_photo import Photo, falcon, image, point

# Foot centre, upper silhouette, pole foot and LM control marks at width 800.
# The first four TV times are probes at existing GET, the last four test
# a possible assignment of the three salutes and an intervening lowered arm.
cases = [
    (558, 154, 212, 51, 264, 404, 146, 334, 411, {"EP": (555, 344), "NK": (708, 186)}),
    (590, 149, 212, 47, 255, 392, 132, 323, 397, {"EP": (546, 326), "NK": (685, 163)}),
    (
        622,
        148,
        212,
        47,
        163,
        345,
        161,
        213,
        350,
        {"EP": (372, 311), "WK": (651, 215), "NK": (479, 191)},
    ),
    (
        654,
        151,
        213,
        46,
        207,
        340,
        169,
        254,
        342,
        {"EP": (329, 297), "WK": (591, 190), "NK": (435, 178)},
    ),
    (836, 157, 213, 39, 326, 340, 134, 398, 338, {"EP": (573, 266), "NK": (672, 119)}),
    (872, 157, 213, 39, 419, 343, 140, 488, 344, {"EP": (586, 283), "NK": (705, 142)}),
    (899, 157, 213, 39, 385, 363, 160, 454, 360, {"EP": (480, 306), "NK": (596, 155)}),
    (920, 140, 213, 39, 332, 394, 184, 410, 390, {"EP": (501, 326), "NK": (612, 190)}),
]
finials = [
    (393, 129),
    (378, 114),
    (249, 151),
    (276, 154),
    (407, 117),
    (506, 126),
    (466, 149),
    (424, 173),
]


def run():
    frames = np.load(D / "84.npy", "r")
    o = pivot(84) - [0, ground(0, 0), 0]
    obs, tiles, windows = [], [], []
    with np.load(WORK / (ROWS[84]["id"] + ".npz")) as data:
        assert data["sha256"].item() == ROWS[84]["sha256"]
        pts = data["times"]
    for k0, k1, note in [
        (698, 710, "catalog 12448-51"),
        (730, 744, "arrival"),
        (829, 843, "first raised"),
        (847, 890, "lowered"),
        (894, 904, "second raised"),
        (907, 914, "lowered"),
        (918, 923, "third raised"),
        (925, 940, "departure"),
    ]:
        windows.append(
            [note, k0, k1, *np.round([pts[k0], pts[k1], get(84, k0), get(84, k1)], 4)]
        )
    table(
        "reverse_windows",
        "action first last pts_first pts_last get_first get_last",
        windows,
    )
    for j, (k, x, y, h, u, v, top, a, b, gear) in enumerate(cases):
        n = 12444 + j
        r = photos[str(n)]
        oldk = round((r["get"] - ROWS[84]["start"]) * 4 * ROWS[84]["rate"])
        f = Photo(n, 800)
        # Solve the vertical span on film with a free lateral lean at the top
        # suppressed. Use the horizontal distance from the foot for the top too.
        lo, hi = f.rays([(u, v), (u, top)])
        lo /= np.linalg.norm(lo[[0, 2]])
        hi /= np.linalg.norm(hi[[0, 2]])
        base = np.array([r["x"], ground(r["x"], r["z"]) - ground(0, 0) + 1.4, r["z"]])
        xyz = np.stack([falcon["landmarks_m"][tag.replace("P", "F")] for tag in gear])
        picks = np.array(list(gear.values()))
        pole = np.array([falcon["landmarks_m"][tag] for tag in ["base", "finial"]])
        pole_rays = f.rays([(a, b), finials[j]])
        d = np.linalg.lstsq(
            np.stack([pole_rays[0], -pole_rays[1]], axis=1),
            pole[0] - pole[1],
            rcond=None,
        )[0]
        pole_only = (pole - d[:, None] * pole_rays).mean(0)
        p = poses(84)[k]
        film = cv2.cvtColor(cv2.resize(image(n), (800, 800)), cv2.COLOR_GRAY2BGR)
        for pt in picks:
            cv2.circle(film, point(pt), 7, (0, 255, 0), 2)
        person = "Irwin" if j < 4 else "Scott"
        ref = track(person, get(84, k)) - [0, ground(0, 0), 0]
        for H in [1.85, 1.7, 2.0]:
            subject = o + body(p, x, y, h, H)
            est = subject - lo * H / (hi[1] - lo[1])

            def plan(q):
                return np.hypot(q[0], q[2])

            errors = []
            for q, col in [
                (base, (0, 110, 255)),
                (est, (255, 225, 0)),
                (pole_only, None),
            ]:
                pred = f.project(xyz - q)
                projected = f.project(pole - q)[0]
                miss = (
                    np.linalg.norm(projected - [a, b])
                    if (pole[0] - q) @ f.matrix[:, 2] > 0
                    else -1
                )
                errors.extend(
                    [np.sqrt(np.mean(np.sum((pred - picks) ** 2, axis=1))), miss]
                )
                if H == 1.85 and col:
                    for src, dst in zip(picks, pred, strict=True):
                        cv2.arrowedLine(
                            film, point(src), point(dst), col, 2, tipLength=0.08
                        )
            obs.append(
                [
                    n,
                    oldk,
                    k,
                    H,
                    *np.round(
                        [
                            get(84, k),
                            *base,
                            *est,
                            plan(est - base),
                            est[1] - base[1],
                            *ref,
                            *subject,
                            plan(subject - ref),
                            subject[1] - ref[1],
                            *errors,
                            *pole_only,
                        ],
                        3,
                    ),
                ]
            )
        pair = []
        for sample in [oldk, k]:
            im = cv2.cvtColor(cv2.equalizeHist(frames[sample]), cv2.COLOR_GRAY2BGR)
            cv2.putText(im, str(sample), (8, 226), 0, 0.58, (0, 230, 255), 2)
            pair.append(im)
        cv2.putText(film, str(n), (28, 60), 0, 1.5, (255, 255, 255), 3)
        tiles.append(np.hstack([*pair, cv2.resize(film[:480], (400, 240))]))
    table(
        "reverse_flag",
        "photo old_k k height get old_x old_y old_z x y z delta_plan dy track_x track_y track_z subject_x subject_y subject_z subject_plan subject_dy old_gear old_pole gear pole pole_only_gear pole_only_base pole_only_x pole_only_y pole_only_z",
        obs,
    )
    cv2.imwrite(str(OUT / "reverse_flag.jpg"), np.vstack(tiles))


if __name__ == "__main__":
    run()
