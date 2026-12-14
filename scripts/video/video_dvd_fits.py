"""Split chapter measurements into independent sound fits. No picture approval."""

from itertools import groupby

from video_dvd import WORK
from video_sources import read_table, write_table
from video_timeline import fit, timing_breaks


def runs(rows):
    if len(rows) < 3:
        return
    lo, hi = [float(r["file_s"]) for r in (rows[0], rows[-1])]
    try:
        a, b, q = fit(rows, lo, hi, (lo, hi + 0.001))
    except ValueError:
        mid = len(rows) // 2
        yield from runs(rows[:mid])
        yield from runs(rows[mid:])
        return
    yield {
        "source": rows[0]["source"],
        "stream": rows[0]["stream"],
        "first_s": lo,
        "last_s": hi,
        "get_first_s": round(a, 6),
        "get_last_s": round(b, 6),
        "file_per_get": round((hi - lo) / (b - a), 9),
        "anchors": q["anchors"],
        "max_residual_s": q["maxResidual"],
    }


def segments(rows):
    for _, group in groupby(rows, lambda r: (r["source"], r["stream"])):
        points = list(group)
        stops = {r["right_s"] for r in timing_breaks(points)}
        start = 0
        for i, p in enumerate(points):
            if float(p["file_s"]) in stops:
                yield from runs(points[start:i])
                start = i
        yield from runs(points[start:])


def collect(dest):
    for kind in ["streams", "hits"]:
        rows = [
            r
            for path in sorted(WORK.glob(f"D?T?.{kind}.tsv"))
            for r in read_table(path)
        ]
        write_table(dest / f"dvd_{kind}.tsv", rows)
    write_table(dest / "dvd_breaks.tsv", list(timing_breaks(rows)))
    write_table(dest / "dvd_fits.tsv", list(segments(rows)))


if __name__ == "__main__":
    collect(WORK)
