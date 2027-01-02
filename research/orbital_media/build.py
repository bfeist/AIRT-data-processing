"""Build the local Apollo 15 orbital viewer from the preserved NASA products."""

import argparse
import base64
import csv
import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import spiceypy as sp

here = Path(__file__).resolve().parent
root = here.parents[1]
cat = root / "MISSION_DATA/15/catalog/trajectory"
archive = Path(
    os.environ.get(
        "AIRT15_TRAJECTORY_ARCHIVE",
        "N:/Projects/Apollo/Mission Data/Apollo 15/Processing records/Trajectory",
    )
)
output = archive / "Orbital photos"
cache = root / ".local/airt15/trajectory"
cv2.setNumThreads(1)


def read(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f, delimiter="," if path.suffix == ".csv" else "\t"))


def encode(data):
    return base64.b64encode(data).decode("ascii")


def write(path, text):
    path.write_text(text, encoding="utf8", newline="\n")


def unit(x):
    length = np.linalg.norm(x, axis=-1, keepdims=True)
    return x / np.where(length > 0, length, np.nan)


def pose(r):
    def vector(prefix):
        return np.array([float(r[prefix + k]) for k in "xyz"])

    pos = vector("selenographic_")
    up = unit(pos)
    east = unit(np.cross([0, 0, 1], up))
    north = np.cross(up, east)
    h = np.radians(float(r["heading"]))
    z = -unit(vector("selenographic_cos_"))
    y = unit(np.cross(up, np.sin(h) * east + np.cos(h) * north))
    x = unit(np.cross(y, z))
    return pos, x, np.cross(z, x), z


# Pixel centres of NASA's 64 px/degree LOLA global cylindrical grid.
def elev(p):
    a = np.degrees(np.arctan2(p[..., 1], p[..., 0]))
    b = np.degrees(np.arcsin(unit(p)[..., 2]))
    return (
        1727.4
        + cv2.remap(
            height,
            ((a + 180) * 64 - 0.5).astype("f"),
            ((90 - b) * 64 - 0.5).astype("f"),
            cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_WRAP,
        )
        * 0.0005
    )


def render(pose_data, sun, pan):
    pos, x, y, z = pose_data
    sz = (480, 56) if pan else (220, 220)
    a, b = np.meshgrid(*(np.linspace(-1, 1, k) for k in sz))
    a, b = a[..., None], b[..., None]
    ray = unit(
        np.sin(a * 0.94248) * y - np.cos(a * 0.94248) * z + b * x * 0.094
        if pan
        else (a * x + b * y) * 0.75 - z
    )
    d = ray @ pos
    rad = 1737.4
    for k in range(4):
        q = (
            pos
            + ray
            * (-d - np.sqrt(np.maximum(0, d * d - (pos @ pos) + rad**2)))[..., None]
        )
        rad = elev(q)
    n = unit(np.cross(np.gradient(q, axis=1), np.gradient(q, axis=0)))
    if pan:
        n = -n
    sim = np.clip((n @ sun) * 250, 0, 255).astype("uint8")
    return sim


def align(im, data, sun, pan):
    # Compare high-pass image content to independently illuminated topography.
    # Orientations are fixed by camera, never chosen to maximize an individual match.
    if pan:
        im = im[27:384, 22:3594]
    ref = render(data, sun, pan)
    ref = ref[::-1, ::-1] if pan else ref[:, ::-1]
    h, w = ref.shape
    im = cv2.resize(im, (w, h), interpolation=cv2.INTER_AREA)

    def detail(a):
        a = a.astype("f")
        return cv2.GaussianBlur(a, (0, 0), 0.8) - cv2.GaussianBlur(a, (0, 0), 4)

    m = 10
    scores = cv2.matchTemplate(
        detail(ref), detail(im)[m:-m, m:-m], cv2.TM_CCOEFF_NORMED
    )
    _, v, _, (i, j) = cv2.minMaxLoc(scores)
    return [round(v, 4), i - m, j - m]


