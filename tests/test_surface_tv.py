"""Offline consistency checks for the Apollo 15 TV search and issue evidence."""

import csv
import itertools
import json
from pathlib import Path

CAT = Path(__file__).resolve().parents[1] / "MISSION_DATA/15/catalog"
TV = CAT / "spatial_media"


def table(path):
    with path.open(encoding="utf8") as file:
        return list(csv.DictReader(file, delimiter="\t"))


def test_every_approved_cut_has_bound_trials_and_complete_coverage():
    web = {
        row["id"]: row
        for row in table(CAT / "video/web.tsv")
        if row["simulation"] == "0"
        and not row["title"].startswith(("Mission Control", "Broadcast studio"))
        and row["status"] == "approved"
        and 400000 < float(row["get_start_s"]) < 623000
    }
    audit = table(TV / "tv_coverage.tsv")
    with (TV / "tv_trials.jsonl").open(encoding="utf8") as file:
        trials = [json.loads(line) for line in file]
    assert len(trials) == len(web) == 122
    assert (
        {row["clip"] for row in audit}
        == {r["clip"]["id"] for r in trials}
        == web.keys()
    )
    for row in trials:
        clip = row["clip"]
        name = clip["id"]
        catalog = web[name]
        assert clip["sha256"] == catalog["sha256"]
        assert abs(clip["start"] - float(catalog["get_start_s"])) < 0.001
        assert abs(clip["end"] - float(catalog["get_end_s"])) < 0.001
        spans = [r for r in audit if r["clip"] == name]
        assert float(spans[0]["start_get"]) == clip["start"]
        assert float(spans[-1]["end_get"]) == clip["end"]
        assert all(a["end_get"] == b["start_get"] for a, b in itertools.pairwise(spans))
        for entry in spans:
            assert float(entry["start_get"]) < float(entry["end_get"])
            assert int(entry["samples"]) == sum(
                int(entry[k]) for k in ("skyline", "estimated", "original")
            )
            assert (int(entry["runs"]) == 0) == (entry["original"] == entry["samples"])
        for tie in row["ties"] + row["second"]:
            assert tie[1] in web


def test_held_search_retains_rejections_and_displaced_camera_checks():
    records = json.loads((TV / "tv_held.json").read_bytes())
    trials = [
        json.loads(line)
        for line in (TV / "tv_held_trials.jsonl").read_bytes().splitlines()
    ]
    assert len(records) == len(trials) == 11
    assert sum(r["samples"] for r in records) == 7729
    for row, result in zip(records, trials, strict=True):
        assert row["chapter"] == result["chapter"]
        assert len(row["delta"]) == row["samples"] - 1
        assert all(0 <= fit[0] < row["samples"] for fit in result["fits"])
    park = json.loads((TV / "tv_liftoff.json").read_bytes())
    assert len({(r["x"], r["z"]) for r in park}) == 9
    # The flat skyline alone cannot validate final park.
    assert all(r["ridge_median_px"] < 1 and abs(r["vertical_px"][0]) > 20 for r in park)


def test_unknown_directions_stay_in_the_original_picture():
    audit = table(TV / "tv_coverage.tsv")
    for r in audit:
        if r["location"] in {
            "Camera move",
            "Departure",
            "Traverse · source uncertain",
        }:
            assert r["runs"] == "0"
    assert len({r["clip"] for r in audit if int(r["runs"])}) == 110
    assert [
        sum(int(r[k]) for r in audit)
        for k in ("samples", "skyline", "estimated", "original", "runs")
    ] == [121767, 11149, 91576, 19042, 428]


def test_falcon_returns_and_signal_breaks():
    evidence = json.loads((TV / "tv_falcon.json").read_bytes())
    frames = evidence["frames"]
    assert [len(frames[str(i)]) for i in range(13, 17)] == [656, 160, 96, 720]
    assert 239 < frames["13"][2][0] < 244
    assert 160 < frames["13"][200][0] < 170
    assert 320 < frames["15"][85][0] < 325
    assert all(p[4] == 2 for p in frames["14"])
    lost = [k for k, p in enumerate(frames["13"]) if not p[4]]
    assert lost == [*range(271, 279), *range(299, 305), *range(328, 331)]
    for cut, samples in frames.items():
        for p in samples:
            if p[4] == 1:
                assert p[5] > 57 and p[6] < 3 and p[7] >= 16 and p[8] < 3
        name = {
            "13": "d2t3c13a1-8133",
            "14": "d2t3c13a1-196133",
            "15": "d2t3c13a1-264133",
            "16": "d2t3c14a1-32066",
        }[cut]
        (row,) = [r for r in table(TV / "tv_coverage.tsv") if r["clip"] == name]
        for flag, key in enumerate(("original", "skyline", "estimated")):
            assert sum(p[4] == flag for p in samples) == int(row[key])
    for check in evidence["checks"][-5:]:
        assert check[10] > 0.95 and check[11] ** 2 + check[12] ** 2 < 3**2


def test_sessions_and_gap_evidence_reconcile_the_entire_sample_grid():
    sessions = table(TV / "tv_sessions.tsv")
    for edition, expected in [
        ("baseline", [10937, 50841, 59989]),
        ("current", [11149, 91576, 19042]),
    ]:
        parts = [r for r in sessions if r["edition"] == edition]
        assert [
            sum(int(r[key]) for r in parts)
            for key in ("skyline", "estimated", "original")
        ] == expected
        gaps = table(TV / f"tv_gaps_{edition}.tsv")
        assert all(
            float(a["seconds"]) >= float(b["seconds"])
            for a, b in itertools.pairwise(gaps)
        )
        assert all(r["decision"] and float(r["seconds"]) > 0 for r in gaps)
        assert (
            sum(int(r["stop_sample"]) - int(r["first_sample"]) for r in gaps)
            == expected[2]
        )
        assert (
            abs(
                sum(float(r["seconds"]) - float(r["projected_seconds"]) for r in parts)
                - sum(float(r["seconds"]) for r in gaps)
            )
            < 0.1
        )
    ladder = [r for r in parts if r["location"] == "Falcon ladder"]
    assert len(ladder) == 2 and sum(int(r["estimated"]) for r in ladder) == 2754
    assert all(int(r["original"]) > 0 and int(r["skyline"]) == 0 for r in ladder)


def test_tv_motion_and_transfers_are_bounded():
    audit = json.loads((TV / "tv_audit.json").read_bytes())
    runs = table(TV / "tv_motion.tsv")
    assert len(runs) == audit["runs"] and min(int(r["samples"]) for r in runs) >= 5
    assert (
        abs(sum(float(r["seconds"]) for r in runs) - audit["projected_seconds"]) < 0.001
    )
    assert all(
        float(r["max_pan_step"]) < 1.4
        and float(r["max_tilt_step"]) < 1.2
        and float(r["max_roll_step"]) < 0.8
        and float(r["max_relative_zoom_step"]) < 0.13
        for r in runs
    )
    assert audit["baseline_by_current_original_direct_estimate"][1][0] == 0
    assert len(table(TV / "object_survey.tsv")) == 1153
    assert len(json.loads((TV / "tv_gnomon.json").read_bytes())["controls"]) == 6
