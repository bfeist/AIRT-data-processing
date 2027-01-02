from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from issues import FIELDS, TRACKER_MARKER, refresh_todo


def test_mission_data_checklist_is_complete_and_reproducible(tmp_path):
    import shutil

    from issues import ROOT, read_issues, review
    from mission_checklist import ALL, SECTIONS, collect, render

    data = tmp_path / "MISSION_DATA"
    for mission in ALL:
        rel = Path(str(mission)) / "review/issues.tsv"
        (data / rel).parent.mkdir(parents=True)
        shutil.copyfile(ROOT / "MISSION_DATA" / rel, data / rel)
    refresh_todo(tmp_path)
    path = data / "CHECKLIST.md"
    original = path.read_bytes()
    assert original == (ROOT / "MISSION_DATA/CHECKLIST.md").read_bytes()
    assert b"\r" not in original
    assert original.count(b"## Apollo ") == len(ALL)
    assert b"MISSION_DATA/CHECKLIST.md#apollo-15" in (tmp_path / "TODO.md").read_bytes()
    assert b"DATA-PATH" not in (tmp_path / "TODO.md").read_bytes()
    assert review(("15", "checklist"), tmp_path) == 1
    rows = {str(m): [] for m in ALL}
    for mission, row in read_issues(tmp_path):
        rows[mission].append(row)
    items = collect(rows)
    assert all("COMMENTS" in mission for mission in items.values())
    assert all("STOOKE" in mission for mission in items.values())
    assert all("CREDITS" in mission for mission in items.values())
    assert "LROC" not in items[13] and "ALSJ" in items[13] and "ORBITPHOTO" in items[13]
    assert all({"EPHEMERIS", "PATH", "SPACEPHOTO"} <= mission.keys() for mission in items.values())
    assert {n for n, mission in items.items() if "CAMERA" in mission} == {15, 16, 17}
    assert "LROC" in items[11] and "ORBITPHOTO" not in items[7]
    assert len(items[15]) == sum(len(section) for section in SECTIONS.values())
    assert render(items) == original

    row = items[15]["PATH"][1]
    row.update(status="open", checklist="PATH/source", checklist_note="A | B")
    assert collect(rows)[15]["PATH"][0] == "Source"
    assert b"A \\| B" in render(collect(rows))
    row["checklist"] = "PATH/partial"
    assert collect(rows)[15]["PATH"][0] == "Partial"
    row["status"] = "blocked"
    assert collect(rows)[15]["PATH"][0] == "Blocked"
    row.update(status="verified", verified_by="checked")
    assert collect(rows)[15]["PATH"][0] == "Verified"
    for bad in ("PATH/done", "MCC", "PATH/", "UNKNOWN"):
        row["checklist"] = bad
        with pytest.raises(ValueError, match="checklist tag"):
            collect(rows)
    rows["15"].remove(row)
    with pytest.raises(ValueError, match="Missing checklist items"):
        collect(rows)
    (data / "15/review/issues.tsv").unlink()
    with pytest.raises(ValueError, match="every Apollo"):
        refresh_todo(tmp_path)
    assert path.read_bytes() == original


def test_project_todo_tracks_register_changes(tmp_path):
    def register(mission, status, proof="-"):
        path = tmp_path / f"MISSION_DATA/{mission}/review/issues.tsv"
        path.parent.mkdir(parents=True, exist_ok=True)
        row = ["ID", "sg", status, "Compare A | B", "file", "Read logs", "Listen", proof]
        path.write_bytes(("\t".join(FIELDS) + "\n" + "\t".join(row) + "\n").encode())

    register(15, "blocked")
    register(7, "open")
    register(11, "verified", "checked")
    tracker = tmp_path / "MISSION_DATA/15/TODO.md"
    tracker.write_bytes(TRACKER_MARKER.encode())
    manual = tmp_path / "MISSION_DATA/7/TODO.md"
    manual.write_bytes(b"Manual notes\n")
    refresh_todo(tmp_path)
    before = tracker.read_bytes()
    assert b"1 blocked" in before and b"Read logs" in before
    assert b"- [ ] **Blocked**" in before
    assert b"\r" not in before
    assert manual.read_bytes() == b"Manual notes\n"
    assert not (tmp_path / "MISSION_DATA/11/TODO.md").exists()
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
    assert tracker.read_bytes() == before
    register(15, "verified", "checked")
    refresh_todo(tmp_path)
    assert b"Apollo 15" not in path.read_bytes()
    assert b"1 verified" in tracker.read_bytes() and b"checked" in tracker.read_bytes()
    assert b"Read logs" not in tracker.read_bytes()
    assert b"- [x] Compare A | B" in tracker.read_bytes()


def test_mission_checklist_keeps_stage_order_and_separates_pilots(tmp_path):
    mission = tmp_path / "MISSION_DATA/16"
    (mission / "review").mkdir(parents=True)
    tracker = mission / "TODO.md"
    tracker.write_bytes(TRACKER_MARKER.encode())
    register = mission / "review/issues.tsv"
    rows = [
        FIELDS + ["stage"],
        ["P", "sg", "verified", "Pilot", "file", "redo", "listen", "heard", "Speech"],
        ["A", "sg", "open", "All reels", "store", "run", "verify", "-", "Speech"],
        ["E", "web", "blocked", "Encode", "files", "wait", "decode", "-", "Delivery"],
    ]

    def refresh():
        register.write_bytes("".join("\t".join(row) + "\n" for row in rows).encode())
        refresh_todo(tmp_path)
        return tracker.read_text(encoding="utf8")

    content = refresh()
    assert content.index("Speech · 1/2 verified") < content.index("Delivery · 0/1 verified")
    assert content.count("- [x]") == 1 and content.count("- [ ]") == 2
    assert "- [x] Pilot" in content and "- [ ] All reels" in content
    assert "[Processing checklist](MISSION_DATA/16/TODO.md)" in (tmp_path / "TODO.md").read_text()
    assert refresh() == content
    rows[2][2], rows[2][7] = "verified", "checked"
    assert "Speech · 2/2 verified" in refresh()
    rows[2][-1] = ""
    with pytest.raises(ValueError, match="Invalid or duplicate issue"):
        refresh()


def test_research_tracker_filters_across_missions(tmp_path):
    path = tmp_path / "research/spatial_media/TRACKER.md"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"Handwritten\n")
    for mission in (17, 15):
        register = tmp_path / f"MISSION_DATA/{mission}/review/issues.tsv"
        register.parent.mkdir(parents=True)
        rows = [
            FIELDS,
            ["TV", "video,spatial_media", "open", "Fit", "file", "Try", "Measure", "-"],
            ["ID", "sg", "blocked", "Unrelated", "file", "Wait", "Check", "-"],
            ["PH", "spatial_media", "verified", "Photo", "ref", "redo", "check", "Pass"],
        ]
        register.write_bytes("".join("\t".join(r)+"\n" for r in rows).encode())
    refresh_todo(tmp_path)
    assert path.read_bytes() == b"Handwritten\n"
    path.write_bytes(TRACKER_MARKER.encode())
    refresh_todo(tmp_path)
    data = path.read_bytes()
    assert data.index(b"Apollo 15") < data.index(b"Apollo 17")
    assert data.count(b"1/2 verified") == 2 and data.count(b"Pass") == 2
    assert b"Unrelated" not in data and b"\r" not in data
    assert b"Try" in data and b"Measure" in data and b"redo" not in data
    refresh_todo(tmp_path)
    assert path.read_bytes() == data
