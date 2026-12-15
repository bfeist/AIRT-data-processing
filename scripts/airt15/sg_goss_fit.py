"""Fit original GOSS MP3s against staged T510111 and cross-check against IA 600."""

import argparse
import json
from pathlib import Path

import numpy as np
from sg_goss import MAP, RECEIPT, decode, source
from sg_media import AUDIO, CATALOG, MEDIA, sha
from sg_replay import RANGES
from sg_timeline import get, table

# Reviewed search corridors (file second, GET minus catalog start minus file second).
# Wide enough for drift, narrow enough to reject line clicks and alternate copies.
GUIDES = {
    "03185": [
        (0, -0.8),
        (1500, -5),
        (3000, -12),
        (4500, -22),
        (5300, -30),
        (5740, -35.5),
    ],
    "03186": [
        (0, -31.3),
        (1800, -38.5),
        (3200, -46),
        (4500, -55),
        (5400, -63.4),
        (5812, -68.5),
    ],
    "03187": [
        (0, -16),
        (1800, -22.6),
        (3300, -29.2),
        (4500, -36.5),
        (5400, -44.4),
        (5809, -49),
    ],
    "03188": [
        (0, -39),
        (1052, -43.5),
        (1250, -40.6),
        (2500, -47),
        (4100, -57.6),
        (5350, -68.2),
        (5773, -73),
    ],
    "03189": [
        (0, -29),
        (1800, -34.5),
        (3200, -41.2),
        (4500, -49.3),
        (5062, -53.8),
        (5796, -62.8),
    ],
}
HOLD = {
    "03185": [(910, 990), (2900, 2970)],
    "03186": [(840, 900), (4490, 4560)],
    "03187": [(1220, 1290), (2480, 2550)],
    "03188": [(1415, 1470), (1890, 1935)],
    "03189": [(3610, 3680), (4400, 4440)],
}
# Trim noisy leaders, keep headset fallback at the short 187/188 gap.
CUTS = {
    "03185": (1032305, 1037970),
    "03186": (1037970, 1043698),
    "03187": (1043698, 1049450),
    "03188": (1049470, 1055180),
    "03189": (1055180, 1060100),
}


def scan(work):
    from sg_scan import descriptors, search

    work.mkdir(exist_ok=True, parents=True)
    for ch in (15, 600):
        if ch == 600:
            path = MEDIA / "A15_SG_600-AAA.mp3"
            late = json.loads((CATALOG / "late_maps.json").read_bytes())
            (segment,) = late["600-AAA"]["segments"]
            origin = segment["constant_s"]
        else:
            path = MEDIA.parent / "MOCR_audio/T510111/A15_T510111_CH15.mp3"
            line = next(
                r.split("|")
                for r in RANGES.read_text().splitlines()
                if r.startswith("T510111|") and r.split("|")[4] == "15"
            )
            origin = float(line[5]) - float(line[7])
        ref = decode(path, work / (path.stem + ".raw"))
        for row in table(RECEIPT):
            reel = row["reel"]
            if ch == 600 and not reel.endswith("89"):
                continue
            src = source(AUDIO, reel)
            if sha(src) != row["sha256"]:
                raise ValueError(src)
            raw = work / (src.stem + ".raw")
            x = descriptors(
                decode(src, raw) if ch == 15 else np.memmap(raw, dtype="<f4", mode="c"),
                "cuda",
            )
            base = get(row["catalog_get_start"])
            out = []
            for t in range(0, len(x) // 40, 240):
                a = max(0, round(base - origin + t - 160))
                b = round(base - origin + t + 410)
                if b <= a or len(x) - t * 40 < 80:
                    continue
                y = descriptors(ref[a * 8000 : b * 8000], "cuda")
                m = search(x[t * 40 : (t + 241) * 40 + 20], y, "cuda")
                for k, (j, s, r) in enumerate(m.tolist()):
                    if s > 0.38 and s - r > 0.065:
                        out.append(
                            [t + k * 0.5 + 1, origin + a + j - base - t - k * 0.5, s, r]
                        )
            with (work / f"{reel[-5:]}-{ch}.txt").open("w", newline="\n") as stream:
                np.savetxt(stream, out, fmt="%.4f")


def fit(work):
    data = {}
    for row in table(RECEIPT):
        reel = row["reel"]
        key = reel[-5:]
        base = get(row["catalog_get_start"])
        duration = float(row["decoded_s"])
        d = np.loadtxt(work / f"{key}-15.txt")
        t, delta, score, _ = d.T
        keep = (score > 0.43) & (
            abs(delta - np.interp(t, *np.array(GUIDES[key]).T)) < 1.1
        )
        for lo, hi in HOLD[key]:
            keep &= (t < lo - 2) | (t > hi + 2)
        # The last shared VHF call precedes a quiet tail. Use 600 to extend only the unplayed tail.
        a = d[keep, :2]
        if key == "03189":
            ia = np.loadtxt(work / f"{key}-600.txt")
            a = np.vstack(
                [
                    a,
                    ia[
                        (ia[:, 0] > 5200)
                        & (
                            abs(
                                ia[:, 1] - np.interp(ia[:, 0], *np.array(GUIDES[key]).T)
                            )
                            < 1
                        ),
                        :2,
                    ],
                ]
            )
        pts = []
        for i in np.unique(a[:, 0] // 120):
            b = a[a[:, 0] // 120 == i]
            if len(b) >= 2:
                pts.append(np.median(b, axis=0))
        p = np.array(pts)
        # Continue the measured local slope over uncovered leaders and tails.
        for edge in (0, duration):
            j = np.argsort(abs(p[:, 0] - edge))
            u, v = p[j[0]], p[next(k for k in j if abs(p[k, 0] - p[j[0], 0]) >= 200)]
            slope = (v[1] - u[1]) / (v[0] - u[0])
            pts.append([edge, u[1] + (edge - u[0]) * slope])
        knots = [
            [float(t), round(float(base + t + z), 4)]
            for t, z in sorted(pts, key=lambda r: r[0])
        ]
        start, end = CUTS[key]
        data[reel] = {
            "sha256": row["sha256"],
            "start": start,
            "end": end,
            "knots": knots,
        }
        print(key, len(a), len(knots), knots[0], knots[-1])
    MAP.write_text(json.dumps(data, indent=2) + "\n", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument(
        "--scan", action="store_true", help="Use a fresh directory for CUDA search"
    )
    args = parser.parse_args()
    if args.scan:
        scan(args.work)
    fit(args.work)
