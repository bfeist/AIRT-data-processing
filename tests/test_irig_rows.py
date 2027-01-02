"""Independent waveform, decision, cache and workflow checks for IRIG row placement."""

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
import irig_rows as r
import one_tape as ot
import verified_irig
from head_rows import shift_at
from tape_metadata import validate_heads


def test_fractional_signed_lag_and_competing_copy():
    rng = np.random.default_rng(23)
    x = np.zeros(64000)
    x[16000:35000] = rng.normal(size=19000)
    lag = 10320.35
    y = np.fft.irfft(np.fft.rfft(x) * np.exp(-2j * np.pi * lag * np.fft.rfftfreq(len(x))))
    rows = list(r.peaks(np.array([x, -y, x + y]), [3, 4, 7]))
    assert abs(rows[0][2] * 8000 - lag) < 0.15
    assert rows[0][3] < 0
    power = {str(c): [-25.0] for c in (3, 4, 7)}
    assert len(r.classify([[0, *v] for v in rows], {}, power)) == 1
    assert not r.classify([[0, 3, 4, 1.29, 0.5, 31, 0.1, 0]], {}, power)


def test_sparse_and_mixed():
    assert r.cluster([]) is None
    assert r.decision([], None)["row"] == "?"
    votes = [(i * 8, 3 + i % 2, 1.31, True) for i in range(8)]
    assert r.decision(votes, 1.31)["row"] == "E"
    assert r.decision(votes + [(88, 4, -1.31, True), (96, 3, -1.31, True)], 1.31)["row"] == "?"
    assert r.decision(votes[:1] * 10, 1.31)["row"] == "?"


def test_changing_stagger_needs_independent_local_support():
    import irig_dominance as dom
    from head_rows import INTERVAL_S

    step = int(INTERVAL_S)
    data = dict(channels={"2": {}, "3": {}, "4": {}}, clock=4, duration=step * 5)
    expected = [1.391, 1.391, 1.410, 1.412, 1.414]
    events = [[i*step + j*8, 2, 3+j%2, gap, .7, 0, .1, 0, "phrase"]
              for i, gap in enumerate(expected) for j in range(20) if not r.withheld(i*step+j*8)]
    assert r.cluster(events) is None
    assert r.local_gaps(data, events) == expected
    assert r.local_gaps(data, [e for e in events if e[2] == 3]) is None
    assert r.local_gaps(data, [e[:3] + [e[3] + (.1 if e[0] >= 2*step else 0)] + e[4:]
                               for e in events]) is None
    rows = r.intervals(data, events, 1.41, gaps=expected)
    assert [p["dominant_gap_s"] for p in rows["2"]] == expected
    dom.resolve(rows, [])
    checks = [[i*step + offset, 2, 3, gap, .003] for i, gap in enumerate(expected) for offset in (16, 56)]
    assert not dom.assess(rows, 1.41, checks, {})
    assert "validation" in dom.assess(rows, 1.41, checks[:6], {})


def test_transition_and_changing_gap():
    parts = [
        {
            "row": row,
            "start": i * 1800,
            "stop": (i + 1) * 1800,
            "dominant_gap_s": gap,
            "validation": {"windows": 3, "after_abs_p95_s": 0.001, "large": 0},
        }
        for i, (row, gap) in enumerate(zip("LLE", [1.37, 1.39, 1.39]))
    ]
    knots = r.proposal(parts)
    assert shift_at(knots, [900, 1800, 2700, 3600, 3900]) == pytest.approx([1.37, 1.38, 1.39, 0.695, 0])
    assert "transition" in r.qualify({"clock": 30}, {"9": parts}, 1.38)["9"][0]


def test_independent_speech_with_nonzero_origin(tmp_path):
    x = np.random.default_rng(8).normal(0, 0.1, 64000)
    channels = []
    for c, origin in [(3, 0), (4, 0.125)]:
        path = tmp_path / f"{c}.wav"
        sf.write(path, np.r_[np.zeros(10000 if c == 4 else 0), x], 8000)
        channels.append({"wav": path, "channel": c, "origin_s": origin})
    idx = {(0, 3): {"this is houston": 2.0}, (0, 4): {"this is houston": 3.4}}
    # Local time zero is before the second file starts. No fabricated padding.
    assert not list(r.check_window(0, channels, idx))
    for c in channels:
        c["origin_s"] += 15
        wave, sr = sf.read(c["wav"])
        sf.write(c["wav"], np.r_[wave, np.zeros(16000)], sr)
    idx = {(16, 3): {"this is houston": 18.0}, (16, 4): {"this is houston": 19.4}}
    assert next(iter(r.check_window(16, channels, idx)))[3] == pytest.approx(1.375, abs=0.0001)


def test_resume_and_provenance(tmp_path, monkeypatch):
    tape = SimpleNamespace(processing=tmp_path, name="G8_T42")
    data = {"duration": 16, "audio": "a"}
    monkeypatch.setattr(r, "inventory", lambda *_: data)
    calls = []
    monkeypatch.setattr(r, "scan_block", lambda *a: calls.append(1) or [[1]])
    root, _, _ = r.survey(tape, [], 1)
    assert r.survey(tape, [], 1)[2] == [[1]]
    assert calls == [1]
    path = root / "0000.json"
    path.write_bytes(path.read_bytes().replace(b"[[1]]", b"[[2]]"))
    with pytest.raises(ValueError, match="Changed"):
        r.survey(tape, [], 1)
    data["audio"] = "b"
    assert r.survey(tape, [], 1)[0] != root
    assert calls == [1, 1]


