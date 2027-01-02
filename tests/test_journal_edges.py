"""Regression checks for the T213 long uncoded tail."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
import one_tape
import journal_edges as journal
from tape_metadata import Tape, digest, encoded, put


SPAN = [70, 23070, 513000]


def test_no_release_for_weak_concentrated_or_conflicting_matches():
    hits = [[t, t + SPAN[2], 0, 30] for t in range(100, 20100, 1000)]
    assert journal.compare(hits, SPAN)["passed"]
    assert not journal.compare([], SPAN)["passed"]
    assert not journal.compare(hits[:-1], SPAN)["passed"]
    assert not journal.compare([[t, t + SPAN[2], 0, 1] for t in range(100, 130)], SPAN)["passed"]
    assert not journal.compare(hits + [[30000, 500000, 2, 1]], SPAN)["passed"]
    assert not journal.compare(hits + [[200, 513210, 0, 1], [250, 513260, 0, 1]], SPAN)["passed"]
    assert not journal.compare([[t, g, 1, n] for t, g, _, n in hits], SPAN)["passed"]


def test_only_single_verified_apollo8_native_interval(tmp_path, monkeypatch):
    monkeypatch.setattr(one_tape, "MISSIONS", tmp_path / "missions")
    tape = Tape(tmp_path, "A8_T213")
    clock = dict(authority="native", intervals=[SPAN], checks=[dict(accepted=22407)])
    assert not journal.eligible(tape, clock, 39419)
    put(journal.manifest(tape), encoded(dict(source="journal")))
    assert journal.eligible(tape, clock, 39419)
    assert not journal.eligible(tape, clock, 23100)
    assert not journal.eligible(tape, clock, 50000)
    for change in [dict(authority="derived"), dict(intervals=[]), dict(intervals=[SPAN, SPAN]),
                   dict(checks=[dict(review="conflict")])]:
        assert not journal.eligible(tape, dict(clock, **change), 39419)
    report, _ = journal.report_path(tape, tmp_path)
    put(journal.manifest(tape), encoded(dict(source="other")), replace=True)
    assert journal.report_path(tape, tmp_path)[0] != report


def test_check_all_edge_transcripts_and_identity(tmp_path):
    tape = Tape(tmp_path, "A8_T213")
    path = tape.path / "channels/CH03/transcript.json"
    identity = dict(canonical_origin_s=20, sample_rate=8000)
    near = dict(sf=23060*8000, ef=23061*8000, text="real speech")
    far = dict(sf=30000*8000, ef=30001*8000, text="you")

    def record(segments):
        put(path, encoded(dict(identity=identity, segments=segments)), replace=True)
        return dict(channels={"3": dict(transcript=digest(path))})

    inputs = record([near, far])
    assert not journal.speech_outside(tape, inputs, SPAN)
    assert journal.speech_outside(tape, record([dict(far, text="some speech")]), SPAN)
    assert journal.speech_outside(tape, record([far] * 4), SPAN)
    with pytest.raises(ValueError, match="Changed transcript"):
        journal.speech_outside(tape, inputs, SPAN)
