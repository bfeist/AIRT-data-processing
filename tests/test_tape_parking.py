from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
import tape_parking as p


@pytest.fixture
def sample(tmp_path):
    tape = p.Tape(tmp_path / "meta", "A7_T100")
    work, store = tmp_path / "work", tmp_path / "cold"
    original = tape.audio(work, p.ORIGINAL) / "A7_T100_CH10_test.wav"
    restored = tape.audio(work, "denoised") / "CH10/CH10.wav"
    p.put(original, b"original")
    p.put(restored, b"restored")
    p.put(tape.path / "originals.tsv", (
        f"archived_wav\tbytes\tsha256\n{original.name}\t8\t{p.digest(original)}\n").encode())
    return tape, work, store, original, restored


def test_roundtrip(sample):
    tape, work, store, original, restored = sample
    sidecar = restored.with_name("notes.txt")
    p.put(sidecar, b"keep")
    p.transfer(tape, work, store, "park", "alignment", reserve=0)
    assert not original.exists() and not restored.exists()
    assert p.read(p.marker(tape))["state"] == "parked"
    assert sidecar.read_bytes() == b"keep"
    from unittest.mock import Mock
    status = Mock()
    p.transfer(tape, work, store, "restore", reserve=0, status=status)
    assert [c.args[:2] for c in status.progress.call_args_list] == [(0, 16), (8, 16), (16, 16)]
    assert original.read_bytes() == b"original" and restored.read_bytes() == b"restored"
    assert not p.marker(tape).exists() and not (store / tape.name).exists()


def test_park_review_path(sample):
    tape, work, store, *_ = sample
    evidence = tape.processing / "irig_rows" / tape.name / "edition"
    reason = f"Review rows in {evidence}/decisions.json"
    p.transfer(tape, work, store, "park", reason, reserve=0)
    assert p.read(p.marker(tape))["reason"] == "Review rows in irig_rows/A7_T100/edition/decisions.json"


def test_park_capture_review(sample):
    tape, work, store, *_ = sample
    reason = f"Capture alignment needs review at {tape.path / 'capture-offsets.json'}"
    p.transfer(tape, work, store, "park", reason, reserve=0)
    assert p.read(p.marker(tape))["reason"] == "Capture alignment needs review at tapes/A7_T100/capture-offsets.json"


def test_retry_named_parked(sample, monkeypatch):
    from types import SimpleNamespace
    import mission_queue

    tape, work, store, original, restored = sample
    monkeypatch.setattr(p, "STORE", store)
    p.transfer(tape, work, store, "park", "denoise", reserve=0)
    seen = []
    evidence = SimpleNamespace(records={tape.name: {}}, tapes={tape.name: tape}, work=work,
                               info={tape.name: {"parking": "parked"}}, refresh=seen.append)
    with pytest.raises(ValueError, match="Unknown tape"):
        mission_queue.restore_parked(evidence, [tape.name, "A8_T100"], 0)
    assert p.marker(tape).exists()
    mission_queue.restore_parked(evidence, [tape.name, tape.name], 0)
    mission_queue.restore_parked(evidence, [tape.name], 0)
    assert seen == [tape.name]
    assert original.read_bytes() == b"original" and restored.read_bytes() == b"restored"


def test_corrupt_copy_and_resume(sample, monkeypatch):
    tape, work, store, original, restored = sample
    with monkeypatch.context() as patch:
        original_digest = p.digest
        patch.setattr(p, "digest", lambda path: "broken" if path.suffix == ".parking-part" else original_digest(path))
        with pytest.raises(ValueError, match="Copy mismatch"):
            p.transfer(tape, work, store, "park", reserve=0)
    assert original.exists() and restored.exists()
    p.transfer(tape, work, store, "park", reserve=0)
    other = store / tape.name / "denoised/CH10/CH10.wav"
    other.write_bytes(b"damaged!")
    with pytest.raises(ValueError, match="Source mismatch"):
        p.transfer(tape, work, store, "restore", reserve=0)
    assert (store / tape.name / p.ORIGINAL / original.name).exists()
    other.write_bytes(b"restored")
    p.transfer(tape, work, store, "restore", reserve=0)
    assert restored.read_bytes() == b"restored"


def test_interrupted_source_removal(sample, monkeypatch):
    tape, work, store, original, restored = sample
    unlink = Path.unlink

    def interrupt(path, *args, **kwargs):
        if path == restored:
            raise OSError("interrupted")
        return unlink(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", interrupt)
        with pytest.raises(OSError, match="interrupted"):
            p.transfer(tape, work, store, "park", reserve=0)
    assert not original.exists() and restored.exists()
    p.transfer(tape, work, store, "park", reserve=0)
    p.transfer(tape, work, store, "restore", reserve=0)
    assert original.read_bytes() == b"original" and restored.read_bytes() == b"restored"


def test_resume_reserves_only_missing_copies_but_checks_existing_hashes(sample, monkeypatch):
    tape, work, store, original, restored = sample
    monkeypatch.setattr(p, "STORE", store)
    p.transfer(tape, work, store, "park", reserve=0)
    original.write_bytes(b"mismatch")
    with pytest.raises(ValueError, match="Destination mismatch"):
        p.transfer(tape, work, store, "restore", reserve=0)
    record = p.read(p.marker(tape))
    assert record["state"] == "restore"
    assert p.restore_bytes(tape, work, record) == 8
    original.write_bytes(b"original")
    p.transfer(tape, work, store, "restore", reserve=0)
    assert p.restore_bytes(tape, work, record) == 0
    assert restored.read_bytes() == b"restored"


def test_low_space_and_conflict(sample):
    tape, work, store, original, restored = sample
    with pytest.raises(ValueError, match="space"):
        p.transfer(tape, work, store, "park", reserve=10**20)
    assert not p.marker(tape).exists()
    p.transfer(tape, work, store, "park", reserve=0)
    restored.write_bytes(b"conflict")
    with pytest.raises(ValueError, match="Destination mismatch"):
        p.transfer(tape, work, store, "restore", reserve=0)
    assert restored.read_bytes() == b"conflict"
    assert (store / tape.name / p.ORIGINAL / original.name).exists()
