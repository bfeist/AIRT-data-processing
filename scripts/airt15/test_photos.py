import pytest

from photos import DATA, FIELDS, render


def test_master_matches_catalog():
    render(DATA / "A15_photos.csv", DATA / "catalog/flight_photos.tsv", True)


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
