"""Test unresolved pictures against nearby projected views at the same scale."""

import json

import numpy as np
from tv_scan import OUT, ROOT, WORK


def stationary(frames, known):
    # Reject sky, suits, blank margins and tiles with little interior contrast.
    # Compare spatial detail after removing each tile's mean brightness.
    x = frames[:, 12:108, 16:144].reshape(-1, 6, 16, 8, 16).transpose(0, 1, 3, 2, 4)
    x = x.reshape(len(frames), 48, 256).astype("f4")
    ok = (x.max(2) < 190) & (x.std(2) > 4.5)
    x -= x.mean(2, keepdims=True)
    x /= np.linalg.norm(x, axis=2, keepdims=True).clip(1)
    x[~ok] = 0
    keys = np.flatnonzero(known)
    if not len(keys):
        return []
    i = np.flatnonzero(~known)
    idx = np.searchsorted(keys, i)
    pairs = []
    for k in [-1, 0]:
        j = keys[(idx + k).clip(0, len(keys) - 1)]
        use = (
            (idx + k >= 0)
            & (idx + k < len(keys))
            & (abs(i - j) < 480)
            & (ok[i].sum(1) >= 8)
        )
        a, b = i[use], j[use]
        for start in range(0, len(a), 64):
            u, v = a[start : start + 64], b[start : start + 64]
            scores = np.einsum("ijk,ijk->ij", x[u], x[v])
            hits = scores > 0.85
            for h in np.flatnonzero(hits.sum(1) >= 8):
                cols = np.flatnonzero(hits[h])
                if (
                    np.ptp(cols % 8) >= 4
                    and np.ptp(cols // 8) >= 2
                    and len(set(cols // 8)) >= 3
                ):
                    pairs.append(
                        [
                            int(u[h]),
                            int(v[h]),
                            len(cols),
                            round(float(np.median(scores[h, cols])), 3),
                        ]
                    )
    return pairs


def survey():
    index = json.loads(
        (ROOT.parent / "airt2/public/15/indexes/surfaceTv.json").read_bytes()
    )
    clips = {r["id"]: r for r in json.loads((WORK / "clips.json").read_bytes())}
    results = {}
    for s in index:
        for shot in s["shots"]:
            if not shot["runs"] or s["start"] < 435900:
                continue
            name = shot["id"]
            r = clips[name]
            with np.load(WORK / (name + ".npz")) as data:
                frames = data["frames"]
            known = np.zeros(len(frames), bool)
            for run in shot["runs"]:
                i = round((run["start"] - r["start"]) * r["rate"] * 4)
                known[i : i + len(run["poses"])] = True
            if known.all():
                continue
            result = stationary(frames, known)
            results[name] = result
            if result:
                print(name, len(result), flush=True)
    (OUT / "tv_static.json").write_bytes(
        (json.dumps(results, indent=None, separators=(",", ":")) + "\n").encode()
    )
    print("Total", sum(len(x) for x in results.values()))


if __name__ == "__main__":
    survey()
