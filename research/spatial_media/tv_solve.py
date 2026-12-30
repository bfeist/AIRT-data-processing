"""Session-wide angular registration using reciprocal LK and repeated ground detail."""

import json

import numpy as np
from scipy import sparse
from scipy.ndimage import gaussian_filter1d
from scipy.sparse.csgraph import dijkstra
from scipy.sparse.linalg import spsolve
from station7 import angles
from tv_contrast import models
from tv_export import basis, stretches, wrap
from tv_fit import X, clean, residual, sky
from tv_gaps import TARGET, codes, table
from tv_graph import IDS, ROWS, D, baseline, dataset
from tv_pivots import candidates, profile_at
from tv_scan import OUT, WORK


def similarity(xy):
    # Fit a similarity in corrected image coordinates. The prior RANSAC
    # discarded moving features. Reject narrow or concentrated support.
    ok = np.any(xy != 0, 2)
    n = ok.sum(1)
    w = ok / n[:, None].clip(1)
    mean = np.einsum("ij,ijk->ik", w, xy)
    z = (xy - mean[:, None]) * ok[:, :, None]
    x, y, u, v = z.transpose(2, 0, 1)
    denom = (x * x + y * y).sum(1).clip(1)
    c = (x * u + y * v).sum(1) / denom
    s = (x * v - y * u).sum(1) / denom
    a, b, h, k = mean.T
    span = np.ptp(z, axis=1)
    err = np.sqrt(
        (
            (
                (x * c[:, None] - y * s[:, None] - u) ** 2
                + (y * c[:, None] + x * s[:, None] - v) ** 2
            )
            * w
        ).sum(1)
    )
    return (
        np.c_[
            h - a * c + b * s,
            k - a * s - b * c,
            np.log(np.hypot(c, s).clip(0.1)),
            np.arctan2(s, c),
        ],
        n,
        span,
        err,
    )


