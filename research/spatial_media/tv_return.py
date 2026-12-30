"""Refine the two wide Station 7 sweeps with off-grid picture constraints.

Run without options to reproduce from the retained rounded baseline and
station.mp4. The baseline contains only the two ranges from the 29 Dec
second-pass export. The exporter reads the resulting samples, without any
change to availability or to the direct skyline support test.
"""

import hashlib
import json

import cv2
import numpy as np
from scipy import sparse
from scipy.sparse.linalg import spsolve
from station7 import angles
from tv_fit import SITES, X, clean, residual, sky
from tv_scan import OUT, WORK
from tv_verify import FPS, PAIRS, START, STRIDE, compare

RESULT = OUT / "tv_return.json"


def apply_return(q, a):
    """Replace only yaw, pitch and roll, in place on the original run grid."""
    if a > 624 * 4 or a + len(q) <= 492 * 4:
        return
    record = json.loads(RESULT.read_bytes())
    for k, old, new in record["samples"]:
        i = k - a
        if 0 <= i < len(q):
            d = q[i, :4] - old
            d[0] = (d[0] + 180) % 360 - 180
            if np.max(abs(d)) > 0.0011:
                raise ValueError(f"Station 7 baseline changed at {k / 4}")
            q[i, :3] = new
            q[i, 0] %= 360


RANGES = [(492, 542), (583, 624)]
CORNERS = np.float32([[0, 0], [639, 0], [639, 479], [0, 479]])
FIRST = np.ceil(START * 2 * FPS) / (2 * FPS)


def transport(p, q, x):
    from check import project  # tv_verify adds the prototype directory

    return np.stack(project(*angles(p, x[:, 0] - 319.5, 239.5 - x[:, 1]), q), axis=-1)


def points(im):
    # Reject blemishes baked into the camera, high gain white dots, and
    # crescents of lens flare on the left as the sun enters the field.
    mask = np.zeros_like(im)
    mask[60:428, 65:576] = 1
    mask[150:265, 475:560] = 0
    mask[280:, :160] = 0
    mask[(im < 45) | (im > 160)] = 0
    filtered = im.astype(np.float32) - cv2.GaussianBlur(im, (31, 31), 6).astype(
        np.float32
    )
    return cv2.goodFeaturesToTrack(filtered, 65, 0.0001, 40, mask=mask, blockSize=13)[
        :, 0
    ]


def measure(a, b, p, q, xy):
    # Warp using the full pinhole transform, then search residual translation
    # independently per ground patch. Include a uniqueness and reverse check.
    h = cv2.getPerspectiveTransform(CORNERS, transport(p, q, CORNERS).astype("f"))
    warp = cv2.warpPerspective(
        b, h, (640, 480), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP
    )
    out = []
    for (i, j), (u, v) in zip(xy.astype(int), transport(p, q, xy)):
        if (
            not (70 < u < 563 and 65 < v < 412)
            or (v > 280 and u < 160)
            or (475 < u < 560 and 150 < v < 265)
        ):
            continue
        if np.hypot(i - u, j - v) < 20:
            continue
        target = a[j - 20 : j + 21, i - 20 : i + 21]
        if target.std() < 2.7:
            continue
        scores = cv2.matchTemplate(
            warp[j - 40 : j + 41, i - 40 : i + 41], target, cv2.TM_CCOEFF_NORMED
        )
        _, peak, _, (x, y) = cv2.minMaxLoc(scores)
        if peak < 0.54 or x in (0, 40) or y in (0, 40):
            continue
        dx, dy = x - 20, y - 20

        def sub(d):
            return (d[0] - d[2]) / (2 * (d[0] - 2 * d[1] + d[2]) - 1e-8)

        du, dv = sub(scores[y, x - 1 : x + 2]), sub(scores[y - 1 : y + 2, x])
        scores[max(0, y - 6) : y + 7, max(0, x - 6) : x + 7] = 0
        if peak - scores.max() < 0.045:
            continue
        inv = cv2.matchTemplate(
            a[j - 40 : j + 41, i - 40 : i + 41],
            warp[j + dy - 20 : j + dy + 21, i + dx - 20 : i + dx + 21],
            cv2.TM_CCOEFF_NORMED,
        )
        if np.linalg.norm(np.array(cv2.minMaxLoc(inv)[3]) - 20) > 2.5:
            continue
        out.append([i, j, i + dx + du, j + dy + dv, peak])
    if not out:
        return np.zeros((0, 5))
    out = np.array(out)
    out[:, 2:4] = transport(p, q, out[:, 2:4])
    return out


