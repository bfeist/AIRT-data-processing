"""Test TV observer offsets independently from image matching."""

import json
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from object_wheels import basis
from station7 import h as terrain
from tv_fit import SITES, sky
from tv_scan import OUT
from tv_sites import profile_at


def candidates():
    trials = json.loads((OUT / "object_wheels.json").read_bytes())
    result = {}
    meta = terrain.read(OUT.parent / "horizon/results.json")
    dem = terrain.Raster(meta["dem"], meta["origin"], raw=OUT.parent / "surface/raw")
    for key, label in [(5, "2 rear"), (7, "6"), (8, "7"), (12, "8 EVA3"), (14, "9A")]:
        rec = trials["sites"][label]
        bridge = np.array(trials["camera"]["point"]) + [0, 0.39, 0]
        x, y, z = bridge @ basis(*rec["heading_pitch_roll"])
        # A wheel solution has its height datum at the rover fix.
        # The player measures above the DEM under the displaced lens.
        h = terrain.sample(
            dem.pixels,
            (SITES[key][-2] + np.array([0, x])) / dem.step + dem.lm[0],
            (SITES[key][-1] + np.array([0, z])) / dem.step + dem.lm[1],
        )
        y += h[0] - h[1]
        result[key] = [
            round(SITES[key][-2] + x, 3),
            round(SITES[key][-1] + z, 3),
            round(y, 3),
        ]
    flag = json.loads((OUT / "object_flag.json").read_bytes())
    for key, indices in [(10, [3, 4]), (11, [0, 1, 2])]:
        y = np.mean([flag["frames"][i]["tv"] for i in indices], axis=0)
        result[key] = [round(y[0], 3), round(y[2], 3), 1.6]
    gear = json.loads((OUT / "tv_gear.json").read_bytes())
    x, _, z = gear["wide"][0]["xyz"]
    result[16] = [x, z, 1.6]
    return result


if __name__ == "__main__":
    from tv_gaps import table

    rows = []
    pivots = candidates()
    with ThreadPoolExecutor(3) as pool:
        for site, h in zip(pivots, pool.map(profile_at, pivots.values())):
            rows.append(
                [
                    site,
                    *pivots[site],
                    *np.percentile(abs(sky(site) - h), [50, 95, 100]).round(6),
                    int(site in (7, 10, 11, 12, 16)),
                ]
            )
    table(
        "tv_pivots",
        "site x z height median_change_deg p95_change_deg max_change_deg estimated_in_index",
        rows,
    )
