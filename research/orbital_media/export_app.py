"""Stage the Apollo 15 Space Photos tab on Britannia after running build.py.

Run with uv run --with spiceypy python research/orbital_media/export_app.py.
The archived viewer packs already contain JPEGs generated from checked
source previews. Decode them byte for byte without recompressing them.
"""

import argparse
import base64
import csv
import hashlib
import io
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from itertools import pairwise
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.interpolate import CubicHermiteSpline

ROOT = Path(__file__).resolve().parents[2]
MISSION = ROOT / "MISSION_DATA/15"
CATALOG = MISSION / "catalog/trajectory"
MAPS = ROOT / ".local/airt15/trajectory"
ARCHIVE = Path(
    os.environ.get(
        "AIRT15_TRAJECTORY_ARCHIVE",
        "N:/Projects/Apollo/Mission Data/Apollo 15/Processing records/Trajectory",
    )
)
DEST = Path("N:/Projects/Apollo/media.apolloinrealtime.org/A15/spacePhotos")
EARTH_PCK = ARCHIVE / "earth_620120_260806.bpc"
EARTH_MAP = ARCHIVE / "world.200407.3x5400x2700.jpg"


def stage(path, data):
    """Reuse identical files. Verify new files before replacing any staged copy."""
    if path.exists() and path.read_bytes() == data:
        return len(data)
    temp = path.with_suffix(path.suffix + ".partial")
    temp.write_bytes(data)
    if temp.read_bytes() != data:
        raise OSError(f"Readback differs from source at {temp}")
    temp.replace(path)
    return len(data)


def stage_weather(dest):
    rows = read_tsv(CATALOG / "earth_weather.tsv")
    if [int(row["utc_hour"]) for row in rows] != list(range(627312, 627624)):
        raise ValueError("Incomplete ERA5 coverage")
    folder = dest / "weather"
    folder.mkdir(exist_ok=True)
    for i, row in enumerate(rows):
        name = f"{i}.bin"
        field = (ARCHIVE / "era5" / name).read_bytes()
        if len(field) != 720 * 360 or hashlib.sha256(field).hexdigest() != row["grid_sha256"]:
            raise ValueError(f"Check ERA5 hour {i}")
        stage(folder / name, field)


def stage_images(dest, frames):
    images = dest / "images"
    images.mkdir(parents=True, exist_ok=True)

    def unpack(frame):
        name = frame["id"]
        pack = ARCHIVE / "Orbital photos/images" / (name + ".js")
        raw = pack.read_bytes().strip()
        prefix = f'photo("{name}","data:image/jpeg;base64,'.encode()
        if not raw.startswith(prefix) or not raw.endswith(b'")'):
            raise ValueError(f"Unexpected photo wrapper in {pack}")
        data = base64.b64decode(raw[len(prefix) : -2], validate=True)
        with Image.open(io.BytesIO(data), formats=["JPEG"]) as image:
            image.load()
        return stage(images / (name + ".jpg"), data)

    with ThreadPoolExecutor(max_workers=8) as pool:
        size = sum(pool.map(unpack, frames))
    print(f"Verified {len(frames)} JPEGs ({size:,} bytes)", flush=True)
    for name in ["height.png", "moon.jpg"]:
        data = (MAPS / name).read_bytes()
        with Image.open(io.BytesIO(data)) as image:
            image.load()
            if image.size != (8192, 4096):
                raise ValueError(f"Unexpected map size for {name}")
        print(f"Verified {name} ({stage(dest / name, data):,} bytes)", flush=True)


def read_frames():
    frames = json.loads((CATALOG / "overlays.json").read_text(encoding="utf-8"))
    if len(frames) != 3429 or len({row["id"] for row in frames}) != len(frames):
        raise ValueError("Expected 3,429 unique orbital photographs")
    # Keep the archived viewer and vector tables intact. The two corrected
    # projections and their terrain measurements are documented in trajectory.md.
    display = json.loads((CATALOG / "camera_display.json").read_bytes())
    for row in frames:
        if patch := display.get(row["id"]):
            x, y, z = row["pos"]
            if patch["pos"] != [x, -y, z] or y >= 0:
                raise ValueError(f"Review selenographic correction for {row['id']}")
            row.update(patch)
    return frames


