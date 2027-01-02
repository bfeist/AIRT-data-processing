"""Rebuild Apollo 15 trajectory research products. See catalog/trajectory.md."""

import csv
import os
import tarfile
from dataclasses import dataclass
from pathlib import Path

import erfa
import numpy as np
import spiceypy as sp
from airt import Mission
from scipy.integrate import solve_ivp
from scipy.interpolate import CubicHermiteSpline
from scipy.optimize import root

mission = Mission(15)
base = mission.catalog / "trajectory"
archive = Path(
    os.environ.get(
        "AIRT15_TRAJECTORY_ARCHIVE",
        "N:/Projects/Apollo/Mission Data/Apollo 15/Processing records/Trajectory",
    )
)
indexes = mission.data / "indexes"
FT = 0.0003048
NM = 1.852
RADIUS = 1737.53
B72 = erfa.pmat76(*erfa.epb2jd(1972)).T


def seconds(s):
    h, m, sec = map(float, s.split(":"))
    return h * 3600 + m * 60 + sec


def clock(t):
    h, s = divmod(round(t, 3), 3600)
    m, s = divmod(s, 60)
    return f"{int(h):03}:{int(m):02}:{s:06.3f}"


def norm(x):
    return np.linalg.norm(x, axis=-1)


def save(name, header, rows):
    with (base / (name + ".tsv")).open("w", encoding="utf8", newline="") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow(header.split())
        writer.writerows(rows)


def read(name):
    with (base / name).open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f, delimiter="," if name.endswith(".csv") else "\t"))


def load():
    global et0
    sp.kclear()
    for path in [
        base / "naif0012.tls",
        base / "pck00011.tpc",
        base / "apollo15-1.bsp",
        archive / "de440s.bsp",
    ]:
        sp.furnsh(str(path))
    et0 = sp.str2et(mission.range_zero().rstrip("Z"))


def body(name, t):
    return sp.spkezr(name, et0 + t, "J2000", "NONE", "EARTH")[0]


def unit(r):
    return r / norm(r)


@dataclass
class Event:
    t: float
    center: str
    state: np.ndarray  # Earth-relative J2000, km and km/s


def events():
    result = {}
    for row in read("events.tsv"):
        t = seconds(row["get"])
        lat, lon, gamma, heading = np.radians(
            [
                float(row[k])
                for k in ("lat_deg", "lon_e_deg", "gamma_deg", "heading_deg")
            ]
        )
        alt = float(row["alt_nmi"]) * NM
        center = row["body"]
        if center == "Earth":
            p = sp.georec(lon, lat, alt, 6378.137, 1 / 298.257223563)
            if row["event"] == "TLI_end":
                # SP-4029 Translunar Injection gives the geocentric direction explicitly.
                p = sp.latrec(norm(p), lon, np.radians(24.8341))
            origin = np.zeros(6)
        else:
            p = sp.latrec(RADIUS + alt, lon, lat)
            origin = body("MOON", t)
        jd = 2451545 + (et0 + t - 41.184) / 86400
        rot = erfa.pmat76(jd, 0.0).T
        if center == "Earth":
            r = rot @ sp.rotate(-erfa.gmst82(jd, 0.0), 3) @ p
        else:
            r = sp.pxform("IAU_MOON", "J2000", et0 + t) @ p
        up = unit(r)
        east = unit(np.cross(rot[:, 2], up))
        north = np.cross(up, east)
        tangent = north * np.cos(heading) + east * np.sin(heading)
        v = (
            float(row["speed_fps"])
            * FT
            * (np.sin(gamma) * up + np.cos(gamma) * tangent)
        )
        result[row["event"]] = Event(t, center, origin + np.r_[r, v])
    return result


def decode36(buf):
    # Seven-track tape stores one 36-bit floating word as six six-bit bytes.
    digits = np.frombuffer(buf, dtype="u1").reshape(-1, 6)
    if digits.max() > 63:
        raise ValueError("Not a six-bit stream")
    words = digits.astype("int64") @ (64 ** np.arange(5, -1, -1))
    fraction = (words & ((1 << 27) - 1)) * (1 - 2 * (words >> 35))
    return np.ldexp(fraction, ((words >> 27) & 255) - 155)


