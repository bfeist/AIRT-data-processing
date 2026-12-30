"""Separate a wrong camera origin from a wrong trajectory in four short runs."""

import csv

import numpy as np
from reverse_people import (
    OUT,
    body,
    get,
    ground,
    marks,
    pivot,
    pixel,
    poses,
    table,
    track,
)


def run():
    cases = list(csv.DictReader((OUT / "reverse_motion.tsv").open(), delimiter="\t"))
    rows = []
    for i in [30, 71, 92, 95]:
        person = "Scott" if i == 92 else "Irwin"
        seq = [r for r in cases if int(r["cut"]) == i]
        stamps = [int(r["sample"]) for r in seq]
        picks = {
            k: (x, y, t) for j, k, n, x, y, t, _ in marks if i == j and person == n
        }
        obs = np.array([picks[k] for k in stamps])
        ref = np.stack([track(person, get(i, k)) for k in stamps])
        vec = np.stack([body(poses(i)[k], *picks[k]) for k in stamps])
        n = len(stamps)
        line = np.column_stack([np.ones(n), np.subtract(stamps, stamps[0])])
        for parity in [0, 1]:
            use = np.arange(n) % 2 == parity
            for name, prior, design in [
                ("translated", ref - pivot(i), line[:, :1]),
                ("hold", np.zeros_like(vec), line[:, :1]),
                ("walk", np.zeros_like(vec), line),
            ]:
                fit = (
                    prior
                    + design
                    @ np.linalg.lstsq(design[use], (vec - prior)[use], rcond=None)[0]
                )
                p = fit + pivot(i)
                gap = p[:, 1] - ground(p[:, 0], p[:, 2])
                err = []
                for j in np.flatnonzero(~use):
                    pose = poses(i)[stamps[j]]
                    boot = pixel(fit[j], pose)
                    top = pixel(fit[j] + [0, 1.85, 0], pose)[1]
                    err.append(
                        [np.linalg.norm(boot - obs[j, :2]), abs(top - obs[j, 2])]
                    )
                delta = p[-1] - p[0]
                rows.append(
                    [
                        i,
                        parity,
                        name,
                        len(err),
                        *np.round(
                            [
                                *np.median(err, axis=0),
                                *delta,
                                np.hypot(*delta[[0, 2]]),
                                min(gap),
                                max(gap),
                            ],
                            4,
                        ),
                    ]
                )
    table(
        "reverse_controls",
        "cut training_parity method reserved median_boot_px median_top_px dx dy dz plan min_clearance max_clearance",
        rows,
    )


if __name__ == "__main__":
    run()
