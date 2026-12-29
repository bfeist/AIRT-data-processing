"""Clock, transport and canonical inverse-map invariants."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts/30-track"))
import one_tape
from flutter import resample_at
from irig_samples import SR, interval, pack, resample, unpack, validate
from irig_waveform import checked_clock, compile_map, seed_clocks, symbols


def test_clock_gaps_and_false_labels():
    t = np.array([0., 1., 2., 5., 6.])
    labels = np.array([100, 101, 900, 105, 106])
    assert checked_clock(t, labels, t, 100, 1., 100, 106).tolist() == [100, 101, 105, 106]
    with pytest.raises(ValueError, match="discontinuity"):
        checked_clock(np.array([0., 1., 2., 4., 5.]), labels, t, 100, 1., 100, 106)
    code = symbols(np.array([86399, 86400]))
    assert code[0, 1] == 5 and code[1, 1] == 2
    assert code[1, 31] == 5 and np.all(code[:, 99] == 8)


def test_strict_reading_near_slot_is_not_a_seed_anchor(monkeypatch):
    import irig_timing
    from types import SimpleNamespace

    times = np.array([0., 1., 1.997, 3., 4.])
    labels = np.arange(100, 105)
    used = [0, 1, 3, 4]
    curve = SimpleNamespace(segments=[dict(idx=used)], rejected=1)
    monkeypatch.setattr(irig_timing, "IrigCurve", lambda t, c: curve)
    seed = np.column_stack((times[used], times[used]))
    evidence = dict(strict=5, rejected=1, clock_at_output_zero_s=100., pulse_rate=1.)
    assert seed_clocks(times, labels, seed, evidence, 100, 104).tolist() == [100, 101, 103, 104]
    seed[1, 1] += .003
    with pytest.raises(ValueError, match="seed anchors"):
        seed_clocks(times, labels, seed, evidence, 100, 104)
    seed[1] = [1.001, 1.]
    with pytest.raises(ValueError, match="seed anchors"):
        seed_clocks(times, labels, seed, evidence, 100, 104)


def test_uncertain_phase_requires_two_consistent_sets_of_seed_markers(monkeypatch):
    import irig_waveform as wave

    monkeypatch.setattr(wave, "demodulate", lambda x: x)
    anchors = np.arange(2, 1026)
    def run(values):
        readings = iter([1, -1]*32 + values)
        monkeypatch.setattr(wave, "seed_samples", lambda *args: np.full(32, next(readings)))
        return wave.calibrate(None, None, 0, 0, 1100, anchors=anchors)

    assert run([1j]*1024) == pytest.approx((np.pi/2, 1))
    with pytest.raises(ValueError, match="Uncertain"):
        run([1j, 1]*512)
    with pytest.raises(ValueError, match="Uncertain"):
        run([1, 1, 1, -1]*256)


def test_fractional_filter_matches_spline():
    x = np.random.default_rng(42).normal(size=6000)
    query = np.linspace(0, len(x)-1, 13007)
    # Zero extension differs from the spline's not-a-knot boundary at file start.
    delta = abs(resample(x, query)-resample_at(x, query))
    assert delta.max() < 3e-6
    assert delta[4:-4].max() < 2e-7
    with pytest.raises(ValueError):
        resample(x, query+2)


def test_offset_is_a_slice_of_one_map():
    positions = np.arange(10003)*1.014
    data = pack(positions)
    spec = dict(ticks=len(positions), output_duration_seconds=(len(positions)-1)/SR,
                frame_anchored=True, duration_anchored=False)
    plan = dict(map=spec, end_seconds=positions[-1]/SR)
    validate(data, plan)
    row = dict(start_seconds=137.25/SR, frames=8192, sample_rate=SR)
    a, b = interval(data, spec, row)
    assert a == np.searchsorted(positions, 137.25)
    assert b == np.searchsorted(positions, 137.25+8191, side="right")
    np.testing.assert_allclose(unpack(data, a, b), positions[a:b], atol=1e-8)
    data[4]["base"] += 1
    with pytest.raises(ValueError):
        validate(data, plan)


def test_cycle_jump_across_map_seam_fades_to_seed(tmp_path):
    seed = np.array([[0., 0.], [21., 21.]])
    blocks = [(np.full(10*SR, v), np.array([], int), 1., np.zeros(4)) for v in (0., 8.)]
    path = tmp_path/"map.npy"
    stats, _ = compile_map(path, seed, 0, blocks)
    assert stats["fade_seconds"] >= 1.
    data = np.load(path)
    seam = 10*SR
    assert unpack(data, seam, seam+1)[0] == seam
    assert unpack(data, seam+SR, seam+SR+1)[0] == seam+SR-8
