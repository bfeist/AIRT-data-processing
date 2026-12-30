"""Station 7 pilot and small fixtures. No external media or GPU required."""

import json
from pathlib import Path
import sys

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research/gaussian_splatting"))
import hadley_scene as scene
from station7 import angles


def test_rewind_and_unobserved():
    times = [10, 20, 40]
    masks = np.array([[1, 1, 0, 0], [0, 1, 1, 0], [1, 0, 0, 0]], bool)
    for get, expected in [(40, [3, 2, 2, 0]), (9, [0]*4), (20, [1, 2, 2, 0]),
                          (19.999, [1, 1, 0, 0]), (39.999, [1, 2, 2, 0])]:
        assert scene.select(get, times, masks).tolist() == expected


def test_visibility_and_depth_order():
    assert scene.visible(np.array([[2., 1., 2., 3.]])).tolist() == [[True, False, False, True]]
    xyz = np.array([[0, 10, 0], [0, 5, 0]])
    rgb = np.array([[255, 0, 0], [0, 0, 255]], "u1")
    vectors = np.repeat(np.eye(3)[None], 2, axis=0)
    out = scene.render(xyz, vectors, rgb, [0, 0, 0, 10], (9, 9))
    assert out[4, 4, 2] > 240 and out[4, 4, 0] < 10


def test_azimuth_wrap_and_gap():
    shot = dict(start=10, end=20, runs=[
        dict(start=10, poses=[[359, 0, 0, 800, 1], [1, 2, 0, 800, 2]]),
        dict(start=18, poses=[[90, 0, 0, 810, 1]])])
    pose, flags = scene.pose_at(shot, 10.25, .5)
    assert pose[0] % 360 == 0 and pose[1] == 1 and flags == [1, 2]
    assert scene.pose_at(shot, 12, .5) is None
    assert scene.pose_at(shot, 20, .5) is None


def test_report_sources_and_edge_statistics():
    catalog = ROOT / "MISSION_DATA/15/catalog/gaussian_splatting"
    data = json.loads((catalog / "result.json").read_bytes())
    for i, snapshot in enumerate(data["snapshots"]):
        assert sum(snapshot["counts"]) == data["count"]
        assert not any(snapshot["counts"][i+1:])
    for i, obs in enumerate(data["observations"], 1):
        assert obs["get"] == data["snapshots"][i]["get"]
        az, el = np.radians(angles(obs["pose"], 8, -6))
        xyz = np.array([[np.sin(az)*np.cos(el), np.cos(az)*np.cos(el), np.sin(el)]])
        expected = [327.5, 245.5]
        if "affine" in obs:
            expected = np.array([.8, .6, 1]) @ obs["affine"]
        else:
            assert obs["start"] + obs["file_s"]/obs["rate"] == pytest.approx(obs["get"], abs=1e-6)
            edge = np.loadtxt(catalog / f"edge{i}.tsv", skiprows=1)
            assert edge.shape == (640, 8)
            use = edge[:, 4] == 1
            assert use.sum() == obs["skyline"]["columns"]
            for key, col in (("rendered_px", 1), ("gradient_px", 7)):
                errors = abs(edge[use, col] - edge[use, 2])
                np.testing.assert_allclose(np.percentile(errors, [50, 95]), obs["skyline"][key])
        np.testing.assert_allclose(scene.project(xyz, obs)[0], expected, atol=1e-7)
