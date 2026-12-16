from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from issues import FIELDS, refresh_todo


def test_project_todo_tracks_register_changes(tmp_path):
    def register(mission, status, proof="-"):
        path = tmp_path / f"MISSION_DATA/{mission}/review/issues.tsv"
        path.parent.mkdir(parents=True, exist_ok=True)
        row = ["ID", "sg", status, "Compare A | B", "file", "Read logs", "Listen", proof]
        path.write_bytes(("\t".join(FIELDS) + "\n" + "\t".join(row) + "\n").encode())

    register(15, "blocked")
    register(7, "open")
    register(11, "verified", "checked")
    refresh_todo(tmp_path)
    path = tmp_path / "TODO.md"
    data = path.read_bytes()
    assert b"\r" not in data
    assert b"1 open" in data and b"1 blocked" in data
    assert data.index(b"## Apollo 7") < data.index(b"## Apollo 15")
    assert b"Apollo 11" not in data
    assert b"MISSION_DATA/15/review/issues.tsv" in data
    assert b"Compare A \\| B" in data

    register(15, "verified")
    with pytest.raises(ValueError):
        refresh_todo(tmp_path)
    assert path.read_bytes() == data
    register(15, "verified", "checked")
    refresh_todo(tmp_path)
    assert b"Apollo 15" not in path.read_bytes()
