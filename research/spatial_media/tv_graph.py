"""Match distributed fixed details across a parking session, including returns across cuts."""

import gzip
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
from tv_network import ROWS, D
from tv_scan import OUT

IDS = {r["id"]: i for i, r in enumerate(ROWS)}


def baseline():
    b = gzip.decompress((OUT / "tv_baseline.json.gz").read_bytes())
    if (
        hashlib.sha256(b).hexdigest()
        != "042231c794de080b1d03a1aa88a3e41e8480d94bbd05aa845400c85634ee5ea0"
    ):
        raise ValueError("Review the TV baseline before transferring controls")
    assert ROWS == [
        json.loads(line)["clip"]
        for line in (OUT / "tv_trials.jsonl").read_bytes().splitlines()
    ]
    return json.loads(b)


def sessions():
    return [s for s in baseline() if not s.get("moving")]


def dataset(s):
    for shot in s["shots"]:
        i = IDS[shot["id"]]
        r = ROWS[i]
        with np.load(D / f"{i}.npz") as d:
            times = r["start"] + np.arange(len(d["tracks"])) / (4 * r["rate"])
            a, b = np.searchsorted(times, [shot["start"], shot["end"]])
            yield i, a, b, shot, d


def sift_matches(a, b):
    x, f = a
    y, g = b
    dist, idx = cv2.batchDistance(f, g, cv2.CV_32F, normType=cv2.NORM_L2, K=2)
    good = (dist[:, 0] < 0.78 * dist[:, 1]) & (dist[:, 0] < 0.46)
    if good.sum() < 7:
        return
    j, h = np.unique(idx[good, 0], return_index=True)
    x, y = x[good][h], y[j]
    if len(x) < 7:
        return
    m, k = cv2.estimateAffinePartial2D(x, y, ransacReprojThreshold=5, maxIters=200)
    if m is None or k.sum() < 7 or k.mean() < 0.43:
        return
    use = k[:, 0] > 0
    x, y = x[use], y[use]
    span = np.minimum(np.ptp(x, 0), np.ptp(y, 0))
    if min(span) < 55 or max(span) < 126:
        return
    if abs(np.arctan2(m[1, 0], m[0, 0])) > 0.23:
        return
    if not 0.37 < np.linalg.norm(m[:, 0]) < 2.7:
        return
    return np.c_[x, y]


def search(site):
    s = sessions()[site]
    keys = []
    feats = []
    matcher = cv2.FlannBasedMatcher({"algorithm": 1, "trees": 3}, {"checks": 25})
    cv2.setRNGSeed(354)
    for i, a, b, shot, d in dataset(s):
        xy, desc = d["xy"], d["desc"].astype("f4")
        desc = np.sqrt(desc / desc.sum(1, keepdims=True).clip(1))
        for t, l, n in zip(*np.unique(xy[:, 0], return_index=True, return_counts=True)):
            if n >= 8 and a <= t < b:
                keys.append((i, int(t)))
                feats.append((xy[l : l + n, 1:], desc[l : l + n]))
    if not keys:
        return
    matcher.add([f for _, f in feats])
    matcher.train()
    seen = set()
    pairs = []
    matches = []
    for j, (i, t) in enumerate(keys):
        # Rank returns and other shots independently from nearby neighbours.
        votes = np.bincount(
            [
                m.imgIdx
                for ns in matcher.knnMatch(feats[j][1], k=7)
                for m in ns
                if m.distance < 0.4
            ],
            minlength=len(keys),
        )
        rank = sorted(np.flatnonzero(votes >= 5), key=lambda k: -votes[k])
        near = [k for k in range(max(j - 3, 0), j) if keys[k][0] == i]
        far = [k for k in rank if keys[k][0] == i and abs(k - j) > 3][:4]
        other = [k for k in rank if keys[k][0] != i][:4]
        for k in near + far + other:
            if (k, j) in seen:
                continue
            seen.add((j, k))
            p = sift_matches(feats[j], feats[k])
            if p is None:
                continue
            pairs.append([i, t, *keys[k], len(p)])
            matches.append(p)
    np.savez(
        D / f"ties{site}.npz",
        pairs=np.array(pairs, int).reshape(-1, 5),
        xy=np.vstack(matches) if matches else [],
    )
    print(site, s["name"], len(keys), len(pairs), flush=True)


if __name__ == "__main__":
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(search, range(3, len(sessions()))))
