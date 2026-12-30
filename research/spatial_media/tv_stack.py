"""Independent transfers from repeated ground patches to Station 2 sample 1015."""

import json

import numpy as np
from scipy.optimize import least_squares
from station7 import angles
from tv_graph import OUT, sessions
from tv_solve import edges, seeds, solve


def transfer(q, pts):
    x, y, u, v = (np.array(pts)[:, :4] * [2, -2, 2, -2] + [-319, 239, -319, 239]).T
    ref = np.array(angles(q, u, v))

    def err(z):
        return (np.array(angles([z[0], z[1], -1.2, z[2]], x, y)) - ref) * 3000 / 57.3

    fit = least_squares(lambda z: err(z).ravel(), [165.0, 11.0, 2900.0], loss="soft_l1")
    return fit.x, np.linalg.norm(err(fit.x), axis=0)


if __name__ == "__main__":
    data = edges(5, sessions()[5], False)
    keys, base = data[:2]
    seed = seeds(keys, base, json.loads((OUT / "tv_gear.json").read_bytes()), False)
    q, d, _, _ = solve(5, data, seed)
    paths = []
    for (i, a, b), (j, c, h), pts in json.loads((OUT / "tv_ground.json").read_bytes()):
        if i != 29 or j != 29:
            continue
        (k,) = np.flatnonzero((keys[:, 0] == 29) & (keys[:, 1] == (c + h) // 2))
        z, e = transfer(q[k], pts)
        paths.append(
            {
                "sample": int(keys[k, 1]),
                "ref": q[k].tolist(),
                "cost": d[k],
                "solution": z.tolist(),
                "residual": e.tolist(),
            }
        )
    valid = np.array(
        [
            r["solution"]
            for r in paths
            if r["cost"] < 0.82 and np.median(r["residual"]) < 5
        ]
    )
    print(valid)
    assert len(valid) >= 3 and np.all(np.ptp(valid, 0) < [1, 1, 500])
    a, b, f = np.median(valid, 0)
    (OUT / "tv_stack.json").write_bytes(
        (
            json.dumps({"paths": paths, "pose": [a, b, -1.2, f]}, indent=2) + "\n"
        ).encode()
    )
