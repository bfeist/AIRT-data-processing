"""Run with uv run python -m pytest scripts/airt15/media_test.py."""
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import wave

import media


def test_waveform():
    pcm = struct.pack("<515h", -32768, 32767, *([0] * 510), -256, 255, 256)
    assert media.waveform(pcm) == struct.pack("<5I4b", 1, 1, 8000, 512, 2, -128, 127, -1, 1)


def make_key(tmp_path):
    (tmp_path / "tape_channel_key.tsv").write_text(
        "tape\tmapped_track\tmapped_channel_name\tfinal_wav\n"
        "A15_T510073\tNo track\t\tunused.wav\n"
        "A15_T510073\tCH01\tIRIG\tunused.wav\n"
        "A15_T510073\tCH08\tFD_RT\tCH24/A15_T510073_CH08_FD_RT_origCH24.wav\n",
        encoding="utf-8", newline="\n",
    )


def test_mapped_tracks(tmp_path):
    make_key(tmp_path)
    assert media.channels(tmp_path) == {
        ("T510073", 8): tmp_path / "CH24/A15_T510073_CH08_FD_RT_origCH24.wav"
    }


def test_encode_and_resume(tmp_path):
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        import pytest
        pytest.skip("Needs ffmpeg and ffprobe")
    make_key(tmp_path)
    source = next(iter(media.channels(tmp_path).values()))
    source.parent.mkdir()
    with wave.open(str(source), "wb") as out:
        out.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        out.writeframes(struct.pack("<2h", -20000, 20000) * 8000)
    command = [sys.executable, str(Path(media.__file__)), "--final", tmp_path, "--media", tmp_path]
    subprocess.run(command, check=True)
    mp3 = tmp_path / "T510073/A15_T510073_CH8.mp3"
    dat = tmp_path / "T510073/audiowaveform_512/A15_T510073_CH8.dat"
    assert media.current(source, 16000, mp3, dat)
    mtime = mp3.stat().st_mtime_ns
    subprocess.run(command, check=True)
    assert mp3.stat().st_mtime_ns == mtime
    dat.write_bytes(b"truncated")
    assert subprocess.run(command + ["--check"]).returncode != 0
    subprocess.run(command, check=True)
    assert media.current(source, 16000, mp3, dat)