def frame(task):
    r, audit, asset, sun = task
    name = r["image_name"]
    pan = r["camera"] == "P"
    item = dict(
        id=name,
        rev=int(audit["indexed_rev"]),
        get=audit["get"],
        utc=audit["utc"],
        sourceRev=int(r["orbit_number"]),
        camera=r["camera"],
        status="unplaced",
        score=0,
        shift=[0, 0],
        vector=int(audit["used"]),
    )
    if not asset or asset["bytes"] == "0":
        item["status"] = "missing"
        return item
    raw = (archive / "previews" / asset["file"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == asset["sha256"]
    im = cv2.imdecode(np.frombuffer(raw, np.uint8), 0)
    encoded = cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 92])[1]
    write(
        output / "images" / (name + ".js"),
        f'photo("{name}","data:image/jpeg;base64,{encode(encoded)}")\n',
    )
    if "recovery" in r:
        item["recovery"] = r["recovery"]
    pos, x, y, z = pose(r)
    if not np.isfinite([pos, x, y, z]).all() or not 1760 < np.linalg.norm(pos) < 1900:
        return item
    d = pos @ z
    disc = d * d - pos @ pos + 1737.4**2
    if (
        disc <= 0
        or d <= 0
        or abs(np.linalg.norm(pos) - float(r["spacecraft_radius"])) > 2
    ):
        return item
    center = unit(pos - (d - np.sqrt(disc)) * z)
    alt = np.linalg.norm(pos) - 1737.4
    score, u, v = align(im, (pos, x, y, z), sun, pan)
    item.update(
        pos=pos.round(5).tolist(),
        axes=np.stack([x, y, z]).round(8).tolist(),
        center=center.round(7).tolist(),
        alt=round(alt, 2),
        score=score,
        shift=[u, v],
        status="candidate",
    )
    if score >= 0.35 and max(abs(u), abs(v)) < 10:
        item["status"] = "matched"
    return item


def recover(rows, audit):
    """Use alternative position evidence for display only. Never change the trajectory."""
    timed = sorted((sp.str2et(r["utc_time_str"]), r["image_name"], r) for r in rows)

    def vec(r, field):
        return np.array([float(r[field + a]) for a in "xyz"])

    for i, (et, name, r) in enumerate(timed):
        p, _, _, z = pose(r)
        radius = np.linalg.norm(p)
        if (
            1760 < radius < 1900
            and abs(radius - float(r["spacecraft_radius"])) <= 2
            and p @ z > 0
            and (p @ z) ** 2 > radius**2 - 1737.4**2
        ):
            continue
        if audit[name]["used"] == "1":
            alt = sp.pxform("B1950", "IAU_MOON", et) @ vec(r, "x1950_")
            source = "B1950"
        elif name in {"AS15-M-0547", "AS15-M-0552"}:
            alt = sp.spkpos("-915", et, "IAU_MOON", "NONE", "301")[0]
            source = "JPL"
        elif name == "AS15-M-2538":
            lon, lat = map(float, r["nadir_point"].strip("()").split(","))
            alt = sp.latrec(
                float(r["spacecraft_radius"]), np.radians(lon), np.radians(lat)
            )
            source = "archive nadir, disputed time"
        else:
            before = next(
                (q for q in reversed(timed[:i]) if audit[q[1]]["used"] == "1"), None
            )
            after = next(
                (q for q in timed[i + 1 :] if audit[q[1]]["used"] == "1"), None
            )
            if not before or not after or after[0] - before[0] > 60:
                continue
            u = (et - before[0]) / (after[0] - before[0])
            alt = (1 - u) * vec(before[2], "x1950_") + u * vec(after[2], "x1950_")
            alt = sp.pxform("B1950", "IAU_MOON", et) @ alt
            source = "between " + before[1] + " and " + after[1]
            if name == "AS15-P-9738":
                r["heading"] = str(
                    (1 - u) * float(before[2]["heading"])
                    + u * float(after[2]["heading"])
                )
        if not 1760 < np.linalg.norm(alt) < 1900:
            continue
        for axis, value in zip("xyz", alt):
            r["selenographic_" + axis] = str(value)
        r["spacecraft_radius"] = str(np.linalg.norm(alt))
        if (
            not np.isfinite(z).all()
            or alt @ z <= 0
            or (alt @ z) ** 2 <= alt @ alt - 1737.4**2
        ):
            lon, lat = map(float, r["camera_axis_intersect"].strip("()").split(","))
            if abs(lat) > 90 or (lon == lat == 0):
                continue
            look = sp.latrec(1737.4, np.radians(lon), np.radians(lat)) - alt
            if np.linalg.norm(look) > 300:
                continue
            for axis, value in zip("xyz", unit(look)):
                r["selenographic_cos_" + axis] = str(value)
            source += " with axis intercept"
        r["recovery"] = source


