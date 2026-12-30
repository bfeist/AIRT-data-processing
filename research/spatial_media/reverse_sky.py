"""Profile one shared TV position per hold with nuisance attitude and zoom per view."""

import json

import cv2
import numpy as np
from scipy.spatial.transform import Rotation
from station7 import angles
from tv_contrast import contours, models
from tv_fit import X, clean, residual
from tv_gaps import IDS, OUT, ROWS, TARGET, WORK, D, codes, table
from tv_sites import positions, profile_at

# Two ladder sessions share the original site number. Skip ladder and tripod.
sessions = [s for s in json.loads(TARGET.read_bytes()) if not s.get("moving")][1:]
assert [s["name"] for s in sessions] == [r[2] for r in positions()]


def grid(site):
    s = sessions[site]
    center = np.array([s["x"], s["z"], s.get("height", 1.6)])
    yield np.zeros(3), profile_at(tuple(center))
    for k, steps in enumerate([[1, 5, 20], [1, 5, 20], [0.3, 0.6]]):
        for size in steps:
            for d in [-size, size]:
                delta = np.eye(3)[k] * d
                yield delta, profile_at(tuple((center + delta).round(3)))
    if site == 8:
        for dz in [-5, 5]:
            for dh in [-0.6, 0.6]:
                delta = np.array([0.0, dz, dh])
                yield delta, profile_at(tuple((center + delta).round(3)))
        yield (
            (np.array([913.879, 4526.253, 0.735]) - center).round(3),
            profile_at((913.879, 4526.253, 0.735)),
        )


