"""EVA 1 first rover sweeps. Quarter-file-second measurements, 640-wide display."""

import json

import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d
from station7 import angles
from tv_export import basis
from tv_fit import residual, sky
from tv_graph import OUT, ROWS, D

# Measured pan stops and reversals. 13/120 and 296 show the same southern
# slope, 85 and 325 the same shadow. Rack stripe moves left another 15
# thumbnail pixels at 592-596. The matching bars recur in 14 and 16.
# Each cut has its own initial condition. 15 matches the ridge in 16/437.
PAN = {
    13: [
        (0, 241.7),
        (89, 241.7),
        (120, 219.6),
        (190, 167.1),
        (195, 165.9),
        (222, 164.8),
        (296, 220.0),
        (325, 241.7),
        (390, 291.1),
        (420, 312.9),
        (440, 329),
        (470, 350.7),
        (475, 352.9),
        (487, 352.9),
        (490, 353.65),
        (560, 353.65),
        (565, 354.1),
        (591, 354.1),
        (596, 355.8),
        (655, 355.8),
    ],
    14: [(0, 355.8), (159, 355.8)],
    15: [(0, 322.4), (95, 322.4)],
    16: [
        (0, 355.8),
        (392, 355.8),
        (437, 322.3),
        (463, 302),
        (479, 312.4),
        (497, 312.4),
        (513, 326),
        (551, 355.8),
        (609, 355.8),
        (642, 331.3),
        (659, 331.3),
        (692, 306),
        (707, 306),
        (719, 297.7),
    ],
}
# The elevations relative to a tilted pan axis show discrete tilt commands.
TILT = {
    13: [
        (0, 4.7),
        (342, 4.7),
        (346, 1.25),
        (361, 1.25),
        (366, -1.45),
        (460, -1.45),
        (464, 1.7),
        (655, 1.85),
    ],
    14: [(0, 1.85), (159, 1.85)],
    15: [(0, 1.4), (95, 1.4)],
    16: [
        (0, 1.85),
        (391, 1.85),
        (405, 1.4),
        (511, 1.4),
        (517, -1.0),
        (609, -1.0),
        (628, -1.25),
        (719, -1.25),
    ],
}
# (cut, sample, yaw, roll) read from individual wide-angle ridge fits
# with free roll. Only use these for the common mount, never for the
# independent test of a particular sample's elevation correction.
SLOPES = [
    (13, 120, 219.73, 0.83),
    (13, 125, 216, 1.45),
    (13, 130, 212.43, 1.8),
    (13, 315, 234.23, -1.25),
    (13, 325, 239, -2.38),
    (13, 335, 247.51, -2.91),
    (13, 340, 251, -3.25),
    (13, 350, 259.7, -3.72),
    (13, 360, 266, -4.58),
    (13, 370, 277.9, -4.91),
    (13, 380, 283.56, -5.46),
    (13, 390, 291.17, -5.36),
    (13, 400, 298.65, -5.57),
    (13, 410, 305.79, -5.73),
    (13, 420, 312.76, -5.78),
    (13, 430, 321, -5.47),
    (13, 440, 329, -5.49),
    (13, 450, 336, -5.05),
    (13, 456, 340.6, -4.78),
    (13, 460, 343.6, -4.6),
    (13, 466, 348.1, -4.23),
    (13, 471, 351, -4.24),
    (16, 180, 356, -4.1),
]
bearings, rolls = np.array(SLOPES).T[2:]
AXIS = np.linalg.lstsq(basis(bearings), rolls, rcond=None)[0].round(2)
# Completely disrupted fields or fragments shorter than five samples.
LOSS = [(271, 279), (299, 305), (328, 331)]
FOCAL = 879.0


def samples(i):
    return np.load(D / f"{i}.npy", "r")


def sectors(i, t):
    # Exclude the lander, moving suits, and low contrast activity from
    # training. These frames can receive only a mechanical estimate.
    if i == 13:
        return ((t <= 130) | ((t >= 285) & (t <= 471))) & ~((t >= 328) & (t <= 336))
    if i == 15:
        return t < 86
    if i == 16:
        return (t >= 120) & ((t <= 527) | (t >= 548))
    return np.zeros_like(t, dtype=bool)


