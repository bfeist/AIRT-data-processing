"""Discovery probes must never substitute for full IRIG timing evidence."""
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
import one_tape as ot
import genus_jobs
import irig_timing
import nara_irig
from mission_evidence import survey
from tape_metadata import Tape, digest, encoded, put


def originals(tmp_path, lengths):
    tape = Tape(tmp_path / "meta", "A7_T900")
    tape.processing.mkdir(parents=True)
    rows = []
    for ch, seconds in lengths.items():
        wav = tmp_path / f"input_CH{ch:02}_voice.wav"
        wav.write_bytes(bytes([ch]))
        rows.append(dict(channel=ch, start_seconds=ch / 100, sample_rate=8000,
                         frames=seconds * 8000, path=str(wav)))
    return tape, dict(channels=rows)


def detector(monkeypatch, lengths, early=(), late=()):
    calls = []
    frame = SimpleNamespace(strict=True, row=lambda: dict(t=1, strict=True, clock=5, quality=1))

    def decode(path, _, rate, *, duration_s=None):
        ch = int(Path(path).stem.split("_")[1][2:])
        calls.append((ch, duration_s))
        assert rate == 8000 and duration_s in (None, 1800)
        hit = ch in early or (duration_s is None and ch in late)
        return [frame] * (irig_timing.MIN_STRICT if hit else 0), duration_s or lengths[ch]

    monkeypatch.setattr(nara_irig, "decode_stream", decode)
    monkeypatch.setattr(ot, "irig_coverage", lambda rec, *_: "continuous" if rec["strict"] else "absent")
    return calls


@pytest.mark.parametrize("lead,expected", [
    (30, [30]), (1, [30, 1]), (29, [30, 1, 3, 29]), (9, [30, 1, 3, 29, 9]),
])
def test_early_lead_only_confirms_one_full_channel(tmp_path, monkeypatch, lead, expected):
    lengths = dict.fromkeys([1, 3, 9, 29, 30], 8000)
    tape, inv = originals(tmp_path, lengths)
    calls = detector(monkeypatch, lengths, early={lead})
    selected = ot.original_irig(tape, tmp_path, inv, None)
    assert calls == [(ch, 1800) for ch in expected] + [(lead, None)]
    assert selected.name == f"CH{lead:02}.json"
    assert ot.read(selected)["decoded_s"] == 8000
    assert list(selected.parent.glob("*.json")) == [selected]
    calls.clear()
    # Full evidence for a later channel is sufficient even without CH30.json.
    assert ot.original_irig(tape, tmp_path, inv, None) == selected
    monkeypatch.setattr("mission_queue.inspect", lambda *_: dict(
        survey="detected", scans={selected.name: digest(selected)}))
    assert survey(tape, inv)["survey"] == "detected"
    assert not calls


def test_all_openings_before_blind_full_search_and_late_hit(tmp_path, monkeypatch):
    lengths = {30: 7200, 2: 7200, 4: 7200, 28: 7200}
    tape, inv = originals(tmp_path, lengths)
    calls = detector(monkeypatch, lengths, late={2})
    assert ot.original_irig(tape, tmp_path, inv, None).name == "CH02.json"
    assert calls == [(30, 1800), (2, 1800), (28, 1800), (4, 1800), (30, None), (2, None)]


def test_no_ch30_short_tracks_and_restart(tmp_path, monkeypatch):
    lengths = {1: 1800, 2: 12, 3: 4000, 27: 6000}
    tape, inv = originals(tmp_path, lengths)
    calls = detector(monkeypatch, lengths)
    original = nara_irig.decode_stream

    def interrupt(path, *args, **kwargs):
        if "CH03" in str(path) and not kwargs:
            raise KeyboardInterrupt
        return original(path, *args, **kwargs)

    monkeypatch.setattr(nara_irig, "decode_stream", interrupt)
    with pytest.raises(KeyboardInterrupt):
        ot.original_irig(tape, tmp_path, inv, None)
    assert calls == [(1, None), (2, None), (3, 1800), (27, 1800)]
    assert not (tape.path / "irig/original/CH03.json").exists()
    monkeypatch.setattr(nara_irig, "decode_stream", original)
    calls.clear()
    assert ot.original_irig(tape, tmp_path, inv, None) is None
    assert calls == [(3, None), (27, None)]


def test_existing_earlier_search_order_reused(tmp_path, monkeypatch):
    lengths = {1: 7200, 30: 7200}
    tape, inv = originals(tmp_path, lengths)
    calls = detector(monkeypatch, lengths)
    saved = tape.path / "irig/original/CH01.json"
    put(saved, encoded(dict(channel=1, sha256=digest(Path(inv["channels"][0]["path"])),
                            decoded_s=7200, strict=1, frames=[dict(t=1, clock=0, quality=1, strict=True)])))
    assert ot.original_irig(tape, tmp_path, inv, None) == saved
    assert not calls