def gather(base):
    video = cv2.VideoCapture(str(WORK.parent / "station.mp4"))
    # Test frames are sampled on a 5-frame grid. Train strictly off-grid.
    ks = np.concatenate(
        [
            np.arange(
                round((a + 0.15 - FIRST) * FPS), round((b - 0.15 - FIRST) * FPS), 7
            )
            for a, b in RANGES
        ]
    )
    ks[ks % 5 == 0] += 1
    ts = FIRST + ks / FPS
    poses = interpolate(base, ts)
    imgs = []
    for k in range(ks[-1] + 1):
        if k != ks[len(imgs)]:
            video.grab()
            continue
        ok, img = video.read()
        assert ok
        imgs.append(
            cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (5, 5), 1.4)
        )
    video.release()
    data = []
    split = ts < 550
    for i, (t, img, p) in enumerate(zip(ts, imgs, poses)):
        other = np.where(split != split[i])[0]
        keys = set()
        for offset in [-10, -4, 0, 4, 10]:
            k = other[abs(poses[other, 0] - p[0] - offset).argmin()]
            if abs(poses[k, 0] - p[0]) < 14:
                keys.add(k)
        for step in [4, 10, 19]:
            if i + step < len(ts) and split[i] == split[i + step]:
                keys.add(i + step)
        xy = points(img)
        for k in sorted(keys):
            out = measure(img, imgs[k], p, poses[k], xy)
            data.extend([[t, ts[k], *row] for row in out])
    return np.array(data)


def interpolate(base, t):
    return np.array([np.interp(t, np.arange(len(base)) / 4, c) for c in base.T]).T


def ridge(base, active):
    p = base[active]
    n = len(p)
    site = next(i for i, s in enumerate(SITES) if s[2] == "Station 7")
    with np.load(WORK / "eva2-genesis.npz") as cache:
        edge = clean(cache["edges"][active])
    use = (edge > 0) & (np.arange(len(X)) % 4 != 1)
    y = 239 - edge
    err = abs(residual(p.T[:, :, None, None], X, y, sky(site)))
    score = np.sum(use * np.minimum(err, 12), axis=2) / np.maximum(1, use.sum(2))
    score[use.sum(2) < 57] = 99
    slot = np.arange(n), score.argmin(1)
    yy = y[slot]

    def objective(q):
        return residual(q.T[:, :, None], X, yy, sky(site))

    e = objective(p)
    j = np.stack([(objective(p + d) - e) / 0.01 for d in np.eye(4)[:3] * 0.01], axis=-1)
    w = (use[slot] & (score[slot] < 4)[:, None]) / (1 + (e / 2.5) ** 2)
    lhs = j.transpose(0, 2, 1) * w[:, None, :]
    return sparse.block_diag([sparse.csr_matrix(t) for t in lhs @ j], format="csr"), (
        lhs @ e[:, :, None]
    ).ravel()


