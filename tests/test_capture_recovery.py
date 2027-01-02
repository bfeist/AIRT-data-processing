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


def test_small_residual_needs_independent_native_and_broadband_support(tmp_path, monkeypatch):
    inv, parent, _, windows, stacks = example(-4.60025)
    inv["input"] = "."
    inv["channels"][4]["end_seconds"] -= 4.60025
    parent["source_key"] = cr.audit.source_key(inv)
    parent["channels"]["5"].update(state="offset", delayed_frames=-36787, end_delta_seconds=-4.60025)
    parent["channels"]["6"]["epoch_lags_seconds"] = [None]*6
    parent["epochs"] = [dict(start_seconds=t, hits={"6": [[i, -36787/8000, 30] for i in range(1, 5)]})
                        for t in (720, 1920, 3120, 4320, 5460)]
    for w in windows:
        w["edges"] = [[i, 6, .004, 20] for i in range(1, 5)]
    for hit in stacks["6"]:
        hit["lag_samples"] = 15
    rows = cr.proposed(inv, parent)
    old = dict(cr.resolve(rows, parent, windows, stacks, extended={}), prior=parent, tape=inv["tape"],
               source_key=parent["source_key"], recovery_method=cr.V2, recovery_windows=windows,
               stacks=stacks, extended_stacks={})
    assert old["action"] == "review"
    monkeypatch.setattr(cr.audit, "inventory", lambda _: inv)
    result = cr.recover(inv, parent, tmp_path, previous=old)
    cr.verify(inv, old)
    cr.verify(inv, result)
    assert result["channels"]["6"]["delayed_frames"] == -36787
    assert result["action"] == "retrace"
    stacks["6"][0]["lag_samples"] = 14
    assert cr.resolve(rows, parent, windows, stacks, extended={}, measured=True)["action"] == "review"
    stacks["6"][0]["lag_samples"] = 15
    parent["epochs"][0]["hits"]["6"] = [[1, -36787/8000, 30]]*4
    assert cr.resolve(rows, parent, windows, stacks, extended={}, measured=True)["action"] == "review"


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


def test_short_tail_is_not_a_late_start_and_v1_stays_replayable(tmp_path, monkeypatch):
    inv, parent, rows, windows, stacks = example(-83/8000)
    inv["input"] = "."
    parent["channels"]["6"]["epoch_lags_seconds"] = [0., 1.39, 0., 0., 0., 0.]
    for w in windows:
        w["edges"] = [[i, 6, 83/8000, 20] for i in range(1, 6)]
    for h in stacks["6"]:
        h["lag_samples"] = 83
    old = dict(cr.resolve(rows, parent, windows, stacks), prior=parent, tape=inv["tape"],
               source_key=parent["source_key"], recovery_method=cr.LEGACY, recovery_windows=windows, stacks=stacks)
    assert old["action"] == "review"
    cr.verify(inv, old)
    monkeypatch.setattr(cr.audit, "inventory", lambda _: inv)
    result = cr.recover(inv, parent, tmp_path, previous=old)
    assert result["action"] == "reuse" and result["channels"]["6"]["delayed_frames"] == 0
    assert result["implementation"] == cr.digest(Path(cr.__file__))
    assert result == cr.recover(inv, parent, tmp_path)
    cr.verify(inv, old)
    result["stacks"]["6"][0]["lag_samples"] = 0
    result["stacks"]["6"][1]["lag_samples"] = 0
    with pytest.raises(ValueError, match="disagree"):
        cr.verify(inv, result)


def test_alternate_boundary_needs_independent_endpoints_and_unique_audio_solution():
    _, parent, rows, windows, _ = example(13.)
    parent["channels"]["6"]["epoch_lags_seconds"] = [13.0075]*6
    for w in windows:
        w["edges"] = [[6, i, -.0075, 20] for i in range(1, 6)]
    for row in rows[:2]:
        row["end_seconds"] -= .0075
    assert cr.resolve(rows, parent, windows, {}, extended={})["action"] == "review"
    rows[2]["end_seconds"] -= .0075
    result = cr.resolve(rows, parent, windows, {}, extended={})
    assert result["channels"]["6"]["delayed_frames"] == 104060
    for w in windows:
        w["fingerprints"] = list("aabcde")
    assert cr.resolve(rows, parent, windows, {}, extended={})["action"] == "review"


