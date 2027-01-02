"""Delivery index tests with small portable receipts and no mounted audio."""
import sys
import zipfile
from pathlib import Path

import pytest
from lxml import etree

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
import one_tape as ot
import mission_catalog as catalog
from tape_metadata import table


def delivered(tmp_path, name, offsets):
    tape = ot.Tape(tmp_path / "meta", name)
    folder = tape.path
    segments = [{"get_equals_output_plus_s": x} for x in offsets]
    ot.put(folder / "timing/plan.json", ot.encoded(dict(tape=name, status="complete", method="test",
                                                       get_placement=dict(segments=segments))))
    key = []
    for ch, start, duration in [(2, -1.375, 119.5), (3, 0, 120)]:
        label = f"CH{ch:02}"
        record = dict(status="complete", output_duration_seconds=duration,
                      shared_plan=dict(channel=ch, tape=name, output_start_seconds=start))
        ot.put(folder / "channels" / label / "retime.json", ot.encoded(record))
        key.append([name, "HR1L", label, "OLD", "No track", "", "low", .67, f"{name}/{label}/file.wav",
                    f"{name}_{label}.wav"])
    ot.put(folder / "originals.tsv", table("archived_wav", [[r[-1]] for r in key]))
    ot.put(folder / "channels.tsv", table(catalog.COLUMNS, key))
    return tape


def test_mission_workbooks_have_distinct_names(tmp_path):
    final = tmp_path / "final"
    for name in ("A8_T194", "A12_T590"):
        tape = ot.Tape(tmp_path / "meta", name)
        catalog.publish(tape, final, workbook_only=True)
        assert tape.is_catalog_file(tape.catalog_book)
        assert tape.is_catalog_file("tape_channel_key.xlsx")
        assert (final / tape.catalog_book).read_bytes() == (tape.base / "shared" / tape.catalog_book).read_bytes()
    assert {p.name for p in final.glob("*.xlsx")} == {"A8_tape_channel_key.xlsx", "A12_tape_channel_key.xlsx"}


def test_mission_refresh(tmp_path):
    final = tmp_path / "final"
    tape = delivered(tmp_path, "A7_T100", [100, 120])
    ot.put(tape.base / "shared/range-zero.json", ot.encoded(dict(mission="Apollo_07", utc="1968-01-01T00:00:00Z")))
    ot.put(tape.base / "tapes/A7_T099/originals.tsv", b"archived_wav\n")
    assert catalog.publish(tape, final) == (1, 2)
    delivered(tmp_path, "A7_T102", [-3600])
    delivered(tmp_path, "A7_T101", [])
    assert catalog.publish(tape, final) == (3, 6)
    summary = ot.rows(final / catalog.SUMMARY)
    assert [r["tape"] for r in summary] == ["A7_T102", "A7_T100", "A7_T101"]
    assert summary[0]["get_start"] == "-001:00:01"
    assert summary[0]["utc_start"] == "1967-12-31T22:59:58.625Z"
    assert float(summary[1]["get_stop_s"]) == 240
    assert summary[2]["get_start_s"] == summary[2]["utc_stop"] == ""
    assert len(ot.rows(final / catalog.KEY)) == 6
    book = final / "A7_tape_channel_key.xlsx"
    with zipfile.ZipFile(book) as z:
        sheet = etree.fromstring(z.read("xl/worksheets/sheet1.xml"))
        assert sheet.findtext(".//{*}c[@r='C2']/{*}v") == "-001:00:01"
        assert "F3" in sheet.findtext(".//{*}c[@r='D3']/{*}f")
        assert sheet.find(".//{*}c[@r='C4']/{*}f") is None
        assert len(etree.fromstring(z.read("xl/worksheets/sheet2.xml")).findall(".//{*}row")) == 7
    before = book.stat().st_mtime_ns, book.read_bytes()
    catalog.publish(tape, final)
    assert (book.stat().st_mtime_ns, book.read_bytes()) == before
    key = tape.path / "channels.tsv"
    ot.put(key, key.read_bytes().replace(b"CH03", b"CH02", 1), replace=True)
    with pytest.raises(ValueError, match="Inconsistent"):
        catalog.publish(tape, final)
    assert book.read_bytes() == before[1]


