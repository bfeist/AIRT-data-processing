"""Check the archived stereo pilot without the network share."""

import base64
import json
from pathlib import Path

import numpy as np

CAT = Path(__file__).resolve().parents[1]/"MISSION_DATA/15/catalog/gaussian_splatting"


def test_spatial_holdouts():
    report = json.loads((CAT/"genesis.json").read_bytes())
    assert {obs["id"] for obs in report["inputs"]} == {"AS15-86-11670", "AS15-86-11671"}
    assert [item["camera"]["id"] for item in report["checks"]] == ["AS15-86-11672", "AS15-86-11673"]
    for check in report["checks"]:
        number = check["camera"]["id"][-5:]
        rows = np.loadtxt(CAT/f"check{number}.tsv", skiprows=1)
        assert len(rows) == check["with_depth"]
        test = rows[:, 4] == 0
        assert test.sum() == check["test"] and test.sum() > 100
        blocks = rows[:, :2]//160
        assert not set(map(tuple, blocks[test])) & set(map(tuple, blocks[~test]))
        for col, key in enumerate(("stereo", "plane", "rotation"), 5):
            err = rows[test, col]
            assert (err <= 5).sum() == check[key]["within_5_px"]
            np.testing.assert_allclose(np.percentile(err, [50, 95]), check[key]["median_p95"], atol=.0001)
        assert check["stereo"]["within_5_px"] > check["plane"]["within_5_px"]


def test_packed_scene():
    page = (CAT/"Genesis.html").read_text(encoding="utf8")
    assert not any(name in page for name in ("CLOUD_DATA", "BASELINE", "PHOTO_LIST", "FOCAL_PX"))
    assert page.count('"image": "/9j/') == 4
    binary = base64.b64decode(page.split("atob('")[1].split("'")[0], validate=True)
    vertices = np.frombuffer(binary, dtype=[("xy", "<i2", (2,)), ("z", "<u2"),
                                            ("rgb", "u1", (3,)), ("type", "u1")])
    assert np.bincount(vertices["type"]).tolist() == [0, 317603, 12511, 6014, 3560]
    assert 1.3 < vertices["z"].min()/10000 < vertices["z"].max()/10000 < 4.5
    report = json.loads((CAT/"genesis.json").read_bytes())
    controls = np.array(report["hardware_m"])
    np.testing.assert_allclose(np.linalg.norm(controls[1:4]-controls[0], axis=1), report["legs_m"])
    assert report["legs_m"][1] < .45 < report["legs_m"][2]