def headers(path):
    with tarfile.open(path) as tf:
        (member,) = [m for m in tf if m.isfile()]
        buf = tf.extractfile(member).read()
    i, blocks = 0, []
    while i < len(buf):
        n = int.from_bytes(buf[i : i + 2], "big")
        if n == 192:
            blocks.append(buf[i + 2 : i + 194])
        elif n not in (78, 3078) and not (
            "DD019721" in path.name and i == 2239676 and n == 1
        ):
            raise ValueError((path, i, n))
        i += n + 2
    if i != len(buf):
        raise ValueError("Incomplete tape block")
    return decode36(b"".join(blocks)).reshape(-1, 32)


def spectrometer():
    tables, log, previous = [], [], set()
    for record in read("archive.tsv"):
        if not record["file"].startswith("PSPG-00585"):
            continue
        path = archive / record["file"]
        raw = headers(path)
        valid = raw[:, 0] > 17847240
        if valid[-1] or not valid[:-1].all():
            raise ValueError(path)
        table = raw[:-1]
        tables.append(table)
        epochs = set(table[:, 0])
        log.append(
            [
                path.name,
                len(raw),
                len(epochs & previous),
                clock(table[0, 0] - 17847240),
                clock(table[-1, 0] - 17847240),
            ]
        )
        previous.update(epochs)
    save("grs_tapes", "file headers repeated_epochs first_get last_get", log)
    raw = np.vstack(tables)
    epochs, first, inverse = np.unique(
        raw[:, 0], return_index=True, return_inverse=True
    )
    if not np.array_equal(raw[first][inverse, :19], raw[:, :19]):
        raise ValueError("Conflicting state at duplicated GRS epoch")
    data = raw[first]
    t = epochs - 17847240
    orbit = t < seconds("223:48:46")
    p = data[orbit, 13:16] * FT @ B72.T
    v = data[orbit, 16:19] * FT @ B72.T
    radius_error = abs(norm(p) - data[orbit, 4] * FT)
    earth = data[~orbit, 2:5] * FT @ B72.T
    print("GRS unique", len(t), "repeat", len(raw) - len(t))
    return t[orbit], p, v, t[~orbit], earth, radius_error


def descriptors(path):
    handle = sp.dafopr(str(path))
    try:
        sp.dafbfs(handle)
        while sp.daffna():
            bounds, info = sp.dafus(sp.dafgs(), 2, 6)
            yield handle, bounds, list(map(int, info))
    finally:
        sp.dafcls(handle)


def jpl_ranges():
    ranges = []
    for _, bounds, info in descriptors(base / "apollo15-1.bsp"):
        assert info[:4] == [-915, 301, 1, 1]
        ranges.append(bounds - et0)
    return merge(ranges)


def jpl(t):
    return sp.spkezr("-915", et0 + t, "J2000", "NONE", "301")[0]


def merge(spans):
    result = []
    for a, b in sorted((a, b) for a, b in spans if a < b):
        if result and a <= result[-1][1]:
            result[-1][1] = max(b, result[-1][1])
        else:
            result.append([a, b])
    return result


def contains(spans, times):
    inside = np.zeros(len(times), dtype=bool)
    for lo, hi in spans:
        inside |= (times >= lo) & (times <= hi)
    return inside


def gaps(spans, lo, hi):
    result = []
    for a, b in spans:
        if lo < min(a, hi):
            result.append((lo, min(a, hi)))
        lo = max(lo, b)
    if lo < hi:
        result.append((lo, hi))
    return result


def links(t, ok):
    return merge(zip(t[:-1][ok], t[1:][ok]))


