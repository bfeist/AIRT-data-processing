"""BBC picture exclusions and independent programme clocks."""

import numpy as np
import pytest
from video_bbc import WORK, check_clip, repeats, unpack
from video_sources import CATALOG, read_table


def test_packed_audio():
    words = np.arange(8, dtype="<i4")
    words[:4] |= np.array([1, -2, 3, -4], dtype="<i4") << 8
    expected = np.array([[1, -2, 3, -4]]) * 4096
    np.testing.assert_array_equal(unpack(words.tobytes(), True), expected)
    pcm = b"".join((x * 16).to_bytes(3, "little", signed=True) for x in [1, -2, 3, -4])
    np.testing.assert_array_equal(unpack(pcm, False), expected)
    with pytest.raises(ValueError):
        unpack(words[::-1].tobytes(), True)


def test_jumps_holds_and_weak_matches_break_runs():
    rows = [
        {"source": "a", "file_s": i * 30, "dvd": "b", "dvd_s": t, "correlation": score}
        for i, (t, score) in enumerate(
            [
                (0, 0.9),
                (30, 0.9),
                (30, 0.9),
                (60, 0.5),
                (90, 0.9),
                (150, 0.9),
                (181, 0.9),
            ]
        )
    ]
    assert [(r["first_sample_s"], r["last_sample_s"]) for r in repeats(rows)] == [
        (0, 30),
        (150, 180),
    ]


def test_excluded_picture_blocks_render():
    clip = {"source": "a", "in_s": 2, "out_s": 10, "status": "review"}
    with pytest.raises(ValueError, match="Overlaps DVD"):
        check_clip(
            clip,
            [{"source": "a", "first_sample_s": 5, "last_sample_s": 35, "dvd": "b"}],
        )


def test_local_bbc_review():
    if not (WORK / "pictures.tsv").exists():
        pytest.skip("Local BBC measurements unavailable")
    excluded = read_table(CATALOG / "bbc_repeats.tsv")
    assert [
        {k: str(v) for k, v in r.items()}
        for r in repeats(read_table(WORK / "pictures.tsv"))
    ] == excluded
    for clip in read_table(CATALOG / "bbc_review.tsv"):
        check_clip(clip, excluded)


def test_broadcast_web_clocks():
    from video_encode import frame_count
    from video_timeline import active, broadcast_edits, compile_index

    index = compile_index(web=True)
    cuts = list(broadcast_edits(CATALOG))
    assert {
        r["id"]: frame_count(r)
        for r in cuts
        if r["id"] in {"bbc-launch", "bbc-eva2", "bbc-ascent"}
    } == {
        "bbc-launch": 1020,
        "bbc-eva2": 15900,
        "bbc-ascent": 3304,
    }
    for r in cuts:
        start, end = float(r["get_start_s"]), float(r["get_end_s"])
        key = r["id"]
        assert active(index, start)[key] == 0
        assert active(index, (start + end) / 2)[key] == pytest.approx(
            frame_count(r) / 100
        )
        assert key not in active(index, end)


def test_broadcast_clock_rejects_changed_marker(tmp_path):
    from video_sources import write_table
    from video_timeline import broadcast_edits

    for name in ("sources.tsv", "bbc_cuts.tsv", "bbc_repeats.tsv", "bbc_alignment.tsv"):
        rows = read_table(CATALOG / name)
        if name == "bbc_alignment.tsv":
            rows[4]["get_s"] = str(float(rows[4]["get_s"]) + 0.1)
        write_table(tmp_path / name, rows)
    with pytest.raises(ValueError, match="broadcast clock"):
        list(broadcast_edits(tmp_path))


def test_broadcast_split_at_replay_and_reference_change():
    from video_bbc_select import split_runs

    points = [
        {"file_s": t, "get_s": g, "reference": ref}
        for t, g, ref in [
            (1, 10, "A"),
            (2, 11, "A"),
            (3, 9, "A"),
            (4, 10, "B"),
            (10, 16, "B"),
        ]
    ]
    assert [len(r) for r in split_runs(points)] == [2, 1, 1, 1]


def test_broadcast_rate_change_shares_endpoint():
    from video_bbc_select import fit_runs

    points = [
        {"file_s": t, "get_s": 3000 + t + max(0, t - 20) * 0.004} for t in range(41)
    ]
    left, right = fit_runs(points)
    assert left[0][-1] == right[0][0] == points[20]
    assert left[1] == pytest.approx(1)
    assert right[1] == pytest.approx(1.004)


def test_simulation_filter_preserves_live_clips():
    from video_timeline import compile_index, without_simulations

    full = compile_index(web=True)
    filtered = without_simulations(full)
    flagged = {c["id"] for c in full["clips"] if c.get("simulation")}
    assert {"bbc-eva2", "bbc-ascent"} <= flagged
    assert flagged == {
        c["id"] for c in full["clips"] if c["title"].startswith("SIMULATION · ")
    }
    assert flagged == {
        r["id"] for r in read_table(CATALOG / "web.tsv") if r["simulation"] == "1"
    }
    assert filtered["clips"] == [c for c in full["clips"] if c["id"] not in flagged]
    assert any(c["id"] == "bbc-launch" for c in filtered["clips"])


def test_all_masters_accounted_for():
    from itertools import pairwise

    from video_bbc_scan import masters
    from video_timeline import broadcast_edits

    report = read_table(CATALOG / "bbc_coverage.tsv")
    decisions = read_table(CATALOG / "bbc_decisions.tsv")
    cuts = list(broadcast_edits(CATALOG))
    assert {r["source"] for r in report} == set(masters())
    for r in report:
        sid = r["source"]
        spans = [d for d in decisions if d["source"] == sid]
        assert float(spans[0]["in_s"]) == 0
        assert float(spans[-1]["out_s"]) == float(masters()[sid]["video_duration_s"])
        assert all(float(a["out_s"]) == float(b["in_s"]) for a, b in pairwise(spans))
        assert int(r["frames"]) == round(float(r["duration_s"]) * 25)
        selected = [c for c in cuts if c["source"] == sid]
        assert len(selected) == int(r["mp4s"])
        for c in selected:
            assert any(
                d["decision"] in {"include", "existing"}
                and float(d["in_s"])
                <= float(c["in_s"])
                < float(c["out_s"])
                <= float(d["out_s"])
                for d in spans
            )
    ordered = sorted(cuts, key=lambda c: float(c["get_start_s"]))
    assert all(
        float(a["get_end_s"]) <= float(b["get_start_s"]) for a, b in pairwise(ordered)
    )
