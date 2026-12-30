"""Exploratory fixed-position skyline fits. No pose, timing or media exports."""

import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
import sys

import cv2
import numpy as np
from scipy.optimize import least_squares

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import horizon as h

CAT = ROOT / "MISSION_DATA/15/catalog"
MEDIA = Path("N:/Projects/Apollo/media.apolloinrealtime.org/A15")


def digest(path, expected):
    if h.sha256(path) != expected:
        raise ValueError(f"Check edition of {path}")


def skyline(media, east_m=0, *, origin=None, lens_height=1.6):
    """Use the existing source valley and decoded regional payload at Station 7."""
    meta = h.read(CAT / "horizon/results.json")
    raw = CAT / "surface/raw"
    name = meta["dem"]
    digest(raw / name, h.read(CAT / "surface/sources.json")["files"][name]["sha256"])
    dem = h.Raster(name, meta["origin"], raw=raw)
    fine = meta["payloads"]["fine"]
    path = media / "surface/horizon" / fine["file"]
    digest(path, fine["sha256"])
    data = np.frombuffer(gzip.decompress(path.read_bytes()), "<i2")
    levels = []
    for layer in fine["levels"]:
        n = layer["half"]
        y, x = np.ogrid[-n:n+1, -n:n+1]
        grid = np.full((2*n+1, 2*n+1), np.nan)
        keep = np.maximum(abs(x), abs(y)) >= layer["inner"]
        grid[keep] = data[:layer["count"]] * .5
        data = data[layer["count"]:]
        levels.append((layer["step"], grid))
    if len(data):
        raise ValueError("Unexpected horizon payload")
    with (CAT / "surface/rover.tsv").open() as f:
        parked = [p for p in csv.DictReader(f, delimiter="\t")
                  if p["eva"] == "2" and p["id"] in ("1260", "1261")]
    positions = {(float(p["longitude_e"]), float(p["latitude_n"])) for p in parked}
    if len(parked) != 2 or len(positions) != 1:
        raise ValueError("Recheck Station 7 rover hold")
    observer, = positions
    observer = h.destination(observer if origin is None else origin, 90, east_m)

    def near(lon, lat):
        x, z = (
            (lon-meta["origin"][0])*h.DEG*np.cos(np.radians(26)),
            (meta["origin"][1]-lat)*h.DEG)
        edge = np.minimum(np.minimum(x-meta["northWest"][0], meta["southEast"][0]-x),
                          np.minimum(z-meta["northWest"][1], meta["southEast"][1]-z))
        height = h.sample(dem.pixels, x/dem.step+dem.lm[0], z/dem.step+dem.lm[1])
        return np.where(edge >= 0, height, 0), np.clip(edge/100, 0, 1)

    eye = near(*np.array(observer)[:, None])[0].item() + lens_height
    values = []
    for az in np.array_split(h.AZIMUTH, 40):
        lon, lat = h.destination(observer, az[:, None], h.RANGES)
        x, y = h.pixel(lon, lat)
        far = h.reduced(levels, x-meta["centerPixel"][0], y-meta["centerPixel"][1])
        local, w = near(lon, lat)
        terrain = w*local + (1-w)*(far+meta["biasMetres"])
        values.extend(h.elevation_angle(terrain, eye, h.RANGES).max(axis=1))
    if not np.isfinite(values).all():
        raise ValueError("Missing terrain")
    return np.array(values)


def angles(params, x, y):
    """Back-project observed edge pixels to azimuth and elevation in degrees."""
    yaw, pitch, roll = np.radians(params[:3])
    c, s = np.cos(roll), np.sin(roll)
    right = x*c - y*s
    up = x*s + y*c
    forward = params[3]*np.cos(pitch) - up*np.sin(pitch)
    vertical = params[3]*np.sin(pitch) + up*np.cos(pitch)
    az = np.degrees(yaw + np.arctan2(right, forward))
    el = np.degrees(np.arctan2(vertical, np.hypot(right, forward)))
    return az, el


def residual(params, x, y, sky):
    az, el = angles(params, x, y)
    return el - np.interp(az, h.AZIMUTH, sky, period=360)