def camera(cam, ranges, revs):
    records = sorted(read(f"AS15_{cam}_SV.csv"), key=lambda r: r["utc_time_str"])
    tag = cam[0]
    prefix = "AS15-" + tag + "_v01"
    times = np.array([sp.str2et(r["utc_time_str"]) for r in records])
    t = times - et0
    x = np.array(
        [
            [float(r["x1950_" + k]) for k in ("x", "y", "z", "xdot", "ydot", "zdot")]
            for r in records
        ]
    )
    present = norm(x[:, :3]) > 0
    same = np.zeros(len(x), bool)
    for h, bounds, info in descriptors(base / (prefix + ".bsp")):
        assert info[:4] == [-915, 301, 2, 9]
        start, end = info[-2:]
        degree, n = map(int, sp.dafgda(h, end - 1, end))
        assert degree == 1 and n == present.sum()
        et = sp.dafgda(h, start + 6 * n, start + 7 * n - 1)
        assert np.max(abs(et - times[present])) < 0.001
        kernel = sp.dafgda(h, start, start + 6 * n - 1).reshape(n, 6)
        same[present] = norm(x[present] - kernel) < 1e-6
        print(
            tag,
            "SPK knots",
            n,
            "max spacing",
            np.diff(et).max(),
            "mismatches",
            [r["image_name"] for r, m in zip(records, ~same) if m],
        )
    ck = [i[:3] for _, _, i in descriptors(base / (prefix + ".bc"))]
    print(tag, "CK", len(ck), ck[0])
    rot = sp.pxform("B1950", "J2000", et0)
    p, v = x[:, :3] @ rot.T, x[:, 3:] @ rot.T
    dt = np.diff(t)
    assert np.all(dt > 0)
    # Flag bad links rather than choosing which of two exposures is wrong.
    dr = norm(np.diff(p, axis=0) - dt[:, None] * (v[:-1] + v[1:]) / 2)
    ok = (norm(p) > 1750) & (norm(p) < 1900) & (abs(norm(v) - 1.63) < 0.06)
    good = (dt <= 60) & (dr < 0.5) & ok[:-1] & ok[1:]
    used = np.r_[good, False] | np.r_[False, good]
    residual = np.full(len(t), np.nan)
    overlap = contains(ranges, t) & used
    residual[overlap] = norm(p[overlap] - jpl(t[overlap])[:, :3])
    sun = sp.spkpos("SUN", times, "J2000", "NONE", "MOON")[0]
    nightside = np.sum(sun * p, axis=1) < 0
    audit = []
    for k, row in enumerate(records):
        status = "ok" if same[k] else "CSV_only" if present[k] else "zero"
        link = (
            "last"
            if k == len(dt)
            else ("gap" if dt[k] > 60 else "pass" if good[k] else "suspect")
        )
        audit.append(
            [
                row["image_name"],
                row["utc_time_str"],
                clock(t[k]),
                row["orbit_number"],
                np.searchsorted(revs, t[k], side="right"),
                status,
                link,
                f"{dt[k]:.3f}" if k < len(dt) else "-",
                f"{dr[k]:.3f}" if k < len(dt) and dt[k] <= 60 else "-",
                f"{residual[k]:.3f}" if overlap[k] else "-",
                int(used[k]),
                int(nightside[k]) if used[k] else "-",
            ]
        )
    print(
        tag,
        "used, nightside, JPL overlap, median/p95 km",
        used.sum(),
        nightside[used].sum(),
        overlap.sum(),
        np.nanpercentile(residual, [50, 95]),
    )
    return links(t, good), CubicHermiteSpline(t, p, v), audit


def gravity(t, state):
    x, y, z = r = state[:3]
    d = np.sqrt(r @ r)
    acc = -398600.4355 * r / d**3
    acc += (
        1.5
        * 1.08263e-3
        * 398600.4355
        * 6378.137**2
        / d**5
        * ((5 * z**2 / d**2 - 1) * r - [0, 0, 2 * z])
    )
    for target, gm in (("MOON", 4902.8001), ("SUN", 132712440041.94)):
        p = sp.spkpos(target, et0 + t, "J2000", "NONE", "EARTH")[0]
        q = p - r
        acc += gm * (q / (q @ q) ** 1.5 - p / (p @ p) ** 1.5)
    return np.concatenate((state[3:], acc))


