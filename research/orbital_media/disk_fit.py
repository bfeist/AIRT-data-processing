"""Apollo 15 Earth limb timing experiment. Run from the processing root.

uv run python research/orbital_media/disk_fit.py

Use --images to select an equivalent local copy of the staged 4175 directory.
See MISSION_DATA/15/catalog/flight_photos.md for scan provenance and regeneration.
No timing edits. Freeze the controls and brackets from A15_photos.csv BEFORE this
test so reruns cannot use a later inference to confirm itself. All GETs are estimates.

12344, 12347, 13136 are Apollo Flight Journal sequence times. Paul White estimated
12345 from Earth orientation and ESSA 9 (links in A15_photos.csv). Nominal lenses
follow https://apollojournals.org/alsj/a15/a15.photidx.pdf pp. 116 and 171–172.
Test the lens assumptions against the image scale, without treating index labels
or the times attached to adjacent transcript entries as ground truth.

The disk subtends twice asin(R/range). Hence d_px = 2 f_px tan(asin(R/range)).
Use a 6371 km sphere. The effective focal length absorbs scan scale. Biases from
atmosphere, exposure, window refraction, off-axis perspective, lens distortion,
scan geometry and errors in the modeled coast or control times remain. Pixel
residuals describe only local circularity. The stress tests below are illustrative
changes to scale, not confidence intervals. Order reversals prevent resolving
individual times in the return sequence.
"""

import argparse
import csv
import hashlib
import math
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import least_squares

CAT = Path("MISSION_DATA/15/catalog/trajectory")
IMAGES = Path("N:/Projects/Apollo/media.apolloinrealtime.org/A15/images/flight/4175")
CONTROLS = {
    12344: "009:59:41",
    12345: "012:56:00",
    12347: "032:45:55",
    13136: "290:00:28",
}

# Approximate x, y, radius in 320 x 320 thumbnails and clockwise illuminated
# limb limits (degrees from image right). Exclude the terminator and horns.
SEEDS = {
    12344: (159, 170, 38, -132, 48),
    12345: (150, 178, 24, -185, -24),
    12346: (147, 180, 24, -185, -24),
    12347: (147, 164, 16, 55, 208),
    13129: (165, 182, 29, 125, 269),
    13130: (149, 207, 29, 125, 269),
    13131: (157, 166, 29, 125, 269),
    13132: (151, 220, 29, 125, 269),
    13133: (160, 183, 29, 125, 269),
    13134: (160, 178, 29, 125, 269),
    13135: (156, 178, 29, 125, 269),
    13136: (170, 170, 50, -45, 80),
}


def fit(img, n, sigma):
    """Sample the steepest outward darkening on each ray and fit a robust circle."""
    x, y, r, start, end = SEEDS[n]
    h, w = img.shape
    x, y, r = x * w / 320, y * h / 320, r * w / 320
    rays = np.deg2rad(np.arange(start, end, 0.5))
    cos, sin = np.cos(rays)[:, None], np.sin(rays)[:, None]
    for extent in [95, 38, 15, 7, 5]:
        radius = np.arange(r - extent, r + extent, 0.25)[None, :]
        grid = cv2.remap(
            img,
            (x + cos * radius).astype("f"),
            (y + sin * radius).astype("f"),
            cv2.INTER_LINEAR,
        )
        line = cv2.GaussianBlur(grid.astype("f"), (0, 0), sigma * 4, sigmaY=0.85)
        d = radius[0, np.argmin(np.gradient(line, axis=1), axis=1)]
        xx, yy = x + cos[:, 0] * d, y + sin[:, 0] * d

        def residual(p, xx=xx, yy=yy):
            cx, cy, rad = p
            return np.hypot(xx - cx, yy - cy) - rad

        x, y, r = least_squares(residual, [x, y, r], loss="soft_l1").x
    err = np.abs(residual([x, y, r]))
    if np.mean(err < 2) < 0.9:
        raise ValueError(f"Check the limb for {n}")
    return x, y, 2 * r, np.percentile(err, 90)


def clouds(a, b):
    """Check the 12345/6 pairing independently of fitted limb diameter."""
    sift = cv2.SIFT_create()
    k1, d1 = sift.detectAndCompute(a[1800:2850, 1400:2500], None)
    k2, d2 = sift.detectAndCompute(b[1800:2850, 1400:2500], None)
    pairs = cv2.BFMatcher().knnMatch(d1, d2, k=2)
    good = [m for m, n in pairs if m.distance < 0.65 * n.distance]
    x = np.float32([k1[m.queryIdx].pt for m in good])
    y = np.float32([k2[m.trainIdx].pt for m in good])
    cv2.setRNGSeed(11)
    mat, mask = cv2.estimateAffinePartial2D(x, y, ransacReprojThreshold=1)
    residual = np.linalg.norm(y - (x @ mat[:, :2].T + mat[:, 2]), axis=1)
    return (
        f"12345 to 12346 SIFT {mask.sum()}/{len(good)} inliers at 1 px, "
        f"scale {np.hypot(*mat[:, 0]):.6f}, roll {np.degrees(math.atan2(*mat[::-1, 0])):.4f} deg, "
        f"median residual {np.median(residual):.3f} px. Relative pairing only."
    )


