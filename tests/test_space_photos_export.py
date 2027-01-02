"""Only the ephemeris comparison requires the archived DE440s and SPICE."""

import json
from datetime import datetime, timedelta, timezone
from itertools import pairwise

import numpy as np
import pytest
from scipy.spatial.transform import Rotation, Slerp

from research.orbital_media import export_app


def test_earth_weather_covers_get_and_starts_at_the_archived_utc_hour():
    catalog = export_app.CATALOG
    weather = json.loads((catalog / "viewer.json").read_bytes())["media"]["weather"]
    rows = export_app.read_tsv(catalog / "earth_weather.tsv")
    start = datetime(1900, 1, 1, tzinfo=timezone.utc) + timedelta(hours=int(rows[0]["utc_hour"]))
    zero = datetime.fromisoformat(json.loads((catalog.parent / "range-zero.json").read_bytes())["utc"])
    assert (start - zero).total_seconds() == weather["start"]
    assert len(rows) == weather["hours"]
    assert weather["start"] <= -43668
    assert weather["start"] + (len(rows) - 1) * 3600 >= 1069166
    for i, row in enumerate(rows):
        assert int(row["utc_hour"]) == int(rows[0]["utc_hour"]) + i
        assert len(row["sha256"]) == len(row["grid_sha256"]) == 64


def test_interpolated_moon_lighting_matches_spice():
    sp = pytest.importorskip("spiceypy")
    de440 = export_app.ARCHIVE / "de440s.bsp"
    if not de440.is_file() or not export_app.EARTH_PCK.is_file():
        pytest.skip("Restore both archived kernels per trajectory.md")
    data = export_app.ephemeris()
    rows = np.array(data["sky"])
    times, sun, q = rows[:, 0], rows[:, 1:4], rows[:, 4:]
    assert times[0] <= -43668 and times[-1] >= 1069166
    assert np.all(np.diff(times) == 3600)
    assert np.all(np.sum(q[1:] * q[:-1], axis=1) > 0)
    midpoints = (times[1:] + times[:-1]) / 2
    rotations = Slerp(times, Rotation.from_quat(q))(midpoints)
    interpolated = rotations.apply((sun[1:] + sun[:-1]) / 2)

    catalog = export_app.CATALOG
    kernels = [catalog / "naif0012.tls", catalog / "pck00011.tpc", de440, export_app.EARTH_PCK]
    with sp.KernelPool([str(path) for path in kernels]):
        # SP-4029 Apollo 15 range zero, independent of the exporter's epoch read.
        et = sp.str2et("1971-07-26T13:34:00") + midpoints
        expected, _ = sp.spkpos("SUN", et, "IAU_MOON", "NONE", "MOON")
        direct = Rotation.from_matrix([sp.pxform("J2000", "IAU_MOON", t) for t in et])
        earth = Slerp(times, Rotation.from_quat(data["earthRotation"]))(midpoints)
        itrf = Rotation.from_matrix([sp.pxform("J2000", "ITRF93", t) for t in et])
        earth_sun, _ = sp.spkpos("SUN", et, "ITRF93", "NONE", "EARTH")
        moon = np.array(data["moon"])[2::4, 1:]
        rendered = earth.apply((sun[1:] + sun[:-1]) / 2 + moon)
    assert np.degrees((earth * itrf.inv()).magnitude()).max() < 1e-6
    # The shader uses direction. Linear interpolation shortens the solar
    # distance by ~14 km at 1 AU, without a comparable angular error.
    sine = np.linalg.norm(np.cross(rendered, earth_sun), axis=1)
    cosine = np.sum(rendered * earth_sun, axis=1)
    assert np.degrees(np.arctan2(sine, cosine)).max() < 2e-6
    assert np.degrees((rotations * direct.inv()).magnitude()).max() < 1e-6
    cross = np.linalg.norm(np.cross(interpolated, expected), axis=1)
    dot = np.sum(interpolated * expected, axis=1)
    assert np.degrees(np.arctan2(cross, dot)).max() < 2e-6