def shoot(a, b):
    def propagate(v, dense=False):
        return solve_ivp(
            gravity,
            (a.t, b.t),
            np.r_[a.state[:3], v],
            method="DOP853",
            rtol=2e-11,
            atol=1e-11,
            dense_output=dense,
        )

    def miss(v):
        return propagate(v).y[:3, -1] - b.state[:3]

    v = root(miss, a.state[3:], tol=1e-10).x
    solution = propagate(v, True)
    if not solution.success or norm(solution.y[:3, -1] - b.state[:3]) > 0.01:
        raise ValueError((a.t, b.t, solution.message))
    return solution.sol


LEGS = [
    ("TLI_end", "MCC1", ["separation", "docking", "ejection"]),
    ("MCC1_end", "MCC2", []),
    ("MCC2_end", "LOI", ["SIM_door"]),
    ("TEI_end", "MCC3", []),
    ("MCC3_end", "entry", ["SM_sep"]),
]


def coasts(ev, t, p, back, earth):
    trajectory, checks, comparison = [], [], []
    for start, end, test in LEGS:
        a, b = ev[start], ev[end]
        f = shoot(a, b)
        for label in [start, *test, end]:
            r = ev[label]
            diff = f(r.t) - r.state
            checks.append(
                [
                    label,
                    "fit" if label in (start, end) else "test",
                    round(norm(diff[:3]), 4),
                    round(norm(diff[3:]) * 1000, 3),
                ]
            )
        grid = np.r_[np.arange(a.t, b.t, 120), b.t]
        for time, state, moon in zip(grid, f(grid).T, body("MOON", grid)):
            trajectory.append(
                [clock(time), start, *[f"{x:.6f}" for x in (*state, *moon[:3])]]
            )
        if start in ("MCC2_end", "TEI_end"):
            times, pts = (back, earth) if start == "TEI_end" else (t, p)
            sel = (times >= a.t) & (times <= b.t)
            times, pts = times[sel], pts[sel]
            model = f(times)[:3].T
            if start != "TEI_end":
                model -= body("MOON", times)[:, :3]
            print(
                start,
                "GRS",
                len(times),
                np.percentile(norm(pts - model), [50, 95, 100]),
            )
            for left, right in links(times, np.diff(times) <= 60):
                mask = (times >= left) & (times <= right)
                err = norm(pts[mask] - model[mask])
                comparison.append(
                    [
                        start,
                        clock(left),
                        clock(right),
                        mask.sum(),
                        round(np.median(err), 3),
                        round(err.max(), 3),
                    ]
                )
    save(
        "coasts",
        "get from_event x_km y_km z_km vx_kms vy_kms vz_kms moon_x_km moon_y_km moon_z_km",
        trajectory,
    )
    save("events_check", "event position_used position_km velocity_mps", checks)
    save("coast_grs", "from_event start end count median_km max_km", comparison)


