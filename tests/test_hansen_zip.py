import io
import json
import subprocess
import sys
import wave
import zipfile
from pathlib import Path

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/30-track/01_ingest/01_hansen_zip.py"


def run_zip(source, *args):
    return subprocess.run([sys.executable, str(SCRIPT), str(source), *args],
                          capture_output=True, text=True)


def make_zip(tmp_path, index=1, rate=8000):
    path = tmp_path / "Hansen-Audio-A7_T89.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for number, span, sample in [(index, "140-00-00-00_140-00-00-01", 2),
                                     (0, "139-23-59-59_139-24-00-00", 1)]:
            data = io.BytesIO()
            with wave.open(data, "wb") as wav:
                wav.setparams((1, 2, rate if number else 8000, 0, "NONE", "NONE"))
                wav.writeframes(bytes([sample, 0]) * rate)
            archive.writestr(f"Audio/A7_T89_HR2l_CH2_FD_OPS_{span}-{number}.wav", data.getvalue())
    return path


def test_zip_inspection_and_ingest(tmp_path):
    path = make_zip(tmp_path)
    root = tmp_path / "orig"
    assert run_zip(tmp_path).returncode == 0
    assert list(tmp_path.iterdir()) == [path]
    result = run_zip(path, "--originals", root)
    assert result.returncode == 0, result.stderr
    folder = root / "A7_T89"
    name = "A7_T89_HR2L_CH2_FD_OPS_139-23-59-59_140-00-00-01.wav"
    with wave.open(str(folder / name)) as wav:
        wav.setpos(7999)
        assert wav.readframes(2) == b"\x01\x00\x02\x00"
    manifest = json.loads((folder / "ingest.json").read_text())
    assert len(manifest["outputs"][name]["sources"]) == 2
    assert run_zip(path, "--originals", root).returncode == 2


@pytest.mark.parametrize("index,rate", [(2, 8000), (0, 8000), (1, 16000)])
def test_no_partial_publication(tmp_path, index, rate):
    root = tmp_path / "orig"
    result = run_zip(make_zip(tmp_path, index, rate), "--originals", root)
    assert result.returncode == 2
    assert not (root / "A7_T89").exists()


def test_silence_and_replacement_request(tmp_path):
    import csv

    path = make_zip(tmp_path)
    with zipfile.ZipFile(path) as src:
        items = [(i.filename.replace("140-00-00-00_140-00-00-01-1", "140-00-00-02_140-00-00-03-3"),
                  src.read(i)) for i in src.infolist()]
    with zipfile.ZipFile(path, "w") as out:
        for name, data in items:
            out.writestr(name, data)
    root, meta = tmp_path / "orig", tmp_path / "meta"
    result = run_zip(path, "--originals", root, "--metadata-root", meta, "--report", tmp_path / "scan.tsv")
    assert result.returncode == 0, result.stdout + result.stderr
    with wave.open(str(next((root / "A7_T89").glob("*.wav")))) as wav:
        assert wav.readframes(32000) == b"\x01\x00" * 8000 + bytes(32000) + b"\x02\x00" * 8000
    folder = meta / "Apollo_07/tapes/A7_T89"
    def read(file):
        return list(csv.DictReader(file.read_text().splitlines(), delimiter="\t"))
    gap, = read(folder / "hansen-replacements.tsv")
    assert gap["missing_indices"] == "1-2"
    assert (gap["start_frame"], gap["end_frame"]) == ("8000", "24000")
    assert read(tmp_path / "scan.tsv")[0]["frames"] == "16000"
    assert [r["index"] for r in read(folder / "source-fragments.tsv")] == ["0", "3"]
