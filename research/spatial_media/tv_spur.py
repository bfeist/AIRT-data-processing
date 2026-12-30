"""Spur crater ray controls. A single optical centre gives direction, not range."""

import json

import cv2
import numpy as np
from scipy.optimize import least_squares
from station7 import angles
from tv_contrast import models
from tv_export import basis
from tv_gaps import OUT, codes
from tv_graph import IDS, D, sessions

# shadow left tip, upper right knob, bright foreground chip, shoulder rock
# 320 x 240. Missing marks are obscured or outside the picture.
marks = [
    (69, 3020, [(80, 117), (129, 99), (242, 204), None]),
    (69, 3500, [(129, 115), None, (291, 201), None]),
    (69, 3600, [(158, 113), (212, 94), None, None]),
    (70, 40, [(127, 110), None, (308, 205), None]),
    (70, 415, [(88, 103), (141, 84), (263, 198), (184, 163)]),
    (70, 540, [(23, 98), (80, 78), (215, 206), (130, 166)]),
    (71, 20, [(6, 151), (70, 128), None, (125, 228)]),
    (71, 740, [None, (49, 125), None, None]),
    (71, 1100, [(73, 143), (109, 130), (191, 208), (139, 183)]),
    (71, 1140, [(86, 142), (115, 132), (185, 197), (141, 176)]),
    (71, 1430, [(141, 142), None, (237, 194), (194, 174)]),
    (71, 1560, [(166, 118), None, (250, 162), (213, 146)]),
    (71, 1610, [(171, 113), (206, 100), (292, 175), (241, 151)]),
]
if __name__ == "__main__":
    shot = next(s for s in sessions()[8]["shots"] if IDS[s["id"]] == 69)
    p = codes(shot, 3860)[3020, :4]
    frames = []
    anchor = np.array(
        angles(
            p, *((np.array([*marks[0][2][:3], (170, 171)]) * [2, -2] + [-319, 239]).T)
        )
    ).T
    results = []
    for i, t, xy in marks:
        if sum(x is not None for x in xy) < 2:
            continue
        use = np.array([x is not None for x in xy])
        x, y = (np.array([k for k in xy if k is not None]) * [2, -2] + [-319, 239]).T

        def pose(z):
            a, b, f = z
            return np.array(
                [
                    a,
                    b,
                    p[2]
                    + ((basis(np.array([a])) - basis(np.array([p[0]]))) @ models[8])[0],
                    f,
                ]
            )

        def error(z, x=x, y=y, use=use):
            return (
                np.radians(
                    np.array(angles(pose(z), x[: use.sum()], y[: use.sum()])).T
                    - anchor[use]
                )
                * z[2]
            )

        fit = least_squares(
            lambda z: error(z).ravel(),
            p[[0, 1, 3]],
            bounds=([250, -20, 865], [310, 20, 5400]),
        )
        q = pose(fit.x)
        if i == 70 and t == 415:
            # Scale and point D from the two long baseline marks.
            use[-1] = False
            fit = least_squares(lambda z: error(z).ravel(), fit.x)
            q = pose(fit.x)
            anchor[3] = angles(q, 184 * 2 - 319, 239 - 163 * 2)
        e = error(fit.x)
        print(i, t, q.round(2), np.linalg.norm(e, axis=1).round(2))
        results.append(
            {
                "cut": i,
                "sample": t,
                "observed": xy,
                "used": use.tolist(),
                "pose": q.tolist(),
                "residual": e.tolist(),
            }
        )
        im = cv2.cvtColor(np.load(D / f"{i}.npy", "r")[t], cv2.COLOR_GRAY2BGR)
        for a, b in zip(x, y):
            cv2.circle(im, ((a + 319) // 2, (239 - b) // 2), 5, (60, 240, 40))
        cv2.putText(im, f"{i}/{t}", (5, 220), 0, 0.5, (255, 220, 30))
        frames.append(im)
    (OUT / "tv_spur.json").write_bytes(
        (
            json.dumps({"rays": anchor.tolist(), "frames": results}, indent=2) + "\n"
        ).encode()
    )
    cv2.imwrite(
        str(OUT / "tv_spur.jpg"),
        np.vstack([np.hstack(frames[k : k + 3]) for k in range(0, len(frames), 3)]),
    )
