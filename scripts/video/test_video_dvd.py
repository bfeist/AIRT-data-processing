"""Rebuild the DVD decisions without accessing media drives."""

import json

import numpy as np
import pytest
from video_dvd import WORK
from video_dvd_fits import segments
from video_dvd_review import select
from video_dvd_trials import trial
from video_sources import CATALOG, read_table
from video_sync import reference
from video_timeline import timing_breaks


def strings(rows):
    return [{key: str(value) for key, value in row.items()} for row in rows]


def test_local_dvd_measurements():
    if not (WORK / "dvd_hits.tsv").exists():
        pytest.skip("Local DVD survey unavailable")
    hits = read_table(WORK / "dvd_hits.tsv")
    fits = read_table(WORK / "dvd_fits.tsv")
    assert strings(timing_breaks(hits)) == read_table(WORK / "dvd_breaks.tsv")
    assert strings(segments(hits)) == fits
    reviews = sorted(
        select(fits, read_table(CATALOG / "dvd_ranges.tsv")),
        key=lambda r: r["get_start_s"],
    )
    assert strings(reviews) == read_table(CATALOG / "dvd_review.tsv")
    chapters = {r["source"]: r for r in read_table(WORK / "dvd_chapters.tsv")}
    for row in reviews:
        name = row["source"]
        assert chapters[name]["state"] == "review"
        assert not chapters[name]["identical_samples"]
        assert 0 <= row["in_s"] < row["out_s"] <= float(chapters[name]["duration_s"])


def test_chapter_decisions():
    ranges = read_table(CATALOG / "dvd_ranges.tsv")
    reviews = read_table(CATALOG / "dvd_review.tsv")
    assert reviews
    for row in reviews:
        name = row["source"]
        assert not name.endswith("A3")
        a, b = float(row["in_s"]), float(row["out_s"])
        assert float(row["fit_first_s"]) <= a < b <= float(row["fit_last_s"])
        assert any(
            r["source"] == name and r["stream"] == row["stream"]
            and float(r["in_s"]) <= a < b <= float(r["out_s"])
            for r in ranges
        )
        duration = float(row["get_end_s"]) - float(row["get_start_s"])
        assert abs(duration * float(row["file_per_get"]) - (b - a)) < 0.00001
        assert row["status"] == "review"
        if name == "D3T2C13A1":
            assert b <= 640 or 852 <= a < b <= 964
        assert name not in {"D4T2C01A1", "D2T2C05A1", "D6T4C04A1"}
        assert not name.startswith("D6T2C02")


def test_picture_trials():
    rows = [trial(r) for r in read_table(CATALOG / "dvd_picture_trials.tsv")]
    assert rows[0]["get_start_s"] == rows[1]["get_start_s"] == 617834.95
    for row in rows:
        assert row["status"] == "trial"
        elapsed = float(row["cue_s"]) - float(row["in_s"])
        cue = row["get_start_s"] + elapsed / float(row["file_per_get"])
        assert abs(cue - float(row["event_get_s"])) < 1e-6


def test_short_cache_edge_excluded(tmp_path):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "segments": [
                    {
                        "start": 0,
                        "end": 10,
                        "offset": 0,
                        "file": "A15_SG_test.mp3",
                        "kind": "sg",
                    }
                ]
            }
        ),
        newline="\n",
    )
    np.zeros(79998, dtype="<i2").tofile(tmp_path / "test.s16")
    _, spans = reference(0, 10, tmp_path, manifest)
    assert spans == [(0, 79998 / 8000, "A15_SG_test.mp3")]
