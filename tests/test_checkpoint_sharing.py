import os
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
import one_tape
from tape_metadata import read, shared_reader


def test_shared_reader_allows_rename(tmp_path):
    path = tmp_path / "checkpoint.json"
    path.write_bytes(b'{"cursor":1}')
    pending = path.with_suffix(".json.partial")
    pending.write_bytes(b'{"cursor":2}')
    with open(path, "rb", opener=shared_reader) as snapshot:
        path.rename(tmp_path / "old.json")
        pending.replace(path)
        assert read(path)["cursor"] == 2
        assert snapshot.read() == b'{"cursor":1}'


@pytest.mark.parametrize("frames", [960000, 2**30])
def test_live_poll_never_opens_checkpoint(tmp_path, monkeypatch, frames):
    import dashboard_progress as progress
    from denoise_v2_production import wav_header

    job = dict(audio_root=str(tmp_path), tape="A7_T89")
    stage = tmp_path / ".denoise-staging/A7_T89/CH16"
    stage.mkdir(parents=True)
    (stage / "checkpoint.json").write_bytes(b"{}")
    (stage / "unity.wav").write_bytes(wav_header(frames, 8000) + bytes(400))
    monkeypatch.setattr(progress, "read", lambda path: pytest.fail(str(path)))
    assert progress.render_cursor(tmp_path, job, "CH16", frames) == 100


@pytest.mark.skipif(os.name != "nt", reason="Windows sharing modes")
@pytest.mark.parametrize("release", [True, False])
def test_original_writer_contention(tmp_path, monkeypatch, release):
    import denoise_v2_production as writer

    path = tmp_path / "checkpoint.json"
    path.write_bytes(b'{"cursor":1}')
    delays = []
    with path.open("rb") as locked:
        def sleep(delay):
            delays.append(delay)
            if release:
                locked.close()

        monkeypatch.setattr(one_tape.time, "sleep", sleep)
        if release:
            one_tape.retry_publication(writer.atomic_json, path, {"cursor": 2})
            assert len(delays) == 1
        else:
            with pytest.raises(PermissionError):
                one_tape.retry_publication(writer.atomic_json, path, {"cursor": 2})
            assert len(delays) == 7
    assert read(path)["cursor"] == (2 if release else 1)


def test_other_errors_propagate(tmp_path):
    def broken(path, value):
        raise OSError(28, "disk full")

    with pytest.raises(OSError, match="disk full"):
        one_tape.retry_publication(broken, tmp_path / "checkpoint.json", {})
