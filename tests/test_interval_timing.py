from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
import one_tape as runner
import companion_fit as fit
import hybrid_motion as motion
import interval_timing as timing
import sg_curve


def test_shared_native_endpoint_preserves_gaps_and_rejects_disagreement():
    native = [[10, 20, 100], [20, 30, 100], [30, 40, 100], [41, 50, 100]]
    groups, _ = timing.joint_groups("A7_T117", 60, native, None, {}, [])
    assert groups == [[[10, 110], [20, 120], [30, 130], [40, 140]], [[41, 141], [50, 150]]]
    grid, output, rate, segments = fit.map_arrays(dict(groups=groups), 60, review=True)
    assert len(segments) == 2
    np.testing.assert_allclose(output, grid)
    np.testing.assert_allclose(rate, 1)
    native[1][2] += .001
    groups, _ = timing.joint_groups("A7_T117", 60, native, None, {}, [])
    with pytest.raises(ValueError, match="Conflicting companion anchors"):
        fit.map_arrays(dict(groups=groups), 60, review=True)


def test_single_partial_and_ambiguous_chains():
    assert runner.select_survey({30: "uncovered", 29: "absent"}, {30: "a"}) == "a"
    assert runner.select_survey({30: "gap", 29: "continuous"}, {29: "b"}) == "b"
    for other in ("gap", "partial", "inconsistent", "discontinuous"):
        with pytest.raises(ValueError):
            runner.select_survey({30: "gap", 29: other}, {})


def test_join_keeps_independent_clocks_and_tone_displacement():
    x = np.arange(0, 200.005, .005)
    tone = np.clip((x-60)/30, 0, 1)*.1
    spans = [(np.arange(40)*1.01+5.2, np.arange(40)+500),
             (np.arange(40)*.99+120.2, np.arange(40)+620)]
    seed, records = motion.join(np.column_stack((x, x+tone)), x, x*0, np.ones_like(x), spans)
    assert np.all(np.diff(seed[:, 1]) > 0)
    for rec, (times, labels) in zip(records, spans):
        y = np.interp(times, seed[:, 0], seed[:, 1])
        assert y + rec["clock_at_output_zero_s"] == pytest.approx(labels)
    assert np.diff(np.interp([55, 95, 115], seed[:, 0], seed[:, 1])) == pytest.approx([40.1, 20])
    assert seed[-1, 1] == pytest.approx(200.1)


def test_one_bad_span_does_not_remove_other_reference():
    frames, records = [], []
    for start, zero, bias in [(10, 5000, 0.), (1800, 4998, .01)]:
        labels = list(range(start+zero, start+zero+1200))
        records.append(dict(first_clock=labels[0], stop_clock=labels[-1],
                            decoded_clocks=labels, clock_at_output_zero_s=zero))
        frames.extend([[g-zero+bias, g, 1] for g in labels])
    intervals, reports = timing.verify(frames, records, 1000)
    assert intervals == [[10, 1209, 4000]]
    assert reports[1]["review"]
    assert fit.placement(dict(intervals=intervals), 12) == 4012
    assert fit.placement(dict(intervals=intervals), 1800) is None


def test_joint_timing_preserves_irig_and_unsupported_time():
    native = [[15, 3600, 500]]
    speech = [[t, t+500] for t in range(3650, 5100, 20)]
    times = np.arange(5500, 7000, 30)
    sg = sg_curve.TapeEvidence("A7_T100", 7200, times, times+500, [.05]*len(times),
                               [None]*len(times), ["nara"]*len(times), ["text"]*len(times))
    groups, diagnostics = timing.joint_groups("A7_T100", 7200, native, sg, {}, [speech])
    assert len(groups) == 3 and diagnostics["heldout"]
    grid, output, rate, segments = fit.map_arrays(dict(groups=groups), 7200, review=True)
    assert segments[0]["get_equals_output_plus_s"] == 500
    assert np.allclose(rate[grid <= 3600], 1)
    assert np.allclose(rate[(grid > 5100) & (grid < 5500)], 1)
    assert all(np.diff(output) > 0)


def test_companion_overlap_must_agree_before_extending():
    events = [[t, t+500, .95, 1, 2] for t in range(10, 2400, 10)]
    native = [[0, 1000, 500]]
    result = timing.check_matches(events, 2500, native)
    assert result["validated"] and result["groups"][0][0][0] > 1000
    assert not timing.check_matches(events, 2500, [[0, 1000, 501]])["validated"]


def test_abrupt_transport_change_keeps_validated_speech_positions():
    speech = [[t, 41500 + .977*(t-41000)] for t in range(41020, 59500, 30)]
    groups, _ = timing.joint_groups("A7_T100", 60200, [[65, 41000, 500]], None, {}, [speech])
    assert groups[1] == speech
    grid, output, _, segments = fit.map_arrays(dict(groups=groups), 60200, review=True)
    x, y = np.asarray(speech).T
    assert np.interp(x, grid, output) + segments[1]["get_equals_output_plus_s"] == pytest.approx(y)