def solve(i):
    a = samples(i)
    t = np.arange(len(a))
    assert len(a) == PAN[i][-1][0] + 1 and ROWS[i]["id"].startswith("d2t3c1")
    yaw = np.interp(t, *zip(*PAN[i]))
    tilt = np.interp(t, *zip(*TILT[i]))
    model = np.c_[
        yaw, tilt + basis(yaw - 90) @ AXIS, basis(yaw) @ AXIS, np.full(len(t), FOCAL)
    ]
    mask = sectors(i, t)
    valid = np.ones(len(a), bool)
    if i == 13:
        for start, end in LOSS:
            valid[start:end] = False
    x = np.arange(12, 303, 2)
    # The western ridge is very bright. North of the rover, exposure
    # changes by >100 luma levels while the rack stays in place.
    im = np.array([cv2.medianBlur(frame, 5)[:, x] for frame in a], dtype=float)
    threshold = (
        np.median(im[:, 24:55], axis=(1, 2)) + np.median(im[:, 150:215], axis=(1, 2))
    ) / 2
    if i in (13, 15):
        threshold[:] = 130
    row = np.argmax(im[:, 11:] > threshold[:, None, None], axis=1) + 11
    hi, lo = (np.take_along_axis(im, (row - k)[:, None], axis=1)[:, 0] for k in (0, 1))
    y = 239 - 2 * (row - (hi - threshold[:, None]) / (hi - lo).clip(1))
    good = (row > 26) & (row < 216) & mask[:, None] & valid[:, None]
    train = good & (np.arange(len(x)) % 4 != 1)
    test = good & ~train

    # The across-column median rejects passing suits. Only adjust elevation
    # within half a degree of the measured pan-axis model. Hold out every
    # fifth sample from this update, as well as interleaved test columns.
    def error(p):
        return residual(p.T[:, :, None], 2 * x - 319, y, sky(3))

    def median(r, m):
        return np.array([np.median(z[k]) if k.any() else 99.0 for z, k in zip(r, m)])

    e = error(model)
    delta = median(e, train)
    use = (
        (abs(delta) < 8)
        & (train.sum(1) > 58)
        & (t % 5 != 0)
        & (median(abs(e - delta[:, None]), train) < 3)
    )
    p = model.copy()
    p[:, 1] -= np.degrees(np.where(use, delta, 0) / FOCAL)
    p = gaussian_filter1d(p, 0.94, axis=0, mode="nearest")
    err = abs(error(p))
    cost = (np.minimum(err, 12) * train).sum(1) / train.sum(1).clip(1)
    check = median(err, test)
    ridge = (cost < 3) & (train.sum(1) > 57) & (test.sum(1) >= 16) & (check < 3)
    flag = np.where(valid, np.where(ridge, 1, 2), 0)
    held = (t % 5 == 0) & mask & valid & (test.sum(1) >= 16)
    print(
        i,
        np.bincount(flag, minlength=3),
        held.sum(),
        np.percentile(check[held], [50, 95]) if held.any() else None,
        np.abs(np.diff(p, axis=0)).max(0),
    )
    return np.c_[p, flag, train.sum(1), cost, test.sum(1), check, held].round(5)


def compare(p, i, t, j, k, rect):
    # Match a patch independently, then compare the two inferred rays.
    x, y, w, h = rect
    template = samples(i)[t, y : y + h, x : x + w]
    score = cv2.matchTemplate(samples(j)[k], template, cv2.TM_CCOEFF_NORMED)
    _, ncc, _, (u, v) = cv2.minMaxLoc(score)

    def ray(i, t, x, y):
        return np.array(angles(p[i][t, :4], 2 * x + w - 319, 239 - 2 * y - h))

    diff = np.radians(ray(i, t, x, y) - ray(j, k, u, v)) * FOCAL
    return [i, t, j, k, *rect, u, v, round(ncc, 4), *diff.round(2)]


def rack():
    # Keep all trials, including occlusion and chance hits. Check both
    # coordinates. A bright sleeve can also correlate with one bar.
    rows = []
    for i, lo, hi in [(13, 470, 656), (14, 0, 160), (16, 0, 392)]:
        for t in range(lo, hi):
            im = samples(i)[t]
            r = im[:, 12:40].mean(axis=1)
            edge = int(np.argmax(r[95:119] - r[90:114]) + 93)
            for w, h in [(20, 48), (29, 54)]:
                patch = samples(13)[630, 145 : 145 + h, 262 : 262 + w]
                m = cv2.matchTemplate(im[125:224, 210:310], patch, cv2.TM_CCOEFF_NORMED)
                _, ncc, _, (x, y) = cv2.minMaxLoc(m)
                rows.append([i, t, w, x - 52, y - 20, round(ncc, 4), edge])
    return rows


def main():
    p = {i: solve(i) for i in PAN}
    checks = [
        compare(p, 13, t, 13, k, (45, 60, 221, 169))
        for t, k in [
            (85, 325),
            (104, 313),
            (120, 298),
            (127, 289),
            (145, 270),
            (150, 266),
            (155, 262),
            (160, 257),
            (165, 250),
            (170, 246),
            (175, 240),
            (180, 234),
            (185, 231),
            (190, 225),
            (195, 224),
        ]
    ]
    for i, t, j, k, rect in [
        (13, 630, 14, 120, (265, 146, 40, 27)),
        (14, 120, 16, 100, (265, 146, 40, 27)),
        (13, 478, 16, 210, (261, 139, 40, 80)),
        (15, 40, 16, 437, (34, 112, 208, 99)),
        (13, 432, 16, 670, (40, 65, 192, 96)),
    ]:
        checks.append(compare(p, i, t, j, k, rect))
    for t, k in [
        (141, 274),
        (148, 267),
        (157, 258),
        (167, 248),
        (173, 242),
        (182, 233),
    ]:
        checks.append(compare(p, 13, t, 13, k, (72, 85, 154, 113)))
    # 274 is an isolated return in the interference, retained as a trial.
    # The final five independent pairs are checks only.
    print(np.array(checks)[-5:, [1, 3, 10, 11, 12]])
    record = {
        "rack_columns": "cut sample width dx dy ncc left_edge_y",
        "rack": rack(),
        "columns": "az pitch roll focal flag train_n clipped_mae test_n test_median held",
        "frames": {i: z.tolist() for i, z in p.items()},
        "check_columns": "cut sample other_cut other_sample x y width height other_x other_y ncc dx_px dy_px",
        "checks": checks,
    }
    (OUT / "tv_falcon.json").write_bytes(
        (json.dumps(record, separators=(",", ":")) + "\n").encode()
    )


if __name__ == "__main__":
    main()