def edge_samples(image, photo, holdout=0, tv_level=60):
    # Work in square-pixel coordinates. Reject obvious blank/edge columns.
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    height, width = gray.shape
    if (width, height) != ((1024, 1024) if photo else (720, 480)):
        raise ValueError("Check calibration and crop")
    aspect = 1 if photo else 8/9
    cols = np.arange(32, width-32, 4)
    binary = cv2.medianBlur(gray, 7)[:, cols] > (55 if photo else tv_level)
    rows = binary.argmax(axis=0)
    use = (rows > 8) & (rows < height*.85)
    x = (cols[use] - (width-1)/2)*aspect
    y = (height-1)/2 - rows[use]
    train = abs(x/(width*aspect) - holdout) >= .1
    return x, y, train


def fit(image, sky, photo, trace=None, holdout=0, tv_level=60):
    x, y, train = edge_samples(image, photo, holdout, tv_level)
    minimum = .45 if holdout else .55
    total = (image.shape[1]-64)//4
    if train.sum() < total*minimum or (~train).sum() < total*.15:
        return {"status": "insufficient edge"}
    # Remove a linear trend to seed pitch/roll for each bearing and focal length.
    a, b = x[train], y[train]
    design = np.column_stack((np.ones_like(a), a))
    inverse = np.linalg.pinv(design)
    # Score in approximate image pixels. Angular cost alone favors extreme zoom.
    def pixel_error(p):
        return np.radians(residual(p, a, b, sky))*p[3]

    trials = []
    for f in ([1164] if photo else [780, 850, 950, 1150, 1500, 2100, 3000, 4500]):
        az = np.arange(360)
        error = np.interp(az[:, None]+np.degrees(np.arctan(a/f)), h.AZIMUTH,
                          sky, period=360) - np.degrees(np.arctan(b/np.hypot(f, a)))
        slope = error @ inverse.T
        # Refine the linearized estimate before ranking steep and rolled views.
        seed = np.array([az, slope[:, 0], slope[:, 1]*f, np.full(len(az), f)])
        for _ in range(2):
            correction = residual(seed[:, :, None], a, b, sky) @ inverse.T
            seed[1] -= correction[:, 0]
            seed[2] -= correction[:, 1]*f
        scores = np.mean(abs(residual(seed[:, :, None], a, b, sky)), axis=1)*f
        for i in np.argsort(scores)[:12]:
            trials.append((scores[i], *seed[:, i]))
    candidates = []
    bounds = ([-np.inf, -40, -20, 1110 if photo else 745],
              [np.inf, 40, 20, 1210 if photo else 5200])
    for _, az, pitch, roll, f in sorted(trials):
        if any(abs((az-p[0]+180) % 360-180) < 5 and abs(f/p[3]-1) < .25
               for _, p in candidates):
            continue
        start = np.clip([az, pitch, roll, f], *bounds)
        result = least_squares(pixel_error, start, bounds=bounds,
                               loss="soft_l1", f_scale=2, x_scale="jac", max_nfev=80)
        candidates.append((result.cost, result.x))
        if len(candidates) >= 10:
            break
    candidates.sort(key=lambda pair: pair[0])
    p = candidates[0][1]
    err = abs(residual(p, x, y, sky))
    if trace is not None:
        trace.extend(zip(*angles(p, x, y), train))
    return dict(az=round(p[0] % 360, 2), pitch=round(p[1], 2), roll=round(p[2], 2),
                f_px=round(p[3], 1), n_fit=int(sum(train)), n_test=int(sum(~train)),
                fit_med=round(np.median(err[train]), 3),
                test_med=round(np.median(err[~train]), 3),
                test_p95=round(np.percentile(err[~train], 95), 3))


