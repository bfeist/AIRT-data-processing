"""Propose PAL cuts only inside reviewed ranges and independently measured SG runs."""

import argparse
from itertools import groupby, pairwise
from pathlib import Path

import numpy as np
from video_bbc_scan import DENSE, masters
from video_sources import media_path, read_table, write_table


def split_runs(points):
    run = []
    for p in points:
        if run:
            last = run[-1]
            gap = p["file_s"] - last["file_s"]
            drift = p["get_s"] - last["get_s"] - gap
            if (
                p["reference"] != last["reference"]
                or not 0 < gap <= 5
                or abs(drift) > 0.020 + 0.003 * gap
            ):
                yield run
                run = []
        run.append(p)
    if run:
        yield run


def fit_runs(points):
    """Use bounded piecewise affine clocks with shared endpoints at rate changes."""
    if len(points) < 3:
        return
    x = np.array([p["file_s"] for p in points])
    y = np.array([p["get_s"] for p in points])
    m, c = np.polyfit(x, y, 1)
    if 0.99 <= m <= 1.01 and max(abs(m * x + c - y)) <= 0.009999:
        yield points, m, c
        return
    if len(points) < 5:
        return
    mid = len(points) // 2
    yield from fit_runs(points[: mid + 1])
    yield from fit_runs(points[mid:])


def load_points(sid):
    return [
        dict(p, file_s=int(p["file_s"]), get_s=float(p["get_s"]))
        for p in read_table(DENSE / f"{sid}.audio.tsv")
    ]


def propose(sid, decisions):
    points = load_points(sid)
    previous_end = -np.inf
    for r in decisions:
        if r["decision"] != "include":
            continue
        a, b = float(r["in_s"]), float(r["out_s"])
        for run in split_runs([p for p in points if a - 1 <= p["file_s"] <= b + 1]):
            for part, m, c in fit_runs(run):
                lo = max(a, part[0]["file_s"])
                hi = min(b, part[-1]["file_s"])
                # Keep adjacent rate fits from creating two active copies at a join.
                if m * lo + c < previous_end and previous_end - (m * lo + c) < 0.02:
                    lo = round(lo + 0.04, 2)
                if hi <= lo:
                    continue
                key = f"bbc-{sid.split('-')[-1].lower()}-{round(lo * 25)}"
                cut = {
                    "id": key,
                    "source": sid,
                    "in_s": lo,
                    "out_s": hi,
                    "get_start_s": round(lo * m + c, 6),
                    "get_end_s": round(hi * m + c, 6),
                    "title": r["subject"],
                    "simulation": int(r["subject"].startswith("SIMULATION · ")),
                    "markers": len(part),
                    "reference": part[0]["reference"],
                }
                previous_end = cut["get_end_s"]
                yield cut, [dict(p, id=key) for p in part]


def coverage(sid, decisions, parts):
    points = load_points(sid)
    duration = float(masters()[sid]["video_duration_s"])
    if (
        not decisions
        or float(decisions[0]["in_s"]) != 0
        or float(decisions[-1]["out_s"]) != duration
    ):
        raise ValueError(f"Missing review boundaries for {sid}")
    for left, right in pairwise(decisions):
        if float(left["out_s"]) != float(right["in_s"]):
            raise ValueError(f"Gap or overlap in decisions for {sid}")
    with np.load(DENSE / f"{sid}.npz") as data:
        frames = len(data["changes"])
    if frames != round(duration * 25):
        raise ValueError(f"Incomplete scan for {sid}")
    existing = [d for d in decisions if d["decision"] == "existing"]
    selected = [c for c, _ in parts] + existing
    return {
        "source": sid,
        "duration_s": duration,
        "frames": frames,
        "dvd_queries": len(read_table(DENSE / f"{sid}.pictures.tsv")),
        "channel": points[0]["channel"],
        "markers": len(points),
        "clock_runs": sum(len(r) >= 3 for r in split_runs(points)),
        "mp4s": len(selected),
        "selected_s": round(
            sum(float(c["out_s"]) - float(c["in_s"]) for c in selected), 2
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("decisions", type=str)
    parser.add_argument("--encode", action="store_true")
    args = parser.parse_args()
    decisions = read_table(Path(args.decisions))
    report = []
    for sid, group in groupby(
        sorted(decisions, key=lambda r: r["source"]), key=lambda r: r["source"]
    ):
        group = list(group)
        parts = list(propose(sid, group))
        report.append(coverage(sid, group, parts))
        print(
            sid, len(parts), sum(float(r["out_s"]) - float(r["in_s"]) for r, _ in parts)
        )
        if parts:
            if args.encode:
                from video_encode import encode
                from video_web_check import check

                source = masters()[sid]
                path = DENSE / source["filename"]
                if not path.exists():
                    path = media_path(source)
                if path.stat().st_size != int(source["bytes"]):
                    raise ValueError(path)
                for cut, _ in parts:
                    item = (cut["id"], path, cut)
                    encode(item)
                    check(item)
            write_table(DENSE / f"{sid}.cuts.tsv", [r for r, _ in parts])
            write_table(
                DENSE / f"{sid}.markers.tsv", [p for _, rows in parts for p in rows]
            )
    write_table(DENSE / "bbc_coverage.tsv", report)


if __name__ == "__main__":
    main()
