"""Recheck source evidence and, where available, the actual packed rover scene."""
import base64
import json
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
CAT = ROOT/"research/gaussian_splatting/apollo15/station7/rover"
DEST = ROOT/".local/gaussian_splatting/spur"


def test_spur_scale_and_breaks():
    pose = json.loads((CAT/"poses.json").read_bytes())
    assert sorted(map(int,pose["centers"])) == list(range(12212,12223))
    np.testing.assert_allclose(pose["centers"]["12217"], 0)
    assert pose["pairs"]["12217"]["ties"] == 4
    assert pose["pairs"]["12218"]["ties"] == 0
    a,b = np.asarray(pose["hubs"])
    assert abs(np.linalg.norm(a-b)-pose["hub_spacing"]) < 1e-7
    assert .10 < abs(pose["hub_spacing"]-2.286) < .11


@pytest.mark.skipif(not (DEST/"Spur.html").exists(),reason="Optional local rover build")
def test_movable_cloud():
    report = json.loads((CAT/"cloud.json").read_bytes())
    html = (DEST/"Spur.html").read_text(encoding="utf8")
    assert "gl.POINTS" in html and "drawImage(" not in html
    binary = base64.b64decode(html.split("atob('")[1].split("'")[0],validate=True)
    packed = np.frombuffer(binary,"u1").reshape(-1,12)
    assert len(packed) == report["count"]
    assert int((packed[:,11] == 1).sum()) == report["paired"]
    with np.load(DEST/"cloud.npz") as data:
        obs = data["observations"]
        assert set(obs[:,9]) == set(range(12212,12223))
        assert not ((obs[:,9]==12215)&(obs[:,10]>=510)&(obs[:,11]<=410)).any()
        assert np.array_equal(packed[:,8:11],data["rgb"])
        assert np.array_equal(packed[:,11],obs[:,7])
        xyz = packed[:,:6].copy().view("<i2")/2000
        np.testing.assert_allclose(xyz,obs[:,:3],atol=.000251)
        np.testing.assert_allclose(packed[:,6:8].copy().view("<u2")[:,0]/1e5,obs[:,6],atol=.0000051)
    raw = (DEST/"Spur.ply").read_bytes().split(b"end_header\n",1)[1]
    ply = np.frombuffer(raw,"<f4").reshape(-1,17)
    assert np.isfinite(ply).all() and np.array_equal(ply[:,:3],obs[:,:3])
    # Lateral translation at fixed orientation must give more disparity nearby.
    depth = .72-xyz[:,1]
    use = (packed[:,11]==1)&(abs(xyz[:,0])<1.8)&(depth>1)
    shift = .4*682/depth[use]
    assert np.median(shift[depth[use]<3.5]) > 1.4*np.median(shift[depth[use]>5])


@pytest.mark.skipif(not (DEST.parent/"station-wide/Station7.html").exists(),reason="Optional station viewer")
def test_open_in_rover_mode():
    viewer = (DEST.parent/"station-wide/Station7.html").read_text(encoding="utf8")
    assert "select('spur');" in viewer
    payload = json.loads(viewer.split("const D=",1)[1].split(";\nconst $=",1)[0])
    assert payload["spur"] == (DEST/"Spur.html").read_text(encoding="utf8")
