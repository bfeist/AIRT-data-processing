"""Run the SSH integration check with AIRT_TEST_GENUS=1."""

import os
from pathlib import Path
import subprocess
import sys
import threading

import numpy as np
import pytest
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
import one_tape as runner
import genus_jobs as genus


@pytest.mark.parametrize("text", [False, True])
def test_heartbeat_after_ssh_exit_does_not_break_close(text, monkeypatch):
    # A small result can fit in the pipe before we get a download slot.
    failed = threading.Event()
    write = os.write

    def observe(fd, data):
        try:
            return write(fd, data)
        except OSError:
            failed.set()
            raise

    command = [sys.executable, "-c", "import sys; assert sys.stdin.buffer.read(1) == b'.'; print('ok')"]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=text) as proc:
        monkeypatch.setattr(genus.os, "write", observe)
        with genus.renew(proc.stdin, interval=0.02):
            assert proc.wait(timeout=10) == 0
            assert failed.wait(5)
            assert proc.stdout.read().strip() == ("ok" if text else b"ok")


def test_bounded_dispatch(monkeypatch):
    monkeypatch.setattr(genus, "slots", 2)

    def submit(pool, item, remote):
        return pool.submit(lambda: (item, remote))

    done = list(genus.distribute(range(20), 3, submit))
    assert sorted(i for i, (j, _), _, _ in done if i == j) == list(range(20))
    assert {remote for _, (_, remote), _, _ in done} == {True, False}
    assert all(active <= 2 and pending - active <= 3 for _, _, active, pending in done)
    assert done[-1][-2:] == (0, 0)


@pytest.mark.skipif(
    os.getenv("AIRT_TEST_GENUS") != "1", reason="requires Genus over SSH"
)
def test_genus_roundtrip(tmp_path, monkeypatch):
    import irig_rows
    import quindar_retime as q
    import repeat_scan
    from shared_render import render_audio
    import json

    monkeypatch.setattr(genus, "slots", 1)
    tape = runner.Tape(tmp_path / "metadata", "A7_T999")
    original = tmp_path / "orig_concatenated" / tape.name
    original.mkdir(parents=True)
    rows = []
    samples = np.random.default_rng(111).normal(0, 0.01, 8000 * 40)
    for ch in (1, 2):
        wav = original / f"{tape.name}_CH{ch:02}_test.wav"
        sf.write(wav, samples, 8000)
        rows.append(
            dict(
                channel=ch,
                path=str(wav),
                frames=len(samples),
                sample_rate=8000,
                role="reference_and_target",
                start_seconds=0.0,
                mtime_ns=wav.stat().st_mtime_ns,
                bytes=wav.stat().st_size,
            )
        )
    import nara_irig

    probe = genus.irig_probe(tmp_path, rows[-1])
    frames, duration = nara_irig.decode_stream(wav, None, 8000)
    assert probe["decoded_s"] == duration and probe["frames"] == [
        f.row() for f in frames if f.strict
    ]
    assert probe["decoder_sha256"] == genus.sha(Path(nara_irig.__file__))
    inv = dict(channels=rows, input=str(original))
    runner.denoise(tape, tmp_path, inv, workers=1, backend="numba")
    audio = sorted((tmp_path / "denoised").rglob("*.wav"))
    assert len(audio) == 2
    np.testing.assert_allclose(sf.read(audio[0])[0], sf.read(audio[1])[0], atol=1e-6)
    runner.denoise(tape, tmp_path, inv, workers=1, backend="numba")
    with genus.run(tmp_path, "scan", {"audio.wav": audio[1]}) as folder:
        assert np.array_equal(np.load(folder / "hits.npy"), repeat_scan.scan(audio[1]))
    channels = [dict(wav=wav, origin_s=0, channel=i) for i in range(1, 4)]
    assert irig_rows.scan_block(channels, 40, 0, tmp_path) == irig_rows.scan_block(
        channels, 40, 0
    )
    data = np.array([[0.0, 0.0, 0.0, 0.0], [40.0, 40.0, 0.0, 0.0]])
    mp = tmp_path / "map.npy"
    np.save(mp, data)
    summary = dict(
        source=rows[1],
        frames=len(samples),
        sample_rate=8000,
        source_offset_frames=0,
        channel=2,
        comparison=False,
        source_audio_sha256=genus.sha(wav),
        map_sha256=genus.sha(mp),
    )
    with genus.run(
        tmp_path,
        "flutter",
        {"audio.wav": wav, "map.npy": mp},
        summary=summary,
        seconds=5,
    ) as folder:
        render_audio(summary, wav, mp, data, tmp_path / "local", 5, print, lambda: None)
        assert q.verify_audio(folder / "deflutter.wav") == q.verify_audio(
            tmp_path / "local" / "deflutter.wav"
        )
    tt = np.array([0.0, 20.0, 40.0])
    speed = np.ones(3)
    np.savez(
        tmp_path / "timing_map.npz",
        input_seconds=tt,
        output_seconds=tt,
        recorded_speed_ratio=speed,
    )
    out = tmp_path / "CH01"
    out.mkdir()
    target = out / "retimed.wav"
    genus.retime_stream(wav, tmp_path / "remote.wav", tt, tt, speed, progress=print)
    q.render_stream(wav, target, tt, tt, speed)
    assert q.verify_audio(tmp_path / "remote.wav") == q.verify_audio(target)
    (out / "retime.json").write_text(
        json.dumps(dict(status="complete", audio=q.verify_audio(target), source={}))
    )
    (out / "timed_transcript.json").write_text("{}")
    runner._deliver(
        dict(source=target, clock=False, name="CH01.wav"),
        tmp_path / "final",
        remote=True,
    )