def test_reviewed_sg_limits_authority_to_checked_audio(tmp_path, monkeypatch):
    tape = runner.Tape(tmp_path / "meta", "A7_T100")
    monkeypatch.setattr(runner, "MISSIONS", tmp_path)
    path = tmp_path / "7/catalog/timing/A7_T100/reference.json"
    calibration = tape.base / "shared/range-zero.json"
    runner.put(calibration, runner.encoded(dict(mission=tape.base.name)))
    plan_file = tape.path / "timing/plan.json"
    plan = dict(method="sg_text_audio_pspline", artifacts={"head_rows.json": "rows"},
                support=dict(first_anchor_s=1, last_anchor_s=200, intervals_600_s=[[1, 50], [125, 200]]),
                get_placement=dict(segments=[dict(tape_start_s=0, tape_end_s=200,
                                                  get_equals_output_plus_s=500)]))
    runner.put(plan_file, runner.encoded(plan))
    arrays = (np.array([0, 200]), np.array([0, 198]), None)
    monkeypatch.setattr(runner.Tape, "timing", lambda self: (plan, arrays))
    approval = dict(tape=tape.name, independent=True, source="external clock check",
                    timing_sha256=runner.digest(plan_file), calibration_sha256=runner.digest(calibration),
                    intervals_s=[[10, 150]])
    runner.put(path, runner.encoded(approval))
    ref = timing.reference(tape)
    assert fit.placement(ref, 20) == 520
    assert fit.placement(ref, 100) is None
    assert fit.placement(ref, 150) is None
    plan["method"] = "companion_speech_v1"
    with pytest.raises(ValueError, match="independent"):
        timing.reference(tape)


def test_review_map_does_not_select_timing(tmp_path):
    tape = runner.Tape(tmp_path / "metadata", "A7_T100")
    tape.processing.mkdir(parents=True)
    heads = tmp_path / "heads.json"
    runner.put(heads, runner.encoded(dict(tape=tape.name, anchors="measured",
               late_row_gap_s=1.38, channels={"2": dict(knots=[[0, 0], [1200, 0]])})))
    path = tmp_path / "review.json"
    runner.put(path, runner.encoded(dict(source=dict(channel=2, absolute_start=100, start_seconds=0),
                                         map_sha256="shared")))
    candidate = tmp_path / "candidate"
    binding = dict(inputs=dict(duration=1200), rows=runner.digest(heads))
    result = dict(groups=[[[10, 510], [950, 1450]]], unsupported=[[0, 10], [950, 1200]])
    fit.solution(tape, result, binding, heads, [dict(review_path=path)], candidate=candidate)
    assert not (tape.path / "timing").exists()
    assert runner.read(candidate / "plan.json")["support"]["unsupported"] == result["unsupported"]
    tape.publish_timing(candidate, candidate / "head_rows.json")
    assert tape.timing()[0]["method"] == "interval_timing_v1"


def test_short_edges_use_fixed_seconds_and_require_one_verified_span():
    clock = dict(authority="native", checks=[{}], intervals=[[229.2, 60190.2, 500]])
    assert timing.short_edges(clock, 60507.4)
    assert timing.short_edges(clock, 61161)
    assert not timing.short_edges(clock, 61161.1)
    assert not timing.short_edges(dict(clock, checks=[{"review": "failed"}]), 60507.4)
    assert not timing.short_edges(dict(clock, intervals=[[0, 30000, 500], [30001, 60507, 500]]), 60507.4)
    assert not timing.short_edges(dict(clock, intervals=[]), 60507.4)
    assert not timing.short_edges(dict(clock, intervals=[[66, 41045, 500]]), 60557)


def test_short_edges_publish_only_verified_get(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import mission_match

    tape = runner.Tape(tmp_path / "metadata", "A7_T106")
    tape.processing.mkdir(parents=True)
    root = timing.folder(tape)
    heads = root / "head_rows.json"
    runner.put(heads, runner.encoded(dict(tape=tape.name, anchors="measured",
               late_row_gap_s=1.38, channels={"2": dict(knots=[[0, 0], [60507, 0]])})))
    path = tmp_path / "review.json"
    runner.put(path, runner.encoded(dict(source=dict(channel=2, absolute_start=100, start_seconds=0),
                                         map_sha256="shared")))
    data = dict(duration=60507)
    clock = dict(authority="native", checks=[{}], intervals=[[229, 60190, 500]],
                 inputs=timing.irig_rows.key(data), rows=runner.digest(heads))
    runner.put(root / "clock.json", runner.encoded(clock))
    monkeypatch.setattr(timing, "selected", lambda tape: True)
    monkeypatch.setattr(timing, "reference", lambda tape: clock)
    monkeypatch.setattr(timing.irig_rows, "inventory", lambda *args, **kw: data)
    monkeypatch.setattr(runner, "post_channels", lambda *args: [dict(review_path=path)])
    status = SimpleNamespace(stage=lambda *args: None)
    assert "hold" not in mission_match.solve({}, tape, [object()], status)
    timing.prepare(tape, tmp_path, SimpleNamespace(stage="timing", workers=1), status)
    plan, (x, y, rate) = tape.timing()
    assert plan["support"]["unsupported"] == [[0, 229], [60190, 60507]]
    segment, = plan["get_placement"]["segments"]
    assert (segment["first_get_s"], segment["last_get_s"]) == (729, 60690)
    assert np.allclose(x, y) and np.allclose(rate, 1)
