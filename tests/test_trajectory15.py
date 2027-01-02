"""Cross-check exported orbit intervals and offline photo geometry without SPICE."""

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

BASE = Path(__file__).resolve().parents[1] / "MISSION_DATA/15/catalog/trajectory"


def rows(name):
    with (BASE / name).open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def seconds(value):
    h, m, s = map(float, value.split(":"))
    return h * 3600 + m * 60 + s


@pytest.mark.parametrize("r", rows("sources.tsv"), ids=lambda r: r["file"])
def test_source_integrity(r):
    path = BASE / r["file"]
    if path.suffix in {".bc", ".bsp", ".csv"} and not path.exists():
        pytest.skip("Restore the local kernels and state tables per trajectory.md")
    data = path.read_bytes()
    assert len(data) == int(r["bytes"])
    assert hashlib.sha256(data).hexdigest() == r["sha256"]


def test_trajectory_coverage():
    revolutions = rows("revolutions.tsv")
    assert [int(r["rev"]) for r in revolutions] == list(range(1, 75))
    assert [r["rev"] for r in revolutions if float(r["union_s"]) == 0] == ["45", "47"]
    for label, key, count in [
        ("all", "union_s", 36),
        ("JPL+camera", "jpl_camera_s", 29),
    ]:
        assert (
            sum(float(r[key]) == float(r["duration_s"]) for r in revolutions) == count
        )
        gaps = [
            (seconds(r["start"]), seconds(r["end"]))
            for r in rows("gaps.tsv")
            if r["sources"] == label
        ]
        intervals = [
            (seconds(r["start"]), seconds(r["end"]))
            for r in rows("intervals.tsv")
            if label == "all" or r["source"] != "GRS"
        ]
        for r in revolutions:
            a, b = seconds(r["start"]), seconds(r["end"])
            times = sorted(
                {a, b, *[t for span in intervals + gaps for t in span if a < t < b]}
            )
            supported = 0
            for lo, hi in zip(times, times[1:]):
                mid = (lo + hi) / 2
                ok = any(x <= mid < y for x, y in intervals)
                assert ok != any(x <= mid < y for x, y in gaps)
                supported += ok * (hi - lo)
            assert abs(supported - float(r[key])) < 0.005


def test_flight_segments():
    if not any((BASE / name).exists() for name in ("lunar.tsv", "coasts.tsv")):
        pytest.skip("Restore or build the local trajectories per trajectory.md")
    arcs = {}
    for r in rows("lunar.tsv"):
        key = r["source"], r["arc"]
        t = seconds(r["get"])
        if key in arcs:
            assert 0 < t - arcs[key] <= 30.001
        arcs[key] = t
        assert 1740 < np.linalg.norm([float(r[a + "_km"]) for a in "xyz"]) < 2060
    coast = rows("coasts.tsv")
    assert len({r["from_event"] for r in coast}) == 5
    assert all(
        float(row["position_km"]) < 0.01
        for row in rows("events_check.tsv")
        if row["position_used"] == "fit"
    )
    assert all(seconds(a["get"]) < seconds(b["get"]) for a, b in zip(coast, coast[1:]))


def test_photo_catalog_and_projection():
    ids = {r["id"] for r in rows("previews.tsv")}
    assert ids == {r["id"] for r in rows("frames.tsv")}
    assert len(ids) == 3429
    assert not ids.intersection(r["id"] for r in rows("outside_tables.tsv"))


def test_local_projections():
    if not (BASE / "overlays.json").exists():
        pytest.skip("Restore or build the local projections per trajectory.md")
    data = json.loads((BASE / "overlays.json").read_text())
    assert {item["id"] for item in data} == {r["id"] for r in rows("frames.tsv")}
    assert len(data) == 3429
    assert Counter(r["status"] for r in data) == {"matched": 1932, "candidate": 1497}
    for r in data:
        axes = np.array(r["axes"])
        np.testing.assert_allclose(axes @ axes.T, np.eye(3), atol=1e-6)
        ray = axes @ (np.array(r["center"]) * 1737.4 - r["pos"])
        assert np.linalg.norm(ray[:2]) < 0.001 and ray[2] < 0
        if r["status"] == "matched":
            assert r["score"] >= 0.35 and max(map(abs, r["shift"])) < 10
