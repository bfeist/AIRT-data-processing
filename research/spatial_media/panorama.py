"""Measure Station 7 scan grids, image overlaps and test camera directions."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import least_squares

from station7 import CAT, MEDIA, ROOT, angles, h, residual, skyline

FRAMES = range(12201, 12223)
GRID = np.mgrid[-2:3, -2:3].reshape(2, -1)[::-1].T.copy()  # right, down in 10 mm
DESIGN = np.column_stack((GRID, np.ones(len(GRID))))


def cross_peak(tile, length):
    """Require a dark line on both sides of the intersection along both axes."""
    def bars(a):
        # Subtract a wider local background and sum each half-arm separately.
        d = cv2.blur(a, (1, 15)) - cv2.blur(a, (1, 3))
        arm = cv2.blur(d, (length, 1))
        shift = length//2 + 3
        return np.minimum(np.roll(arm, shift, 1), np.roll(arm, -shift, 1))

    h, v = bars(tile), bars(tile.T).T
    score = np.minimum(h, v)
    r, c = np.unravel_index(score[100:-100, 100:-100].argmax(), score[100:-100, 100:-100].shape)
    r, c = r+100, c+100

    def peak(values):
        i = values.argmax()
        if i in (0, len(values)-1):
            return i-3
        a, b, d = values[i-1:i+2]
        return i-3 + .5*(d-a)/max(2*b-a-d, 1e-6)

    point = [c+peak(v[r, c-3:c+4]), r+peak(h[r-3:r+4, c])]
    return np.array(point), float(score[r, c])


def measure(gray, *, robust=False):
    if gray.shape != (4000, 4000):
        raise ValueError("Check 4175 scan edition")
    points, strength = [], []
    for x, y in GRID:
        u, v = 2000+750*x, 2000+750*y
        tile = gray[v-172:v+172, u-172:u+172].astype(np.float32)
        point, score = cross_peak(tile, 89 if x == y == 0 else 59)
        points.append(point + [u-172, v-172])
        strength.append(score)
    points, strength = np.array(points), np.array(strength)
    use = strength >= 9
    if robust:
        # A single strong rock or instrument edge can spoil the initial
        # least-squares transform. Start from a consensus of cross centres.
        affine, _ = cv2.estimateAffine2D(GRID.astype(float), points,
                                         ransacReprojThreshold=2.5)
        if affine is None:
            raise ValueError("Insufficient grid support")
        use = (strength >= 6) & (np.linalg.norm(DESIGN @ affine.T - points, axis=1) < 3)
    for limit in (8, 4, 2, 2, None):
        if use.sum() < 6 or np.linalg.matrix_rank(DESIGN[use]) != 3:
            raise ValueError("Insufficient grid support")
        affine = np.linalg.lstsq(DESIGN[use], points[use], rcond=None)[0]
        if limit is None:
            break
        distance = np.linalg.norm(DESIGN @ affine - points, axis=1)
        use = (strength >= 6) & (distance < limit)
    return affine, points, strength, use


def film(affine, pixels):
    """Return coordinates relative to centre cross, right/up in mm."""
    return (pixels-affine[2]) @ np.linalg.inv(affine[:2]) * [10, -10]


def features(gray, affine):
    image = cv2.resize(gray, (1600, 1600), interpolation=cv2.INTER_AREA)
    mask = np.zeros_like(image)
    mask[50:-55, 50:-50] = 255
    for i, (x, y) in enumerate(DESIGN @ affine):
        r = 80 if i == 12 else 49
        u, v = round(x*.4), round(y*.4)
        mask[v-r:v+r+1, u-r:u+r+1] = 0
    image = cv2.createCLAHE(3., (16, 16)).apply(image)
    keys, desc = cv2.SIFT_create(nfeatures=7000, contrastThreshold=.015).detectAndCompute(image, mask)
    pixels = (np.array([k.pt for k in keys])+.5)/.4-.5
    return film(affine, pixels), np.sqrt(desc/desc.sum(axis=1, keepdims=True))


def match(first, second):
    def best(a, b):
        pairs = cv2.BFMatcher().knnMatch(a, b, k=2)
        return {m.queryIdx: m.trainIdx for m, n in pairs if m.distance < .8*n.distance}

    ab, ba = best(first[1], second[1]), best(second[1], first[1])
    pairs = [(first[0][i], second[0][j]) for i, j in ab.items() if ba.get(j) == i]
    # SIFT can return multiple orientations at the same point.
    return np.unique(np.round(np.array(pairs).reshape(-1, 2, 2), 4), axis=0)


def rays(xy, focal):
    v = np.column_stack((xy, np.full(len(xy), focal)))
    return v/np.linalg.norm(v, axis=1, keepdims=True)


def rotation(a, b):
    """Row vectors. Find the proper rotation a @ R closest to b."""
    u, _, vh = np.linalg.svd(a.T @ b)
    u[:, -1] *= np.sign(np.linalg.det(u @ vh))
    return u @ vh


def contours(gray, affine):
    cols = np.arange(92, 3908, 8)
    smooth = cv2.medianBlur(gray, 11)
    rows = (smooth[:, cols] > 55).argmax(axis=0)
    level = film(affine, np.column_stack((cols, rows))[rows > 40])
    stripe = cv2.blur(smooth[:1650], (13, 1))[:, cols].astype(float)
    gradient = stripe[56:] - stripe[40:-16]
    step = np.column_stack((cols, gradient.argmax(axis=0)+48))
    return level, film(affine, step[gradient.max(axis=0) >= 25])


def search(xy, sky, f=61.):
    """Seed all bearings. Keep separated local alternatives at the same focal length."""
    x, y = xy.T
    az = np.arange(360)
    inverse = np.linalg.pinv(np.column_stack((np.ones_like(x), x/f)))
    seed = np.array([az, np.zeros(360), np.zeros(360), np.full(360, f)])
    for _ in range(3):
        seed[1:3] -= (residual(seed[:, :, None], x, y, sky) @ inverse.T).T
    scores = np.mean(abs(residual(seed[:, :, None], x, y, sky)), axis=1)
    trials = []
    for i in np.argsort(scores):
        if any(abs((i-p[0]+180) % 360-180) < 8 for _, p in trials):
            continue
        fit = least_squares(lambda p: residual([*p, f], x, y, sky), seed[:3, i],
                            bounds=(seed[:3, i]-[4, 10, 10], seed[:3, i]+[4, 10, 10]),
                            loss="soft_l1", f_scale=.03)
        if not fit.success:
            raise ValueError(fit.message)
        trials.append((fit.cost, fit.x))
        if len(trials) == 6:
            break
    return sorted(trials, key=lambda t: t[0])


def calibrate(edges, sky):
    trials = {}
    train = {}
    for i in (12204, 12205, 12206, 12208):
        train[i] = edges[i][abs(edges[i][:, 0]) >= 5]
        trials[i] = search(train[i], sky)
    start = np.r_[np.concatenate([v[0][1] for v in trials.values()]), 61.]

    def errors(t):
        return np.concatenate([residual([*p, t[-1]], *xy.T, sky)
                               for p, xy in zip(t[:-1].reshape(-1, 3), train.values())])

    fit = least_squares(errors, start, bounds=(start-3, start+3), loss="soft_l1", f_scale=.03)
    if not fit.success:
        raise ValueError(fit.message)
    poses = {i: np.r_[p, fit.x[-1]] for i, p in zip(train, fit.x[:-1].reshape(-1, 3))}
    return poses, trials


def world(pose, xy):
    az, el = np.radians(angles(pose, *xy.T))
    return np.column_stack((np.sin(az)*np.cos(el), np.sin(el), np.cos(az)*np.cos(el)))


def separation(a, b):
    return np.degrees(2*np.arcsin(np.clip(np.linalg.norm(a-b, axis=1)/2, 0, 1)))


def transfer(reference, matches):
    """Recover an orientation from upper-slope matches alone, with no target skyline."""
    focal = reference[3]
    a, b = matches.transpose(1, 0, 2)
    camera = rays(a, focal)
    target = world(reference, b)
    matrix = rotation(camera, target)
    yaw = np.arctan2(matrix[2, 0], matrix[2, 2])
    pitch = np.arcsin(matrix[2, 1])
    roll = np.arctan2(matrix[0, 1], matrix[1, 1])
    fit = least_squares(lambda p: (world([*p, focal], a)-target).ravel(),
                        np.degrees([yaw, pitch, roll]), loss="soft_l1", f_scale=.0004)
    if not fit.success:
        raise ValueError(fit.message)
    return np.r_[fit.x, focal]


def stats(values):
    return [len(values), *np.percentile(np.abs(values), [50, 95]).round(5).tolist()] if len(values) else [0]


def parallax(left, right, matches):
    """Fit a baseline direction on the middle ground and test lower matches."""
    a, b = matches.transpose(1, 0, 2)
    u, v = world(left, a), world(right, b)
    train = (a[:, 1] >= -12) & (a[:, 1] < 0)
    test = a[:, 1] < -12
    normals = np.cross(u, v)
    unit = normals[train]/np.maximum(np.linalg.norm(normals[train], axis=1, keepdims=True), 1e-12)
    _, _, vh = np.linalg.svd(unit, full_matrices=False)

    def errors(t):
        # Baseline and two rays must be coplanar. Point-to-epipolar-plane angle.
        plane = np.cross(t, u)
        return np.degrees(np.arcsin(np.clip((plane*v).sum(axis=1) /
                          np.maximum(np.linalg.norm(plane, axis=1), 1e-12), -1, 1)))

    def objective(t):
        return np.r_[errors(t)[train], 100*(np.linalg.norm(t)-1)]

    fit = min((least_squares(objective, seed, loss="soft_l1", f_scale=.025)
               for seed in [vh[-1], *np.eye(3)]), key=lambda trial: trial.cost)
    if not fit.success:
        raise ValueError(fit.message)
    t = fit.x/np.linalg.norm(fit.x)
    return dict(middle_fit=stats(errors(t)[train]), lower_epipolar=stats(errors(t)[test]),
                lower_rotation=stats(separation(u[test], v[test])), axis=t.round(6).tolist())


def tracks(ab, bc):
    """Join by feature in the middle scan. No test on the outer pair."""
    second = {tuple(v): w for v, w in bc}
    return np.array([(u, v, second[tuple(v)]) for u, v in ab if tuple(v) in second])


def triangulate(u, v, baseline, train):
    """Closest approach of two sightlines. Units of the first camera separation."""
    design = np.stack((u, -v), axis=-1)
    depths = np.linalg.pinv(design) @ baseline
    if np.median(depths[train]) < 0:
        depths, baseline = -depths, -baseline
    point = (depths[:, :1]*u + baseline + depths[:, 1:]*v)/2
    return point, baseline, depths


def triple(poses, motion, pairs, out):
    a, b, c = 12206, 12207, 12208
    xyz = tracks(pairs[a, b], pairs[b, c])
    train = ((xyz[:, :2, 1] >= -12) & (xyz[:, :2, 1] < 0)).all(axis=1)
    test = (xyz[:, :2, 1] < -12).all(axis=1)
    u, v, w = (world(poses[i], xy) for i, xy in zip((a, b, c), xyz.transpose(1, 0, 2)))
    point, base, depths = triangulate(u, v, np.array(motion[f"{a}-{b}"]["axis"]), train)
    axis = np.array(motion[f"{b}-{c}"]["axis"])
    design = np.stack((w, np.broadcast_to(axis, w.shape)), axis=-1)
    scales = (np.linalg.pinv(design) @ (point-base)[..., None])[:, 1, 0]
    ratio = np.median(scales[train])
    pred = point-base-ratio*axis
    pred /= np.linalg.norm(pred, axis=1, keepdims=True)
    err = separation(pred, w)
    direct = {tuple(m.ravel()) for m in pairs[a, c]}
    cycle = np.array([tuple(row[[0, 2]].ravel()) in direct for row in xyz])
    rotation_error = separation(u, w)
    data = np.column_stack((xyz.reshape(-1, 6), train, test, cycle, depths, rotation_error, err))
    with (out / "photo_tracks.tsv").open("w", encoding="utf8", newline="\n") as f:
        np.savetxt(f, data, delimiter="\t", comments="", fmt=["%.4f"]*6+["%d"]*3+["%.6f"]*4,
                   header="x06\ty06\tx07\ty07\tx08\ty08\tfit\ttest\tcycle\tdepth06\tdepth07\trotation_deg\tprediction_deg")
    return dict(cycles=int(cycle.sum()), cycle_lower_deg=stats(err[test & cycle]), total=len(xyz),
                ratio=round(ratio, 6), middle_deg=stats(err[train]),
                lower_deg=stats(err[test]), positive=int((depths[test] > 0).all(axis=1).sum()),
                lower_rotation=stats(rotation_error[test]))


def overlap(matches, focal):
    """Screen adjacent pairs for distributed epipolar support, without chaining poses."""
    result = dict(matches=len(matches))
    if len(matches) < 8:
        return dict(**result, status="too few matches")
    a, b = matches.transpose(1, 0, 2)/focal
    _, mask = cv2.findEssentialMat(a, b, np.eye(3), method=cv2.RANSAC,
                                  prob=.999, threshold=.0005)
    if mask is None or not mask.any():
        return dict(**result, status="no consensus")
    inliers = matches[mask.ravel() != 0]
    span = np.ptp(np.percentile(inliers, [10, 90], axis=0), axis=0)
    status = "candidate" if len(inliers) >= 12 and span.min() >= 4 else "weak or clustered"
    return dict(**result, status=status, inliers=len(inliers), spans_mm=span.round(3).tolist())


def lm_bearing():
    with (CAT / "surface/rover.tsv").open() as f:
        rover, = [p for p in csv.DictReader(f, delimiter="\t") if p["eva"] == "2" and p["id"] == "1260"]
    lon, lat = np.radians([float(rover["longitude_e"]), float(rover["latitude_n"])])
    x, y = np.radians(h.read(CAT / "surface/map.json")["originLonLat"])
    return np.degrees(np.arctan2(np.sin(x-lon)*np.cos(y),
                      np.cos(lat)*np.sin(y)-np.sin(lat)*np.cos(y)*np.cos(x-lon))) % 360


def candidates(trials):
    return [[round(cost, 6), *p.round(5).tolist()] for cost, p in trials]


def screen(xy, sky, focal):
    train = abs(xy[:, 0]) >= 5
    row = dict(columns=len(xy), central=int((~train).sum()))
    if train.sum() < 120 or (~train).sum() < 40:
        return dict(**row, status="insufficient edge")
    trials = search(xy[train], sky, focal)
    p = [*trials[0][1], focal]
    return dict(**row, status="trial only", alternatives=candidates(trials),
                central_deg=stats(residual(p, *xy[~train].T, sky)),
                outer_deg=stats(residual(p, *xy[train].T, sky)))


def solve(levels, gradients, pairs, sky):
    poses, trials = calibrate(levels, sky)
    reference = poses[12208]
    results = {}
    for i in (12207, 12209):
        m = pairs[i, 12208] if i == 12207 else pairs[12208, i][:, ::-1]
        # Use mountain texture away from the reference contour. Do not consult
        # the target contour or the earlier 1024 px fit when selecting matches.
        use = (m[:, 0, 1] > 5) & (residual(reference, *m[:, 1].T, sky) < -2)
        if use.sum() < 12 or np.ptp(m[use, 0], axis=0).min() < 4:
            raise ValueError(f"Recheck mountain overlap for {i}")
        poses[i] = transfer(reference, m[use])
        results[i] = dict(source=12208, upper_matches=int(use.sum()),
                          level_deg=stats(residual(poses[i], *levels[i].T, sky)),
                          gradient_deg=stats(residual(poses[i], *gradients[i].T, sky)))
    for i, tests in trials.items():
        part = abs(levels[i][:, 0]) < 5
        err = residual(poses[i], *levels[i].T, sky)
        results[i] = dict(source="skyline", alternatives_61mm=candidates(tests),
                          outer_deg=stats(err[~part]), central_deg=stats(err[part]))
    for i, p in poses.items():
        results[i]["pose"] = p.round(6).tolist()
    motion = {f"{i}-{j}": parallax(poses[i], poses[j], m) for (i, j), m in pairs.items()
              if i in poses and j in poses}
    return poses, results, motion


def plot(path, poses, levels, gradients, top, sky):
    """Show both detectors at the same pose, including the off-ridge responses."""
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1040 500" '
        'font-family="Segoe UI, sans-serif" font-size="14" fill="#183246">',
        '<title>Station 7 skyline checks from surface matches to 12208</title>',
        '<rect width="1040" height="500" fill="#f6f8f9"/>',
        '<text x="30" y="40" font-size="23" font-weight="600">Station 7  /  Predicting the ridge from mountain texture</text>',
        '<text x="30" y="77">Elevation (°)</text>',
    ]
    for x, color, label in [(193, "#798a96", "Terrain"), (337, "#006c72", "Brightness threshold"),
                            (568, "#cb551c", "Vertical gradient"), (784, "#8054b2", "Top of scan")]:
        svg.append(f'<path d="M{x} 72h20" stroke="{color}" stroke-width="4"/>'
                   f'<text x="{x+30}" y="77">{label}</text>')
    for i, left, start, label in [(12207, 68, 4, "12207  ·  Summit above the frame"),
                                  (12209, 566, 28, "12209  ·  Glare above the ridge")]:
        svg.append(f'<text x="{left}" y="119" font-size="17" font-weight="600">{label}</text>')
        for tick in (-5, 0, 5, 10, 15):
            y = 316-11*tick
            svg.append(f'<path d="M{left} {y}h450" stroke="#d6dfe4"/>'
                       f'<text x="{left-11}" y="{y+5}" text-anchor="end">{tick}</text>')
        for tick in range(10, 80, 10):
            if start <= tick <= start+45:
                x = left+(tick-start)*10
                svg.append(f'<text x="{x}" y="425" text-anchor="middle">{tick}°</text>')
        az = np.arange(start, start+45.01, .25)
        for bearing, el, color, width in [
                (az, np.interp(az, h.AZIMUTH, sky), "#798a96", 6),
                (*angles(poses[i], *top[i].T), "#8054b2", 1.6)]:
            pts = " ".join(f"{left+10*(a-start):.1f},{316-11*b:.1f}" for a, b in zip(bearing, el))
            svg.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="{width}"/>')
        for xy, color, r in [(levels[i], "#006c72", 2), (gradients[i], "#cb551c", 1.45)]:
            az, el = angles(poses[i], *xy.T)
            points = "".join(f"M{left+10*(a-start):.1f} {316-11*b:.1f}h.01" for a, b in zip(az, el))
            svg.append(f'<path d="{points}" stroke="{color}" stroke-width="{2*r}" stroke-linecap="round"/>')
    svg.extend(['<text x="520" y="472" text-anchor="middle">Bearing clockwise from true north (°)</text>', '</svg>'])
    path.write_text("\n".join(svg)+"\n", encoding="utf8", newline="\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--media", type=Path, default=MEDIA)
    parser.add_argument("--out", type=Path, default=ROOT / ".local/spatial/panorama")
    args = parser.parse_args()
    cv2.setNumThreads(6)
    sky = skyline(args.media)
    measure_lm = {12204: [3551, 1461], 12205: [2534, 1185], 12206: [1090, 1376]}
    grids, levels, gradients, keys, marks = {}, {}, {}, {}, {}
    top = {}
    for i in FRAMES:
        data = (args.media / f"images/flight/4175/AS15-90-{i}.jpg").read_bytes()
        gray = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)
        affine, points, strength, use = measure(gray)
        errors = np.linalg.norm(DESIGN @ affine - points, axis=1)
        grids[i] = dict(sha256=hashlib.sha256(data).hexdigest(), affine=affine.round(6).tolist(),
                        fit_px=stats(errors[use]),
                        peaks=np.column_stack((points, strength, use)).round(3).tolist())
        levels[i], gradients[i] = contours(gray, affine)
        if i in (12207, 12209):
            top[i] = film(affine, np.column_stack((np.linspace(92, 3900, 100), np.zeros(100))))
        keys[i] = features(gray, affine)
        if i in measure_lm:
            marks[i] = film(affine, measure_lm[i])
    order = list(zip(FRAMES, [*FRAMES[1:], FRAMES[0]]))
    pairs = {(i, j): match(keys[i], keys[j]) for i, j in [*order, (12206, 12208)]}
    poses, results, motion = solve(levels, gradients, pairs, sky)
    focal = poses[12208][-1]
    baseline = lm_bearing()
    for i, point in marks.items():
        az, el = angles(poses[i], *point)
        results[i]["lm"] = dict(pixel=measure_lm[i], az=round(az, 5), el=round(el, 5),
                                delta_deg=round(az-baseline, 5))
    args.out.mkdir(exist_ok=True, parents=True)
    plot(args.out / "photo_skyline.svg", poses, levels, gradients, top, sky)
    report = dict(three_view=triple(poses, motion, pairs, args.out),
                  opencv=cv2.__version__, lm_from_rover_deg=round(baseline, 6),
                  directions=results, motion=motion,
                  overlaps={f"{i}-{j}": overlap(pairs[i, j], focal) for i, j in order},
                  gradient_screen={i: screen(gradients[i], sky, focal) for i in FRAMES}, grids=grids)
    path = args.out / "panorama.json"
    path.write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False)+"\n",
                    encoding="utf8", newline="\n")
    print(f"{len(grids)} grids, {len(order)} adjacent pairs, {len(poses)} candidate directions in {path}")


if __name__ == "__main__":
    main()
