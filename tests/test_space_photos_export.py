"""The space-photo index can be checked without Britannia or SPICE kernels."""

from itertools import pairwise

import numpy as np
import pytest

from research.orbital_media import export_app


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