def read_tsv(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def seconds(get):
    h, m, s = map(float, get.split(":"))
    return round(h * 3600 + m * 60 + s, 3)


def coasts():
    """Earth-centered geometric J2000 km, one ID per uninterrupted coast."""
    result = []
    ids = {}
    for row in read_tsv(CATALOG / "coasts.tsv"):
        arc = ids.setdefault(row["from_event"], len(ids) + 1)
        xyz = [
            round(float(row[prefix + axis + "_km"]), 3)
            for prefix in ("", "moon_")
            for axis in "xyz"
        ]
        result.append([seconds(row["get"]), *xyz, arc])
    return result


def ephemeris():
    """Geometric DE440 positions and the Moon frame used by build.py."""
    import spiceypy as sp

    epoch = json.loads((MISSION / "catalog/range-zero.json").read_bytes())["utc"]
    kernels = [
        CATALOG / "naif0012.tls", CATALOG / "pck00011.tpc",
        ARCHIVE / "de440s.bsp", EARTH_PCK,
    ]
    with sp.KernelPool([str(path) for path in kernels]):
        start = sp.str2et(epoch.rstrip("Z"))
        times = np.arange(-13 * 3600, 297 * 3600 + 1, 900)
        xyz, _ = sp.spkpos("MOON", times + start, "J2000", "NONE", "EARTH")
        moon = [[t, *p] for t, p in zip(times.tolist(), xyz.round(3).tolist())]

        # Bracket countdown through recovery (catalog/historical_delivery.tsv).
        # SPICE returns wxyz. Emit continuous xyzw for browser interpolation.
        sky = []
        earth = []
        for t in range(-13 * 3600, 297 * 3600 + 1, 3600):
            sun, _ = sp.spkpos("SUN", start + t, "J2000", "NONE", "MOON")
            q = np.roll(sp.m2q(sp.pxform("J2000", "IAU_MOON", start + t)), -1)
            if sky and np.dot(q, sky[-1][4:]) < 0:
                q = -q
            sky.append([t, *sun.round(3).tolist(), *q.round(12).tolist()])
            terrestrial = np.roll(sp.m2q(sp.pxform("J2000", "ITRF93", start + t)), -1)
            if earth and np.dot(terrestrial, earth[-1]) < 0:
                terrestrial = -terrestrial
            earth.append(terrestrial.round(12).tolist())
        return {"moon": moon, "sky": sky, "earthRotation": earth}


def selected_spans(arcs):
    """Split only at arc ends, selecting a single source in each open interval.

    At a switch both independent endpoints have the same GET and distinct
    output IDs. Never draw a line or interpolate between different IDs.
    """
    priority = ["JPL", "metric", "pan", "GRS"]
    order = sorted(arcs, key=lambda k: priority.index(k[0]))
    bounds = sorted({arc[i, 0] for arc in arcs.values() for i in (0, -1)})
    spans = []
    for lo, hi in pairwise(bounds):
        for key in order:
            arc = arcs[key]
            if arc[0, 0] <= lo and hi <= arc[-1, 0]:
                if spans and spans[-1][0] == key and spans[-1][2] == lo:
                    spans[-1] = (key, spans[-1][1], hi)
                else:
                    spans.append((key, lo, hi))
                break
    return spans


def lunar():
    """Moon-centered J2000 km. Preserve all interior samples and exact gaps."""
    samples = {}
    for row in read_tsv(CATALOG / "lunar.tsv"):
        key = (row["source"], row["arc"])
        samples.setdefault(key, []).append(
            [
                seconds(row["get"]),
                *[float(row[axis + "_km"]) for axis in "xyz"],
                *[float(row["v" + axis + "_kms"]) for axis in "xyz"],
            ]
        )
    arcs = {k: np.array(v) for k, v in samples.items()}
    spans = selected_spans(arcs)

    # Check the coverage independently against the catalog, including both
    # the post-LOI and pre-TEI gaps. No interpolation crosses a missing span.
    revs = read_tsv(CATALOG / "revolutions.tsv")
    starts = [lo for _, lo, _ in spans] + [seconds(revs[-1]["end"])]
    ends = [seconds(revs[0]["start"])] + [hi for _, _, hi in spans]
    actual = [(a, b) for a, b in zip(ends, starts) if a < b]
    expected = [
        (seconds(r["start"]), seconds(r["end"]))
        for r in read_tsv(CATALOG / "gaps.tsv")
        if r["sources"] == "all"
    ]
    if actual != expected:
        raise ValueError("Lunar track gaps do not agree with the catalog")

    result = []
    for arc_id, (key, lo, hi) in enumerate(spans, 1):
        arc = arcs[key]
        t = arc[:, 0]
        curve = CubicHermiteSpline(t, arc[:, 1:4], arc[:, 4:], extrapolate=False)
        times = np.r_[lo, t[(t > lo) & (t < hi)], hi]
        points = curve(times).round(3).tolist()
        result.extend([time, *p, arc_id] for time, p in zip(times.tolist(), points))
    return result


def crew_photos():
    """Select by exposure ID, since orbital photos overlap the surface stay."""
    surface = {
        r["id"] for r in read_tsv(MISSION / "catalog/spatial_media/exposures.tsv")
    }
    with (MISSION / "A15_photos.csv").open(encoding="utf-8-sig", newline="") as f:
        master = {r["photo_id"]: r for r in csv.DictReader(f, delimiter="|")}
    if len(surface) != 1153 or not surface.issubset(master):
        raise ValueError("Expected 1,153 surface IDs including SEVA")
    crew = []
    untimed = []
    for name, row in master.items():
        if name in surface:
            continue
        if row["status"] == "estimate" and row["GET_taken"]:
            crew.append(name)
        elif row["status"] == "open" and not row["GET_taken"]:
            untimed.append(
                {
                    "id": name,
                    "description": row["description"],
                    "earliest": row["earliest_GET"],
                    "latest": row["latest_GET"],
                }
            )
        elif row["status"] != "skip" or row["description"] != "Blank frame.":
            raise ValueError(f"Review flight photo status for {name}")
    return {"surfaceIds": sorted(surface), "crewIds": crew, "untimed": untimed}


def unreviewed(frames):
    """Only link to named source previews. No inferred exposure times or poses."""
    seen = {f["id"] for f in frames}
    rows = read_tsv(CATALOG / "outside_tables.tsv")
    for row in rows:
        name = row["id"]
        if name in seen or not re.fullmatch(r"AS15-[MP]-[0-9]{4}", name):
            raise ValueError(f"Unexpected outside-table ID {name}")
        seen.add(name)
        folder, suffix = (
            ("metric", "_SML.png") if name[5] == "M" else ("pancam", "_FULL_SML.png")
        )
        url = f"https://data.lroc.im-ldi.com/data/{folder}/AS15/png/{name}{suffix}"
        if row["url"] != url:
            raise ValueError(f"Unexpected outside-table URL for {name}")
    return rows


def disk_measurements():
    """Export the measured limbs and conditional controls separately from GET."""
    rows = {r["photo_id"]: r for r in read_tsv(CATALOG / "disk_fit.tsv")}
    result = {}
    for name, row in rows.items():
        w, h = map(int, row["scan_size"].split("x"))
        lens = int(row["index_lens_mm"])
        page = (
            116
            if name.startswith("AS15-91-")
            else (171 if int(name.split("-")[-1]) < 13135 else 172)
        )
        item = {
            "lens": lens,
            "source": f"https://apollojournals.org/alsj/a15/a15.photidx.pdf#page={page}",
            "center": [float(row[k]) * 100 / w for k in ("center_x_px", "center_y_px")],
            "aspect": h / w,
            "diameter": float(row["diameter_px"]) * 100 / w,
            "limits": row["limits"],
        }
        if row["anchor"] != "-":
            anchor = rows[row["anchor"]]
            item.update(
                anchor=row["anchor"],
                equivalentWidth=lens / float(anchor["f_over_scan_width"]),
                tolerance=float(row["scale_stress_pct"]),
            )
        result[name] = item
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", type=Path, default=DEST)
    parser.add_argument(
        "--index-only", action="store_true", help="Skip images already staged"
    )
    args = parser.parse_args()
    frames = read_frames()
    payload = {
        **json.loads((CATALOG / "viewer.json").read_bytes()),
        "measurements": disk_measurements(),
        "revolutions": [
            [int(r["rev"]), seconds(r["start"]), seconds(r["end"]), float(r["percent"])]
            for r in read_tsv(CATALOG / "revolutions.tsv")
        ],
        "frames": frames,
        "coasts": coasts(),
        "lunar": lunar(),
        **ephemeris(),
        **crew_photos(),
        "unreviewed": unreviewed(frames),
    }
    data = json.dumps(
        payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode()
    args.dest.mkdir(parents=True, exist_ok=True)
    if not args.index_only:
        stage_images(args.dest, frames)
    stage(args.dest / payload["media"]["earth"], EARTH_MAP.read_bytes())
    stage_weather(args.dest)
    size = stage(args.dest / "flight.json", data)
    print(
        f"Verified flight.json ({size:,} bytes)",
        {k: len(v) for k, v in payload.items() if isinstance(v, list)},
    )


if __name__ == "__main__":
    main()