@pytest.mark.parametrize("seconds,expected", [(3599.5, "001:00:00"), (0, "000:00:00"), (None, "")])
def test_time_display(seconds, expected):
    assert catalog.hms(seconds) == expected


def test_reel_inventory_becomes_delivery_without_losing_label(tmp_path):
    tape = ot.Tape(tmp_path / "meta", "A7_T121")
    final = tmp_path / "final"
    assert catalog.publish(tape, final) == (0, 0)
    assert not (final / catalog.KEY).exists()

    def cells():
        with zipfile.ZipFile(final / "A7_tape_channel_key.xlsx") as z:
            sheet = etree.fromstring(z.read("xl/worksheets/sheet1.xml"))
        return [[c.findtext("{*}v") for c in r] for r in sheet.findall(".//{*}row")[1:]]

    before = cells()
    label = next(r for r in before if r[0] == tape.name)
    assert label[2:6] == [None] * 4 and label[14] == "A7_T120"
    tape = delivered(tmp_path, tape.name, [0])
    plan_path = tape.path / "timing/plan.json"
    plan = ot.read(plan_path)
    plan.update(method="irig_timecode_frame_anchored", evidence=dict(timecode_channel=30))
    plan["get_placement"]["segments"][0].update(first_frame_s=1, last_frame_s=80)
    ot.put(plan_path, ot.encoded(plan), replace=True)
    rec = dict(tape=tape.name, channel=30, frames=[[0, 99999, 1], [1, 0, 1], [80, 79, 1], [81, 88888, 1]])
    ot.put(tape.path / "timing/timecode/CH30.json", ot.encoded(rec))
    assert catalog.publish(tape, final) == (1, 2)
    after = cells()
    assert len(after) == len(before)
    assert after[0][11:16] == label[11:16]
    assert after[0][6] == plan["method"]
    assert float(after[0][9]) == catalog.excel_date("1968-01-01")
    assert (float(after[0][10]) - float(after[0][9])) * 86400 == pytest.approx(79)
    assert len(ot.rows(final / catalog.SUMMARY)) == 1


def test_master_sources_and_delivery_precedence(tmp_path):
    import master_catalog as master

    directory = catalog.MISSIONS / "11/catalog"
    earlier = ot.rows(directory / "earlier_processing.tsv")
    dates = ot.rows(directory / "digitization.tsv")
    records = {r[1]: r for r in master.combine(11, [], dates, earlier)}
    assert records["A11_T498"][2:7] == ["HR2L", None, None, "Digitization evidence", "Late 2015"]
    assert records["A11_T868"][3:6] == ["-015:31:48", "-001:33:57", "Earlier IRIG GET (split)"]
    assert records["A11_T868"][-2:] == [-55908, -5637]
    assert len([r for r in earlier if r["tape"] == "A11_T868"]) == 2
    delivery = dict(tape="A11_T868", head="HR2U", get_start="000:00:00", get_stop="000:01:00",
                    get_start_s=0, get_stop_s=60, timing="irig_timecode_frame_anchored")
    updated = {r[1]: r for r in master.combine(11, [delivery], dates, earlier)}
    assert updated.keys() == records.keys()
    assert updated["A11_T868"][-2:] == [0, 60]
    assert updated["A11_T868"][5] == delivery["timing"]
    with pytest.raises(ValueError, match="Duplicate"):
        list(master.combine(11, [], dates + dates, earlier))


