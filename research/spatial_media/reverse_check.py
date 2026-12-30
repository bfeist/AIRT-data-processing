"""Read-only checks against the measured edition. Run before regenerating evidence."""

import csv
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
from reverse_people import OUT, ROWS, TARGET, D, body, marks, pixel, poses


def rows(name):
    with (OUT / f"reverse_{name}.tsv").open(encoding="utf8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def run():
    if not __debug__:
        raise RuntimeError("Assertions required")
    inputs = json.loads((OUT / "reverse_inputs.json").read_bytes())
    for name, expected in inputs.items():
        if name.isdecimal():
            rec = ROWS[int(name)]
            assert [rec["id"], rec["sha256"]] == expected[:2]
            path = D / (name + ".npy")
            expected = expected[2]
        else:
            root = (
                TARGET.parent
                if name.startswith("surface") or name.endswith(".csv")
                else OUT
            )
            path = (
                OUT.parent / "surface/rover.tsv" if name == "rover.tsv" else root / name
            )
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected, path
    assert ROWS == [
        json.loads(line)["clip"]
        for line in (OUT / "tv_trials.jsonl").read_bytes().splitlines()
    ]
    for i, k, _, x, y, t, _ in marks:
        p = poses(i)[k]
        v = body(p, x, y, t)
        np.testing.assert_allclose(pixel(v, p), [x, y], atol=1e-7, rtol=0)
        assert abs(pixel(v + [0, 1.85, 0], p)[1] - t) < 1e-7
    assert len(marks) == 69 and len(rows("people")) == 72
    for name, n in {
        "sky": 243,
        "views": 6426,
        "stations": 28,
        "crest": 66,
        "photo": 4,
        "controls": 24,
        "cap": 36,
        "flag": 24,
    }.items():
        data = rows(name)
        assert len(data) == n and all(None not in row.values() for row in data)
    sky = rows("sky")
    assert (
        sum(
            int(r["views"])
            for r in sky
            if not any(float(r[k]) for k in ("dx", "dz", "dh"))
        )
        == 368
    )
    for r in rows("people") + rows("photo") + rows("rover") + rows("flag"):
        dx, dy, dz = [float(r[k]) - float(r["old_" + k]) for k in "xyz"]
        assert abs(np.hypot(dx, dz) - float(r["delta_plan"])) < 0.002
        assert abs(dy - float(r.get("dy", r.get("delta_y")))) < 0.002
    for parity in ["0", "1"]:
        for cut, method in [("30", "translated"), ("71", "walk"), ("95", "hold")]:
            a = [
                r
                for r in rows("controls")
                if r["training_parity"] == parity and r["cut"] == cut
            ]
            assert min(a, key=lambda r: float(r["median_boot_px"]))["method"] == method
    for r in rows("flag"):
        if r["height"] == "1.85":
            assert float(r["pole_only_gear"]) < float(r["gear"]) < float(r["old_gear"])
    clock = json.loads((OUT / "reverse_clock.json").read_bytes())
    assert [clock[k]["n"] for k in ("broadcast", "disc")] == [130, 30]
    assert max(abs(r[2] - r[4]) for r in clock["records"]) < 0.2
    assert (
        float(rows("windows")[2]["get_first"]) - float(rows("windows")[0]["get_last"])
        > 29
    )
    images = list(OUT.glob("reverse_*.jpg"))
    assert len(images) == 6 and all(cv2.imread(str(im)) is not None for im in images)
    for path in [*Path(__file__).parent.glob("reverse*.py"), *OUT.glob("reverse*")]:
        if path.suffix != ".jpg":
            assert b"\r" not in path.read_bytes(), path
    print(
        "Verified input digests, 69 ray round trips, coverage, offsets, splits, clocks and six overlays."
    )


if __name__ == "__main__":
    run()