def prepare(previous=None):
    global height
    cache.mkdir(exist_ok=True, parents=True)
    (output / "images").mkdir(exist_ok=True, parents=True)
    path = archive / "ldem_64_uint.tif"
    height = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    assert height.shape == (11520, 23040) and height.dtype == np.uint16
    for path in [
        cat / "naif0012.tls",
        cat / "pck00011.tpc",
        archive / "de440s.bsp",
        cat / "apollo15-1.bsp",
    ]:
        sp.furnsh(str(path))
    assets = {r["id"]: r for r in read(cat / "previews.tsv")}
    audit = {r["id"]: r for r in read(cat / "frames.tsv")}
    rows = read(cat / "AS15_Metric_SV.csv") + read(cat / "AS15_Pancam_SV.csv")
    assert len(assets) == len(rows) == len(audit)
    recover(rows, audit)
    tasks = []
    for r in rows:
        name = r["image_name"]
        if previous and previous[name]["status"] != "unplaced":
            continue
        sun = unit(
            sp.spkpos("SUN", sp.str2et(r["utc_time_str"]), "IAU_MOON", "NONE", "MOON")[
                0
            ]
        )
        tasks.append((r, audit[name], assets.get(name), sun))
    with ThreadPoolExecutor(6) as pool:
        items = sorted(pool.map(frame, tasks), key=lambda item: item["get"])
    if previous:
        items.extend(r for r in previous.values() if r["status"] != "unplaced")
        items.sort(key=lambda i: i["get"])
    write(
        cat / "overlays.json",
        "[\n"
        + ",\n".join(
            json.dumps(i, separators=(",", ":"), allow_nan=False) for i in items
        )
        + "\n]\n",
    )
    for camera in "MP":
        for status in ["missing", "unplaced", "candidate", "matched"]:
            print(
                camera,
                status,
                sum(r["status"] == status and r["camera"] == camera for r in items),
            )


def maps():
    # Two global layers with the same 0 longitude centre. Store heights in 80 m steps.
    h = cv2.imread(str(archive / "ldem_64_uint.tif"), cv2.IMREAD_UNCHANGED)
    heights = cv2.resize(h, (8192, 4096), interpolation=cv2.INTER_AREA)
    packed = np.clip(np.rint(heights / 160), 0, 255).astype("uint8")
    (cache / "height.png").write_bytes(cv2.imencode(".png", packed)[1].tobytes())
    color = cv2.imread(str(archive / "lroc_color_poles_16k.tif"), 0)
    color = cv2.resize(color, (8192, 4096), interpolation=cv2.INTER_AREA)
    (cache / "moon.jpg").write_bytes(
        cv2.imencode(".jpg", color, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes()
    )


def package():
    html = (here / "index.html").read_text(encoding="utf8")
    for name, source in [
        ("__FRAMES__", cat / "overlays.json"),
        ("__SCRIPT__", here / "viewer.js"),
    ]:
        html = html.replace(name, source.read_text(encoding="utf8"))
    for key, path in [("__MOON__", "moon.jpg"), ("__DEM__", "height.png")]:
        html = html.replace(key, encode((cache / path).read_bytes()))
    write(output / "Apollo 15.html", html)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--frames", action="store_true")
    parser.add_argument("--maps", action="store_true")
    args = parser.parse_args()
    if args.frames:
        prepare()
    if args.maps:
        maps()
    package()