def test_archived_hansen_sources_and_new_transcripts(tmp_path):
    import catalog_sources

    incoming = tmp_path / "incoming"
    books = tmp_path / "hansen_transcripts"
    originals = tmp_path / "Apollo_12_30-Track/originals"
    for folder in (incoming, books, originals):
        folder.mkdir(parents=True)
    name = "Hansen-Transcripts-A12.zip"
    with zipfile.ZipFile(books / name, "w") as z:
        for tape in ("A12_T590", "A12_T591"):
            z.writestr(f"Transcripts/A12/{tape}/example.trs", "")
    (originals / "Hansen-Audio-A12_T590.zip").touch()
    (originals / "A12_T593 - duplicate mislabeled as A8_T208.zip").touch()
    expected = [["A12_T590", "Yes", "Hansen ZIP"], ["A12_T591", "Yes", ""]]
    assert list(catalog_sources.inventory(12, incoming, tmp_path)) == expected
    with zipfile.ZipFile(incoming / name, "w") as z:
        z.writestr("Transcripts/A12/A12_T592/new.trs", "")
    (incoming / "Hansen-Audio-A12_T590.zip").touch()
    assert list(catalog_sources.inventory(12, incoming, tmp_path)) == expected + [["A12_T592", "Yes", ""]]


def test_transcript_only_tape_and_legacy_versions(tmp_path):
    import catalog_sources
    import master_catalog as master

    with zipfile.ZipFile(tmp_path / "Hansen-Transcripts-A13.zip", "w") as z:
        z.writestr("Transcripts/A13/A13_T700/", "")
        z.writestr("Transcripts/A13/A13_T701/example.trs", "")
    base = tmp_path / "Apollo_13_30-Track"
    for folder in ("44.1/original", "44.1_redacted/original", "44.1_redacted/denoised"):
        (base / folder).mkdir(parents=True)
        (base / folder / "A13_T701_HR1U_CH4.wav").touch()
    missing, present = catalog_sources.inventory(13, tmp_path, tmp_path)
    assert missing == ["A13_T700", "Yes", ""]
    assert present == ["A13_T701", "Yes", "Legacy WAV"]
    row, = master.combine(13, [], [], [], {missing[0]})
    assert row[1:6] == ["A13_T700", None, None, None, "Source inventory only"]


def test_master_reel_identities_and_companions(tmp_path, monkeypatch):
    import master_catalog as master

    monkeypatch.setattr(catalog, "quarantine", lambda n: {"A8_T208": "Wrong mission"} if n == 8 else {})
    historical = ot.rows(catalog.MISSIONS / "15/catalog/historical_delivery.tsv")
    channels = [dict(tape=r["tape"], delivered_channel=1) for r in historical]
    ot.put(tmp_path / "Apollo_15/shared" / catalog.KEY,
           table(catalog.COLUMNS, [[c.get(k, "") for k in catalog.COLUMNS] for c in channels]))
    tables = master.collect(tmp_path)
    path = tmp_path / master.BOOK
    path.write_bytes(master.workbook(tables))
    a8 = master.companions.catalog_rows(path, 8)
    assert len(a8) == 14 and not a8["A8_T203"]["GET start (s)"]
    assert not a8["A8_T203"]["UTC start"]
    assert not any(key.startswith("Gap ") for key in a8)
    display = {r[1]: r for r in tables[0] if r[0] == "Apollo 10"}
    assert display["A10_T414"][8:11] == ["-003:59:00", "012:42:00", "Label estimate"]
    assert display["A10_T414"][23:25] == [-14340, 45720]
    assert display["A10_T414"][18] == catalog.excel_date("1969-05-19T05:31:00Z")
    assert all(r[2:5] == [None, None, None] and not r[19] and not r[20]
               for k, r in display.items() if k.startswith("Gap "))
    assert len(master.companions.catalog_rows(path, 10)) == 15
    rejected = a8["A8_T208"]
    assert rejected["Audio evidence"] == rejected["Timing source"] == "Quarantined"
    assert rejected["Companion review"] == "Wrong mission"
    assert not rejected["Candidate companions"]
    assert not master.companions.discover(a8)["A8_T208"]
    assert not any("A8_T208" in (r["Candidate companions"] or "") for r in a8.values())
    a11 = master.companions.catalog_rows(path, 11)
    assert len(a11) == 30 and "A11_T519" not in a11
    with zipfile.ZipFile(path) as book:
        sheets = etree.fromstring(book.read("xl/workbook.xml")).find("{*}sheets")
        assert [sheet.get("name") for sheet in sheets] == ["Tapes", "Digitization", "Earlier processing", "Sources"]
    assert not {"Possible redactions", "Redacted WAVs", "Legacy WAV channels"} & a11["A11_T648"].keys()
    assert a11["A11_T648"]["Transcript ZIP"] == "Yes"
    assert [a11["A11_T650"][k] for k in master.IDENTITY_FIELDS] == ["0519", "650 AAE", "A11_T650"]
    assert a11["A11_T867"]["Possible companion"] == "A11_T868"
    assert a11["A11_T889"]["Head"] == "HR2U"
    assert a11["A11_T873"]["NASA reel"] is None
    assert "track sheet" in a11["A11_T873"]["Review"]
    assert any(row[:2] == ["A11_T650", "T519"] for row in tables[1])
    a13 = master.companions.catalog_rows(path, 13)
    assert len(a13) == 22
    assert a13["A13_T716"]["Archive ID"] == "932 AAB"
    assert a13["A13_T717"]["Archive ID"] == "931 AAB"


