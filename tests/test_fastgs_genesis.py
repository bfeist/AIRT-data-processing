"""Audit the delivered FastGS comparison offline without requiring an NVIDIA GPU."""
import base64
import json
from pathlib import Path

import numpy as np
import pytest

CAT = Path(__file__).resolve().parents[1]/"research/gaussian_splatting/apollo15/station7"


def test_reserved_appearance_and_coverage():
    result = json.loads((CAT/"result.json").read_bytes())
    refinement = json.loads((CAT/"refinement.json").read_bytes())
    check = result["gradient"]
    assert abs(check["analytic"]-check["finite_difference"]) < 1e-4
    assert result["held_colour"] == 11674
    seed, pair, four = [result[k]["11674"] for k in ("seed", "fit2", "fit4")]
    assert seed["compared"] == pair["compared"] == four["compared"]
    assert seed["mae_255"] > pair["mae_255"] > four["mae_255"]
    held = refinement["scores"]["11674"]
    assert result["wide4"]["scores"]["11674"]["compared"]-seed["compared"] == held["new"] == 5056
    assert held["covered"][1] == held["covered"][2] > held["covered"][3]


def test_viewer_provenance():
    if not any((CAT / name).exists() for name in ("FastGS.html", "support.npz")):
        pytest.skip("Restore FastGS.html and support.npz per station7/fastgs.md")
    result = json.loads((CAT/"result.json").read_bytes())
    html = (CAT/"FastGS.html").read_text(encoding="utf8")
    assert html.count('"image": "/9j/') == 5 and "Five views · mixed times" in html
    raw, rgb = [base64.b64decode(s.split("'")[0], validate=True) for s in html.split("atob('")[1:]]
    cloud = np.frombuffer(raw, dtype="u1").reshape(-1, 10)
    assert len(cloud) == result["wide5"]["points"]
    with np.load(CAT/"support.npz") as evidence:
        assert evidence["original_rgb"].tobytes() == rgb
        np.testing.assert_array_equal(cloud[:, 9], evidence["flags"])
        np.testing.assert_array_equal(cloud[:, 6:9], evidence["trained_rgb"])
        extra = evidence["extra"]
        start = result["points"]
        assert start == len(evidence["original_xy"]) == len(evidence["original_rgb"])
        assert np.all(cloud[start:, 9] == 5) and len(extra) == len(cloud)-start
        assert (extra[:, 10] > .85).all()
        assert not (extra[:result["wide4"]["points"]-start, 11:] == 11674).any()
        assert (extra[:, 11] != extra[:, 12]).all()
        xyz = cloud[start:, :6].copy().view("<i2")
        np.testing.assert_allclose(xyz[:, :2]/10000, extra[:, :2], atol=.000051)
        np.testing.assert_allclose(xyz[:, 2].view("<u2")/10000, extra[:, 2], atol=.000051)
