import hashlib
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


def test_reviewed_working_names_preserve_members_and_require_exact_inventory(tmp_path, monkeypatch):
    from importlib import import_module

    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    ingest = import_module("01_hansen_zip")
    monkeypatch.setattr(ingest, "MISSIONS", tmp_path)
    catalog = tmp_path / "7/catalog"
    catalog.mkdir(parents=True)
    path = make_zip(tmp_path)
    with zipfile.ZipFile(path) as z:
        items = [(i.filename.replace("139-23-59-59_139-24-00-00", "139-2079-59-59_139-2080-00-00")
                  .replace("140-00-00-00_140-00-00-01", "140-2056-00-00_140-2056-00-01"), z.read(i))
                 for i in z.infolist()]
    with zipfile.ZipFile(path, "w") as z:
        for name, data in items:
            z.writestr(name, data)
    with zipfile.ZipFile(path) as z:
        with pytest.raises(ValueError, match="invalid clock"):
            ingest.inventory(z, "A7_T89")
        members = sorted(f"{i.filename}\t{i.file_size}\t{i.CRC:08x}\n" for i in z.infolist())
    review = dict(tape="A7_T89", members_sha256=hashlib.sha256("".join(members).encode()).hexdigest(),
                  delivered_start="139-2079-59-59", head="HR1U", nominal_start="139-23-59-59",
                  source="synthetic reel")
    (catalog / "A7_T89-ingest.json").write_text(json.dumps(review), encoding="utf8")
    ingest.inspect_zip(path, tmp_path / "work")
    manifest = json.loads((tmp_path / "work/A7_T89/ingest.json").read_text())
    sources = manifest["outputs"]["A7_T89_HR1U_CH2_FD_OPS_139-23-59-59_140-00-00-01.wav"]["sources"]
    assert [s["member"] for s in sources] == [items[1][0], items[0][0]]
    with zipfile.ZipFile(path, "a") as z:
        z.writestr("extra.wav", items[0][1])
    with pytest.raises(ValueError, match="reviewed ZIP"):
        ingest.inspect_zip(path)


def test_unassigned_stream_requires_review_and_survives_resume(tmp_path, monkeypatch):
    from importlib import import_module

    monkeypatch.syspath_prepend(str(SCRIPT.parent.parent))
    import one_tape
    from tape_metadata import Tape, rows

    ingest = import_module("01_hansen_zip")
    monkeypatch.setattr(ingest, "MISSIONS", tmp_path)
    path = make_zip(tmp_path)
    with zipfile.ZipFile(path) as z:
        audio = z.read(z.namelist()[0])
    base = "A7_T89_HR2L_"
    span = "140-00-00-00_140-00-00-01-0.wav"
    extra = [f"A7-/{base}_{span}", f"A7-/{base}_140-00-00-01_140-00-00-05-1.wav"]
    tail = io.BytesIO()
    with wave.open(tail, "wb") as wav:
        wav.setparams((1, 2, 8000, 0, "NONE", "NONE"))
        wav.writeframes(bytes(4 * 16000))
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(extra[1], tail.getvalue())
        z.writestr(extra[0], audio)
        for ch in range(1, 31):
            z.writestr(f"{base}CH{ch}_TEST_{span}", audio)
    with pytest.raises(ValueError, match="unexpected fragment"):
        ingest.inspect_zip(path)
    with zipfile.ZipFile(path) as z:
        members = sorted(f"{i.filename}\t{i.file_size}\t{i.CRC:08x}\n" for i in z.infolist())
        expected = {i.filename: f"{i.CRC:08x}" for i in z.infolist()}
    review = dict(tape="A7_T89", members_sha256=hashlib.sha256("".join(members).encode()).hexdigest(),
                  delivered_start="140-00-00-00", head="HR2L", nominal_start="140-00-00-00",
                  source="synthetic reel", unassigned_base=base)
    catalog = tmp_path / "7/catalog"
    catalog.mkdir(parents=True)
    (catalog / "A7_T89-ingest.json").write_text(json.dumps(review), encoding="utf8")
    with zipfile.ZipFile(path) as z:
        assert ingest.inventory(z, "A7_T89")[1] == "140-00-00-00_140-00-00-01"
    work = tmp_path / "work"
    tape = Tape(tmp_path / "meta", "A7_T89")
    monkeypatch.setattr(sys, "argv", ["one_tape.py", "ingest", "--zip", str(path),
                                      "--work", str(work), "--metadata-root", str(tmp_path / "meta")])
    one_tape.main()
    one_tape.main()
    assert len(list(work.rglob("*.wav"))) == len(rows(tape.path / "originals.tsv")) == 30
    fragments = rows(tape.path / "source-fragments.tsv")
    assert {r["delivered_path"]: r["crc32"] for r in fragments} == expected
    assert [r["delivered_path"] for r in fragments if not r["archived_wav"]] == extra
    receipt = tape.receipts("orig_concatenated") / "ingest.json"
    manifest = json.loads(receipt.read_text())
    assert [r["frames"] for r in manifest["unassigned"]] == [8000, 32000]
    del manifest["unassigned"]
    receipt.write_text(json.dumps(manifest), encoding="utf8")
    with pytest.raises(SystemExit) as error:
        one_tape.main()
    assert error.value.code == 2
    # A corrupt payload can still have an unchanged central directory.
    with path.open("r+b") as stream:
        stream.seek(30 + len(extra[1]) + 44)
        stream.write(b"\x01")
    with pytest.raises(zipfile.BadZipFile, match="CRC"):
        ingest.inspect_zip(path, tmp_path / "corrupt")
    assert not (tmp_path / "corrupt/A7_T89").exists()
    with zipfile.ZipFile(path, "a") as z:
        z.writestr(f"A7-/{base}_140-00-00-05_140-00-00-06-2.wav", audio)
    with pytest.raises(ValueError, match="reviewed ZIP"):
        ingest.inspect_zip(path)
