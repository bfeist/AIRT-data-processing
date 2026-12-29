"""Check that pre-reviewed timing cannot supply a different map or replace row measurement."""
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
import one_tape
import interval_timing
import reviewed_intervals as reviews
from tape_metadata import Tape, digest, encoded, put


def test_review_replays_only_the_same_native_candidate(tmp_path, monkeypatch):
    tape = Tape(tmp_path / "metadata", "A12_T599")
    monkeypatch.setattr(one_tape, "MISSIONS", tmp_path / "missions")
    root = tmp_path / "candidate"
    rows = root / "head_rows.json"
    put(rows, encoded(dict(timecode_channel=30)))
    clock = dict(tape=tape.name, authority="native", calibration="cal", waveform="map",
                 decode="decode", verification="verified", rows=digest(rows))
    data = dict(native=clock, companions=[], sg={}, inputs=dict(clock=30), solver="solver", recovery_code={})
    plan = dict(tape=tape.name, evidence=data, method="interval_timing_v1", get_placement=dict(segments=[1]),
                support=dict(unsupported=[[0, 100]]), artifacts={"timing_map.npz": "reviewed"})
    put(reviews.record(tape), encoded(dict(source="review", candidate=reviews.fingerprint(plan))))
    published = []
    monkeypatch.setattr(interval_timing, "reference", lambda t: clock)
    monkeypatch.setattr(one_tape, "post_channels", lambda t, w: [30])

    def candidate(t, channels, native, sg, prior, workers, attempts):
        assert (t, channels, native, sg, prior, attempts) == (tape, [30], clock, None, None, [])
        return root

    monkeypatch.setattr(interval_timing, "candidate", candidate)
    monkeypatch.setattr(reviews, "check_timing", lambda p, k: (plan, None))
    monkeypatch.setattr(Tape, "publish_timing", lambda t, p, r: published.append((p, r)))
    status = SimpleNamespace(stage=lambda s: None)
    reviews.replay(tape, tmp_path, 1, status)
    for mapping, field, value in (
        (clock, "rows", "stale"), (clock, "calibration", "other"), (clock, "authority", "derived"),
        (data, "companions", ["peer"]), (data, "sg", {"source": "other"}), (data["inputs"], "clock", 3),
        (plan["artifacts"], "timing_map.npz", "other"), (plan, "get_placement", {}), (plan, "support", {})
    ):
        with monkeypatch.context() as patch:
            patch.setitem(mapping, field, value)
            with pytest.raises(ValueError):
                reviews.replay(tape, tmp_path, 1, status)
    assert published == [(root, rows)]
