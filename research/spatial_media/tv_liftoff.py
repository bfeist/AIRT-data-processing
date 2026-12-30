"""Test a fixed camera at final park against Falcon and the pre-ascent skyline."""

import json
import struct

import numpy as np
from scipy.optimize import least_squares
from station7 import angles, h
from tv_fit import residual
from tv_scan import CAT, ROOT, WORK
from tv_sites import profile_at


def measure(x, z):
    # Hypothesis only. Sight through the model's central axis at the LM.
    meta = h.read(CAT / "horizon/results.json")
    d = h.Raster(meta["dem"], meta["origin"], raw=CAT / "surface/raw")
    ground = h.sample(
        d.pixels,
        np.array([0, x]) / d.step + d.lm[0],
        np.array([0, z]) / d.step + d.lm[1],
    )
    glb = (ROOT.parent / "airt2/public/15/models/falcon.glb").read_bytes()
    model = json.loads(glb[20 : 20 + struct.unpack_from("<I", glb, 12)[0]])
    axis = model["accessors"][0]
    height = axis["max"][1] - axis["min"][1]
    distance = np.hypot(x, z)
    bearing = np.degrees(np.arctan2(-x, z)) % 360
    eye = ground[1] + 1.6
    base = np.degrees(np.arctan2(ground[0] - eye, distance))
    top = np.degrees(np.arctan2(ground[0] + height - eye, distance))
    # Manual optical centre of the lander, top and base in the 160-wide sample.
    focal = 4 * (103 - 54) / np.tan(np.radians(top - base))
    sky = profile_at((x, z, 1.6))
    images = np.fromfile(WORK / "D6T2C02A1.gray", np.uint8).reshape(-1, 120, 160)
    u = np.r_[10:39, 86:151]

    def ridge(views):
        mid = np.median(views, axis=0)
        rows = (mid[:, u] > 106).argmax(0)
        return (u - 79.5) * 4, (59.5 - rows) * 4

    def error(p):
        return residual([*p, focal], *ridge(images[:16]), sky)

    def loss(w):
        p = [*w, focal]
        az, _ = angles(p, (64 - 79.5) * 4, (59.5 - 103) * 4)
        return np.r_[error(w), np.radians(az - bearing) * focal * 10]

    p = least_squares(loss, [281, 2, 0]).x
    q = [*p, focal]
    print(
        "position", x, z, "range", distance, "target", bearing, "model height", height
    )
    print("pose", np.round(q, 3))
    print(
        "ridge px medians",
        np.median(abs(error(p))),
        np.median(abs(residual(q, *ridge(images[40:100]), sky))),
    )
    offsets = (
        np.radians(
            angles(q, (64 - 79.5) * 4, (59.5 - np.array([103, 54])) * 4)[1]
            - [base, top]
        )
        * focal
    )
    print("base and top offset px", offsets)
    return {
        "x": x,
        "z": z,
        "pose": np.round(q, 4).tolist(),
        "range_m": round(distance, 3),
        "ground_m": ground.round(3).tolist(),
        "bearing": round(bearing, 3),
        "ridge_median_px": round(float(np.median(abs(error(p)))), 3),
        "after_median_px": round(
            float(np.median(abs(residual(q, *ridge(images[40:100]), sky)))), 3
        ),
        "vertical_px": offsets.round(3).tolist(),
    }


if __name__ == "__main__":
    results = [
        measure(round(127.349 + i, 3), round(21.344 + j, 3))
        for i in (0, -4, 4)
        for j in (0, -4, 4)
    ]
    (CAT / "spatial_media/tv_liftoff.json").write_bytes(
        (json.dumps(results, indent=2) + "\n").encode()
    )
