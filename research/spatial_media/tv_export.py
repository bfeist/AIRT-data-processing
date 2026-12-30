"""Export only continuous A15 camera runs. A shot without a run stays original."""

import csv
import itertools
import json

import numpy as np
from scipy.ndimage import gaussian_filter1d, median_filter
from tv_fit import SITES, X, clean, residual, sky
from tv_scan import OUT, ROOT, WORK, clips


def wrap(angle):
    return (angle + 180) % 360 - 180


def basis(yaw):
    r = np.radians(yaw)
    return np.stack([np.sin(r), np.cos(r)], axis=-1)


def mount(rows):
    # A tilted pan axis gives approximately sinusoidal roll. Learn the two
    # coefficients independently at each parking position from wide views.
    r = rows[
        (rows[:, 6] < 2.6)
        & (rows[:, 7] < 2.6)
        & (rows[:, 8] < 5)
        & (rows[:, 9] > 0.55)
        & (rows[:, 5] < 945)
    ]
    if len(r) < 10:
        return None
    a = basis(r[:, 2])
    use = np.ones(len(a), bool)
    for i in range(5):
        if use.sum() < 8:
            return None
        d = np.linalg.lstsq(a[use], r[use, 4], rcond=None)[0]
        use = abs(a @ d - r[:, 4]) < max(1.5, 4 - i)
    return d


def anchors(rows, model):
    if model is None:
        return {}
    p = rows[
        (rows[:, 6] < 3.25)
        & (rows[:, 7] < 3)
        & (rows[:, 8] < 5.5)
        & (rows[:, 5] < 965)
        & (abs(basis(rows[:, 2]) @ model - rows[:, 4]) < 1.55)
    ]
    found = {}
    for row in p:
        # Require a coherent neighbour even at the edge of a shot. Ambiguous
        # ridges must be corroborated by a more distinctive fit nearby.
        dt = abs(p[:, 0] - row[0]) / 4
        close = (
            (dt <= 3)
            & (abs(wrap(p[:, 2] - row[2])) < 3.45 * dt + 0.8)
            & (abs(p[:, 3] - row[3]) < 3.6 * dt + 0.6)
        )
        if close.sum() >= 2 and np.any(close & (p[:, 9] > 0.48) & (p[:, 6] < 2.6)):
            found[int(row[0])] = np.r_[row[2:5], 879.0]
    return found


def supplement(name, refs, flow):
    # Independent constrained search. Admit only repeated, distinctive
    # solutions consistent with observed movement and nearby primary anchors.
    path = WORK / (name + ".mount.json")
    alt = np.array(json.loads(path.read_bytes())).reshape(-1, 10)
    good = alt[
        (alt[:, 6] < 2.8) & (alt[:, 7] < 2.8) & (alt[:, 8] < 5.0) & (alt[:, 9] > 0.75)
    ]
    for r in good:
        i = int(r[0])
        if i in refs:
            continue
        if any(
            abs(wrap(q[0] - r[2])) > abs(i - j) * 0.9 + 2
            or abs(np.log(q[3] / r[5])) > 0.15 + abs(i - j) * 0.06
            for j, q in refs.items()
            if abs(i - j) <= 24
        ):
            continue
        votes = 0
        for other in good[(abs(good[:, 0] - i) <= 12) & (good[:, 0] != i)]:
            j = int(other[0])
            motion = flow[min(i, j) + 1 : max(i, j) + 1]
            if np.mean(motion[:, 4] >= 8) < 0.7:
                continue
            dx, dy, z = np.sum(motion[:, :3], axis=0) * np.sign(j - i)
            d = np.radians(r[4])
            yaw = np.degrees((-dx * np.cos(d) - dy * np.sin(d)) / r[5])
            pitch = np.degrees((dy * np.cos(d) - dx * np.sin(d)) / r[5])
            if (
                abs(wrap(other[2] - r[2] - yaw)) < 1.4
                and abs(other[3] - r[3] - pitch) < 1.0
                and abs(np.log(other[5] / r[5]) - z) < 0.12
            ):
                votes += 1
        if votes >= 3 and (r[5] <= 1120 or r[9] > 1.5):
            refs[i] = r[2:6]


