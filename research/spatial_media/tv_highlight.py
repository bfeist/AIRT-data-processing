"""Allow bright foreground only for screening broad, repeated ridge fits."""

import json

import numpy as np
from scipy.ndimage import median_filter
from tv_contrast import models
from tv_fit import clean
from tv_graph import IDS, OUT, D, sessions
from tv_mount import search


def extract(i):
    im = median_filter(
        np.load(D / f"{i}.npy", "r")[::4, 12:209, 16:304:2], (1, 3, 3)
    ).astype(float)
    edges = []
    for cut in [82, 126, 168]:
        y = (im > cut).argmax(1)
        e = np.where((y > 6) & (y < 192), 2 * y + 24, -1)
        e[abs(e - median_filter(e, (1, 9))) > 5] = -1
        edges.append(clean(e))
    return np.stack(edges, axis=1)


if __name__ == "__main__":
    fits = {}
    for j, s in enumerate(sessions()):
        if j < 3:
            continue
        for shot in s["shots"]:
            i = IDS[shot["id"]]
            f = search(j, models[j], extract(i))
            fits[i] = np.round(f, 4).tolist()
            if f:
                print(i, len(f), flush=True)
    (OUT / "tv_highlight.json").write_bytes(
        (json.dumps(fits, separators=(",", ":")) + "\n").encode()
    )
