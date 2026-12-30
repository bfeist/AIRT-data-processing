"""Reconcile both GET editions with the actual app, without using frame caches."""

import csv
import hashlib
import json
from collections import Counter
from itertools import pairwise

import numpy as np
from tv_export import wrap
from tv_gaps import TARGET, codes, table
from tv_graph import IDS, OUT, ROWS, baseline


def read(name):
    with (OUT / (name + ".tsv")).open(encoding="utf8") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def audit():
    index = json.loads(TARGET.read_bytes())
    assert all(a["end"] <= b["start"] for a, b in pairwise(index))
    old = {(sh["id"], sh["start"]): sh for s in baseline() for sh in s["shots"]}
    coverage = read("tv_coverage")
    gaps = read("tv_gaps_current")
    lengths = Counter()
    for row in coverage:
        lengths[row["clip"]] += int(row["samples"])
    records = []
    used = set()
    seconds = 0.0
    total = 0.0
    transition = np.zeros((3, 3), int)
    for s in index:
        for sh in s["shots"]:
            name = sh["id"]
            i = IDS[name]
            row = ROWS[i]
            n = lengths[name]
            t = row["start"] + np.arange(n) / 4 / row["rate"]
            part = (t >= sh["start"]) & (t < sh["end"])
            ref = old.pop((name, sh["start"]))
            assert ref["end"] == sh["end"]
            a = codes(ref, n)[:, 4].astype(int)
            b = codes(sh, n)[:, 4].astype(int)
            assert not np.any(b[~part])
            np.add.at(transition, (a[part], b[part]), 1)
            missing = np.zeros(n, int)
            for gap in gaps:
                if gap["clip"] == name:
                    missing[int(gap["first_sample"]) : int(gap["stop_sample"])] += 1
            assert np.array_equal(missing[part], (b == 0)[part])
            (auditrow,) = [
                r
                for r in coverage
                if r["clip"] == name and float(r["start_get"]) == sh["start"]
            ]
            assert [
                int(auditrow[k]) for k in ("original", "skyline", "estimated")
            ] == np.bincount(b[part], minlength=3).tolist()
            total += sh["end"] - sh["start"]
            for r in sh["runs"]:
                used.add(i)
                assert not s.get("moving")
                p = np.array(r["poses"])
                assert len(p) >= 5 and np.isfinite(p).all() and (p[:, 3] > 0).all()
                d = np.diff(p[:, :4], axis=0)
                d[:, 0] = wrap(d[:, 0])
                d[:, 3] /= p[:-1, 3]
                peak = abs(d).max(0)
                assert np.all(peak < [1.4, 1.2, 0.8, 0.13])
                length = min(len(p) / 4 / row["rate"], sh["end"] - r["start"])
                seconds += length
                records.append(
                    [i, name, r["start"], len(p), round(length, 6), *peak.round(6)]
                )
    assert not old and transition.sum() == 121767 and len(lengths) == 122
    table(
        "tv_motion",
        "cut clip start_get samples seconds max_pan_step max_tilt_step max_roll_step max_relative_zoom_step",
        records,
    )
    summary = {
        "sha256": hashlib.sha256(TARGET.read_bytes()).hexdigest(),
        "clips_with_runs": len(used),
        "runs": len(records),
        "gaps": len(gaps),
        "one_sample_gaps": sum(
            int(g["stop_sample"]) - int(g["first_sample"]) == 1 for g in gaps
        ),
        "seconds": total,
        "projected_seconds": seconds,
        "gap_seconds": sum(float(g["seconds"]) for g in gaps),
        "percent": 100 * seconds / total,
        "baseline_by_current_original_direct_estimate": transition.tolist(),
    }
    print(summary)
    (OUT / "tv_audit.json").write_bytes((json.dumps(summary, indent=2) + "\n").encode())


if __name__ == "__main__":
    audit()