def plot(path, sky, traces):
    """Compare individual edge measurements to the continuous terrain profile."""
    elements = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 940 430" '
        'font-family="Segoe UI, sans-serif" font-size="14" fill="#183246">',
        '<title>Station 7 skyline measurements at a shared assumed position</title>',
        '<rect width="940" height="430" fill="#f6f8f9"/>',
        '<text x="38" y="42" font-size="23" font-weight="600">Station 7  /  One ridge in three views</text>',
        '<text x="38" y="72">Elevation above local horizontal (°)</text>',
    ]
    for i, (label, color) in enumerate([("Terrain", "#8596a0"), ("12208", "#006c72"),
                                        ("TV 530 s", "#ce5617"), ("TV 595 s", "#8054b2")]):
        x = 452+113*i
        elements.append(f'<circle cx="{x}" cy="67" r="5" fill="{color}"/>'
                        f'<text x="{x+12}" y="72">{label}</text>')
    for tick in range(0, 16, 5):
        y = 342-16*tick
        elements.append(f'<text x="48" y="{y+5}" text-anchor="end">{tick}</text>'
                        f'<path d="M62 {y}H902" stroke="#d6dfe4"/>')
    for tick in range(10, 61, 10):
        x = 62+14*tick
        elements.append(f'<text x="{x}" y="368" text-anchor="middle">{tick}°</text>')
    elements.append('<text x="62" y="368">N</text>')
    for key, color in [(None, "#8596a0"), (12208, "#006c72"), (530, "#ce5617"), (595, "#8054b2")]:
        points = zip(h.AZIMUTH, sky, np.ones(len(sky))) if key is None else traces[key]
        for az, el, train in points:
            if 0 <= az <= 60 and 0 <= el <= 16:
                fill = color if train else "#f6f8f9"
                radius = 3.4 if key is None else 2.0
                elements.append(f'<circle cx="{62+14*az:.1f}" cy="{342-16*el:.1f}" '
                                f'r="{radius}" stroke="{color}" fill="{fill}"/>')
    elements.append('<text x="62" y="406">Bearing clockwise from north</text>'
                    '<text x="450" y="406">Open circles mark samples withheld from each fit.</text></svg>')
    path.write_text("\n".join(elements)+"\n", encoding="utf8", newline="\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--media", type=Path, default=MEDIA)
    parser.add_argument("--video", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / ".local/spatial/measurements")
    args = parser.parse_args()
    sky = skyline(args.media)
    offset = skyline(args.media, east_m=20)
    rows, traces = [], {}
    for num in range(12205, 12209):
        path = args.media / f"images/flight/1024/AS15-90-{num}.jpg"
        data = path.read_bytes()
        image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        result = fit(image, sky, True, traces.setdefault(num, []))
        rows.append(dict(id=path.stem, sha256=hashlib.sha256(data).hexdigest(), **result,
                         east20=fit(image, offset, True)))
        if num == 12207:
            rows[-1]["alternate_left"] = fit(image, sky, True, holdout=-.25)
    with (CAT / "video/web.tsv").open(encoding="utf8") as f:
        clip, = [r for r in csv.DictReader(f, delimiter="\t") if r["id"] == "eva2-genesis"]
    video = args.video or args.media / "video/eva2-genesis.mp4"
    digest(video, clip["sha256"])
    capture = cv2.VideoCapture(str(video), cv2.CAP_FFMPEG)
    rate = ((float(clip["out_s"])-float(clip["in_s"])) /
            (float(clip["get_end_s"])-float(clip["get_start_s"])))
    if abs(capture.get(cv2.CAP_PROP_FPS)-60000/1001) > .001:
        raise ValueError("Check video cadence")
    try:
        for second in (82, 485, 500, 515, *range(520, 542, 2), 550, 565, 580, 590, 595, 600, 605):
            index = round(second * 60000/1001)
            capture.set(cv2.CAP_PROP_POS_FRAMES, index)
            ok, frame = capture.read()
            if not ok or abs(capture.get(cv2.CAP_PROP_POS_MSEC)-index*1001/60) > 1:
                raise ValueError(f"Check video seek at {second}")
            pts = index*1001/60000
            get = float(clip["get_start_s"]) + (pts-float(clip["web_offset_s"]))/rate
            rows.append(dict(target_s=second, frame=index, pts_s=round(pts, 6),
                             get_s=round(get, 3), **fit(frame, sky, False, traces.setdefault(second, []))))
            if second in (530, 550, 565, 595):
                rows[-1]["alternate_level42"] = fit(frame, sky, False, tv_level=42)
    finally:
        capture.release()
    args.out.mkdir(exist_ok=True, parents=True)
    report = dict(clip=clip["id"], sha256=clip["sha256"], rows=rows)
    (args.out / "fits.json").write_text(json.dumps(report, indent=2)+"\n",
                                        encoding="utf8", newline="\n")
    plot(args.out / "skyline.svg", sky, traces)
    print(f"{len(rows)} trials in {args.out}")


if __name__ == "__main__":
    main()
