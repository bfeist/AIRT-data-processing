"""Cross-predict still landmarks using only TV suit scale, chest and gear."""

import json

import cv2
import numpy as np
from object_control import Photo, image
from object_falcon import gear, rot
from object_wheels import basis
from reverse_people import (
    OUT,
    D,
    body,
    ground,
    photos,
    pivot,
    pixel,
    poses,
    ray,
    table,
)
from scipy.optimize import least_squares
from tv_dvd_geometry import project
from tv_gear import STRUTS

# Boot, suit top and chest proxy from TV. Aperture, WK, NK, NF (buried)
# on 800px portraits. 11062 uses 1000px and the two near hubs.
shots = [
    (
        11864,
        92,
        293,
        (144, 163, 72),
        (138, 104),
        [(725, 349), (633, 286), (463, 261), (441, 387)],
    ),
    (
        11865,
        92,
        313,
        (111, 159, 80),
        (108, 106),
        [(712, 407), (632, 356), (479, 333), (460, 447)],
    ),
    (
        11866,
        92,
        333,
        (111, 159, 80),
        (108, 106),
        [(632, 364), (556, 315), (401, 303), (395, 410)],
    ),
    (11062, 95, 658, (136, 162, 25), (141, 69), [(648, 525), (133, 810), (678, 704)]),
]
wheels = json.loads((OUT / "object_wheels.json").read_bytes())
falcon = json.loads((OUT / "object_falcon.json").read_bytes())
gear_tv = json.loads((OUT / "tv_gear.json").read_bytes())
att = rot(falcon["omitted"]["11866"]["zxy_deg"])


def gear_camera():
    # Solve location only. No portrait, track, flag or rover prior.
    pts = att.apply([gear(t) for t in ("NK", "WK", "NF", "WF")])
    p = poses(89)[1470]

    def err(t):
        return (project(pts - t, p) - STRUTS[2][2]).ravel()

    fits = []
    for idx in [-1, 0, 1, 2, 3]:
        sel = np.arange(8) // 2 != idx
        fit = least_squares(lambda t, sel=sel: err(t)[sel], [0, 1, -10])
        fits.append([idx, *fit.x, *err(fit.x)])
    table(
        "reverse_gear",
        "omit x y z nk_x nk_y wk_x wk_y nf_x nf_y wf_x wf_y",
        np.round(fits, 4),
    )
    return np.array(fits[0][1:4])


def point(a):
    return tuple(np.rint(a).astype(int))


def run():
    tv = gear_camera()
    rows, tests, tiles = [], [], []
    for key, i, k, boots, chest, marks in shots:
        film = Photo(key, 800 if i == 92 else 1000)
        r = photos[str(key)]
        p = poses(i)[k]
        v = body(p, *boots)
        unit = ray(p, *chest)
        lens = (np.hypot(v[0], v[2]) - 0.25) * unit
        reverse = -film.rays(marks[0])[0]
        check = pixel(reverse, p)
        controls = att.apply([gear(t) for t in ("WK", "NK", "NF")])
        if i == 92:
            origin = tv
            reference = ground(0, 0).item()
            trials = {
                "gear": origin,
                "flag": pivot(i) - [0, reference, 0],
                "alt": np.array(gear_tv["independent_strut_trials"][2][4:]),
            }
            label = "Falcon EVA3"
        else:
            # Prior-free relative range test. Omit this head observation
            # from bracket training. Wheel attitude and rover origin remain inputs.
            label = "8 EVA3"
            rec = wheels["sites"][label]
            origin = np.array([-68.324, 0.39, -41.748]) + np.array(
                wheels["camera"]["omitted"]["11062"]
            ) @ basis(*rec["heading_pitch_roll"])
            reference = ground(-68.324, -41.748).item()
            controls = np.array([rec["landmarks"][j] for j in ("BR", "FR")])
            trials = {"bracket": origin, "index": pivot(i) - [0, reference, 0]}
        old = np.array(
            [r["x"], ground(r["x"], r["z"]).item() + 1.4 - reference, r["z"]]
        )
        pred = origin + lens
        norm = lambda x: np.linalg.norm(x, axis=-1)
        plan = lambda x: np.hypot(x[0], x[2])
        alt = least_squares(
            lambda x, film=film, controls=controls, marks=marks: (
                film.project(controls[:2] - x) - marks[1:3]
            ).ravel(),
            old,
        ).x
        rows.append(
            [
                key,
                i,
                k,
                *np.round(
                    [
                        *old,
                        *pred,
                        plan(pred - old),
                        pred[1] - old[1],
                        *alt,
                        plan(pred - alt),
                        *check,
                        norm(check - chest),
                        np.degrees(
                            np.arccos(np.clip(reverse @ unit / norm(unit), -1, 1))
                        ),
                    ],
                    4,
                ),
            ]
        )
        canvas = cv2.cvtColor(
            cv2.resize(image(key), (film.side, film.side)), cv2.COLOR_GRAY2BGR
        )
        for pt in marks:
            cv2.circle(canvas, pt, 7, (0, 255, 0), 2)
        for method, o in trials.items():
            targets = np.vstack([o, controls])
            for name, q in [
                ("old", old),
                ("body", o + lens),
                ("low", o + (0.8 * plan(v) - 0.4) * unit),
                ("high", o + 1.2 * plan(v) * unit),
                ("film", alt),
            ]:
                proj = film.project(targets - q)
                err = norm(proj - marks)
                tests.append(
                    [
                        key,
                        method,
                        name,
                        *np.round(
                            [
                                *o,
                                *q,
                                *err[:3],
                                err[3] if len(err) == 4 else -1,
                                np.sqrt(np.mean(err[1:] ** 2)),
                            ],
                            4,
                        ),
                    ]
                )
                if method in ["gear", "bracket"] and name in ["old", "body"]:
                    color = (60, 100, 255) if name == "old" else (255, 235, 0)
                    for a, b in zip(marks, proj, strict=True):
                        cv2.arrowedLine(canvas, a, point(b), color, 2, tipLength=0.1)
        cv2.putText(canvas, str(key), (20, 55), 0, 1.3, (255, 255, 255), 2)
        frame = cv2.cvtColor(np.load(D / f"{i}.npy", "r")[k], cv2.COLOR_GRAY2BGR)
        cv2.circle(frame, chest, 5, (0, 255, 0), 1)
        cv2.drawMarker(frame, point(check), (255, 235, 0), cv2.MARKER_CROSS, 13)
        cv2.putText(frame, f"{i}/{k}", (8, 225), 0, 0.55, (255, 255, 255))
        tiles.append(
            np.hstack([cv2.resize(frame, (480, 360)), cv2.resize(canvas, (360, 360))])
        )
    table(
        "reverse_photo",
        "photo cut sample old_x old_y old_z x y z delta_plan delta_y film_x film_y film_z film_difference aperture_x aperture_y miss_px separation_deg",
        rows,
    )
    table(
        "reverse_checks",
        "photo pivot estimate tv_x tv_y tv_z x y z aperture_px wk_or_br_px nk_or_fr_px nf_px landmark_rms_px",
        tests,
    )
    cv2.imwrite(str(OUT / "reverse_photo.jpg"), np.vstack(tiles))


if __name__ == "__main__":
    run()