def solve(base, data, smooth=1, prior=1, fscale=0.9, ridge_weight=0.25):
    active = np.concatenate([np.arange(a * 4, b * 4 + 1) for a, b in RANGES])
    n = len(active)
    # Linearize angular disagreements in equivalent centre pixels.
    jac = []
    rr = []
    m = len(data)
    for side in [0, 1]:
        ts = data[:, side]
        q = interpolate(base, ts)
        u, v = data[:, 2 + side * 2 : 4 + side * 2].T

        def rays(p, u=u, v=v):
            return np.radians(np.array(angles(p.T, u - 319.5, 239.5 - v)).T) * 879

        rays0 = rays(q)
        j = np.stack(
            [(rays(q + d) - rays0) / 0.001 for d in np.eye(4)[:3] * 0.001], axis=-1
        )
        left = np.searchsorted(active, np.floor(ts * 4))
        part = (ts * 4) % 1
        i = np.arange(m * 2).reshape(m, 2, 1)
        c = left[:, None, None] * 3 + np.arange(3)
        jac.append(
            sum(
                sparse.csr_matrix(
                    (
                        (j * w[:, None, None]).ravel(),
                        (
                            np.broadcast_to(i, j.shape).ravel(),
                            np.broadcast_to(c + delta, j.shape).ravel(),
                        ),
                    ),
                    shape=(m * 2, n * 3),
                )
                for w, delta in [(1 - part, 0), (part, 3)]
            )
        )
        rr.append(rays0)
    J = jac[0] - jac[1]
    e = (rr[0] - rr[1]).ravel()
    q = base[active, :3].copy()
    a = np.flatnonzero(np.diff(active, 2) == 0)
    D = sparse.kron(
        sparse.diags([1.0, -2.0, 1.0], [0, 1, 2], shape=(n - 2, n)).tocsr()[a],
        sparse.eye(3),
    ).tocsr()
    accel = D @ q.ravel()
    # Retain pan starts and stops. Stronger regularity on pitch and roll
    # during both continuous sweeps.
    s = smooth * np.tile([12.0, 35.0, 18.0], len(a))
    s[::3] /= np.maximum(1, abs(accel[::3]) / 0.13)
    w = np.tile([3.0, 9.0, 4.0], n) * prior
    w[np.repeat(np.isin(active, np.ravel(RANGES) * 4), 3)] = 500
    C = sparse.diags(w**2) + D.T @ sparse.diags(s**2) @ D
    z = D.T @ (accel * s**2)
    matrix, r = ridge(base, active)
    C += matrix * ridge_weight
    z += r * ridge_weight
    x = np.zeros(n * 3)
    for k in range(8):
        norm = np.linalg.norm((J @ x + e).reshape(-1, 2), axis=1)
        weights = (data[:, 6] ** 2) / (1 + (norm / (max(fscale * 2, 8 - k * 1.5))) ** 2)
        lhs = J.T @ sparse.diags(np.repeat(weights, 2))
        x = spsolve(lhs @ J + C, -lhs @ e - z)
    q = base.copy()
    q[active, :3] += x.reshape(-1, 3)
    return q, active, np.linalg.norm((J @ x + e).reshape(-1, 2), axis=1)


def index_base():
    samples = json.loads(RESULT.read_bytes())["samples"]
    base = np.zeros((max(row[0] for row in samples) + 1, 4))
    for k, old, _ in samples:
        base[k] = old
    return base


def records(base, q, ix):
    return [[int(i), base[i].round(3).tolist(), q[i, :3].round(3).tolist()] for i in ix]


def write(record):
    RESULT.write_bytes(
        (json.dumps(record, separators=(",", ":"), allow_nan=False) + "\n").encode()
    )


def held_pairs(base):
    # Every 6th source sample. Return 5 degrees either side of the first
    # bearing, alternating. Exclude every frame used by the old check.
    reserved = {round((s - START) * FPS / STRIDE) for pair in PAIRS for s in pair}

    def use(t):
        return round((t - START) * FPS / STRIDE) not in reserved

    keys = [k for k in np.arange(585, 617, 0.25) if use(k)]
    pairs = []
    for i, t in enumerate(np.arange(493.25, 542, 1.5)):
        assert use(t)
        other = min(
            keys,
            key=lambda k: abs(
                base[int(4 * k), 0] - base[int(4 * t), 0] - (-1) ** i * 5
            ),
        )
        keys.remove(other)
        pairs.append((float(t), float(other)))
    return pairs