def test_recorder_gaps_use_physical_reels_and_ignore_short_handoffs():
    import recorder_coverage as coverage

    def reel(name, head, start, stop):
        row = [None] * 41
        row[:2] = ["Apollo 7", name]
        row[7] = head
        row[14:17] = [40000 + start // 24, start % 24 / 24, stop % 24 / 24]
        return row

    a = reel("A7_T1", "HR1U", 0, 16)
    a[23:25] = [0, 3 * 3600]
    b = reel("A7_T2", "HR1L", 17, 33)
    c = reel("A7_T3", "HR2L", 0, 16)
    d = reel("A7_T4", "HR2L", 32, 33)
    rows = coverage.complete([b, c, a, d], 40000)
    gap, = [r for r in rows if r[10] == "Inferred gap"]
    assert len(rows) == 5 and gap[7:10] == ["HR2", "016:00:00", "032:00:00"]
    assert a[23:25] == [0, 10800]
    assert coverage.estimated_count(104 * 3600, 60000, "HR1U", "HR1U") == 7
    assert coverage.estimated_count(88 * 3600, 60000, "HR2U", "HR2L") == 6


def test_master_workbook_and_local_only(tmp_path, monkeypatch):
    import master_catalog as master
    from types import SimpleNamespace

    tape = ot.Tape(tmp_path, "A7_T121")
    monkeypatch.setattr(ot, "ROOT", tmp_path)
    monkeypatch.setattr(master, "ARCHIVE", tmp_path)
    data = list(master.combine(7, [dict(tape=tape.name, head="HR2U", timing="Label only")], [], []))
    monkeypatch.setattr(master, "collect", lambda: (data, [], [], master.SOURCES))
    args = SimpleNamespace(local_only=True, work=tape.default_work(ot.WORK_ROOT), final=None)
    ot.refresh_master(tape, args)
    path = tmp_path / master.BOOK
    assert path.name == "Apollo_all_tape_channel_key.xlsx"
    assert not path.exists()
    args.local_only = False
    ot.refresh_master(tape, args)
    with zipfile.ZipFile(path) as z:
        sheet = etree.fromstring(z.read("xl/worksheets/sheet1.xml"))
        assert sheet.find("{*}autoFilter").get("ref") == "A1:T2"
        assert sheet.findtext(".//{*}c[@r='B2']/{*}v") == tape.name
    before = path.stat().st_mtime_ns, path.read_bytes()
    master.publish()
    assert (path.stat().st_mtime_ns, path.read_bytes()) == before