def test_rendered_search_and_truncated_preview(tmp_path, monkeypatch):
    lengths = {1: 3000, 30: 4000}
    tape, inv = originals(tmp_path, lengths)
    items = [dict(channel=r["channel"], wav=r["path"], duration_s=lengths[r["channel"]],
                  origin_s=r["start_seconds"], review_sha256="review") for r in inv["channels"]]
    calls = detector(monkeypatch, lengths, early={1})

    def confirm(row, *_):
        calls.append((row["channel"], None))
        return dict(strict=int(row["channel"] == 1))

    monkeypatch.setattr(ot, "_decode", confirm)
    assert ot.scan_irig(tape, tmp_path, items) == {1: "continuous"}
    assert calls == [(30, 1800), (1, 1800), (1, None)]
    Path(items[-1]["wav"]).write_bytes(b"changed")
    monkeypatch.setattr(nara_irig, "decode_stream", lambda *a, **kw: ([], 1799))
    with pytest.raises(ValueError, match="Incomplete"):
        ot.scan_irig(tape, tmp_path, items)


def test_remote_prefix_is_lossless_and_bounded(tmp_path, monkeypatch):
    signal = np.arange(32000, dtype="int16")
    wav = tmp_path / "original.wav"
    sf.write(wav, signal, 8000, subtype="PCM_16")

    def probe(parent, row):
        excerpt = Path(row["path"])
        assert excerpt != wav
        samples, rate = sf.read(excerpt, dtype="int16")
        assert rate == 8000
        np.testing.assert_array_equal(samples, signal[:16000])
        return dict(sha256=digest(excerpt), decoded_s=2)

    monkeypatch.setattr(genus_jobs, "irig_probe", probe)
    result = genus_jobs.irig_prefix(tmp_path, dict(channel=30, path=str(wav), sample_rate=8000), 2)
    assert result["decoded_s"] == 2
    assert not list(tmp_path.rglob("prefix.wav"))

def test_genus_does_not_start_full_recordings_during_screening(tmp_path, monkeypatch):
    lengths = dict.fromkeys([1, 2, 3, 30, 29, 28], 8000)
    tape, inv = originals(tmp_path, lengths)
    calls = detector(monkeypatch, lengths, early={29})
    prefixes = []

    def prefix(parent, row, seconds):
        prefixes.append((row["channel"], seconds))
        frames = [dict(strict=True)] * (irig_timing.MIN_STRICT if row["channel"] == 29 else 0)
        return dict(channel=row["channel"], strict=len(frames), frames=frames,
                    decoded_s=seconds, decoder_sha256=digest(Path(nara_irig.__file__)))

    monkeypatch.setattr(genus_jobs, "slots", 2)
    monkeypatch.setattr(genus_jobs, "irig_prefix", prefix)
    monkeypatch.setattr(genus_jobs, "irig_probe", lambda *_: pytest.fail("speculative full decode"))
    assert ot.original_irig(tape, tmp_path, inv, None).name == "CH29.json"
    assert sorted(prefixes) == [(28, 1800), (29, 1800)]
    assert calls == [(30, 1800), (1, 1800), (2, 1800), (3, 1800), (29, None)]


def test_real_irig_preview_and_full_verification(tmp_path):
    from test_sg_nara import frame_codes

    tape, inv = originals(tmp_path, {30: 1810, 2: 1810})
    wav = Path(inv["channels"][0]["path"])
    # A 1 kHz carrier, modulated in 10 ms symbols. Build one second at a
    # time so the fixture never needs a full tape in memory.
    t = np.arange(80) / 8000
    symbols = np.array([np.where(t < width, .3, .09) * np.sin(2 * np.pi * 1000 * t)
                        for width in (.002, .005, .008)])
    with sf.SoundFile(wav, "w", 8000, 1, subtype="PCM_16") as audio:
        for s in range(1810):
            audio.write(symbols[frame_codes(215, 11, s // 60, s % 60)].ravel())
    selected = ot.original_irig(tape, tmp_path, inv, None)
    assert selected.name == "CH30.json"
    record = ot.read(selected)
    preview = ot.read(tape.processing / "irig-previews" / tape.name / "original/CH30.json")
    assert preview["key"]["duration_s"] == 1800
    assert 1750 < preview["strict"] < record["strict"]
    assert record["decoded_s"] == 1810 and record["frames"][-1]["t"] > 1805
    assert not (selected.parent / "CH02.json").exists()