def build():
    load()
    revs = np.array(
        [
            seconds(line.split("|")[0])
            for line in (indexes / "orbitData.csv").read_text().splitlines()
        ]
    )
    assert len(revs) == 75 and np.all(np.diff(revs) > 0)
    jp = jpl_ranges()
    metric, fm, ma = camera("Metric", jp, revs)
    pan, fp, pa = camera("Pancam", jp, revs)
    save(
        "frames",
        "id utc get source_rev indexed_rev spk link_to_next seconds closure_km jpl_km used night",
        ma + pa,
    )
    t, p, v, back, earth, radial = spectrometer()
    # Keep source time untouched in the archive. Trim the repeated minute,
    # do not invert or stretch either corrupt transition.
    offset = (t >= 722399) & (t < 729177)
    keep = (t <= 722278.5) | offset | (t >= 729240.75)
    for tag, func, spans in [("M", fm, metric), ("P", fp, pan)]:
        for shift in [0, 120]:
            q = offset & contains(spans, t - shift)
            print(
                tag,
                shift,
                q.sum(),
                np.percentile(norm(p[q] - func(t[q] - shift)), [50, 95]),
            )
    raw = t[keep]
    t = raw - 120 * offset[keep]
    p, v, radial = p[keep], v[keep], radial[keep]
    fg = CubicHermiteSpline(t, p, v)
    dt = np.diff(t)
    err = norm(np.diff(p, axis=0) - dt[:, None] * (v[:-1] + v[1:]) / 2)
    good = (dt <= 60) & (err < 1) & (radial[:-1] < 2) & (radial[1:] < 2)
    print("GRS suspect links", np.sum((dt <= 60) & ~good))
    good &= np.diff(raw) == dt
    gr = links(t, good)
    for name, spans, func in [
        ("JPL", jp, lambda x: jpl(x)[:, :3]),
        ("M", metric, fm),
        ("P", pan, fp),
    ]:
        idx = contains(spans, t) & contains(gr, t)
        print(
            "GRS vs",
            name,
            idx.sum(),
            np.percentile(norm(p[idx] - func(t[idx])), [50, 95, 100]),
        )
    primary = merge(jp + metric + pan)
    total = merge(primary + gr)
    for spans in [jp, merge(metric + pan), primary, total]:
        miss = np.array(
            [sum(b - a for a, b in gaps(spans, l, h)) for l, h in zip(revs, revs[1:])]
        )
        print(
            "full",
            sum(miss == 0),
            "no",
            np.where(miss >= np.diff(revs))[0] + 1,
            "hours",
            (revs[-1] - revs[0] - sum(miss)) / 3600,
            "n gaps",
            len(gaps(spans, *revs[[0, -1]])),
        )

    sources = {"JPL": jp, "metric": metric, "pan": pan, "GRS": gr}
    footprint = merge(metric + pan)
    table, missed = [], []
    for k, (a, b) in enumerate(zip(revs, revs[1:]), 1):
        row = [k, clock(a), clock(b), int(b - a)]
        for spans in (jp, footprint, primary, gr, total):
            missing = gaps(spans, a, b)
            row.append(round(b - a - sum(y - x for x, y in missing), 3))
        row.extend([round(b - a - row[-1], 3), round(100 * row[-1] / (b - a), 2)])
        table.append(row)
    save(
        "revolutions",
        "rev start end duration_s jpl_s camera_s jpl_camera_s grs_s union_s missing_s percent",
        table,
    )
    for label, spans in [("JPL+camera", primary), ("all", total)]:
        for a, b in gaps(spans, revs[0], revs[-1]):
            missed.append(
                [
                    label,
                    np.searchsorted(revs, a, side="right"),
                    np.searchsorted(revs, b),
                    clock(a),
                    clock(b),
                    round(b - a, 3),
                ]
            )
    save("gaps", "sources first_rev last_rev start end seconds", missed)
    save(
        "intervals",
        "source start end seconds",
        [
            [key, clock(a), clock(b), round(b - a, 3)]
            for key, runs in sources.items()
            for a, b in runs
        ],
    )
    # Each segment has its own endpoints. Never interpolate across a source switch.
    rows = []
    for name, func in [("JPL", None), ("metric", fm), ("pan", fp), ("GRS", fg)]:
        for k, (a, b) in enumerate(sources[name]):
            a, b = max(a, revs[0]), min(b, revs[-1])
            if a >= b:
                continue
            grid = np.r_[np.arange(a, b, 30.0), b]
            states = (
                jpl(grid)
                if func is None
                else np.column_stack([func(grid), func(grid, 1)])
            )
            for get, state in zip(grid, states):
                rows.append([clock(get), name, k + 1, *[f"{x:.6f}" for x in state]])
    save("lunar", "get source arc x_km y_km z_km vx_kms vy_kms vz_kms", sorted(rows))
    coasts(events(), t, p, back, earth)


if __name__ == "__main__":
    build()