def drift(flow, model, refs):
    # LK translation in display pixels. Discard narrow tracks, gate zoom
    # on persistent scale change and suppress jitter on stationary shots.
    dx, dy, scale, rot, n, span = flow.astype(float).T
    good = (
        (n >= 8)
        & (span >= 155)
        & (abs(rot) < 2)
        & (abs(scale) < 0.15)
        & (np.hypot(dx, dy) < 100)
    )
    motion = np.c_[dx, dy, scale]
    motion[~good] = 0
    filt = median_filter(motion, size=(3, 1), mode="nearest")
    stable = abs(filt) < [2.2, 2.2, 0.009]
    motion = np.where(
        stable, 0, np.where(abs(filt - motion) > [5, 5, 0.025], filt, motion)
    )
    # Work outwards from the nearest accepted skyline control in each direction.
    length = len(flow)
    result = np.zeros((2, length, 4))
    costs = np.full((2, length), np.inf)
    for k, step in enumerate([1, -1]):
        cost = np.inf
        for i in range(length) if step > 0 else reversed(range(length)):
            if i in refs:
                q = refs[i]
                cost = 0
            elif cost < 1:
                j = max(i, i - step)
                a, b, c, f = q
                u, v, zoom = motion[j] * step
                u, v = np.degrees(np.array([-u, v]) / f)
                roll = np.radians(c)
                yaw = (u * np.cos(roll) - v * np.sin(roll)) / max(
                    0.8, np.cos(np.radians(b))
                )
                tilt = v * np.cos(roll) + u * np.sin(roll)
                # Nominal pan drive is about three degrees per second.
                yaw = np.clip(yaw, -0.87, 0.87)
                tilt = np.clip(tilt, -0.95, 0.95)
                angle = a + yaw
                z = np.clip(f * np.exp(zoom), 879, 5300)
                q = np.array(
                    [angle, b + tilt, c + (basis(angle) - basis(a)) @ model, z]
                )
                cost += (
                    1 / 540
                    + (not good[j]) * 0.12
                    + abs(yaw) / 65
                    + abs(tilt) / 28
                    + abs(zoom) / 2.5
                )
            if cost < 1:
                result[k, i] = q
                costs[k, i] = cost
    valid = costs.min(0) < 1
    p = result[costs.argmin(0), np.arange(length)]
    both = np.isfinite(costs).all(0)
    delta = result[1] - result[0]
    delta[:, 0] = wrap(delta[:, 0])
    agree = (abs(delta) < [4, 3, 2.5, 200]).all(1)
    valid[both & ~agree & (costs.min(0) > 0.015)] = False
    blend = both & agree
    p[blend] = (
        result[0, blend]
        + delta[blend]
        * (costs[0, blend] / np.maximum(0.001, costs[:, blend].sum(0)))[:, None]
    )
    return p, valid


def stretches(ok):
    starts, ends = np.where(np.diff(np.r_[False, ok, False]))[0].reshape(-1, 2).T
    return zip(starts, ends)


def pilot(p, valid, t, refs):
    # Preserve the reviewed pan pauses, zoom and glare exclusion. Use fresh
    # wide-angle fits to correct its two sweeps independently, never across glare.
    source = np.array(json.loads((OUT / "station7_track.json").read_bytes()))
    u = (t - 465.01455) * 30000 / 5005
    ix = np.arange(len(source))
    use = (u >= 0) & (u < len(source))
    track = np.array([np.interp(u, ix, col) for col in source[:, :4].T]).T
    for start, end in [(492, 542), (583, 625)]:
        region = (t >= start) & (t < end)
        keys = np.array(
            [
                i
                for i in sorted(refs)
                if region[i] and abs(wrap(refs[i][0] - track[i, 0])) < 1.5
            ],
            int,
        )
        if len(keys) < 3:
            continue
        bias = np.array([refs[i] for i in keys]) - track[keys]
        bias[:, 0] = wrap(bias[:, 0])
        for k in range(3):
            correction = np.interp(
                t[region], t[keys], gaussian_filter1d(bias[:, k], 1.4)
            )
            track[region, k] += correction * np.clip(
                np.minimum(t[region] - start, end - t[region]) / 2, 0, 1
            )
    p[use] = track[use]
    valid[use] = source[np.rint(u[use]).astype(int).clip(0, len(ix) - 1), 4] > 0


