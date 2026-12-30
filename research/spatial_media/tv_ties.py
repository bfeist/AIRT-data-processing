"""Check for returning TV views with no direct ridge. Only within a single hold."""

import json

import cv2
import numpy as np
from scipy.optimize import least_squares
from station7 import angles
from tv_scan import ROOT, WORK


def features(frame):
    im = cv2.resize(frame, (320, 240), interpolation=cv2.INTER_CUBIC)
    mask = cv2.dilate((im > 174).astype("uint8"), np.ones((15, 15), np.uint8))
    mask[:18] = mask[-16:] = mask[:, :20] = mask[:, -22:] = 1
    # Work in display pixels for angular transfer. Exclude bright suits.
    kp, desc = cv2.SIFT_create(nfeatures=180, contrastThreshold=0.009).detectAndCompute(
        im, 1 - mask
    )
    if desc is None or len(kp) < 10:
        return None
    pts = np.array([k.pt for k in kp]) * [2, -2] + [-319, 239]
    return pts, np.sqrt(desc / np.maximum(1, desc.sum(1, keepdims=True)))


def tie(q, pts, a, b):
    x, y = pts[a].T
    u, v = b.T
    az, el = angles(q, x, y)

    def delta(w):
        yaw, pitch = angles(w, u, v)
        return (
            np.radians(np.c_[(yaw - az + 180) % 360 - 180, pitch - el]).ravel() * w[3]
        )

    fit = least_squares(delta, q, loss="soft_l1", f_scale=3, max_nfev=18)
    p = fit.x
    error = np.linalg.norm(delta(p).reshape(-1, 2), axis=1)
    ok = error < 4
    if (
        ok.sum() >= 9
        and ok.mean() > 0.65
        and min(np.ptp(b[ok], axis=0)) > 85
        and max(np.ptp(b[ok], axis=0)) > 200
        and 830 < p[3] < 5400
        and abs(p[2] - q[2]) < 3
    ):
        return p, int(ok.sum()), float(np.median(error))


def search(session, clips):
    refs, targets = [], []
    for shot in session["shots"]:
        r = clips[shot["id"]]
        with np.load(WORK / (r["id"] + ".npz")) as data:
            frames = data["frames"]
        covered = np.zeros(len(frames), bool)
        for run in shot["runs"]:
            i = round((run["start"] - r["start"]) * r["rate"] * 4)
            covered[i : i + len(run["poses"])] = True
            for j, q in enumerate(run["poses"]):
                if j % 12 and j != len(run["poses"]) - 1:
                    continue
                f = features(frames[i + j])
                if f:
                    refs.append((r["id"], i + j, q[:4], *f))
        for i in np.flatnonzero(~covered)[::16]:
            f = features(frames[i])
            if f:
                targets.append((r["id"], int(i), *f))
    if not refs:
        return []
    index = cv2.FlannBasedMatcher({"algorithm": 1, "trees": 4}, {"checks": 60})
    index.add([r[-1] for r in refs])
    index.train()
    output = []
    for name, i, pts, desc in targets:
        pairs = index.knnMatch(desc, k=5)
        votes = np.bincount(
            [m.imgIdx for ns in pairs for m in ns if m.distance < 0.42],
            minlength=len(refs),
        )
        for k in np.argsort(-votes)[:4]:
            if votes[k] < 9:
                break
            ref, j, q, xy, d = refs[k]
            matches = [
                m
                for m, n in cv2.BFMatcher().knnMatch(desc, d, k=2)
                if m.distance < 0.76 * n.distance
            ]
            if len(matches) < 9:
                continue
            src = [m.trainIdx for m in matches]
            dst = pts[[m.queryIdx for m in matches]]
            if len(set(src)) < 9 or min(np.ptp(dst, axis=0)) < 85:
                continue
            result = tie(q, xy, src, dst)
            if result:
                p, n, err = result
                output.append([name, i, ref, j, n, round(err, 3), *p.round(4)])
                break
    return output


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--second", action="store_true")
    second = parser.parse_args().second
    cv2.setNumThreads(1)
    cv2.setRNGSeed(42)
    clips = {r["id"]: r for r in json.loads((WORK / "clips.json").read_bytes())}
    source = (
        ROOT.parent / "airt2/public/15/indexes/surfaceTv.json"
        if second
        else WORK / "first.json"
    )
    index = json.loads(source.read_bytes())
    results = []
    for s in index:
        if s.get("moving") or s["start"] < 435900:
            continue
        pairs = search(s, clips)
        print(s["name"], len(pairs), flush=True)
        results.extend(pairs)
    (WORK / ("second.json" if second else "ties.json")).write_bytes(
        json.dumps(results).encode()
    )
