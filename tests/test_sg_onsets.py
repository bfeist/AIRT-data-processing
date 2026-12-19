import json
import sys
from collections import defaultdict
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import _bootstrap  # noqa: F401
from sg_onsets import (
    align,
    allowed_run,
    check_clocks,
    clusters,
    locate,
    main,
    minute_errors,
    programme,
    read,
    reviewed_openings,
    scheduled,
    select,
    waveform_index,
)


def test_witnesses_require_complete_unchanged_text():
    import hashlib
    from export_sg import overlapping_witnesses

    events = [dict(event_id=k, who="PAO", text=t)
              for k, t in zip("abc", ["first second", "first", "second"])]
    digest = hashlib.sha256(b"first second\nfirst\nsecond").hexdigest()
    review = [dict(omit="a", retain="b,c", pdf_pages="1-2", text_sha256=digest)]
    assert overlapping_witnesses(events, review, pao=True) == {"a"}
    with pytest.raises(ValueError, match="Missing"):
        overlapping_witnesses(events[:2], review, pao=True)
    with pytest.raises(ValueError, match="Missing"):
        overlapping_witnesses(events, review, pao=False)
    events[1]["text"] = "changed"
    with pytest.raises(ValueError, match="Recheck"):
        overlapping_witnesses(events, review, pao=True)


def test_reviewed_openings_require_current_audio():
    events = [dict(event_id=k, who="PAO") for k in ("a", "b")]
    sources = {"619": {"get_zero_s": 100, "pao_openings_s": {"a": 10, "b": 3610}}}
    clips = {"619": [dict(start=105, end=3715, offset=5)]}
    assert reviewed_openings(events, clips, sources) == {
        "a": (110, "619"), "b": (3710, "619")
    }
    clips["619"][0]["end"] = 3710
    with pytest.raises(ValueError, match="opening b"):
        reviewed_openings(events, clips, sources)


def test_concurrent_announcement_requires_same_tape_and_clock():
    events = [dict(event_id="a", who="PAO"), dict(event_id="b", who="CDR")]
    sources = {
        "main": dict(metadata_sha256="one", get_zero_s=100, concurrent_openings_s={"a": 9}),
        "voice": dict(source_tape="main", metadata_sha256="one", get_zero_s=100,
                      crew_openings_s={"b": 11}),
    }
    clips = {"voice": [dict(start=105, end=120, offset=5)]}
    assert reviewed_openings(events, clips, sources) == {
        "a": (109, "main"), "b": (111, "voice")
    }
    sources["voice"]["metadata_sha256"] = "other"
    with pytest.raises(ValueError, match="opening a"):
        reviewed_openings(events, clips, sources)


def test_reviewed_ia_opening_follows_scheduled_offset():
    events = [dict(event_id="a", who="PAO")]
    sources = {"549": dict(clock="schedule", pao_openings_s={"a": 10})}
    clips = {"549": [dict(start=105, end=120, offset=5)]}
    assert reviewed_openings(events, clips, sources) == {"a": (110, "549")}
    clips["549"].append(dict(start=205, end=220, offset=5))
    with pytest.raises(ValueError, match="opening a"):
        reviewed_openings(events, clips, sources)


def event(key, stamp, text, baseline=None):
    return {
        "event_id": key,
        "key": None,
        "stamp": stamp,
        "baseline": stamp if baseline is None else baseline,
        "text": text,
        "who": "CDR",
    }


def test_partial_reel_and_skipped_audio():
    clips = programme(
        [
            {
                "kind": "sg",
                "file": "SG_audio/A15_SG_608-AAA.mp3",
                "start": 110,
                "end": 120,
                "offset": 50,
            }
        ]
    )
    assert list(scheduled(clips, "608-AAA", 50)) == [110]
    assert list(scheduled(clips, "608-AAA", 60)) == []
    run = {
        "source": "255-PAOa-608-AAA",
        "offset": 56,
        "first_center": 40,
        "last_center": 70,
        "peak": 0.81,
    }
    waves = waveform_index(clips, [run])
    assert waves[110] == {(106, 116, "608-AAA", 4)}
    assert not waves[105] and not waves[116]
    assert not waveform_index(clips, [dict(run, offset=0)])


