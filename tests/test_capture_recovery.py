"""Boundary time is a hypothesis only. Require measured audio for all recovered channels."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
import one_tape
import capture_recovery as cr


def example(delta=85.0375):
    rows = [dict(channel=i, start_seconds=0., end_seconds=6000.+(delta if i == 6 else 0.),
                 sample_rate=8000, bytes=1, mtime_ns=1, frames=48000000, path=str(i)) for i in range(1, 7)]
    inv = dict(tape="A7_T104", channels=rows)
    parent = dict(source_key=cr.audit.source_key(inv), tape=inv["tape"], unresolved=[6], action="review",
                  channels={str(i): dict(delayed_frames=None if i == 6 else 0,
                                         state="unresolved" if i == 6 else "aligned",
                                         end_delta_seconds=delta if i == 6 else 0.) for i in range(1, 7)})
    proposed = cr.proposed(inv, parent)
    starts, times = cr.epochs(proposed)
    windows = [dict(start_seconds=t, fingerprints=list("abcdef"),
                    edges=[[i, 6, .0005, 20] for i in range(1, 6)]) for t in starts]
    stacks = {"6": [dict(start=t, lag_samples=2, score=25, ratio=3, contributors=4) for t in times]}
    return inv, parent, proposed, windows, stacks


@pytest.mark.parametrize("delay", [85.0375, 100.17075, -12.7635, 0.])
def test_capture_sign_replay_and_unchanged_acquisition(delay):
    inv, parent, rows, windows, _ = example(delay)
    result = cr.resolve(rows, parent, windows, {})
    assert result["action"] == ("retrace" if delay else "reuse")
    assert result["channels"]["6"]["delayed_frames"] == round(delay*8000)
    assert inv["channels"][-1]["start_seconds"] == 0.
    assert parent["channels"]["6"]["state"] == "unresolved"
    report = dict(result, prior=parent, tape=inv["tape"], source_key=parent["source_key"],
                  recovery_method=cr.METHOD, recovery_windows=windows, stacks={})
    cr.verify(inv, report)
    result["channels"]["6"]["delayed_frames"] += 1
    with pytest.raises(ValueError, match="disagree"):
        cr.verify(inv, report)


def test_no_boundary_only_or_duplicate_votes():
    _, parent, rows, windows, _ = example()
    for w in windows:
        w["fingerprints"] = list("aaaaab")
    assert cr.resolve(rows, parent, windows, {})["action"] == "review"
    for w in windows:
        w["edges"] = []
    assert cr.resolve(rows, parent, windows, {})["unresolved"] == [6]


def test_repeatable_weak_energy_requires_all_epochs_and_no_competing_lags():
    _, parent, rows, windows, stacks = example()
    for w in windows:
        w["edges"] = []
    assert cr.resolve(rows, parent, windows, stacks)["action"] == "retrace"
    stacks["6"][1]["lag_samples"] = 6
    assert cr.resolve(rows, parent, windows, stacks)["action"] == "review"
    stacks["6"][1]["lag_samples"] = 2
    for w in windows[:3]:
        w["edges"] = [[i, 6, 1.37, 35] for i in range(1, 6)]
    assert cr.resolve(rows, parent, windows, stacks)["action"] == "review"
