import importlib.util
import json
import os
from pathlib import Path
import zipfile

import pytest


spec = importlib.util.spec_from_file_location(
    "tape_evidence", Path(__file__).resolve().parents[1] / "scripts/30-track/tape_evidence.py"
)
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)


def put(path, data=b"evidence"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def test_legacy_split_and_verify(tmp_path):
    d, f, idx, out = [tmp_path / n for n in ("d", "f", "index", "out")]
    put(d / "orig_delivery/A15_T123/source.zip")
    put(d / "channel_id/shared-v2/maps/A15_T123.json")
    put(d / "stage_evidence/archive/aligned-x-A15_T123/A15_T123/CH01/evidence.json")
    put(d / "stage_evidence/compare-A15_T123-A15_T1234.tsv")
    put(d / "retimed/A15_T1234/CH01/retime.json")
    put(d / "retimed/A15_T123/CH01/retimed.WAV")
    put(f / "final/tape_channel_key.tsv")
    put(f / "deflutter_alignment/v1/A15_T123/.planning_locks/busy.lock")
    raw = put(f / "deflutter_alignment/v1/A15_T123/map.npy", b"\x00\xff\r\n")
    ev.index("A15", [d, f], idx, True)
    assert sorted(p.stem for p in idx.iterdir()) == ["A15", "A15_T123", "A15_T1234"]
    assert len(json.loads((idx / "A15.json").read_bytes())["files"]) == 2
    plan = idx / "A15_T123.json"
    ev.pack(plan, out)
    archive = out / "A15_T123.evidence.zip"
    ev.verify(archive, sources=True)
    with zipfile.ZipFile(archive) as z:
        assert len(z.namelist()) == 4
        assert z.read("root1/deflutter_alignment/v1/A15_T123/map.npy") == raw.read_bytes()
        assert not any("1234" in n or n.endswith((".WAV", ".lock")) for n in z.namelist())
    with pytest.raises(FileExistsError):
        ev.pack(plan, out)
    before = raw.stat()
    raw.write_bytes(b"abcd")
    os.utime(raw, ns=(before.st_atime_ns, before.st_mtime_ns))
    with pytest.raises(ValueError, match="Source hash"):
        ev.verify(archive, sources=True)
    ev.verify(archive)


def test_native_workspace_and_stale_inventory(tmp_path):
    root = tmp_path / "A7_T89"
    src = put(root / "02/offsets.json")
    idx = tmp_path / "index"
    ev.index("A7_T89", [root], idx, False)
    src.write_bytes(b"changed after inventory")
    with pytest.raises(ValueError, match="changed"):
        ev.pack(idx / "A7_T89.json", tmp_path / "out")
    assert not list((tmp_path / "out").iterdir())
    put(root / "05/A7_T890/plan.json")
    with pytest.raises(ValueError, match="Foreign tape"):
        ev.index("A7_T89", [root], tmp_path / "more", False)


def test_link_is_recorded_without_traversal(tmp_path):
    root = tmp_path / "A7_T89"
    put(root / "01/ingest.json")
    external = put(tmp_path / "outside/data.json")
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(external.parent), str(root / "linked"))
    else:
        (root / "linked").symlink_to(external.parent, target_is_directory=True)
    ev.index("A7_T89", [root], tmp_path / "idx", False)
    data = json.loads((tmp_path / "idx/A7_T89.json").read_bytes())
    assert [r["kind"] for r in data["files"]] == ["record", "link"]
