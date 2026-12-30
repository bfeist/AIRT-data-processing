"""Second pass over all rover holds, using their independent pan-axis estimates."""

import json

import numpy as np
from scipy.ndimage import median_filter
from tv_export import basis, mount, wrap
from tv_fit import SITES, WORK, F, X, clean, residual, sky


def limb(frames):
    v = median_filter(frames[:, 5:103, 8:152], size=(1, 3, 3))
    black = np.percentile(v[:, :4], 35, axis=(1, 2))
    rows = (v > black[:, None, None] + 14).argmax(1)
    samples = np.arange(len(v))[:, None]
    bright = np.maximum.reduce(
        [
            v[samples, (rows + i).clip(0, len(v[0]) - 1), np.arange(len(X))]
            for i in (0, 3, 6)
        ]
    )
    return clean(
        np.where(
            (rows >= 2) & (bright < 184) & (black[:, None] < 108), rows * 4 + 20, -1
        )
    )


def search(site, model, edges):
    # Score a bank of projected ridge lines, varying only the vertical
    # intercept per image. Exact rays are checked after the coarse search.
    a, f = np.meshgrid(np.arange(0, 360, 0.5), F)
    a, f = a.ravel(), f.ravel()
    roll = basis(a) @ model
    train = np.arange(len(X)) % 4 != 1
    x = X[train]
    predicted = np.zeros((len(a), len(x)))
    seed = np.array([a, np.zeros(len(a)), roll, f])[:, :, None]
    for _ in range(3):
        predicted -= residual(seed, x, predicted, sky(site))
    t = predicted.astype("f4").T.copy()
    observations = []
    for start in range(0, len(edges), 64):
        batch = edges[start : start + 64]
        e = batch[:, :, train].reshape(-1, len(x))
        used = (e > 0).astype("f4")
        n = used.sum(1, keepdims=True).clip(1)
        y = (239 - e).astype("f4") * used
        # Exclude large excursions above or below the typical central height.
        means = y.sum(1, keepdims=True) / n
        used[abs(y - means) > 130] = 0
        n = used.sum(1, keepdims=True).clip(1)
        y *= used
        offset = (used @ t - y.sum(1, keepdims=True)) / n
        mse = (
            used @ (t * t) - 2 * y @ t + (y * y).sum(1, keepdims=True)
        ) / n - offset**2
        scores = np.sqrt(np.maximum(0, mse)) + 0.65 * np.log(f / 879)
        scores[n[:, 0] < 46] = 999
        best = scores.argmin(1)
        for j in range(len(batch)):
            begin = j * len(batch[j])
            choice = min(
                range(begin, begin + len(batch[j])), key=lambda i: scores[i, best[i]]
            )
            i = best[choice]
            cost = scores[choice, i]
            if cost > 6:
                continue
            gap = scores[choice, abs(wrap(a - a[i])) > 10].min() - cost
            if gap < 0.55:
                continue
            observations.append(
                (
                    start + j,
                    choice - begin,
                    a[i],
                    np.degrees(offset[choice, i] / f[i]),
                    roll[i],
                    f[i],
                    cost,
                    gap,
                )
            )
    if not observations:
        return []
    obs = np.array(observations)
    e = edges[obs[:, 0].astype(int), obs[:, 1].astype(int)]
    p = obs[:, 2:6].copy()
    for _ in range(5):
        err = residual(p.T[:, :, None], X, 239 - e, sky(site))
        j = np.stack(
            [
                (residual((p + d).T[:, :, None], X, 239 - e, sky(site)) - err) / 0.04
                for d in np.eye(4)[:2] * 0.04
            ],
            axis=2,
        )
        w = train * (e > 0) / (1 + (err / 3) ** 2)
        lhs = j.transpose(0, 2, 1) * w[:, None, :]
        p[:, :2] -= np.linalg.solve(lhs @ j + np.eye(2), lhs @ err[:, :, None])[
            :, :, 0
        ].clip(-0.55, 0.55)
    err = abs(residual(p.T[:, :, None], X, 239 - e, sky(site)))
    rows = []
    for o, q, edge, dist in zip(obs, p, e, err):
        vals = dist[(edge > 0) & ~train]
        if len(vals) < 13:
            continue
        rows.append(
            [
                o[0] * 4,
                site,
                *q,
                np.mean(np.minimum(dist[(edge > 0) & train], 12)),
                *np.percentile(vals, [50, 80]),
                o[-1],
            ]
        )
    return rows


if __name__ == "__main__":
    rows = json.loads((WORK / "clips.json").read_bytes())
    fits = np.vstack(
        [
            np.array(json.loads((WORK / (r["id"] + ".fit.json")).read_bytes())).reshape(
                -1, 10
            )
            for r in rows
        ]
    )
    for row in rows:
        file = WORK / (row["id"] + ".mount.json")
        for i, (a, b, *_) in enumerate(SITES):
            if not a <= row["start"] < b or i < 3:
                continue
            model = mount(fits[fits[:, 1] == i])
            if model is None:
                continue
            with np.load(WORK / (row["id"] + ".npz")) as data:
                frames = data["frames"][::4]
                edges = np.concatenate(
                    [clean(data["edges"][::4]), limb(frames)[:, None, :]], axis=1
                )
            result = search(i, model, edges)
            file.write_bytes(json.dumps(np.round(result, 4).tolist()).encode())
            print(row["id"], len(result), flush=True)
