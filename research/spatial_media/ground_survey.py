"""Transfer camera attitude using common ground, including stereo steps."""

import json
from collections import defaultdict

import cv2
import numpy as np
from fit_survey import CACHE, FOCAL
from hatch_survey import pose
from panorama import rays, rotation, separation, world


def matrix(p):
    xy = np.array([[0.0, 0.0], [15.0, 0.0], [0.0, 15.0]])
    return rotation(rays(xy, p[3]), world(p, xy))


def relation(m, f):
    """m goes reference -> new scan. Hold back every fourth correspondence."""
    if len(m) < 14:
        return
    m = np.asarray(m)
    train = np.arange(len(m)) % 4 != 1
    x, y = m.transpose(1, 0, 2)
    h, good = cv2.findHomography(x[train], y[train], cv2.RANSAC, 0.22)
    if h is None or good.sum() < 10:
        return
    use = train.copy()
    use[train] = good.ravel() > 0
    a, b = rays(x, f), rays(y, f)
    tol = 0.045 if f == 500 else 0.22
    r = rotation(a[use], b[use])
    error = separation(a @ r, b)
    keep = train & (error < tol)
    if keep.sum() >= 10:
        r = rotation(a[keep], b[keep])
        error = separation(a @ r, b)
        keep = train & (error < tol)
        if (
            np.sum(~train & (error < tol)) >= 3
            and np.median(error[~train]) < tol
            and min(np.ptp(x[keep], axis=0)) > 2
            and keep.sum() >= 0.55 * train.sum()
        ):
            return dict(r=r, error=error, use=keep, train=train, ground=False)
    if f == 500 or use.sum() < 18 or min(np.ptp(x[use], axis=0)) < 9:
        return
    # Sideways steps cause parallax. Test the plane on withheld points
    # before using its normal and the camera's known up direction.
    projected = cv2.perspectiveTransform(x[None], h)[0]
    error = separation(rays(projected, f), b)
    if np.sum(~train & (error < 0.27)) < 6 or np.median(error[~train]) > 0.22:
        return
    _, rotations, shifts, normals = cv2.decomposeHomographyMat(h, np.diag([f, f, 1.0]))
    candidates = [
        (mat.T, n.ravel(), v.ravel())
        for mat, n, v in zip(rotations, normals, shifts)
        if np.min(a[use] @ n) > 0 and np.linalg.norm(v) < 1.4
    ]
    if candidates:
        return dict(candidates=candidates, error=error, use=use, train=train, ground=True)


def edges(lens):
    graph = defaultdict(dict)
    for filename in ("ridge_ties", "ties", "tele_ties", "strip_ties"):
        for line in (CACHE.parent / (filename + ".jsonl")).read_text().splitlines():
            a, b, m = json.loads(line)
            if len(m) < 14 or a not in lens or b not in lens or lens[a] != lens[b]:
                continue
            f = 500 if int(lens[a]) == 500 else FOCAL
            for k, ref, points in [(b, a, m), (a, b, np.asarray(m)[:, ::-1])]:
                if ref in graph[k]:
                    continue
                if link := relation(points, f):
                    test = link.pop("error")[~link.pop("train")]
                    link.update(
                        inliers=int(link.pop("use").sum()),
                        held=len(test),
                        median=round(float(np.median(test)), 6),
                    )
                    graph[k][ref] = link
    return graph


def apply(link, ref):
    base = matrix(ref)
    if link["ground"]:
        options = [
            (m, n @ base, v)
            for m, n, v in link["candidates"]
            if (n @ base)[1] < -0.93 and abs((v @ m.T @ base)[1]) < 0.27
        ]
        if len(options) != 1:
            return
        r, normal, shift = options[0]
    else:
        r = link["r"]
    result = pose(r.T @ base)
    result[3] = ref[3]
    return np.round(result, 6).tolist()


def sweep_step(reference, matches):
    """Solve rotation and translation separately for a moving observer."""
    if len(matches) < 35:
        return
    x, y = matches.transpose(1, 0, 2)
    train = np.arange(len(x)) % 4 != 1
    e, mask = cv2.findEssentialMat(x[train], y[train], FOCAL, (0, 0), threshold=0.045, prob=0.999)
    if e is None or e.shape != (3, 3):
        return
    count, r, _, mask = cv2.recoverPose(e, x[train], y[train], focal=FOCAL, pp=(0, 0), mask=mask)
    if count < 20 or np.trace(r) < 2.45:
        return
    a, b = rays(x[~train], FOCAL), rays(y[~train], FOCAL)
    lines = a @ e.T
    errors = np.degrees(
        np.arcsin(np.clip(np.abs((lines * b).sum(axis=1)) / np.linalg.norm(lines, axis=1), 0, 1))
    )
    if np.median(errors) > 0.12:
        return
    return dict(
        pose=np.round(pose(r @ matrix(reference)), 6).tolist(),
        inliers=count,
        held=len(errors),
        median=round(float(np.median(errors)), 6),
    )


def sweeps(chosen, trials, graph):
    links = {}
    for line in (CACHE.parent / "ridge_ties.jsonl").read_text().splitlines():
        a, b, m = json.loads(line)
        if len(m) >= 35:
            links[a, b] = np.asarray(m)
            links[b, a] = np.asarray(m)[:, ::-1]
    for start, end in [
        (11168, 11169),
        (11173, 11170),
        (11402, 11403),
        (11405, 11410),
        (11429, 11427),
        (11429, 11431),
        (11455, 11457),
        (11585, 11583),
        (11600, 11602),
    ]:
        ref = next(k for k in chosen if k[8:] == str(start))
        step = 1 if end > start else -1
        for n in range(start + step, end + step, step):
            key = ref[:8] + str(n)
            if (ref, key) not in links:
                continue
            sol = sweep_step(chosen[ref]["pose"], links[ref, key])
            if sol is None:
                continue
            chosen[key] = dict(basis="moving panorama", estimated=True, reference=ref, **sol)
            ref = key
    for n, anchor in [(11426, 11427), (11586, 11583), (11587, 11586), (11515, 11514), (12425, 12427)]:
        ref = next((k for k in chosen if k[8:] == str(anchor)), None)
        if ref is None:
            continue
        key = ref[:8] + str(n)
        if key in chosen or ref not in graph[key]:
            continue
        link = graph[key][ref]
        angle = apply(link, chosen[ref]["pose"])
        if angle:
            chosen[key] = dict(
                basis="ground plane" if link["ground"] else "ground overlap",
                reference=ref,
                estimated=True,
                pose=angle,
                **{k: link[k] for k in ("inliers", "held", "median")},
            )
