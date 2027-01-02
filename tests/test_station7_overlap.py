"""Check the archived wide-scene evidence without the optional SfM package."""

import csv
from itertools import combinations
import json
from pathlib import Path

import numpy as np

CAT = Path(__file__).resolve().parents[1]/"research/gaussian_splatting/apollo15/station7"


def rows(name):
    with (CAT/f"{name}.tsv").open(encoding="utf8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def test_pair_census():
    ids = sorted(int(r["id"][-5:]) for r in rows("scans"))
    assert ids == list(range(11662, 11695)) + list(range(12201, 12237))
    for name, frames in (("pairs", ids), ("contrast", list(range(12223, 12233)))):
        values = rows(name)
        assert [(int(r["first"]), int(r["second"])) for r in values] == list(combinations(frames, 2))
    cross = [int(r["inliers"]) for r in rows("pairs") if int(r["first"]) < 12000 < int(r["second"])]
    assert len(cross) == 1188 and not any(cross)
    assert sum(int(r["inliers"]) >= 30 for r in rows("pairs")) == 94


def test_independent_scenes_and_control_residuals():
    models = rows("models")
    assert len(models) == 13 and len(rows("datasets")) == 12
    assert len({r["frame"] for r in rows("poses")}) == 52
    assert len({f for r in models if int(r["points"]) >= 100 for f in r["frames"].split(",")}) == 50
    control = json.loads((CAT/"controls.json").read_bytes())
    centers = control["scott_centres_m"]
    assert sorted(centers) == [f"AS15-86-{n}.jpg" for n in range(11670, 11675)]
    span = max(np.linalg.norm(np.subtract(a, b)) for a, b in combinations(centers.values(), 2))
    assert .70 < span < .72
    for item in control["candidates"]:
        errors = np.linalg.norm(np.subtract(item["picks"], item["predicted"]), axis=1)
        assert abs(errors[-1]-item["sample_error_px"]) < .001
        assert abs(np.sqrt(np.mean(errors[:-1]**2))-item["control_rms_px"]) < .001