def seconds(get):
    h, m, s = get.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def clock(t):
    if np.isnan(t):
        return "-"
    h, m = divmod(round(t / 60), 60)
    return f"{h:03}:{m:02}"


def projection():
    with (CAT / "coasts.tsv").open() as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    times = np.array([seconds(row["get"]) for row in rows])
    arcs = np.array([row["from_event"] for row in rows])
    ranges = np.array(
        [math.hypot(*(float(row[f"{i}_km"]) for i in "xyz")) for row in rows]
    )

    def scale(t):
        left = np.searchsorted(times, t, "right") - 1
        right = np.searchsorted(times, t, "left")
        if (
            np.any(left < 0)
            or np.any(right >= len(times))
            or np.any(arcs[left] != arcs[right])
        ):
            raise ValueError("No continuous coast at this GET")
        distance = np.interp(t, times, ranges)
        return 12742 / np.sqrt(distance**2 - 6371**2)

    def invert(lo, hi, focal, diameter):
        t = np.r_[lo, times[(times > lo) & (times < hi)], hi]
        apparent = focal * scale(t)
        if apparent[0] > apparent[-1]:
            apparent, t = apparent[::-1], t[::-1]
        if not np.all(np.diff(apparent) > 0):
            raise ValueError("Range inversion needs a monotone leg")
        result = np.interp(diameter, apparent, t, left=np.nan, right=np.nan)
        scale(result)  # Reject a root between independent coast solutions.
        return result

    return scale, invert


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images", type=Path, default=IMAGES)
    args = parser.parse_args()
    scale, invert = projection()
    rows, diameters, pair = {}, {}, {}
    for n in SEEDS:
        photo = f"AS15-{91 if n < 13000 else 96}-{n}"
        data = (args.images / f"{photo}.jpg").read_bytes()
        img = cv2.imdecode(np.frombuffer(data, "uint8"), cv2.IMREAD_GRAYSCALE)
        if n in (12345, 12346):
            pair[n] = img
        x, y, d, p90 = fit(img, n, 2)
        diameters[n] = d
        rows[n] = {
            "photo_id": photo,
            "scan_size": f"{img.shape[1]}x{img.shape[0]}",
            "index_lens_mm": 80 if n < 13000 else 105,
            "center_x_px": f"{x:.2f}",
            "center_y_px": f"{y:.2f}",
            "diameter_px": f"{d:.2f}",
            "residual_p90_px": f"{p90:.2f}",
            "diameter_sigma1_px": f"{fit(img, n, 1)[2]:.2f}",
            "diameter_sigma3p5_px": f"{fit(img, n, 3.5)[2]:.2f}",
            "control_get": CONTROLS.get(n, "-"),
            "anchor": "-",
            "effective_f_px": "-",
            "f_over_scan_width": "-",
            "bracket": "-",
            "conditional_get_hm": "-",
            "scale_stress_pct": "-",
            "stress_get_hm": "-",
            "alternate_80mm_get_hm": "-",
            "limits": "-",
            "sha256": hashlib.sha256(data).hexdigest(),
        }
    focal = {}
    for n, get in CONTROLS.items():
        focal[n] = diameters[n] / scale(seconds(get))
        rows[n].update(
            effective_f_px=f"{focal[n]:.1f}",
            f_over_scan_width=f"{focal[n] / (4275 if n < 13000 else 4400):.5f}",
            limits=(
                "AFJ sequence. Implied scale conflicts with 12345 under one 80 mm lens."
                if n in (12344, 12347)
                else "White approximate UTC estimate. Absolute timing uncertain."
                if n == 12345
                else "AFJ sequence. Opposite crescent orientation from 13129-35."
            ),
        )

    for n, row in rows.items():
        if n in CONTROLS:
            continue
        outbound = n == 12346
        anchor = 12345 if outbound else 13136
        lo, hi = ("012:56:00", "032:45:55") if outbound else ("271:04:31", "290:00:28")
        # Keep the earlier edge of the outbound stress test at the first photo.
        # A lower focal length predicts 12346 before 12345, violating order.
        delta = 0.005 if outbound else 0.05

        def estimate(multiplier, lo=lo, hi=hi, anchor=anchor, n=n):
            t = invert(
                seconds(lo), seconds(hi), focal[anchor] * multiplier, diameters[n]
            )
            return clock(t)

        first = lo[:6] if outbound else estimate(1 + delta)
        last = estimate(1 + delta if outbound else 1 - delta)
        row.update(
            anchor=rows[anchor]["photo_id"],
            bracket=f"{lo}..{hi}",
            conditional_get_hm=estimate(1),
            scale_stress_pct=f"{100 * delta:g}",
            stress_get_hm=f"{first}..{last}",
            alternate_80mm_get_hm="-" if outbound else estimate(80 / 105),
            limits=(
                clouds(pair[12345], pair[12346])
                if outbound
                else "Assumes 13136 scale. Nonmonotone sizes. Group only. Alternate uses 80 vs 105 mm."
            ),
        )

    with (CAT / "disk_fit.tsv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream, fieldnames=list(rows[12344]), delimiter="\t", lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows.values())


if __name__ == "__main__":
    main()