def views(s, site):
    # Take one image per 8 degree bin and cut. Choose by continuity alone.
    chosen = {}
    for shot in s["shots"]:
        i = IDS[shot["id"]]
        with np.load(WORK / (shot["id"] + ".npz")) as data:
            assert data["sha256"].item() == ROWS[i]["sha256"]
            e = clean(data["edges"])
            if site in (3, 12, 13):
                frames = data["frames"]
                use = np.flatnonzero(codes(shot, len(e))[:, 4] == 1)
                if len(use):
                    extra = contours(frames[use])
                    e[use, 1] = extra[np.arange(len(use)), (extra > 0).sum(2).argmax(1)]
        p = codes(shot, len(e))
        for k in np.flatnonzero(p[:, 4] == 1):
            key = i, int(p[k, 0] % 360 // 8)
            a = e[k, 1]
            n = (a > 0).sum()
            if n >= 85 and (key not in chosen or n > chosen[key][0]):
                chosen[key] = n, i, k, p[k, :4], a
    return list(chosen.values())


def refit(p0, e, sky):
    # Vectorized damped IRLS, pose prior in degrees and focal pixels.
    def err(q):
        return residual(q.T[:, :, None], X, 239 - e, sky)

    p = p0.copy()
    reg = np.array([1.0, 1.0, 1.0, 0.0004]) * np.ones_like(p)
    reg[p[:, 3] < 900, 3] = 0.05
    train = (e > 0) & (np.arange(len(X)) % 4 != 1)
    for k in range(10):
        r = err(p)
        h = np.array([0.03, 0.02, 0.02, 1.5])
        j = np.stack([(err(p + d) - r) / t for d, t in zip(np.diag(h), h)], 2)
        w = train / (1 + (r / (8 if k < 4 else 3)) ** 2)
        lhs = j.transpose(0, 2, 1) * w[:, None, :]
        step = np.linalg.solve(
            lhs @ j + reg[:, :, None] * np.eye(4),
            lhs @ r[:, :, None] + (reg * (p - p0))[:, :, None],
        )
        p -= step[:, :, 0].clip([-1, -1, -2, -100], [1, 1, 2, 100])
        p[:, 3] = p[:, 3].clip(864, 5300)
    return p, err(p), train


def run():
    trials, samples, tiles, limits = [], [], [], []
    for site in range(3, 17):
        s = sessions[site]
        v = views(s, site)
        a = np.concatenate(
            [np.array(r["poses"]) for sh in s["shots"] for r in sh["runs"]]
        )
        for flag in (1, 2):
            yaw, tilt = np.radians(a[a[:, 4] <= flag, :2].T)
            # Rotate into the small-angle staff frame fitted to the roll sinusoid.
            directions = np.column_stack(
                [np.sin(yaw) * np.cos(tilt), np.sin(tilt), -np.cos(yaw) * np.cos(tilt)]
            )
            south, east = models[site]
            flat = Rotation.from_rotvec(np.radians([south, 0, -east])).apply(directions)
            yaw = np.degrees(np.arctan2(flat[:, 0], -flat[:, 2]))
            gap = np.min(abs((yaw[:, None] - np.arange(360)) % 360 - 180), axis=0)
            runs = np.split(
                np.flatnonzero(gap >= 10),
                np.flatnonzero(np.diff(np.flatnonzero(gap >= 10)) > 1) + 1,
            )
            spans = ",".join(f"{r[0]}-{r[-1]}" for r in runs if len(r))
            limits.append(
                [
                    site,
                    s["name"],
                    *positions()[site][-2:],
                    s["x"],
                    s["z"],
                    s.get("height", 1.6),
                    flag,
                    len(yaw),
                    len(v),
                    sum(gap >= 10),
                    sum(gap >= 7),
                    spans or "-",
                ]
            )
        if not v:
            print(site, "No broad edges")
            continue
        p = np.stack([x[3] for x in v])
        e = np.stack([x[4] for x in v])
        folds = np.arange(len(v)) % 3 == 2
        start = len(trials)
        for delta, sky in grid(site):
            q, r, train = refit(p, e, sky)
            test = (e > 0) & ~train
            if not delta.any():
                base_r = r
                first = sky
            a, _ = angles(p.T[:, :, None], X, 239 - e)
            diff = np.interp(a, np.arange(1440) / 4, sky - first, period=360)
            fixed = -np.radians(diff) * p[:, 3, None]

            def score(mask, r=r):
                return np.minimum(abs(r[mask]), 12).mean() if mask.any() else -1

            trials.append(
                [
                    site,
                    s["name"],
                    len(v),
                    *delta,
                    *np.round(
                        [
                            score(train & ~folds[:, None]),
                            score(test & folds[:, None]),
                            score(test),
                            np.percentile(abs(diff[e > 0]), 95),
                            np.percentile(abs(fixed[e > 0]), 95),
                            np.percentile(abs((r - base_r)[test]), 95),
                            np.max(abs(diff[e > 0])),
                        ],
                        6,
                    ),
                ]
            )
            for j, (n, i, k, _, _) in enumerate(v):
                samples.append(
                    [
                        site,
                        i,
                        k,
                        int(folds[j]),
                        n,
                        *delta,
                        *q[j].round(5),
                        *np.round(
                            [
                                np.median(abs(r[j, test[j]])),
                                np.percentile(abs(fixed[j, e[j] > 0]), 95),
                            ],
                            4,
                        ),
                    ]
                )
            if (site == 8 and delta[1] == 5 and delta[2] == 0) or (
                site != 8 and delta[0] == 20
            ):
                j = np.abs(fixed * test).max(1).argmax()
                _, i, k, _, _ = v[j]
                frame = np.load(D / f"{i}.npy", "r")[k]
                im = cv2.cvtColor(cv2.resize(frame, (640, 480)), cv2.COLOR_GRAY2BGR)
                for idx in np.flatnonzero(e[j] > 0):
                    for shift, color in [
                        (base_r[j, idx], (255, 255, 0)),
                        (r[j, idx], (0, 130, 255)),
                        (0, (0, 255, 0)),
                    ]:
                        cv2.circle(
                            im, (X[idx] + 319, round(e[j, idx] + shift)), 1, color, -1
                        )
                shift = "5 S" if site == 8 else "20 E"
                cv2.putText(
                    im,
                    f"{site} {s['name']}  {i}/{k}  {shift}",
                    (12, 456),
                    0,
                    0.85,
                    (255, 255, 255),
                    2,
                )
                tiles.append(cv2.resize(im, (400, 300)))
        print(
            site,
            len(v),
            np.round(min(trials[start:], key=lambda a: a[6])[3:8], 4),
            flush=True,
        )
    table(
        "reverse_sky",
        "site name views dx dz dh train_px reserve_px all_test_px fixed_p95_deg fixed_p95_px refit_change_p95_px max_deg",
        trials,
    )
    table(
        "reverse_views",
        "site cut sample reserve columns dx dz dh yaw pitch roll focal median_test_px fixed_p95_px",
        samples,
    )
    table(
        "reverse_stations",
        "site name original_x original_z tv_x tv_z height max_flag poses views nominal_count relaxed_count headings",
        limits,
    )
    if len(tiles) % 2:
        tiles.append(tiles[0] * 0)
    cv2.imwrite(
        str(OUT / "reverse_sky.jpg"),
        np.vstack([np.hstack(tiles[i : i + 2]) for i in range(0, len(tiles), 2)]),
    )


if __name__ == "__main__":
    run()
