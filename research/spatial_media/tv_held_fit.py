"""Offline ridge trials at the EVA 1 return and the final EVA 3 rover point."""

import json

import numpy as np
from tv_fit import SITES, adaptive, candidates, clean, refine
from tv_held import CHAPTERS
from tv_scan import OUT, WORK


def review(path, site):
    frames = np.fromfile(path, np.uint8).reshape(-1, 120, 160)
    found = []
    for i, f in enumerate(frames):
        # Include rejected source windows. No match authorizes picture use or GET.
        if np.mean(f < 10) > 0.65 or np.std(f) < 8:
            continue
        v = f[5:104, 8:152]
        edges = [adaptive(f)]
        for threshold in (31, 43, 61):
            y = (v > threshold).argmax(0)
            edges.append(clean(np.where(y > 1, y * 4 + 20, -1)))
        seeds, samples = [], []
        for e in edges:
            if (e > 0).sum() < 75:
                continue
            poses = candidates(site, e)
            seeds.extend(poses)
            samples.extend([e] * len(poses))
        if seeds:
            result = refine(site, seeds, samples)
            if result is not None:
                found.append([i, *np.round(result, 4).tolist()])
    return {"chapter": path.stem, "point": SITES[site][-2:], "fits": found}


if __name__ == "__main__":
    base = len(SITES)
    SITES.extend(
        [
            (446457, 447823, "EVA 1 return", 4.393, -9.167),
            (603324, None, "Final rover point", 127.349, 21.344),
        ]
    )
    results = []
    for d, t, c in CHAPTERS:
        path = WORK / f"D{d}T{t}C{c:02}A1.gray"
        if not path.exists():
            continue
        result = review(path, base + int(d != 3))
        print(path.name, len(result["fits"]), flush=True)
        results.append(result)
    if len(results) == len(CHAPTERS):
        output = OUT / "tv_held_trials.jsonl"
    else:
        output = WORK / "held_preview.jsonl"
    output.write_bytes(
        b"".join(
            (json.dumps(row, separators=(",", ":")) + "\n").encode() for row in results
        )
    )