def test_distinct_channels_and_short_replies():
    assert not list(clusters({"t": [(1, "a"), (1, "a"), (1, "b")]}))
    e = event("call", 100, "Ready.")
    hits = {"t": [(102.1, x) for x in range(6)]}
    waves = {102: [(101, 104, "reel", 4.3)]}
    value = locate(e, hits, waves, {})
    assert value == (106.4, "reel", 6, False)
    assert not select([e], {"call": value})
    reply = event("reply", 102, "Roger.")
    assert select([e, reply], {"call": value, "reply": (108.1, "reel", 5, False)}) == {
        "call": 106,
        "reply": 108,
    }
    hits["t"].extend((103.5, x) for x in range(5))
    waves[103] = waves[102]
    assert locate(e, hits, waves, {}) is None


def test_repeated_opening_and_stationary_neighbor():
    first = event("a", 70, "How do you read?", 100)
    second = event("b", 100, "How do you read?")
    occurrence = (70.4, "reel", 7, True)
    assert select([first, second], {"a": occurrence, "b": occurrence}) == {"a": 70}
    assert not select(
        [first, event("c", 101, "Okay.")], {"a": (102.2, "reel", 8, True)}
    )


def test_minute_error_needs_two_confirmed_anchors():
    rows = [event(str(i), i, "This is a transmission") for i in (30, 33, 37)]
    result = {"30": (90.1, "reel", 5, True)}
    minute_errors(rows, result, defaultdict(dict), {})
    assert "33" not in result
    result["37"] = (97.3, "reel", 6, True)
    minute_errors(rows, result, defaultdict(dict), {})
    assert "33" not in result
    hits = {("clause", "33"): {"t": [(93.2, ch) for ch in range(5)]}}
    minute_errors(rows, result, defaultdict(dict, hits), {93: [(90, 95, "reel", 0.0)]})
    assert result["33"] == (93.2, "reel", 5, False)


def test_afj_direct_only_and_unmatched_rows(tmp_path, monkeypatch):
    """An AFJ ground table can be processed before any 30-track delivery."""
    monkeypatch.setattr("sg_onsets.ROOT", tmp_path)
    manifest = tmp_path / "MISSION_DATA/7/catalog/sg_web/manifest.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(
        json.dumps(
            {
                "segments": [
                    {
                        "kind": "sg",
                        "file": "SG_audio/A07_SG_255-avt-07-03001.mp3",
                        "start": 100,
                        "end": 150,
                        "offset": 500,
                    },
                ]
            }
        ),
        newline="\n",
    )
    events = tmp_path / "afj_ground.tsv"
    events.write_text(
        "block_key\tget_seconds\tspeaker_label\ttext\n"
        "a\t101\tCrew\tWe have the signal.\n"
        "b\t109\tGround\tYou are looking good.\n"
        "c\t200\tCrew\tThis is outside coverage.\n",
        newline="\n",
    )
    direct = tmp_path / "observed.tsv"
    direct.write_text(
        "event_id\treel\tfile_s\tasr_text\n"
        "a\t255-avt-07-03001\t504.1\twe have the signal\n"
        "b\t255-avt-07-03001\t512.3\tyou are looking good\n"
        "c\t255-avt-07-03001\t600\tthis is outside coverage\n",
        newline="\n",
    )
    output, audit = tmp_path / "aligned.tsv", tmp_path / "audit.tsv"
    main(
        [
            "--mission",
            "7",
            str(events),
            str(output),
            "--direct",
            str(direct),
            "--timing-audit",
            str(audit),
        ]
    )
    rows = list(read(output))
    assert [(r["event_id"], r["stamp"], r["get_seconds"]) for r in rows] == [
        ("a", "101", "101"),
        ("b", "109", "109"),
        ("c", "200", "200"),
    ]
    assert rows[0]["text"] == "We have the signal."
    assert list(read(audit))[2]["selected"] == ""
    assert b"\r" not in output.read_bytes() + audit.read_bytes()