def edges(site, session, stacks=True):
    blocks = []
    keys = []
    starts = {}
    base = []
    offset = 0
    for i, a, b, shot, d in dataset(session):
        starts[i] = offset - a
        t = d["tracks"]
        path = D / f"fast{i}.npz"
        if path.exists():
            with np.load(path) as saved:
                fast = saved["tracks"]
            replace = np.any(fast != 0, axis=(1, 2))
            t[replace] = fast[replace]
        base.append(codes(shot, len(t))[a:b])
        keys.extend((i, k) for k in range(a, b))
        blocks.append(t[a:b])
        blocks[-1][0] = 0
        offset += b - a
    keys = np.array(keys)
    base = np.vstack(base)
    tracks = np.concatenate(blocks).astype(float) / 32
    raw, n, span, err = similarity(tracks)
    motion = raw.copy()
    speed = np.linalg.norm(raw[:, :2], axis=1)
    still = (speed < 2.15) & (abs(raw[:, 2]) < 0.009)
    motion[still] = 0
    motion[abs(motion[:, 2]) < 0.007, 2] = 0
    use = (
        (n >= 7)
        & (span.max(1) > 141)
        & (span.min(1) > 49)
        & (speed < 106)
        & (abs(raw[:, 2]) < 0.16)
        & (abs(raw[:, 3]) < 0.021)
    )
    right = np.flatnonzero(use)
    cost = (
        0.0007
        + 0.00085 * (~still)
        + speed * 0.00078
        + abs(motion[:, 2]) * 0.31
        + 0.01 * (n < 13)
        + 0.003 * (span.min(1) < 92)
    )
    # A long stationary span should not accumulate subpixel raster jitter.
    costs = cost[use]
    links = np.c_[right - 1, right]
    with np.load(D / f"ties{site}.npz") as d:
        pairs = d["pairs"]
        xy = d["xy"]
    if site == 5 and stacks:
        for (i, a, b), (j, c, d), pts in json.loads(
            (OUT / "tv_ground.json").read_bytes()
        ):
            if i != 29 or len(pts) < 9:
                continue
            pairs = np.vstack((pairs, [i, (a + b) // 2, j, (c + d) // 2, len(pts)]))
            xy = np.vstack((xy, np.array(pts)[:, :4] * 2 - [319, 239, 319, 239]))
    obs = np.zeros((len(pairs), 50, 4))
    ref = []
    start = 0
    for k, (i, t, j, u, num) in enumerate(pairs):
        ref.append((starts[i] + t, starts[j] + u))
        obs[k, : min(50, num)] = xy[start : start + min(50, num)]
        start += num
    m, count, w, e = similarity(obs)
    far = (pairs[:, 0] != pairs[:, 2]) | (abs(pairs[:, 1] - pairs[:, 3]) > 18)
    keep = (
        (count >= np.where(far, 14, 10))
        & (w.min(1) > 86)
        & (w.max(1) > 199)
        & (e < 2.55)
        & (abs(m[:, 3]) < 0.108)
    )
    # Zero-lag ties need wider support. Exclude the circular-glare control.
    keep &= (np.linalg.norm(m[:, :2], axis=1) > 3) | (count >= 18)
    if len(pairs):
        keep &= (pairs[:, 0] != 84) & (pairs[:, 2] != 84)
    extra = (
        0.036
        + 0.04 * far
        + 0.00042 * np.linalg.norm(m[:, :2], axis=1)
        + 0.2 * abs(m[:, 2])
    )
    records = np.c_[pairs, m, e, w.min(1), w.max(1), keep.astype(int)]
    return (
        keys,
        base,
        np.vstack((links, np.array(ref, int).reshape(-1, 2)[keep])),
        np.r_[costs, extra[keep]],
        np.vstack((motion[use], m[keep])),
        np.vstack((tracks[use, ::4], obs[keep, ::4])),
        len(links),
        records,
        raw,
        n,
        span,
        err,
    )


def solve(site, data, seed, withhold=False):
    keys, _base, links, costs, m, points, local, *_ = data
    n = len(keys)
    model = models[site]
    # Shortest paths supply initialization only. A missing edge cannot
    # carry a pose, even across a single bad field or a clip boundary.
    anchor = seed[:, 4] > 0
    if withhold:
        anchor &= keys[:, 1] % 320 >= 80
    graph = sparse.csr_matrix((costs, links.T), shape=(n, n))
    dist, parent, origin = dijkstra(
        graph,
        directed=False,
        indices=np.flatnonzero(anchor),
        min_only=True,
        return_predecessors=True,
        limit=1.2,
    )
    q = seed[:, :4].copy()
    idx = sparse.csr_matrix((np.arange(1, len(links) + 1), links.T), shape=(n, n))
    visit = np.flatnonzero((parent >= 0) & (dist > 0))
    p = parent[visit]
    pos = np.asarray(idx[p, visit]).ravel()
    sign = np.where(pos > 0, 1, -1)
    k = np.where(pos > 0, pos, np.asarray(idx[visit, p]).ravel()) - 1
    delta = np.zeros((n, 3))
    delta[visit] = m[k, :3] * sign[:, None]
    order = visit[np.argsort(dist[visit])]
    for i in order:
        j = parent[i]
        a, b, r, f = q[j]
        x, y, z = delta[i]
        g = np.clip(f * np.exp(z), 865, 5300)
        rad = np.radians(r)
        yaw = a + np.degrees(
            (-x * np.cos(rad) - y * np.sin(rad))
            / (np.sqrt(g * f) * np.cos(np.radians(b)))
        )
        el = b + np.degrees((y * np.cos(rad) - x * np.sin(rad)) / np.sqrt(g * f))
        q[i] = (
            yaw % 360,
            el,
            r
            + (np.sin(np.radians(yaw)) - np.sin(np.radians(a))) * model[0]
            + (np.cos(np.radians(yaw)) - np.cos(np.radians(a))) * model[1],
            g,
        )
    valid = np.isfinite(dist)
    active = valid[links].all(1)
    a, b = links[active].T
    moving = np.any(m[active] != 0, 1)
    long = np.flatnonzero(active) >= local
    # Exact pinhole rays for sampled inliers. Jointly adjust direction,
    # recomputing the pan-axis roll as azimuth changes. Keep anchor poses
    # fixed and robustly downweight inconsistent edges between paths.
    use = active.copy()
    use[active] = moving
    obs = points[use]
    match = np.any(obs != 0, 2)
    incidence = sparse.csr_matrix(
        (
            np.tile([-1.0, 1.0], len(a)),
            (np.repeat(np.arange(len(a)), 2), np.c_[a, b].ravel()),
        ),
        shape=(len(a), n),
    )
    free = valid & ~anchor
    design = incidence[:, free]
    if not free.any():
        return q, dist, origin, parent
    for iteration in range(9):
        r = q[b, :2] - q[a, :2]
        if len(obs):

            def rays(t, x, y):
                return np.stack(angles(q[t[moving]].T[:, :, None], x, -y), axis=2)

            x, y, u, v = obs.transpose(2, 0, 1)
            diff = rays(b, u, v) - rays(a, x, y)
            diff[:, :, 0] = wrap(diff[:, :, 0])
            r[moving] = np.nanmedian(np.where(match[:, :, None], diff, np.nan), axis=1)
        r[:, 0] = wrap(r[:, 0])
        dz = np.log(q[b, 3] / q[a, 3]) - m[active, 2]
        r = np.c_[r, dz]
        weight = np.where(long, 0.28, np.where(moving, 1.0, 4.0))
        penalty = np.linalg.norm(r * [1, 1, 12], axis=1)
        weight /= 1 + (penalty / max(0.18, 3 * 0.60**iteration)) ** 2
        lhs = design.T.multiply(weight).tocsr()
        shift = spsolve(lhs @ design + sparse.eye(free.sum()) * 0.00001, -lhs @ r)
        before = q[free, 0].copy()
        q[free, :2] += shift[:, :2]
        q[free, 0] %= 360
        q[free, 2] += (basis(q[free, 0]) - basis(before)) @ model
        q[free, 3] = (q[free, 3] * np.exp(shift[:, 2])).clip(865, 5300)
    return q, dist, origin, parent


def support(q, edges, horizon):
    err = abs(residual(q.T[:, :, None, None], X, 239 - edges, horizon))
    train = (edges > 0) & (np.arange(len(X)) % 4 != 1)
    test = (edges > 0) & ~train
    score = (train * np.minimum(err, 12)).sum(2) / train.sum(2).clip(1)
    score[train.sum(2) < 57] = 99
    slot = np.arange(len(q)), score.argmin(1)
    n = test[slot].sum(1)
    check = np.sort(np.where(test[slot], err[slot], np.inf), axis=1)[
        np.arange(len(q)), n // 2
    ]
    return (score[slot] < 3) & (n >= 16) & (check < 3)


def check(site, data, q, dist, origin, limit):
    keys, base, links, _costs, _m, _points, n, *_ = data
    ok = (dist < limit) & (abs(q[:, 1]) < 46) & (abs(q[:, 2]) < 16)
    good = base[:, 4] > 0
    # Leave the prototype's glare and a known circular flare out.
    ok[(keys[:, 0] == 69) & (keys[:, 1] >= 1860) & (keys[:, 1] < 3000)] = False
    # Raster noise wins over ground on the clipped sweeps, even with
    # reciprocal tracking. Only accept measured ridge samples there.
    ok[np.isin(keys[:, 0], [62, 84, 97])] = False
    ok &= ~good
    _a, b = links[:n].T
    physical = np.zeros(len(q), bool)
    physical[b] = True
    d = np.diff(q, axis=0)
    d[:, 0] = wrap(d[:, 0])
    breaks = np.r_[
        True,
        (abs(d[:, :3]) > [1.12, 1.12, 0.65]).any(1)
        | (abs(d[:, 3]) > q[:-1, 3] * 0.125),
    ]
    breaks |= ~physical
    # No connection across lost tracks. Keep a blank sample at a
    # conflicting boundary so the player cannot interpolate over it.
    bad = (
        breaks
        & (ok | good)
        & np.r_[False, (ok | good)[:-1]]
        & np.r_[False, np.diff(keys[:, 0]) == 0]
    )
    ok[bad] = False
    ok[:-1] &= ~(bad[1:] & good[1:])
    for i in np.unique(keys[:, 0]):
        ix = np.flatnonzero(keys[:, 0] == i)
        for l, h in stretches(ok[ix]):
            x, y = ix[l], ix[h - 1] + 1
            if h - l < 12 and not (
                (l > 0 and good[x - 1] and not breaks[x])
                or (h < len(ix) and good[y] and not breaks[y])
            ):
                ok[x:y] = False
    return ok


def ladder_sessions(index, gear):
    # The MESA was raised. Reset the panorama at the second fixed pose.
    first = index[0]
    after = dict(first, shots=first["shots"][3:])
    first["shots"] = first["shots"][:3]
    first["end"] = first["shots"][-1]["end"]
    after["start"] = after["shots"][0]["start"]
    index.insert(1, after)
    for s, solution, intervals in [
        (first, gear["ladder"][0], [[(0, 528)], [(0, 1033)], [(0, 171)]]),
        (after, gear["ladder"][1], [[(0, 685), (739, 792), (901, 1185)]]),
    ]:
        x, height, z = solution["xyz"]
        s.update(x=x, z=z, height=height)
        for shot, runs in zip(s["shots"], intervals, strict=True):
            row = ROWS[IDS[shot["id"]]]
            for a, b in runs:
                shot["runs"].append(
                    {
                        "start": row["start"] + a / 4 / row["rate"],
                        "poses": [[*solution["pose"], 2]] * (b - a),
                    }
                )


def seeds(keys, base, gear, stacks=True):
    seed = base.copy()
    clip, t = keys.T
    # The stationary crater shadow cannot jump by 115 degrees. Use
    # its continuous wide sequence, not isolated alternate silhouettes.
    seed[(clip == 27) & (t < 307) & ((t < 100) | (seed[:, 3] > 950))] = 0
    # Same foreground instrument and horizon as cuts 74 to 76. The
    # alternate wide solution jumps 15 degrees at unchanged picture scale.
    seed[(clip == 77) & (seed[:, 3] < 2000)] = 0
    # The Spur boulder remains in picture as the old solution flips
    # between unrelated ridges at 347, 262, 298 and 92 degrees.
    seed[((clip == 69) & (t > 3024)) | (clip == 70) | ((clip == 71) & (t < 1720))] = 0
    if 29 in clip and stacks:
        seed[(clip == 29) & (t == 1015)] = [
            *json.loads((OUT / "tv_stack.json").read_bytes())["pose"],
            2,
        ]
    if 106 in clip:
        fits = json.loads((OUT / "tv_contrast.json").read_bytes())["106"]
        for k, _, a, b, r, f, *_ in fits:
            if k in [72, 104, 124, 140, 160, 216, 240, 268] and f == 879:
                seed[(clip == 106) & (t == k)] = [a, b, r, f, 2]
    if 56 in clip and stacks:
        for row in json.loads((OUT / "tv_gnomon.json").read_bytes())["controls"]:
            if row["sample"] not in (1502, 1900):
                seed[(clip == 56) & (t == row["sample"])] = [*row["pose"], 2]
    if 69 in clip:
        for row in json.loads((OUT / "tv_spur.json").read_bytes())["frames"]:
            if (row["cut"], row["sample"]) in [(69, 3020), (69, 3600), (71, 1610)]:
                continue
            seed[(clip == row["cut"]) & (t == row["sample"])] = [*row["pose"], 2]
    if 87 in clip:
        rack = json.loads((OUT / "tv_rack.json").read_bytes())
        for row in rack["controls"]:
            if row["sample"] in [110, 310, 523, 622, 980, 120, 300, 930, 1060]:
                seed[(clip == row["cut"]) & (t == row["sample"])] = [*row["pose"], 2]
        for row in rack["sweep"]:
            if row["error"][0] < 3:
                seed[(clip == 87) & (t == row["sample"])] = [*row["pose"], 2]
    if stacks:
        for i, rows in json.loads((OUT / "tv_sweeps.json").read_bytes()).items():
            if int(i) not in clip:
                continue
            for k, a, b, r, f, score, test, threshold, accepted in rows:
                if accepted:
                    seed[(clip == int(i)) & (t == k)] = [a, b, r, f, 2]
    for row in gear["wide"]:
        seed[(clip == row["cut"]) & (t == row["sample"])] = [*row["pose"], 2]
    return seed


def edition(trial=True):
    from tv_return import apply_return

    index = baseline()
    falcon = (
        json.loads((OUT / "tv_falcon.json").read_bytes())["frames"] if not trial else {}
    )
    gear = json.loads((OUT / "tv_gear.json").read_bytes())
    pivots = candidates()
    actual = [s for s in index if not s.get("moving")]
    evidence = []
    tests = []
    all_records = []
    total = 0
    for site, s in enumerate(actual):
        if site < 3:
            continue
        if not (D / f"ties{site}.npz").exists():
            assert trial
            continue
        data = edges(site, s)
        keys, base, links, _costs, _m, _points, local, recs, raw, count, span, err = (
            data
        )
        seed = seeds(keys, base, gear)
        horizon = sky(site)
        if site in (7, 10, 11, 12, 16):
            x, z, h = pivots[site]
            s.update(x=x, z=z, height=h)
            horizon = profile_at(pivots[site])
        if site == 8:
            use = keys[:, 0] == 69
            p = seed[use].copy()
            apply_return(p, 0)
            seed[use] = p
        q, dist, origin, parent = solve(site, data, seed)
        data = (keys, seed, *data[2:])
        ok = check(site, data, q, dist, origin, 0.82)
        total += ok.sum()
        old = seed[:, 4] > 0
        print(
            site,
            s["name"],
            "add",
            ok.sum(),
            "of",
            (~old).sum(),
            "links",
            len(links) - local,
            flush=True,
        )
        pred, cost, _source, _ = solve(site, data, seed, True)
        for flag in (1, 2):
            ix = (cost > 0) & (cost < 0.95) & (seed[:, 4] == flag)
            if ix.any():
                delta = pred[ix] - seed[ix, :4]
                delta[:, 0] = wrap(delta[:, 0])
                errors = np.linalg.norm(delta[:, :2], axis=1)
                tests.append(
                    [
                        site,
                        s["name"],
                        flag,
                        ix.sum(),
                        *np.percentile(errors, [50, 95]).round(4),
                        *np.percentile(abs(delta[:, 3] / seed[ix, 3]), [50, 95]).round(
                            4
                        ),
                        int((errors > 3).sum()),
                    ]
                )
        np.savez(
            D / f"solution{site}.npz",
            keys=keys,
            q=q,
            dist=dist,
            origin=origin,
            parent=parent,
            base=base,
            ok=ok,
            raw=raw,
            count=count,
            span=span,
            err=err,
        )
        if trial:
            continue
        all_records.extend([[site, *row] for row in recs.round(5).tolist()])
        for shot in s["shots"]:
            i = IDS[shot["id"]]
            sel = keys[:, 0] == i
            xx = keys[sel, 1]
            r = ROWS[i]
            with np.load(WORK / (r["id"] + ".npz")) as d:
                edge = clean(d["edges"][xx])
            placed = old[sel] | ok[sel]
            for lo, hi in stretches(placed):
                if hi - lo < 5:
                    placed[lo:hi] = False
                    ok[np.flatnonzero(sel)[lo:hi]] = False
            poses = q[sel].copy()
            poses[~placed] = [0, 0, 0, 879]
            flags = seed[sel, 4].copy()
            for u, v in stretches(ok[sel]):
                part = poses[u:v]
                part[:, 0] = np.degrees(np.unwrap(np.radians(part[:, 0])))
                part[:] = gaussian_filter1d(part, 0.72, axis=0, mode="nearest")
                part[:, 0] %= 360
            update = placed & (
                (site in (7, 10, 11, 12, 16))
                | ok[sel]
                | ((i == 69) & (xx >= 1968) & (xx < 2497))
            )
            flags[update] = np.where(
                support(poses[update], edge[update], horizon), 1, 2
            )
            # Strong, clipped ridges have their own training/held columns.
            if i in (18, 62, 97):
                for k, a, b, roll, f, score, test, threshold, accepted in json.loads(
                    (OUT / "tv_sweeps.json").read_bytes()
                )[str(i)]:
                    if accepted and score < 2.5 and test < 2.5:
                        flags[xx == k] = 1
            # The first Falcon sweeps have an independently checked mount
            # solution. Retain the rejected graph in the research cache.
            if str(i) in falcon:
                measured = np.array(falcon[str(i)])
                assert site == 3 and np.array_equal(xx, np.arange(len(measured)))
                poses = measured[:, :4]
                flags = measured[:, 4]
                placed = flags > 0
            if i == 25:
                # Station 2 glare tracks the screen instead of the terrain.
                controls = json.loads((OUT / "tv_station2.json").read_bytes())
                for sample, pose in controls.items():
                    (j,) = np.flatnonzero(xx == int(sample))
                    assert placed[j] and flags[j] == 2
                    poses[j] = pose
            shot["runs"] = []
            for u, v in stretches(placed):
                assert np.all(flags[u:v] > 0)
                shot["runs"].append(
                    {
                        "start": float(r["start"] + xx[u] * 0.25 / r["rate"]),
                        "poses": [
                            [*a, int(b)]
                            for a, b in zip(poses[u:v].round(3).tolist(), flags[u:v])
                        ],
                    }
                )
        for k in np.flatnonzero(ok):
            if str(keys[k, 0]) in falcon:
                continue
            evidence.append(
                [
                    site,
                    *keys[k],
                    *keys[origin[k]],
                    *keys[parent[k]],
                    round(dist[k], 5),
                    *q[k].round(4),
                ]
            )
    print("Total gain", total)
    if not trial:
        table(
            "tv_links",
            "site cut sample other_cut other_sample inliers dx dy log_zoom rotation rms min_span max_span eligible",
            all_records,
        )
        table(
            "tv_paths",
            "site cut sample anchor_cut anchor_sample previous_cut previous_sample cost yaw elevation roll focal",
            evidence,
        )
        table(
            "tv_withheld",
            "site location flag predicted median_deg p95_deg median_zoom_fraction p95_zoom_fraction over_3_deg",
            tests,
        )
        ladder_sessions(index, gear)
        TARGET.write_bytes(
            (json.dumps(index, separators=(",", ":"), allow_nan=False) + "\n").encode()
        )
    else:
        print(tests)


if __name__ == "__main__":
    import sys

    edition("--write" not in sys.argv)
