import numpy as np

from indexes import Recording, handovers, transcribe, START
from tail105 import Clock, ZERO, RATE, headroom, interpolate, kernels


def test_audio_and_transcript_clock(tmp_path):
    clock = Clock()
    assert clock.convert(53000.) == 53000.
    assert np.all(np.diff(clock.new) > 0)
    assert clock.convert(61000.) == 61000. - clock.cut / RATE
    assert np.interp(clock.new[32000], clock.new, clock.old) == clock.old[32000]
    # No second head-row correction, even on a channel with a negative origin.
    origin = ZERO - 1.3505
    start = 889560.75
    p = tmp_path / "timed_transcript.tsv"
    p.write_text("kind\ttext\tstart_s\tget_start_s\tget_end_s\n"
                 f"segment\tcall\t{start-origin}\t{start}\t{start+2}\n", newline="\n")
    recording = Recording("T510105", "HR1U", 18, origin, 892035, 0, p)
    activity = np.zeros((892040 - START, 19), dtype=bool)
    assert transcribe(18, [recording], tmp_path, activity) == 1
    assert (tmp_path/"transcripts/CH18_transcript.txt").read_text() == "2470457|call\n"
    assert np.flatnonzero(activity[:, 18]).tolist() == list(range(889497-START, 889500-START))


def test_handoff(tmp_path):
    left = Recording("T510105", "HR1U", 14, ZERO, 893000, 0, tmp_path)
    right = Recording("T510105", "HR1U", 15, ZERO, 893000, 0, tmp_path)
    incoming = Recording("T510107", "HR1L", 15, 891226, 950000, 0, tmp_path)
    a, b, c = handovers([left, right, incoming])
    assert (a.end, b.end, c) == (892068, 892035, incoming)


def test_interpolation_gain_phase_and_antialiasing():
    bank = kernels()
    pos = 200 + np.arange(2000)*1.06
    for hz in [1000, 3900]:
        x = np.rint(20000*np.sin(np.arange(2500)*2*np.pi*hz/RATE)).astype(np.int16)
        y = interpolate(x, pos, bank)
        expected = 20000*np.sin(pos*2*np.pi*hz/RATE) if hz == 1000 else 0
        assert np.max(np.abs((y.astype(float)-expected)[160:-160])) < 8


def test_peak_control_preserves_joins():
    x = np.full(8000, 50, dtype=np.int16)
    assert headroom(x) == 1 and np.all(x == 50)
    x[4000] = -29500
    assert .98 < headroom(x) < 1
    assert x[0] == x[-1] == 50
    assert x.min() == -int(32768 * 10**(-1/20))
