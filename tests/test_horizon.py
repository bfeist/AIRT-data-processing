from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from horizon import DEG, R, destination, elevation_angle, pack, pixel, reduced, region


def test_spherical_horizon():
    # The tangent to a sphere is the highest apparent point.
    eye = 1.6
    theta = np.arccos(R/(R+eye))
    distance = R*theta
    angle = elevation_angle(0, eye, distance)
    assert np.isclose(angle, -np.degrees(theta))
    assert angle > elevation_angle(0, eye, distance*2)
    assert angle > elevation_angle(0, eye, distance/2)
    assert np.allclose(destination([15, 0], 90, DEG), (16, 0))
    assert np.allclose(destination([15, -9], 0, DEG), (15, -8))
    assert pixel(.5/512, .5/512) == (0, -1)
    assert pixel(.5/512, -.5/512) == (0, 0)


def test_ring_payload(tmp_path):
    y, x = np.mgrid[-128:129, -128:129]
    a = 2*x-y*.5
    levels, meta = pack(a, 8, 1, tmp_path / "test.gz")
    xx = np.linspace(-128, 128, 1025)
    yy = xx[::-1]*.3
    assert np.allclose(reduced(levels, xx, yy), 2*xx-yy*.5)
    assert meta["vertices"] < 5*17**2
    levels, meta = pack(a, 8, 1, tmp_path / "wider.gz", inner_half=12)
    assert np.allclose(reduced(levels, xx, yy), 2*xx-yy*.5)


def test_measured_skylines():
    import json
    for mission in ("11", "15", "16", "17"):
        folder = Path(__file__).resolve().parents[1] / "MISSION_DATA" / mission / "catalog/horizon"
        data = json.loads((folder / "results.json").read_bytes())
        rows = np.loadtxt(folder / "profiles.tsv", skiprows=1, usecols=range(1, 10))
        assert rows.shape == (len(data["views"])*2*1440, 9)
        assert np.isfinite(rows).all()
        for record, block in zip(data["measurements"], rows.reshape(-1, 1440, 9), strict=True):
            eye, az, near, ref, fine, small, raw, distance, clipped = block.T
            assert np.all(eye == record["eye"])
            assert np.array_equal(az, np.arange(1440)/4)
            assert (ref >= clipped).all()
            assert distance.max()/1000 == record["maxPeakKm"]
            for name, curve in [("fine", fine), ("small", small)]:
                expected = record[name+"AbsDegP95Max"]
                assert np.allclose(np.percentile(abs(ref-curve), [95, 100]), expected, atol=.00002)



def test_prime_meridian(monkeypatch, tmp_path):
    def tile(path, *args, **kwargs):
        west = "315_360" in path.name
        values = np.arange(23040) - (23040 if west else 0)
        return np.broadcast_to(values / 1000, (15360, 23040))

    monkeypatch.setattr(np, "memmap", tile)
    heights, cx, cy = region([.5/512, 1], tmp_path, size=2)
    assert cx == 0
    assert np.allclose(heights, np.arange(-2, 3))
