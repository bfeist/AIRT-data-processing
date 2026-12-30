"""Partition baseline and proposed surface TV editions and rank missing pictures."""

import csv
import json

import cv2
import numpy as np
from tv_export import stretches
from tv_graph import IDS, ROWS, D, baseline
from tv_scan import OUT, ROOT, WORK

TARGET = ROOT.parent / "AiRT2/public/15/indexes/surfaceTv.json"


def table(name, cols, rows):
    with (OUT / (name + ".tsv")).open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(cols.split())
        w.writerows(rows)


def codes(shot, n):
    row = ROWS[IDS[shot["id"]]]
    p = np.zeros((n, 5))
    for r in shot["runs"]:
        a = round((r["start"] - row["start"]) * 4 * row["rate"])
        b = a + len(r["poses"])
        assert not np.any(p[a:b])
        p[a:b] = r["poses"]
    return p


def inventory(index, edition):
    gaps = []
    audit = []
    groups = []
    sheets = []
    decision = {}
    if edition == "current":
        for j in range(3, 17):
            with np.load(D / f"solution{j}.npz") as f:
                keys, dist = f["keys"], f["dist"]
            for i in np.unique(keys[:, 0]):
                decision[int(i)] = dist[keys[:, 0] == i]
    for site, s in enumerate(index):
        total = 0
        placed = 0
        start = len(audit)
        for shot in s["shots"]:
            i = IDS[shot["id"]]
            r = ROWS[i]
            with np.load(WORK / (r["id"] + ".npz")) as d:
                frames = d["frames"]
                edges = d["edges"]
                flow = d["flow"]
            get = r["start"] + np.arange(len(frames) + 1) / 4 / r["rate"]
            a, b = np.searchsorted(get[:-1], [shot["start"], shot["end"]])
            p = codes(shot, len(frames))[:, 4]
            good = p[a:b] > 0
            direct = int((p[a:b] == 1).sum())
            audit.append(
                [
                    r["id"],
                    s["name"],
                    shot["start"],
                    shot["end"],
                    b - a,
                    direct,
                    int(good.sum()) - direct,
                    int((~good).sum()),
                    len(shot["runs"]),
                ]
            )
            total += shot["end"] - shot["start"]
            placed += sum(
                min(shot["end"] - u["start"], len(u["poses"]) / 4 / r["rate"])
                for u in shot["runs"]
            )
            for lo, hi in stretches(~good):
                l, h = a + lo, a + hi
                times = np.linspace(l, h - 1, 7).round().astype(int)
                pictures = frames[times].copy()
                span = (edges[l:h] > 0).sum(2).max(1)
                low = (flow[l:h, 4] < 8) | (flow[l:h, 5] < 155)
                why = (
                    "move or disputed"
                    if s.get("moving")
                    else "ladder adjustment or signal"
                    if s["name"].startswith("Falcon ladder")
                    else "weak tracks"
                    if low.mean() > 0.5
                    else "no reliable ridge"
                    if np.median(span) < 30
                    else "fragment or occlusion"
                    if np.median(span) < 85
                    else "ambiguous contour"
                )
                duration = (min(get[h], shot["end"]) if h < b else shot["end"]) - (
                    get[l] if l > a else shot["start"]
                )
                reason = why
                if edition == "current" and i in decision:
                    distances = decision[i][lo:hi]
                    reason = (
                        "signal loss or isolated field in Falcon sweep"
                        if i == 13
                        else "circular glare"
                        if i == 84
                        else "raster motion unreliable outside measured ridge"
                        if i in (62, 97)
                        else "prototype glare"
                        if i == 69 and 1860 <= l < 3000
                        else "no anchor within search cost"
                        if not np.isfinite(distances).any()
                        else "excess path cost"
                        if np.min(distances) >= 0.82
                        else "tracking break, motion conflict or short fragment"
                    )
                gaps.append(
                    [
                        round(duration, 6),
                        i,
                        r["id"],
                        s["name"],
                        l,
                        h,
                        round(
                            max(shot["start"], get[l]) if l > a else shot["start"], 6
                        ),
                        round(min(get[h], shot["end"]) if h < b else shot["end"], 6),
                        why,
                        int(np.median(span)),
                        round(low.mean(), 3),
                        reason,
                    ]
                )
                sheets.append(pictures)
        counts = np.sum([r[4:] for r in audit[start:]], axis=0)
        groups.append(
            [edition, s["start"], s["name"], *counts, round(total, 6), round(placed, 6)]
        )
        print(site, s["name"], counts, round(placed, 2))
    order = sorted(range(len(gaps)), key=lambda k: -gaps[k][0])
    table(
        "tv_gaps_" + edition,
        "rank seconds clip_no clip session first_sample stop_sample start_get end_get screen median_edge_columns weak_flow_fraction decision",
        [[rank, *gaps[k]] for rank, k in enumerate(order, 1)],
    )
    for j in range(0, len(order), 14):
        lines = []
        for rank, k in enumerate(order[j : j + 14], j + 1):
            label = np.zeros((120, 100), np.uint8)
            for y, string in enumerate(
                [f"#{rank}", f"cut {gaps[k][1]}", f"{gaps[k][4]}", f"{gaps[k][0]:.1f}s"]
            ):
                cv2.putText(
                    label, string, (4, y * 26 + 21), 0, 0.53, 224, 1, cv2.LINE_AA
                )
            lines.append(np.hstack([label, *sheets[k]]))
        cv2.imwrite(str(D / f"{edition}{j // 14}.jpg"), np.vstack(lines))
    print(
        edition,
        np.sum([r[4:] for r in audit], 0),
        sum(r[-1] for r in groups),
        len(gaps),
    )
    if edition == "current":
        table(
            "tv_coverage",
            "clip location start_get end_get samples skyline estimated original runs",
            audit,
        )
    return groups


if __name__ == "__main__":
    import sys

    groups = inventory(baseline(), "baseline")
    if "--final" in sys.argv:
        groups.extend(inventory(json.loads(TARGET.read_bytes()), "current"))
        table(
            "tv_sessions",
            "edition start_get location samples skyline estimated original runs seconds projected_seconds",
            groups,
        )