def test_dispatch_measure_then_reuse(tmp_path, monkeypatch):
    plan = {"artifacts": {}}
    tape = SimpleNamespace(timing=lambda: (plan, None))
    args = SimpleNamespace(stage="run", maps=None, workers=2, assessments=None)
    status = SimpleNamespace(stage=lambda *_: None)
    calls = []
    monkeypatch.setattr(verified_irig, "selected", lambda _: True)
    monkeypatch.setattr(ot, "timing", lambda *_: calls.append("GET"))
    monkeypatch.setattr(ot, "transcribe", lambda *_: calls.append("ASR"))
    monkeypatch.setattr(ot, "post_channels", lambda *_: [])

    def measure(*_):
        calls.append("rows")
        plan["artifacts"]["head_rows.json"] = "digest"

    monkeypatch.setattr(r, "measure", measure)
    from contextlib import nullcontext

    import processing_files

    monkeypatch.setattr(processing_files, "stage_receipts", lambda *_: nullcontext())

    def render(*_, **kwargs):
        calls.append("07b")
        raise ValueError("end test")

    monkeypatch.setattr(ot, "retime", render)
    for _ in range(2):
        with pytest.raises(ValueError, match="end test"):
            ot.finish(args, status, tape, tmp_path)
    assert calls == ["GET", "ASR", "rows", "07b", "GET", "ASR", "07b"]


def test_qualified_selection_and_hold(tmp_path, monkeypatch):
    data = {"clock": 30, "channels": {str(c): {} for c in (1, 2, 3, 4, 30)}, "duration": 320}
    plan = {
        "tape": "G8_T42",
        "targets": [{"channel": int(c)} for c in data["channels"]],
        "method": "irig_timecode_frame_anchored",
        "evidence": {"timecode_channel": 30},
    }
    from contextlib import nullcontext

    selected = []
    tape = SimpleNamespace(
        path=tmp_path,
        name=plan["tape"],
        update=nullcontext,
        attach_rows=lambda path: selected.append(ot.read(path)),
    )
    events = [
        [at, a, b, 1.31, 0.6, 0, 0.1, 0, ["word", at, at + 1.31]]
        for at in range(0, 320, 8)
        for a in (1, 2)
        for b in (3, 4)
    ]
    monkeypatch.setattr(r, "survey", lambda *_: (tmp_path, data, events))
    monkeypatch.setattr(r, "phrases", lambda *_: {})
    monkeypatch.setattr(r, "levels", lambda *_: {})
    monkeypatch.setattr(r, "classify", lambda *args: events)
    monkeypatch.setattr(
        r,
        "checks",
        lambda *_: [
            [at, a, b, lag, 0.7, 0.1, "word", at, at + lag] for at, a, b, lag, *_ in events if r.withheld(at)
        ],
    )
    r.measure(tape, [], 1)
    validate_heads(plan, selected[0])
    assert selected[0]["channels"]["3"]["rows"] == "L"
    assert selected[0]["channels"]["1"]["rows"] == "E"
    events.clear()
    with pytest.raises(ValueError, match="Review rows"):
        r.measure(tape, [], 1)
    assert len(selected) == 1


def test_dominant_signal_outweighs_duplicate_monitors():
    import irig_dominance as dom

    events = [[i * 8, 6, 3 + i % 2, 0, "E", 1.37, True, 0.03] for i in range(8)]
    events.extend([[i * 8, 6, peer, 0, "L", -1.37, True, 0.004] for i in range(20) for peer in (9, 15, 19)])
    parts = [{"row": "?", "confidence": "unresolved", "reason": "conflicting rows"}]
    dom.resolve({"6": parts}, events)
    assert parts[0]["row"] == "E"
    assert parts[0]["basis"] == "mixed-dominant"
    assert parts[0]["levels"]["L"]["windows"] == 20


def test_no_guess_and_no_false_slide():
    import irig_dominance as dom

    parts = [{"row": s, "confidence": "high", "reason": None, "dominant_gap_s": 1.37} for s in "ELE?"]
    events = [
        [k * 1800 + i * 8, 6, 3 + i % 2, k, s, 1.37 if s == "E" else -1.37, True, 0.03 if s == "E" else 0.002]
        for k, s in enumerate("ELE")
        for i in range(8)
    ]
    missing = [{"row": "?", "confidence": "unresolved", "reason": "missing"}]
    dom.resolve({"6": parts, "2": missing}, events)
    assert [p["row"] for p in parts] == list("EEEE")
    assert parts[1]["basis"] == "held-weaker-opposite"
    assert missing[0]["basis"] == "unresolved" and missing[0]["row"] == "?"


def test_component_uses_target_level():
    import irig_dominance as dom

    x = np.random.default_rng(47).normal(size=64000)
    y = np.roll(x, 8000)
    assert dom.component(x * 0.1, y, 1.0) == pytest.approx(0.1, abs=0.002)
    assert dom.component(x * 0.5, y, 1.0) == pytest.approx(0.5, abs=0.005)
    assert dom.component(x, y, -1.0) < 0.001
