"""Test ray intersections with valley terrain and join exposure times to TV shots."""

import json

import numpy as np
from station7 import h as terrain
from tv_audit import read
from tv_gaps import TARGET, codes, table
from tv_graph import IDS, OUT, ROWS


def intersect(dem, s, az, el, height_change):
    # Find the first intersection along the ground, including folds in the slope.
    d = np.arange(0, 150, 0.025)
    x = s["x"] + d * np.sin(np.radians(az))
    z = s["z"] - d * np.cos(np.radians(az))
    h = terrain.sample(dem.pixels, x / dem.step + dem.lm[0], z / dem.step + dem.lm[1])
    ray = h[0] + s.get("height", 1.6) + height_change + d * np.tan(np.radians(el))
    hit = np.flatnonzero(ray <= h)
    if not len(hit):
        return None
    k = hit[0]
    return np.round([x[k], h[k] - h[0], z[k], d[k]], 3).tolist()


def landmarks(index):
    meta = terrain.read(OUT.parent / "horizon/results.json")
    dem = terrain.Raster(meta["dem"], meta["origin"], raw=OUT.parent / "surface/raw")
    result = []
    for name, source, names in [
        ("Station 6", "tv_gnomon", ["raised", "gnomon foot", "dark rock"]),
        (
            "Station 7",
            "tv_spur",
            ["shadow tip", "boulder knob", "bright chip", "shoulder rock"],
        ),
    ]:
        (s,) = [s for s in index if s["name"] == name]
        rays = np.array(json.loads((OUT / (source + ".json")).read_bytes())["rays"])
        if source == "tv_gnomon":
            rays = rays.T
        for label, (a, b) in zip(names, rays, strict=True):
            if label == "raised":
                continue
            xyz = intersect(dem, s, a, b, 0)
            trials = [
                intersect(dem, s, a + da, b + db, h)
                for da in [-1, 0, 1]
                for db in [-1, 0, 1]
                for h in [-0.3, 0, 0.3]
            ]
            hits = [v[3] for v in trials if v is not None]
            result.append(
                [
                    name,
                    label,
                    source + ".json",
                    round(a, 4),
                    round(b, 4),
                    *(xyz or ["-"] * 4),
                    len(hits),
                    min(hits, default="-"),
                    max(hits, default="-"),
                ]
            )
    table(
        "tv_landmarks",
        "location feature evidence bearing elevation x y_local z range_m hits_of_27 min_m max_m",
        result,
    )


def reciprocal(index):
    """Check the 11062 lens direction against the parked TV, without refining GET."""
    import cv2
    from object_wheels import basis
    from tv_dvd_geometry import project
    from tv_graph import D

    w = json.loads((OUT / "object_wheels.json").read_bytes())
    rec = w["sites"]["8 EVA3"]
    offset = np.array(w["camera"]["point"]) @ basis(*rec["heading_pitch_roll"])
    ray = -np.array(rec["axle_delta"]) - offset
    (shot,) = [sh for s in index for sh in s["shots"] if IDS[sh["id"]] == 95]
    p = codes(shot, len(np.load(D / "95.npy", "r")))
    frames = np.load(D / "95.npy", "r")
    plates = []
    rows = []
    for t in [630, 646, 658, 662, 666, 676]:
        x, y = project(ray[None, :], p[t, :4])[0] / 2
        im = cv2.cvtColor(frames[t], cv2.COLOR_GRAY2BGR)
        cv2.drawMarker(im, (round(x), round(y)), (0, 210, 250), cv2.MARKER_CROSS, 16, 1)
        cv2.putText(im, str(t), (8, 222), 0, 0.55, (0, 210, 250))
        plates.append(im)
        rows.append([t, *p[t, :4], round(x, 2), round(y, 2)])
    table("tv_reciprocal", "sample yaw pitch roll focal x320 y240", rows)
    cv2.imwrite(
        str(OUT / "tv_reciprocal.jpg"),
        np.vstack([np.hstack(plates[:3]), np.hstack(plates[3:])]),
    )


def times(index):
    result = []
    for r in read("object_survey"):
        if r["LRV"] == r["LM"] == r["head"] == "-":
            continue
        t = sum(
            int(v) * w for v, w in zip(r["get"].split(":"), [3600, 60, 1], strict=True)
        )
        session = next((s for s in index if s["start"] <= t < s["end"]), None)
        shot = session and next(
            (sh for sh in session["shots"] if sh["start"] <= t < sh["end"]), None
        )
        row = [r[k] for k in ("id", "get", "LRV", "LM", "head")] + [
            session["name"] if session else "-"
        ]
        if not shot:
            result.append([*row, "-", "-", "-", "-", "-"])
            continue
        i = IDS[shot["id"]]
        src = ROWS[i]
        k = int((t - src["start"]) * 4 * src["rate"])
        q = codes(shot, int((src["end"] - src["start"]) * 4 * src["rate"]) + 5)[k]
        result.append([*row, i, k, *(q[[0, 1, 4]].tolist() if q[4] else ["-", "-", 0])])
    table(
        "tv_exposures",
        "id approximate_get LRV LM head location cut sample yaw pitch flag",
        result,
    )


if __name__ == "__main__":
    index = json.loads(TARGET.read_bytes())
    landmarks(index)
    times(index)
    reciprocal(index)