def test_waveform_only_uses_selected_bank_and_full_tape_id(tmp_path):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "segments": [
                    {
                        "kind": "sg",
                        "reel": "long-reel-name",
                        "file": "mixed.mp3",
                        "start": 100,
                        "end": 150,
                        "offset": 0,
                    },
                ]
            }
        ),
        newline="\n",
    )
    runs = tmp_path / "runs.csv"
    runs.write_text(
        "source,offset,first_center,last_center,peak\nlong-reel-name,97,1,10,0.88\n",
        newline="\n",
    )
    key = ["tape\thead\tdelivered_channel\tfinal_wav"]
    for i in range(5):
        channel = f"CH{i:02}"
        key.append(f"A7_T1\tHR2U\t{channel}\t{channel}/file.wav")
        (tmp_path / channel).mkdir()
        (tmp_path / channel / "timed_transcript.tsv").write_text(
            "segment\t1\t\tWe have the signal.\t0\t1\t0\t1\t102.1\t103\t0\t1\t1\taligned\n",
            newline="\n",
        )
    (tmp_path / "tape_channel_key.tsv").write_text("\n".join(key) + "\n", newline="\n")
    events = [event("call", 102, "We have the signal.")]
    # The feed is three seconds late. Keep the mission time.
    assert align(events, manifest, runs=runs, final=tmp_path) == {}
    runs.write_text(runs.read_text().replace(",97,", ",100,"), newline="\n")
    events[0]["baseline"] = 99
    assert align(events, manifest, runs=runs, final=tmp_path) == {"call": 102}
    assert align(events, manifest, runs=runs, final=tmp_path, heads=("HR1",)) == {}
    with pytest.raises(ValueError, match="go together"):
        align(events, manifest, runs=runs)
    with pytest.raises(ValueError, match="No alignment evidence"):
        align(events, manifest)


def test_clock_checks_preserve_irig_and_allow_verified_adjacent_reply():
    events = [event("ask", 100, "Ready."), event("reply", 102, "Roger.")]
    clips = {"a": [{"start": 95, "end": 120, "offset": 25}]}
    hits = {
        k: {"T": [(t, ch) for ch in range(6)]}
        for k, t in [("ask", 102.2), ("reply", 103.8)]
    }
    waves = {i: [(99, 110, "a", 4)] for i in (102, 103)}
    candidates = {"ask": (106.2, "a", 6, False), "reply": (107.8, "a", 6, False)}
    plan = {"irig": [[98, 108, "T"]]}
    # Timing the transcript to the delayed programme would move both lines.
    assert check_clocks(events, candidates, clips, hits, waves, plan)[0] == {}
    plan["reels"] = {"a": {"knots": [[0, 0], [34, -4], [40, -4], [60, 0]]}}
    assert check_clocks(events, candidates, clips, hits, waves, plan)[0] == {
        "ask": 102,
        "reply": 103,
    }
    events[0]["irig_get_s"] = 100.4
    assert check_clocks(events, candidates, clips, hits, waves, plan)[0] == {}


def test_refit_rejects_duplicate_support_and_dependent_clock_bias():
    from sg_refit import fit_blocks, supported_groups

    seg = {"start": 100, "end": 250, "offset": 0, "timing": "ia"}
    run = {"first_center": 5, "last_center": 10, "offset": 107, "peak": 0.83}
    assert not list(supported_groups(seg, [run, run]))
    run["last_center"] = 105
    calls = [(t + 0.3, t) for t in range(110, 200, 10)]
    assert next(iter(fit_blocks(seg, [run], calls, [], 7)))[4] == 0
    assert next(iter(fit_blocks(seg, [run], calls, [[100, 230, "T"]], 7)))[4] == 7
    # The same timecode tape with a gap through the call is insufficient.
    gap = [[100, 130, "T"], [150, 230, "T"]]
    assert next(iter(fit_blocks(seg, [run], calls, gap, 7)))[4] == 0


