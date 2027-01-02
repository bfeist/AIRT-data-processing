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


def test_clock_recovery_tests_held_out_slots_and_preserves_native_rate(tmp_path):
    tape = runner.Tape(tmp_path / "metadata", "A7_T106")
    path = timing.folder(tape) / "decode.json"
    zero = tape.base / "shared/range-zero.json"
    runner.put(zero, runner.encoded(dict(range_zero_s=5000)))
    frames = [[100 + i * 1.02, 5600 + i, .4] for i in range(1, 100)]
    frames[40][1] -= 86400
    runner.put(path, runner.encoded(dict(frames=frames)))
    native = [[4., 100., 500.], [202., 300., 498.]]
    clock = dict(authority="native", intervals=native, decode=runner.digest(path), calibration=runner.digest(zero))
    groups, checks = timing.recovery(tape, clock, 314)
    assert checks[0]["held_out_ms"]["count"] >= 40
    assert checks[0]["held_out_ms"]["max"] < 5
    assert timing.bounded_recovery(tape, clock, 314)
    assert not timing.bounded_recovery(tape, clock, 1510)
    original, _ = timing.joint_groups(tape.name, 314, native, None, {}, [])
    x, y, rate, segments = fit.map_arrays(dict(groups=sorted(original+groups)), 314, review=True)
    assert len(segments) == 3
    assert np.allclose(rate[(x <= 100) | (x >= 202)], 1.)
    assert np.interp(202, x, y) == pytest.approx(200)
    assert segments[-1]["first_get_s"] == 700
    path.write_bytes(b"{}")
    with pytest.raises(ValueError, match="Changed interval recovery"):
        timing.recovery(tape, clock, 314)


def test_clock_recovery_rejects_breaks_and_never_fills_uncoded_time():
    frames = [[i, 5000+i, .4] for i in range(100, 400) if not 175 <= i < 260]
    native = [[0, 99, 0], [400, 500, 0]]
    groups, _ = timing.frame_groups(frames, 5000, native, 500)
    assert [(a[0][0], a[-1][0]) for a in groups] == [(99, 174), (260, 400)]
    for row in frames[85:]:
        row[1] += 120
    groups, checks = timing.frame_groups(frames, 5000, native, 500)
    assert not groups and "Inconsistent" in checks[0]["review"]
    frames = [[i + (i % 2)*.035, 5000+i, .4] for i in range(100, 399)]
    groups, checks = timing.frame_groups(frames, 5000, native, 500)
    assert not groups and "Held-out" in checks[0]["review"]
    assert timing.frame_groups(frames, 5000, [], 500) == ([], [])