def raster_trial(q, train, test):
    # A diagnostic residual model on the shared sensor. Test differential
    # anisotropic scale, radial and tangential terms. Never modify live pixels.
    def design(data):
        diff = []
        for side in range(2):
            x, y = (data[:, 2 + 2 * side : 4 + 2 * side] - [319.5, 239.5]).T / 300
            r = x * x + y * y
            zero = x * 0
            diff.append(
                np.stack(
                    [
                        np.stack([x, zero, x * r, 2 * x * y, r + 2 * x * x], axis=-1),
                        np.stack([zero, y, y * r, r + 2 * y * y, 2 * x * y], axis=-1),
                    ],
                    axis=1,
                )
            )
        return diff[0] - diff[1]

    def error(data):
        a, b = [interpolate(q, data[:, i]).T for i in (0, 1)]
        predicted = transport(a, b, data[:, 2:4])
        return predicted - data[:, 4:6]

    d = design(train)
    e = error(train)
    lhs = d.reshape(-1, 5)
    v = np.zeros(5)
    for _ in range(8):
        w = train[:, 6] ** 2 / (1 + (np.linalg.norm(e + d @ v, axis=1) / 3) ** 2)
        v = np.linalg.lstsq(
            lhs * np.repeat(w, 2)[:, None], -e.ravel() * np.repeat(w, 2), rcond=None
        )[0]
    return {
        "coefficients_px_per_300": v.round(4).tolist(),
        "train": statistics(e + d @ v),
        "test": statistics(error(test) + design(test) @ v),
    }


def statistics(errors):
    if len(errors) == 0:
        return [0, None, None]
    return [
        len(errors),
        *np.percentile(np.linalg.norm(errors, axis=1), [50, 95]).round(4).tolist(),
    ]


def verify(base, q):
    video = cv2.VideoCapture(str(WORK.parent / "station.mp4"))

    def time(s):
        return FIRST + round((s - START) * FPS / STRIDE) * STRIDE / FPS

    def frame(s):
        video.set(cv2.CAP_PROP_POS_FRAMES, round((s - START) * FPS / STRIDE) * STRIDE)
        ok, img = video.read()
        assert ok
        return cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (5, 5), 1)

    checks = {}
    overlays = []
    for name, pairs in [("legacy", PAIRS), ("unused", held_pairs(base))]:
        old, new, fixed, rows = [], [], [], []
        for a, b in pairs:
            first, second = frame(a), frame(b)
            t = np.array([time(a), time(b)])
            p0, p1 = interpolate(base, t)
            r0, r1 = interpolate(q, t)
            old_offsets = compare(first, second, p0, p1)
            new_offsets = compare(first, second, r0, r1)
            old.extend(old_offsets)
            new.extend(new_offsets)
            rows.append([a, b, old_offsets, new_offsets])
            # Freeze the matched points under the original projection.
            xy = points(first)
            m = measure(first, second, p0, p1, xy[xy[:, 1] > 270])
            if not len(m):
                continue
            before = transport(p0, p1, m[:, :2]) - m[:, 2:4]
            after = transport(r0, r1, m[:, :2]) - m[:, 2:4]
            fixed.extend(
                [[*t, *point, *u, *v] for point, u, v in zip(m, before, after)]
            )
            if a in {530, 533.5, 527.75}:
                overlays.append(overlay(first, second, m, before, after, a, b))
        fixed = np.array(fixed)
        hi = fixed[fixed[:, 6] >= 0.6]
        checks[name] = {
            "before": statistics(old),
            "after": statistics(new),
            "pairs": rows,
            "fixed_before": statistics(fixed[:, 7:9]),
            "fixed_after": statistics(fixed[:, 9:11]),
            "strong_before": statistics(hi[:, 7:9]),
            "strong_after": statistics(hi[:, 9:11]),
            "fixed": fixed.round(6).tolist(),
        }
    video.release()
    cv2.imwrite(
        str(OUT / "tv_return.jpg"), np.vstack(overlays), [cv2.IMWRITE_JPEG_QUALITY, 94]
    )
    return checks, fixed


def overlay(first, second, m, before, after, a, b):
    left, right = [cv2.cvtColor(im, cv2.COLOR_GRAY2BGR) for im in (first, second)]
    for point, old, new in zip(m, before, after):
        start = tuple(np.rint(point[2:4]).astype(int))
        for v, color in [(old, (0, 144, 255)), (new, (30, 240, 80))]:
            end = tuple(np.rint(point[2:4] + v * 3).astype(int))
            cv2.arrowedLine(right, start, end, color, 2, cv2.LINE_AA, tipLength=0.22)
        color = (255, 255, 255) if point[4] >= 0.6 else (255, 100, 200)
        cv2.circle(left, tuple(point[:2].astype(int)), 5, color, 1, cv2.LINE_AA)
        cv2.circle(right, start, 4, color, 1, cv2.LINE_AA)
    for im, label in [
        (left, f"File {a} s    Ground checks"),
        (right, f"{b} s    Original (orange)    Joint (green)    3x error"),
    ]:
        cv2.rectangle(im, (0, 0), (639, 34), (18, 18, 18), -1)
        cv2.putText(
            im,
            label,
            (15, 23),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.56,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )
    return np.hstack([left, right])