def test_refit_keeps_full_duration_and_honors_speech():
    import numpy as np
    from sg_refit import displacement, fit_curve, inverse_map

    seg = {"start": 0, "end": 60, "offset": 0, "timing": "irig"}
    audio = np.zeros(60 * 8000, dtype=np.int16)
    audio[18 * 8000 : 43 * 8000] = 900
    blocks = [(18, 43, -3, 25, -3, "broadcast delay", 5, -3.1)]
    knots = fit_curve(seg, blocks, audio)
    assert displacement(knots, 25) == pytest.approx(-3, abs=0.01)
    reel = {"drift_scale_s": 60, "drift_coefficients_s": [0.3]}
    t, u = inverse_map(reel, 60, knots)
    assert u[0] == 0 and u[-1] == pytest.approx(60.3)
    assert (np.diff(u) > 0).all()
    assert np.max(np.abs(np.diff(u[(t >= 20) & (t <= 40)]) / 0.1 - 1.005)) < 0.001
    assert not fit_curve(seg, [], audio)
    with pytest.raises(ValueError, match="invalid refit"):
        inverse_map(reel, 60, [[0, 0], [15, -18], [60, 0]])


def test_short_opposite_runs_limit_extrapolation():
    from sg_refit import fit_blocks

    segment = {"offset": 0, "start": 100, "end": 230, "timing": "ia"}
    # Three 1.5 s matches are below the six seconds of pooled support.
    runs = [
        {"first_center": x, "last_center": x + 1.5, "offset": 98, "peak": 0.9}
        for x in (2, 20, 35)
    ]
    runs.append({"first_center": 50, "last_center": 100, "offset": 102, "peak": 0.9})
    guard, supported = fit_blocks(segment, runs, [], [[100, 230, "T"]], None)
    assert guard[4] == 0 and supported[4] == 2
    assert guard[1] < supported[0]
    # At the threshold, the earlier matches have their own IRIG support.
    for run in runs[:3]:
        run["last_center"] = run["first_center"] + 2
    first, second = fit_blocks(segment, runs, [], [[100, 230, "T"]], None)
    assert first[4] == -2 and second[4] == 2


def test_replays_are_playback_only():
    from sg_onsets import direct_index

    clips = programme(
        [
            {
                "kind": "sg",
                "timing": "replay",
                "reel": "R",
                "start": 100,
                "end": 150,
                "offset": 0,
            }
        ]
    )
    row = {"event_id": "a", "reel": "R", "file_s": 2, "asr_text": "We have the signal."}
    assert not direct_index(clips, [row])
    run = {
        "source": "R",
        "first_center": 1,
        "last_center": 10,
        "offset": 100,
        "channel": "15",
        "peak": 0.95,
    }
    assert not waveform_index(clips, [run])
    plan = {
        "exclude_file_s": {"R": [[10.5, 20]]},
        "exclude_capcom_get": {"15": [[200, 230]]},
    }
    assert not allowed_run(run, plan)
    assert not allowed_run(dict(run, first_center=30, last_center=38, offset=180), plan)
    assert allowed_run(dict(run, first_center=30, last_center=38, offset=100), plan)


def test_replay_intervals_have_zero_displacement():
    import numpy as np
    from sg_refit import check_replays, displacement

    root = Path(__file__).resolve().parents[1]
    path = root / "MISSION_DATA/15/catalog/sg_refit/map.json"
    plan = json.loads(path.read_bytes())
    check_replays(plan, path.parent.parent)
    with pytest.raises(ValueError, match="Replay review changed"):
        check_replays(dict(plan, replay_inputs={}), path.parent.parent)
    assert sum(plan["excluded_anchors"].values()) == 22
    for reel, spans in plan["exclude_file_s"].items():
        if reel not in plan["reels"]:
            continue
        knots = plan["reels"][reel]["knots"]
        assert np.all(np.diff(np.asarray(knots)[:, 0]) > 0)
        for a, b in spans:
            probes = np.array([a, b, *[x for x, _ in knots if a < x < b]])
            assert np.max(abs(displacement(knots, probes))) < 1e-5
