"""Ridge candidates from local black reference with occluder rejection."""

import json

import numpy as np
from scipy.ndimage import median_filter
from tv_export import mount
from tv_fit import SITES, clean
from tv_graph import IDS, sessions
from tv_mount import search
from tv_scan import OUT, WORK

fits = np.vstack(
    [
        np.asarray(json.loads(line)["fits"]).reshape(-1, 10)
        for line in (OUT / "tv_trials.jsonl").read_bytes().splitlines()
    ]
)
models = [mount(fits[fits[:, 1] == k]) for k in range(len(SITES))]


def contours(frames):
    im = median_filter(frames[:, 5:111, 8:152], (1, 3, 3)).astype(float)
    # Local background for a rising black pedestal near the raster edge.
    black = np.median(im[:, 1:5], axis=1)
    rows = []
    for step in [8, 19, 32]:
        y = (im > black[:, None, :] + step).argmax(1)

        def sample(d, y=y):
            return np.take_along_axis(im, (y[:, None, :] + d).clip(0, 105), axis=1)[
                :, 0
            ]

        ok = (
            (y >= 5)
            & (y < 98)
            & (black < 98)
            & (sample(3) < 185)
            & (sample(6) < 186)
            & (sample(4) - sample(-4) > step * 0.75)
        )
        e = np.where(ok, 4 * y + 20, -1)
        # Retain connected, gently changing fragments only.
        smooth = median_filter(e, (1, 9))
        e[abs(e - smooth) > 6] = -1
        rows.append(clean(e))
    return np.stack(rows, axis=1)


if __name__ == "__main__":
    results = {}
    for site, s in enumerate(sessions()):
        model = models[site]
        if site < 3 or model is None:
            continue
        print(site, s["name"], model, flush=True)
        for shot in s["shots"]:
            i = IDS[shot["id"]]
            with np.load(WORK / (shot["id"] + ".npz")) as d:
                frames = d["frames"][::4]
            fits = search(site, model, contours(frames))
            results[i] = np.round(fits, 4).tolist()
    (OUT / "tv_contrast.json").write_bytes(
        (json.dumps(results, separators=(",", ":")) + "\n").encode()
    )
