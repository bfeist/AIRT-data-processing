"""Register rover rack across the two sweeps bracketing Falcon EVA 3."""

import json

import cv2
import numpy as np
from scipy.optimize import least_squares
from station7 import angles
from tv_contrast import models
from tv_export import basis
from tv_fit import residual, sky
from tv_graph import OUT, D


def pose(a, b):
    return np.array([a, b, (basis(np.array([a])) @ models[11])[0], 879.0])


def ridge(t):
    f = np.load(D / "87.npy", "r")[t]
    x = np.arange(max(68, 207 - 6 * (t - 465)), 270)
    y = (f[38:, x] > 85).argmax(0) * 2 + 76
    a = 283.1 + 0.746 * (t - 540)
    p = pose(a, 0)
    for _ in range(3):
        e = residual(p, x * 2 - 319, 239 - y, sky(11))
        p[1] -= np.degrees(np.median(e) / 879)
    return p, np.percentile(abs(e), [50, 90])


# Right corner of upper edge and top of the cylindrical fitting, including
# an opposite sweep. Checks are coarse because of clipping and parallax.
picks = [
    (87, 465, 196, 115, 117, 14),
    (87, 475, 125, 109, 56, 17),
    (87, 447, 286, 113, 198, 10),
    (86, 310, 225, 149, 151, 48),
    (86, 523, 171, 121, 102, 30),
    (86, 622, 121, 93, 53, 0),
    (86, 816, 65, 143, 6, 45),
    (86, 980, 66, 118, None, None),
    (86, 110, 141, 148, 76, 49),
    (87, 120, 66, 126, None, None),
    (87, 300, 286, 113, 198, 12),
    (92, 930, 167, 106, 92, 6),
    (92, 950, 166, 106, 91, 6),
    (92, 1060, 145, 132, 75, 30),
]
if __name__ == "__main__":
    sweep = []
    refs = []
    for t in range(465, 535):
        q, e = ridge(t)
        sweep.append({"sample": t, "pose": q.tolist(), "error": e.tolist()})
        for i, j, x, y, u, v in picks[:2]:
            if t == j:
                refs.append(
                    angles(q, np.array([x, u]) * 2 - 319, 239 - np.array([y, v]) * 2)
                )
    pt, cyl = np.mean(refs, 0).T
    views = []
    images = []
    for i, t, x, y, u, v in picks:

        def diff(z, x=x, y=y):
            return np.array(angles(pose(*z), x * 2 - 319, 239 - y * 2)) - pt

        q = pose(*least_squares(diff, pt).x)
        error = None
        if u is not None:
            error = (
                (np.radians(np.array(angles(q, u * 2 - 319, 239 - v * 2)) - cyl) * 879)
                .round(2)
                .tolist()
            )
        print(i, t, q.round(2), error)
        views.append(
            {
                "cut": i,
                "sample": t,
                "xy": [x, y, u, v],
                "pose": q.tolist(),
                "cylinder_error": error,
            }
        )
        im = cv2.cvtColor(np.load(D / f"{i}.npy", "r")[t], cv2.COLOR_GRAY2BGR)
        cv2.circle(im, (x, y), 5, (0, 220, 0))
        if error:
            cv2.arrowedLine(
                im,
                (u, v),
                (round(u - error[0] / 2), round(v + error[1] / 2)),
                (0, 0, 255),
                2,
            )
        cv2.putText(im, f"{i}/{t}", (5, 220), 0, 0.5, (255, 220, 30))
        images.append(im)
    cv2.imwrite(
        str(OUT / "tv_rack.jpg"),
        np.vstack([np.hstack(images[k : k + 2]) for k in range(0, len(images), 2)]),
    )
    (OUT / "tv_rack.json").write_bytes(
        (
            json.dumps(
                {"sweep": sweep, "controls": views, "rays": np.array(refs).tolist()},
                indent=2,
            )
            + "\n"
        ).encode()
    )