def test_common_endpoint_rechecks_prior_offset_and_requires_whole_group():
    _, parent, rows, windows, _ = example(13.)
    for row in rows[:3]:
        row["end_seconds"] -= .0075
    rows.extend([dict(rows[-1], channel=7), dict(rows[-1], channel=8)])
    parent["channels"]["6"]["epoch_lags_seconds"] = [13.0075]*6
    parent["channels"]["7"] = dict(parent["channels"]["6"], state="offset", delayed_frames=104000)
    parent["channels"]["8"] = dict(parent["channels"]["6"])
    parent["unresolved"].append(8)
    for w in windows:
        w["fingerprints"] = list("abcdefgh")
        w["edges"] = [[i, j, .0075, 20] for i in (1, 2, 3) for j in (6, 7)]
        w["edges"] += [[1, 8, .0075, 20], [6, 8, 0., 20], [7, 8, 0., 20]]
    result = cr.resolve(rows, parent, windows, {}, extended={})
    assert [result["channels"][k]["delayed_frames"] for k in ("6", "7", "8")] == [104060]*3
    assert parent["channels"]["7"]["delayed_frames"] == 104000
    for w in windows:
        w["fingerprints"] = list("abcdeffh")
    held = cr.resolve(rows, parent, windows, {}, extended={})
    assert held["unresolved"] == [6, 8]
    assert held["channels"]["7"]["delayed_frames"] == 104000


def test_longer_stacks_need_consistent_initial_peaks_and_original_quality_gates():
    _, parent, rows, windows, stacks = example(0.)
    for row in rows:
        row["end_seconds"] += 20000
    starts, times = cr.epochs(rows)
    for w, t in zip(windows, starts):
        w.update(start_seconds=t, edges=[])
    for h, t in zip(stacks["6"], times):
        h.update(start=t, score=11.)
    extended = {"6": [dict(start=t, lag_samples=0, score=40, ratio=4, contributors=10)
                      for t in cr.extended_epochs(rows)]}
    assert cr.resolve(rows, parent, windows, stacks, extended={})["action"] == "review"
    assert cr.resolve(rows, parent, windows, stacks, extended=extended)["action"] == "reuse"
    extended["6"][1]["score"] = 14.99
    assert cr.resolve(rows, parent, windows, stacks, extended=extended)["action"] == "review"
    stacks["6"][2]["lag_samples"] = 90
    with pytest.raises(ValueError, match="initial peaks"):
        cr.resolve(rows, parent, windows, stacks, extended=extended)


def test_extended_stack_uses_independently_confirmed_channels_once(tmp_path, monkeypatch):
    inv, parent, _, _, _ = example(0.)
    inv["input"] = "."
    for row in inv["channels"]:
        row["end_seconds"] = 30000.
    parent["unresolved"] = [5, 6]
    parent["channels"]["5"] = dict(parent["channels"]["6"])
    rows = cr.proposed(inv, parent)
    starts, times = cr.epochs(rows)
    windows = [dict(start_seconds=t, fingerprints=list("abcdef"), edges=[]) for t in starts]
    stacks = {ch: [dict(start=t, score=30 if ch == "5" else 12, ratio=3, contributors=4, lag_samples=0)
                   for t in times] for ch in ("5", "6")}
    old = dict(cr.resolve(rows, parent, windows, stacks), prior=parent, tape=inv["tape"],
               source_key=parent["source_key"], recovery_method=cr.LEGACY, recovery_windows=windows, stacks=stacks)
    assert old["unresolved"] == [6]

    def measure(target, donors, start, seconds):
        assert target["channel"] == 6 and seconds == 1920
        assert [r["channel"] for r in donors] == [1, 2, 3, 4, 5]
        return dict(start=start, score=28, ratio=3, contributors=5, lag_samples=0)

    monkeypatch.setattr(cr.audit, "inventory", lambda _: inv)
    monkeypatch.setattr(cr, "coherent", measure)
    result = cr.recover(inv, parent, tmp_path, previous=old)
    assert result["action"] == "reuse"
    assert [h["start"] for h in result["extended_stacks"]["6"]] == cr.extended_epochs(rows)
    cr.verify(inv, result)