def test_carrier_recovery_decodes_real_symbols_without_forcing_endpoints(tmp_path):
    import soundfile as sf

    # Day 1, first 72 seconds of IRIG-B, with the recorder playing 2% slow.
    widths = np.full((72, 100), 2)
    widths[:, 0] = widths[:, 9::10] = 8
    for i, row in enumerate(widths):
        for start, value in ((1, i % 10), (6, i % 60 // 10), (10, i // 60), (30, 1), (80, i)):
            for bit in range(value.bit_length()):
                if value & (1 << bit):
                    row[start+bit] = 5
    seconds = np.arange(72 * 8160) / 8160
    symbol = seconds * 100
    high = (symbol % 1) * 10 < widths.ravel()[symbol.astype(int)]
    wav = tmp_path / "clock.wav"
    sf.write(wav, (.2 + .6*high)*np.cos(2*np.pi*1000*seconds), 8000)
    channel = dict(wav=wav, origin_s=10.)
    lo, hi = 10+3*1.02, 10+68*1.02
    frames, check = timing.carrier_frames(channel, lo, hi, 65)
    assert abs(check["endpoint_ms"]) < 1
    assert [f[1] for f in frames] == list(range(4, 68))
    assert all(abs(t-(10+label*1.02)) < .001 for t, label, _ in frames)
    assert not timing.carrier_frames(channel, lo, hi, 66)[0]
    tape = runner.Tape(tmp_path / "metadata", "A7_T106")
    path = timing.folder(tape) / "decode.json"
    zero = tape.base / "shared/range-zero.json"
    runner.put(zero, runner.encoded(dict(range_zero_s=0)))
    runner.put(path, runner.encoded(dict(frames=frames[5:12])))
    clock = dict(authority="native", intervals=[[1, lo, 3-lo], [hi, 83, 68-hi]],
                 decode=runner.digest(path), calibration=runner.digest(zero))
    assert timing.bounded_recovery(tape, clock, 84, channel)
    for f in frames[5:12]:
        f[0] += .04
    runner.put(path, runner.encoded(dict(frames=frames[5:12])), replace=True)
    clock["decode"] = runner.digest(path)
    assert not timing.bounded_recovery(tape, clock, 84, channel)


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


def test_join_keeps_exact_marker_instead_of_nearly_coincident_grid_tick():
    grid = np.arange(0, 100, .005)
    t = np.arange(60) + 25.000001314
    g = np.arange(60) + 500
    seed, _ = motion.join(np.column_stack((grid, grid)), grid, grid*0, np.ones_like(grid), [(t, g)])
    assert np.all(np.isin(t, seed[:, 0]))
    assert np.min(np.diff(seed[:, 0])) >= motion.MARKER_RADIUS
    assert np.max(abs(np.diff(seed[:, 1])/np.diff(seed[:, 0])-1)) <= .05


def test_reviewed_motion_gap_preserves_anchors_and_requires_exact_survey(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "MISSIONS", tmp_path)
    tape = "A7_T106"
    survey = tmp_path / "CH30.json"
    rec = dict(channel=30, sha256="original")
    motion.put(survey, motion.encoded(rec))
    times = np.arange(10, dtype=float)
    clocks = np.arange(100, 110)
    spans = [(times, clocks)]
    assert motion.reviewed_split(tape, survey, rec, spans) == (spans, None)
    path = tmp_path / "7/catalog/timing" / tape / "motion_gap.json"
    gap = dict(tape=tape, channel=30, source="test", wav_sha256="original",
               survey_sha256=motion.digest(survey), left_clock=104, right_clock=105)
    motion.put(path, motion.encoded(gap))
    parts, review = motion.reviewed_split(tape, survey, rec, spans)
    assert review == gap
    assert [(g[0], g[-1]) for t, g in parts] == [(100, 104), (105, 109)]
    assert np.array_equal(np.concatenate([t for t, g in parts]), times)
    with pytest.raises(ValueError, match="adjacent"):
        motion.reviewed_split(tape, survey, rec, [(times, clocks+20)])
    motion.put(survey, b"changed", replace=True)
    with pytest.raises(ValueError, match="survey"):
        motion.reviewed_split(tape, survey, rec, spans)


def test_slow_interval_needs_carrier_and_interior_labels(monkeypatch):
    times = np.r_[np.arange(6), 39.9, 40.9]
    labels = np.r_[np.arange(6), 39, 40]
    frames = [[5+i*34.9/34, 5+i, .5] for i in range(1, 34)]
    checks = []
    diagnostic = dict(endpoint_ms=.1)
    monkeypatch.setattr(timing, "carrier_frames", lambda *args: (frames, diagnostic))

    def verify():
        return motion.wave.checked_clock(times, labels, labels, 0, 1, 0, 40,
            carrier_check=lambda *args: motion.confirm_interval({}, checks, *args))

    assert np.array_equal(verify(), labels)
    assert len(checks) == 1
    diagnostic["review"] = "Carrier disagrees with bounding labels"
    with pytest.raises(ValueError, match="discontinuity"):
        verify()
    del diagnostic["review"]
    frames[12][1] += 1
    with pytest.raises(ValueError, match="discontinuity"):
        verify()
    assert len(checks) == 1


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
