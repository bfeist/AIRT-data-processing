"""Station 6 close-up controls and tests across signal interruptions."""

import json

import cv2
import numpy as np
from scipy.optimize import least_squares
from station7 import angles
from tv_graph import OUT, D, sessions
from tv_ground import stack
from tv_solve import edges, seeds, solve

# top, foot, small dark rock. Occlusion and raster blur limit the picks.
picks = {
    1502: [[112, 130], [123, 153], [91, 171]],
    1530: [[88, 127], [104, 165], [49, 195]],
    1850: [[110, 133], [121, 157], [85, 177]],
    1900: [[60, 133], [69, 157], [34, 179]],
}


def ray(q, t):
    x, y = (np.array(picks[t]) * [2, -2] + [-319, 239]).T
    return np.array(angles(q, x, y))


def patches(a, b):
    def get(t):
        return stack(56 if t > 500 else 57, t - 3, t + 4)

    l, r = get(a), get(b)
    results = []
    for x, y in [(112, 141), (85, 178), (287, 151), (257, 177), (166, 182), (210, 83)]:
        corr = cv2.matchTemplate(
            r[y - 31 : y + 31, x - 31 : x + 31],
            l[y - 16 : y + 16, x - 16 : x + 16],
            cv2.TM_CCOEFF_NORMED,
        )
        _, peak, _, (u, v) = cv2.minMaxLoc(corr)
        results.append([x, y, u - 15, v - 15, round(peak, 4)])
    return results


if __name__ == "__main__":
    data = edges(7, sessions()[7])
    keys, base = data[:2]
    seed = seeds(keys, base, json.loads((OUT / "tv_gear.json").read_bytes()), False)
    q, dist, _, _ = solve(7, data, seed)
    (k,) = np.flatnonzero((keys[:, 0] == 56) & (keys[:, 1] == 1502))
    p = q[k]
    rays = ray(p, 1502)
    results = []
    images = []
    for t, points in picks.items():

        def pose(z):
            return [z[0], z[1], p[2], z[2]]

        def err(z, t=t):
            return np.radians(ray(pose(z), t) - rays) * p[3]

        z = least_squares(
            lambda z: err(z).ravel(),
            p[[0, 1, 3]],
            bounds=([320, -25, 865], [360, 5, 5200]),
        ).x
        e = err(z) * z[2] / p[3]
        print(t, z, np.linalg.norm(e, axis=0))
        results.append(
            {"sample": t, "pose": pose(z), "observed": points, "error": e.tolist()}
        )
        m = np.median(np.load(D / "56.npy", "r")[t - 2 : t + 3], axis=0).astype("f4")
        im = cv2.cvtColor(
            (128 + 14 * (m - cv2.GaussianBlur(m, (0, 0), 3)))
            .clip(0, 255)
            .astype("uint8"),
            cv2.COLOR_GRAY2BGR,
        )
        for (x, y), (u, v) in zip(points, e.T):
            cv2.circle(im, (x, y), 4, (0, 220, 0))
            cv2.arrowedLine(
                im, (x, y), (round(x - u / 2), round(y + v / 2)), (0, 0, 255)
            )
        cv2.putText(im, str(t), (10, 20), 0, 0.5, (255, 220, 30))
        images.append(im)
    tests = [
        [a, b, patches(a, b)]
        for a, b in [
            (1850, 2020),
            (2020, 2130),
            (2130, 2450),
            (2130, 2800),
            (2450, 30),
            (2800, 30),
            (30, 345),
        ]
    ]
    assert all(
        sum(abs(x) + abs(y) <= 3 and peak > 0.6 for _, _, x, y, peak in r) >= 2
        for a, b, r in tests[:2]
    )
    results.extend([{"sample": t, "pose": results[2]["pose"]} for t in (2020, 2130)])
    cv2.imwrite(
        str(OUT / "tv_gnomon.jpg"),
        np.vstack([np.hstack(images[:2]), np.hstack(images[2:])]),
    )
    (OUT / "tv_gnomon.json").write_bytes(
        (
            json.dumps(
                {"controls": results, "rays": rays.tolist(), "patches": tests}, indent=2
            )
            + "\n"
        ).encode()
    )
