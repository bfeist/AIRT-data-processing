import csv
import json

import pytest

from photos import DATA, FIELDS, render
from _mission import START, END
from airt.photos import merge_supporting


def test_supporting_gallery():
    flight = render(DATA / "A15_photos.csv", DATA / "catalog/flight_photos.tsv", True)
    path = DATA / "catalog/supporting_photos.tsv"
    index = merge_supporting(flight, path, start=START, end=END)
    assert merge_supporting(index, path, start=START, end=END) == index
    assert "".join(line for line in index.splitlines(True) if line.split("|")[2]) == flight
    rows = [line.split("|") for line in index.splitlines()]
    times = [int(row[0]) for row in rows]
    assert times == sorted(times)
    assert rows[0][:2] == ["-120747", "S71-37963"]
    assert rows[1][:2] == ["-045900", "71-H-1180"]
    assert rows[-1][:2] == ["2964800", "S71-42037"]
    assert all(times.count(int(t)) == 1 for t, _, _, name, _, _ in rows if name)
    by_id = {row[1]: row for row in rows}
    with (DATA / "catalog/commentary_image_candidates.tsv").open(encoding="utf8") as f:
        references = {r["photo_id"] for r in csv.DictReader(f, delimiter="\t")}
    assert {"MR-14-52", "71-HC-932", "KSC-71P-384", "S71-42955"} <= references
    assert references.isdisjoint(by_id)
    assert by_id["S71-41357"][:4] == ["0004542", "S71-41357", "", "S71-41357.jpg"]
    assert by_id["S71-41836"][0] == "1655725"
    assert by_id["S71-43543"][0] == "2951153"
    assert by_id["S71-42032"][0] == "2964600"


@pytest.mark.parametrize("bad", [
    "-12:07:48", "296:59:26", "-00:00:00", "000:60:00", "000:00:60",
])
def test_supporting_bounds(tmp_path, bad):
    path = tmp_path / "images.tsv"
    path.write_bytes(("display_GET\tphoto_id\tfilename\tdescription\tcredit\n"
                      f"{bad}\tA\ta.jpg\tTest\tNASA\n").encode())
    with pytest.raises(ValueError):
        merge_supporting("", path, start=START, end=END)


def test_master_matches_catalog():
    render(DATA / "A15_photos.csv", DATA / "catalog/flight_photos.tsv", True)


def test_traverse_photo_timing():
    surface = DATA / "catalog/surface"
    with (surface / "photo_retime.tsv").open(encoding="utf8") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    decisions = {r["photo_id"]: r for r in rows}
    assert len(decisions) == len(rows)
    clocks = json.loads((surface / "sources.json").read_bytes())["launchToEvaSeconds"]
    with (surface / "photo_times.tsv").open(encoding="utf8") as f:
        images = list(csv.DictReader(f, delimiter="\t"))
    assert len(images) == 713
    candidates = set()
    for r in images:
        t = clocks["EVA " + r["eva"]] + int(r["surface_seconds"])
        assert r["lroc_get"] == f"{t//3600:03d}:{t//60%60:02d}:{t%60:02d}"
        decision = decisions[r["photo_id"]]
        assert decision["selected_get"] == r["airt_get"]
        candidates.add((r["photo_id"], r["lroc_get"]))

    text = render(DATA / "A15_photos.csv", DATA / "catalog/flight_photos.tsv", True)
    exported = {r[1]: r[0] for r in (line.split("|") for line in text.splitlines())}
    for key, d in decisions.items():
        assert exported[key] == d["selected_get"].replace(":", "")
        if d["basis"] == "image":
            assert (key, d["selected_get"]) in candidates
        else:
            assert d["review"]
    ids = sorted(exported)
    for first, second in zip(ids, ids[1:]):
        if first[:7] == second[:7] and (first in decisions or second in decisions):
            assert exported[first] <= exported[second], (first, second)
    assert all(exported[k].startswith("16") for k in decisions if k.startswith("AS15-88-"))
    assert exported["AS15-84-11346"] <= "1445050"
    assert exported["AS15-86-11587"] < "1234529"
    # The first Station 2 panorama shared one journal link. Every exposure
    # must now have its own tick, including the up-Sun frame 11431.
    station2 = [exported[f"AS15-85-{n}"] for n in range(11422, 11439)]
    assert station2 == sorted(set(station2))
    assert (station2[0], station2[9], station2[-1]) == ("1223847", "1223923", "1223951")
    assert exported["AS15-85-11421"] < station2[0] < station2[-1] < exported["AS15-85-11439"]
    # Irwin finished the ALSEP pan before the heat-flow pair exhausted mag 87.
    pan = [exported[f"AS15-87-{frame}"] for frame in range(11843, 11859)]
    assert pan == sorted(set(pan)) and pan[-1] <= "1473840"
    assert pan[-1] < exported["AS15-87-11859"] <= exported["AS15-87-11860"] <= "1474108"
    assert ("AS15-87-11860", "147:44:02") in candidates
    assert exported["AS15-87-11839"] < exported["AS15-87-11841"] < exported["AS15-87-11842"]
    assert [r["surface_seconds"] for r in images if r["photo_id"] == "AS15-87-11839"] == [
        "18244", "18256"]


def export(tmp_path, rows, preview=False):
    inventory = tmp_path / "inventory.tsv"
    inventory.write_text("photo_id\tkind\tsource_file\nA\tflight\tA.jpg\n"
                         "Aa\tflight\tAa.jpg\nC\tchart\tC.jpg\n", encoding="utf8")
    master = tmp_path / "master.csv"
    master.write_text("|".join(FIELDS) + "\n" + rows, encoding="utf8")
    return render(master, inventory, preview)


def test_preview_and_ties(tmp_path):
    rows = "012:00:00|Aa|estimate|||Test|NASA|||\n012:00:00|A|ready||||NASA|||\n"
    ready = "0120000|A|A.jpg|||NASA\n"
    assert export(tmp_path, rows) == ready
    assert export(tmp_path, rows, True) == ready + "0120000|Aa|Aa.jpg||[Estimated time] Test|NASA\n"
    assert export(tmp_path, rows.replace("estimate", "skip"), True) == ready
    assert export(tmp_path, rows.replace("estimate", "open"), True) == ready


@pytest.mark.parametrize("row", [
    "", "|A|open|||||||", "|C|skip|||||||", "|Aa|ready|||||||",
    "012:60:00|Aa|ready|||||||", "012:00:00|Aa|ready|013:00:00||||||",
    '012:00:00|Aa|ready|||"a|b"|NASA|||',
])
def test_invalid_rows(tmp_path, row):
    with pytest.raises(ValueError):
        export(tmp_path, "|A|open|||||||\n" + row)
