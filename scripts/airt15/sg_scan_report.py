"""Group short CAPCOM matches without imposing constant delay across a pause."""

import csv
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2] / ".local/airt15/sg/pause-scan"


def runs(data):
    for channel in (14, 15):
        rows = data[data[:, 2] == channel]
        if len(rows) < 3:
            continue
        offset = rows[:, 3] - rows[:, 0]
        breaks = (
            np.flatnonzero(
                (np.diff(rows[:, 0]) > 1.51) | (abs(np.diff(offset)) > 0.101)
            )
            + 1
        )
        for group in np.split(rows, breaks):
            peak = group[:, 4].max()
            if len(group) < 3 or peak < 0.60:
                continue
            start, end = group[0, 0], group[-1, 0]
            shift = np.median(group[:, 3] - group[:, 0])
            delta = np.median(group[:, 3] - group[:, 1])
            yield (
                start,
                end,
                channel,
                round(start + shift, 3),
                round(shift, 3),
                round(delta, 3),
                len(group),
                round(peak, 3),
            )


def main():
    with (ROOT / "runs.csv").open("w", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(
            [
                "source",
                "first_center",
                "last_center",
                "channel",
                "get_first",
                "offset",
                "vs_baseline",
                "windows",
                "peak",
            ]
        )
        for path in sorted(ROOT.glob("*.tsv")):
            rows = np.loadtxt(path, skiprows=1, ndmin=2)
            if rows.size:
                for run in sorted(runs(rows)):
                    out.writerow([path.stem, *run])

    # Comparisons are per headset. A match can itself be a rebroadcast.
    manifest = (
        Path(__file__).resolve().parents[2]
        / "MISSION_DATA/15/catalog/sg_web/manifest.json"
    )
    clips = {}
    for s in json.loads(manifest.read_text())["segments"]:
        if s["kind"] == "sg":
            clips.setdefault(s["file"][-11:-4], []).append(s)
    with (
        (ROOT / "runs.csv").open() as src,
        (ROOT / "review.csv").open("w", newline="") as dst,
    ):
        out = csv.writer(dst, lineterminator="\n")
        out.writerow(
            [
                "source",
                "channel",
                "file_s",
                "scheduled_get",
                "matched_get",
                "difference",
                "span",
                "peak",
            ]
        )
        for r in csv.DictReader(src):
            a, b, o = map(float, (r["first_center"], r["last_center"], r["offset"]))
            for s in clips.get(r["source"][-7:], []):
                t = s["start"] - s["offset"]
                x = max(a, s["offset"])
                length = min(b, s["end"] - t) - x
                if length >= 4 and abs(o - t) > 10:
                    out.writerow(
                        [
                            r["source"],
                            r["channel"],
                            x,
                            round(x + t, 3),
                            round(x + o, 3),
                            round(o - t, 3),
                            round(length, 3),
                            r["peak"],
                        ]
                    )


if __name__ == "__main__":
    main()