def test_priority_resumes_lower_sources_and_preserves_gaps():
    grs, pan, metric, jpl = [
        (source, "1") for source in ("GRS", "pan", "metric", "JPL")
    ]
    later = ("GRS", "2")
    spans = {grs: (0, 10), pan: (1, 9), metric: (2, 7), jpl: (3, 5), later: (12, 14)}
    arcs = {k: np.array([[a], [b]]) for k, (a, b) in spans.items()}
    assert export_app.selected_spans(arcs) == [
        (grs, 0, 1),
        (pan, 1, 2),
        (metric, 2, 3),
        (jpl, 3, 5),
        (metric, 5, 7),
        (pan, 7, 9),
        (grs, 9, 10),
        (later, 12, 14),
    ]


def test_contiguous_samples_and_separate_maneuvers():
    if not all(
        (export_app.CATALOG / name).exists() for name in ("lunar.tsv", "coasts.tsv")
    ):
        pytest.skip("Restore local trajectory outputs per trajectory.md")
    lunar = export_app.lunar()  # Also verifies every gap against gaps.tsv.
    assert all(a[0] <= b[0] for a, b in pairwise(lunar))
    assert all(0 < b[0] - a[0] <= 30.001 for a, b in pairwise(lunar) if a[-1] == b[-1])
    coasts = export_app.coasts()
    assert [p[-1] for p, q in pairwise(coasts) if p[-1] != q[-1]] == [1, 2, 3, 4]
    assert coasts[0][0] == export_app.seconds("002:56:03.610")
    assert coasts[-1][0] == export_app.seconds("294:58:54.700")


def test_flight_selection_by_id():
    photos = export_app.crew_photos()
    surface = set(photos["surfaceIds"])
    timed = set(photos["crewIds"])
    untimed = {r["id"] for r in photos["untimed"]}
    assert not surface & (timed | untimed)
    assert not timed & untimed
    assert {"AS15-84-11235", "AS15-92-12405a"} <= surface  # SEVA and partial frame
    assert {
        "AS15-99-13402",
        "AS15-96-13003",
        "AS15-96-13004",
    } <= timed  # Parking orbit and simultaneous CSM frames
    assert "AS15-84-11350" in untimed  # Post-rendezvous on a shared magazine
    assert "AS15-96-13105" not in timed | untimed  # Blank


def test_display_repairs_preserve_shutter_times_and_original_states():
    source = export_app.CATALOG / "overlays.json"
    if not source.exists():
        pytest.skip("Restore orbital overlays per trajectory.md")
    original = json.loads(source.read_bytes())
    updated = export_app.read_frames()
    changes = [(a, b) for a, b in zip(original, updated, strict=True) if a != b]
    assert [a["id"] for a, _ in changes] == ["AS15-M-0079", "AS15-M-0459"]
    for a, b in changes:
        for key in ("id", "utc", "get", "vector", "rev", "sourceRev", "alt"):
            assert a[key] == b[key]
        assert np.allclose(np.array(a["pos"]) * [1, -1, 1], b["pos"])
        assert np.allclose(np.cross(b["axes"][0], b["axes"][1]), b["axes"][2])
        assert a["score"] < 0.05 and b["score"] > 0.57
    assert json.loads(source.read_bytes()) == original


def test_unreviewed_previews_have_no_invented_time_or_pose():
    if not (export_app.CATALOG / "overlays.json").exists():
        pytest.skip("Restore orbital overlays per trajectory.md")
    rows = export_app.unreviewed(export_app.read_frames())
    assert all(set(r) == {"id", "url"} for r in rows)
    assert len(rows) == 1476


def test_measurements_use_width_for_both_axes_and_preserve_open_status():
    fits = export_app.disk_measurements()
    assert len(fits) == 12
    example = fits["AS15-96-13129"]
    assert example["aspect"] == pytest.approx(4600 / 4400)
    assert example["center"][1] == pytest.approx(2623.51 / 44)
    assert example["anchor"] == "AS15-96-13136"
    assert example["equivalentWidth"] == pytest.approx(105 / 1.86009)
    assert fits["AS15-91-12346"]["lens"] == 80
    assert "AS15-91-12346" in {r["id"] for r in export_app.crew_photos()["untimed"]}