def burst(q):
    """Measure residual translations in two bands at the review frame rate."""
    video = cv2.VideoCapture(str(WORK.parent / "station.mp4"))

    def read():
        ok, img = video.read()
        assert ok
        return cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (9, 9), 2.0)

    rows = []
    for a, b in [(530, 595), (533.5, 590.5), (527.75, 596.75)]:
        k = round((a - START) * FPS / STRIDE) * STRIDE
        video.set(cv2.CAP_PROP_POS_FRAMES, k)
        image = read()
        p = interpolate(q, FIRST + k / FPS)
        mid = round((b - START) * FPS / STRIDE) * STRIDE
        video.set(cv2.CAP_PROP_POS_FRAMES, mid - 35)
        for j in range(mid - 35, mid + 36):
            target = read()
            t = FIRST + j / FPS
            y = interpolate(q, t)
            h = cv2.getPerspectiveTransform(
                CORNERS, transport(p, y, CORNERS).astype("f")
            )
            warp = cv2.warpPerspective(
                target, h, (640, 480), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP
            )
            row = [a, b, j - mid, t]
            for y1, y2 in [(68, 190), (265, 426)]:
                # Keep to columns visible throughout all three comparisons.
                score = cv2.matchTemplate(
                    warp[y1 - 40 : y2 + 40, 120:470],
                    image[y1:y2, 150:440],
                    cv2.TM_CCOEFF_NORMED,
                )
                _, peak, _, (dx, dy) = cv2.minMaxLoc(score)
                row.extend([dx - 30, dy - 40, peak])
            rows.append(row)
    video.release()
    return np.array(rows)


def main():
    cv2.setNumThreads(1)
    base = index_base()
    train = gather(base)
    q, ix, norm = solve(base, train, smooth=3)
    q = q.round(3)
    checks, test = verify(base, q)
    with (OUT / "tv_return_bands.tsv").open("wb") as f:
        np.savetxt(
            f,
            burst(q),
            delimiter="\t",
            comments="",
            header="first_request_s\treturn_request_s\tframe_delta\treturn_s\tupper_dx\tupper_dy\tupper_peak\tlower_dx\tlower_dy\tlower_peak",
            fmt=["%g", "%g", "%d", "%.6f", "%d", "%d", "%.5f", "%d", "%d", "%.5f"],
        )
    trials = []
    for f in [859, 869, 879, 889, 899]:
        alt = base.copy()
        alt[:, 3] = f
        _, _, err = solve(alt, train, smooth=3, ridge_weight=0.2)
        trials.append([f, *np.percentile(err, [50, 95]).round(4).tolist()])
    with (WORK.parent / "station.mp4").open("rb") as fp:
        sha = hashlib.file_digest(fp, "sha256").hexdigest()
    record = {
        "review_sha256": sha,
        "samples": records(base, q, ix),
        "checks": checks,
        "training_count": len(train),
        "wide_trials": trials,
        "raster": raster_trial(q, train, test),
    }
    for name, r in checks.items():
        print(name, {k: v for k, v in r.items() if k not in ("pairs", "fixed")})
    print(record["raster"], trials)
    # Retain every match, including points with near-zero robust weight.
    with (OUT / "tv_return.tsv").open("wb") as f:
        np.savetxt(
            f,
            np.c_[train, norm],
            delimiter="\t",
            comments="",
            header="first_s\tsecond_s\tx1\ty1\tx2\ty2\tpeak\tlinearized_error_px",
            fmt=["%.9f", "%.9f", "%d", "%d", "%.4f", "%.4f", "%.5f", "%.4f"],
        )
    write(record)


if __name__ == "__main__":
    main()