def compile_shot(r, site, fit, model, start, end, ties):
    with np.load(WORK / (r["id"] + ".npz")) as data:
        assert data["sha256"] == r["sha256"]
        edges, flow, t = clean(data["edges"]), data["flow"], data["times"]
    get = r["start"] + np.arange(len(t)) * 0.25 / r["rate"]
    inside = (get >= start) & (get < end)
    refs = anchors(fit, model)
    if model is not None:
        supplement(r["id"], refs, flow)
        for name, i, ref, j, n, err, *q in ties:
            if name != r["id"] or n < 12 or err > 2.2 or not inside[i]:
                continue
            if abs(q[2] - basis(q[0]) @ model) > 2.5:
                continue
            if any(
                abs(wrap(p[0] - q[0])) > abs(i - k) * 0.9 + 2
                for k, p in refs.items()
                if abs(i - k) <= 20
            ):
                continue
            refs.setdefault(i, np.array(q))
    p, valid = drift(flow, model, refs)
    if r["id"] == "eva2-genesis":
        pilot(p, valid, t, refs)
    if site in (1, 2):
        p[:] = [95.24, 6.51, 5.25, 879] if site == 1 else [67.68, 4.45, 7.05, 879]
        valid = inside.copy()
    valid &= inside
    # Do not animate between conflicting solutions. Open the gap on both
    # sides of an instantaneous change and drop sub-second fragments.
    delta = np.diff(p, axis=0)
    delta[:, 0] = wrap(delta[:, 0])
    jumps = np.flatnonzero(
        valid[1:]
        & valid[:-1]
        & (
            (abs(delta[:, :3]) > [1.9, 1.8, 1.5]).any(1)
            | (abs(delta[:, 3]) > p[1:, 3] * 0.15)
        )
    )
    valid[jumps] = False
    runs = []
    residuals = []
    direct = 0
    for a, b in stretches(valid):
        if b - a < 5:
            continue
        q = p[a:b].copy()
        q[:, 0] = np.degrees(np.unwrap(np.radians(q[:, 0])))
        q = gaussian_filter1d(q, 0.85, axis=0, mode="nearest")
        q[:, 0] %= 360
        edge = edges[a:b]
        err = abs(residual(q.T[:, :, None, None], X, 239 - edge, sky(site)))
        train = (edge > 0) & (np.arange(len(X)) % 4 != 1)
        test = (edge > 0) & ~train
        score = np.sum(train * np.minimum(err, 12), axis=2) / np.maximum(
            1, train.sum(2)
        )
        score[train.sum(2) < 57] = 99
        best = score.argmin(1)
        slot = np.arange(len(q)), best
        support = (score[slot] < 3.0) & (test[slot].sum(1) >= 16)
        checks = np.where(test[slot], err[slot], np.inf)
        support &= (
            np.sort(checks, axis=1)[np.arange(len(q)), test[slot].sum(1) // 2] < 3
        )
        residuals.extend(err[slot][support[:, None] & test[slot]])
        direct += int(support.sum())
        runs.append(
            {
                "start": float(get[a]),
                "poses": [
                    [*sample, 1 if ok else 2]
                    for sample, ok in zip(q.round(3).tolist(), support)
                ],
            }
        )
    return runs, int(inside.sum()), direct, residuals


def export(with_ties=False, second=False):
    ties = json.loads((WORK / "ties.json").read_bytes()) if with_ties else []
    if second:
        ties.extend(
            t
            for t in json.loads((WORK / "second.json").read_bytes())
            if t[4] >= 18 and t[5] < 1.6
        )
    rows = list(clips())
    assert rows == json.loads((WORK / "clips.json").read_bytes())
    fits = {
        r["id"]: np.array(
            json.loads((WORK / (r["id"] + ".fit.json")).read_bytes())
        ).reshape(-1, 10)
        for r in rows
    }
    all_fit = np.vstack(list(fits.values()))
    sessions, audit, errors = [], [], []
    for site, (a, b, name, x, z) in enumerate(SITES):
        model = mount(all_fit[all_fit[:, 1] == site])
        shots = []
        for r in rows:
            start, end = max(a, r["start"]), min(b, r["end"])
            if start >= end:
                continue
            fit = fits[r["id"]]
            runs, count, direct, err = compile_shot(
                r, site, fit[fit[:, 1] == site], model, start, end, ties
            )
            placed = sum(len(k["poses"]) for k in runs)
            errors.extend(err)
            audit.append(
                [
                    r["id"],
                    name,
                    start,
                    end,
                    count,
                    direct,
                    placed - direct,
                    count - placed,
                    len(runs),
                ]
            )
            shots.append({"id": r["id"], "start": start, "end": end, "runs": runs})
        if not shots:
            continue
        sessions.append(
            {
                "name": name,
                "x": x,
                "z": z,
                "start": shots[0]["start"],
                "end": shots[-1]["end"],
                "shots": shots,
            }
        )
        print(site, name, np.sum([r[4:] for r in audit[-len(shots) :]], axis=0))
    # Preserve footage during moves and source disputes in original form.
    # These entries never supply coordinates to a projected frame.
    for a, b, name in [
        (432404, 432678, "Camera move"),
        (434418, 434426, "Camera move"),
        (521990, 522162, "Traverse · source uncertain"),
        (595010, 595016, "Departure"),
    ]:
        shots = []
        for r in rows:
            start, end = max(a, r["start"]), min(b, r["end"])
            if start >= end:
                continue
            with np.load(WORK / (r["id"] + ".npz")) as data:
                get = r["start"] + np.arange(len(data["times"])) * 0.25 / r["rate"]
            count = int(np.sum((get >= start) & (get < end)))
            audit.append([r["id"], name, start, end, count, 0, 0, count, 0])
            shots.append({"id": r["id"], "start": start, "end": end, "runs": []})
        sessions.append(
            {
                "name": name,
                "moving": True,
                "start": shots[0]["start"],
                "end": shots[-1]["end"],
                "shots": shots,
            }
        )
    sessions.sort(key=lambda s: s["start"])
    audit.sort(key=lambda r: r[2])
    for row in rows:
        spans = [a for a in audit if a[0] == row["id"]]
        assert spans[0][2] == row["start"] and spans[-1][3] == row["end"], row["id"]
        assert all(left[3] == right[2] for left, right in itertools.pairwise(spans))
    print(
        "Total",
        np.sum([r[4:] for r in audit], axis=0),
        "test px",
        len(errors),
        np.percentile(errors, [50, 95]),
    )
    target = ROOT.parent / "airt2/public/15/indexes/surfaceTv.json"
    if not with_ties:
        target = WORK / "first.json"
    target.write_bytes(
        (json.dumps(sessions, separators=(",", ":"), allow_nan=False) + "\n").encode()
    )
    if not with_ties:
        return
    if second:
        # Preserve the actual search and tie candidates, even when no run
        # was selected. Flow and image caches are regenerable from the MP4s.
        with (OUT / "tv_trials.jsonl").open("wb") as evidence:
            for row in rows:
                name = row["id"]
                constrained = WORK / (name + ".mount.json")
                record = {
                    "clip": row,
                    "fits": fits[name].tolist(),
                    "constrained": json.loads(constrained.read_bytes())
                    if constrained.exists()
                    else [],
                    "ties": [
                        t[1:]
                        for t in json.loads((WORK / "ties.json").read_bytes())
                        if t[0] == name
                    ],
                    "second": [
                        t[1:]
                        for t in json.loads((WORK / "second.json").read_bytes())
                        if t[0] == name
                    ],
                }
                evidence.write(
                    (
                        json.dumps(record, separators=(",", ":"), allow_nan=False)
                        + "\n"
                    ).encode()
                )
    with (OUT / "tv_coverage.tsv").open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(
            [
                "clip",
                "location",
                "start_get",
                "end_get",
                "samples",
                "skyline",
                "estimated",
                "original",
                "runs",
            ]
        )
        w.writerows(audit)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--with-ties", action="store_true")
    parser.add_argument("--second", action="store_true")
    args = parser.parse_args()
    export(args.with_ties or args.second, args.second)
