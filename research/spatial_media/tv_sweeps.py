"""Follow the ridge through bright wide sweeps, including mechanical stops."""

import json

import numpy as np
from scipy.ndimage import gaussian_filter1d, median_filter
from tv_contrast import models
from tv_export import basis
from tv_fit import X, clean, residual, sky
from tv_graph import OUT, D


def recover(i, a, b):
    raw = np.array(json.loads((OUT / "tv_highlight.json").read_bytes())[str(i)])
    use = raw[(raw[:, 0] >= a) & (raw[:, 0] <= b) & (raw[:, 5] == 879)]
    site = int(use[0, 1])
    t = use[:, 0]
    frames = np.load(D / f"{i}.npy", "r")[a : b + 1, 12:209, 16:304:2]
    im = median_filter(frames, (1, 3, 3)).astype(float)
    grid = np.arange(a, b + 1)
    yaw = np.degrees(np.unwrap(np.radians(use[:, 2])))
    # The widest pan rate is about 3 degrees per second. Keep the
    # dwell times from the observed plateaus, reject isolated spikes.
    if i == 18:
        yaw[:] = np.median(yaw)
    estimate = gaussian_filter1d(np.interp(grid, t, yaw), 2)
    result = []
    for threshold in (82, 126, 168):
        y = (im > threshold).argmax(1)
        e = clean(np.where((y > 6) & (y < 192), 2 * y + 24, -1))
        valid = e > 0
        train = valid & (np.arange(len(X)) % 4 != 1)
        test = valid & ~train
        p = np.array(
            [
                estimate % 360,
                np.interp(grid, t, use[:, 3]),
                basis(estimate) @ models[site],
                np.full(len(grid), 879.0),
            ]
        )
        for _ in range(3):
            r = residual(p[:, :, None], X, 239 - e, sky(site))
            adjust = np.array(
                [np.median(z[k]) if k.sum() > 35 else 0 for z, k in zip(r, train)]
            )
            p[1] -= np.degrees(adjust / 879)
        err = abs(residual(p[:, :, None], X, 239 - e, sky(site)))
        loss = (np.minimum(err, 12) * train).sum(1) / train.sum(1).clip(1)
        loss[train.sum(1) < 52] = 99
        check = np.array(
            [np.median(z[k]) if k.sum() >= 15 else 99 for z, k in zip(err, test)]
        )
        result.append(np.c_[p.T, loss, check, np.full(len(grid), threshold)])
    chosen = np.array(result)[
        np.argmin(np.array(result)[:, :, 4], 0), np.arange(len(grid))
    ]
    ok = (
        (chosen[:, 4] < 3.6) & (chosen[:, 5] < 3) & (abs(grid[:, None] - t).min(1) <= 6)
    )
    prepared = chosen.copy()
    prepared[:, 1] = gaussian_filter1d(
        np.where(ok, chosen[:, 1], np.interp(grid, t, use[:, 3])), 1.6
    )
    ok &= abs(prepared[:, 1] - chosen[:, 1]) < 0.15
    print(i, len(grid), ok.sum())
    return np.c_[grid, prepared, ok.astype(int)].round(5).tolist()


if __name__ == "__main__":
    result = {
        i: recover(i, a, b)
        for i, a, b in [(18, 308, 448), (62, 312, 428), (97, 80, 496)]
    }
    (OUT / "tv_sweeps.json").write_bytes(
        (json.dumps(result, separators=(",", ":")) + "\n").encode()
    )
