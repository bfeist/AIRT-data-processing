import csv
import json
from pathlib import Path
import sys

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts/airt15"))
from issues import FIELDS, read_issues, review
from surface import CATALOG, HEIGHT_BASE, HEIGHT_STEP, coverage, get_time, heights, local


def test_rover_catalog():
    meta = json.loads((CATALOG / "map.json").read_bytes())
    clocks = json.loads((CATALOG / "clocks.json").read_bytes())
    with (CATALOG / "rover.tsv").open() as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    tracks = []
    for clock, count in zip(clocks, [1363, 2290, 1445], strict=True):
        points = []
        for row in rows:
            if int(row["eva"]) != clock["eva"]:
                continue
            t = int(row["get_seconds"])
            assert get_time(t) == row["get"]
            assert t == clock["roverZeroGET"] + int(row["surface_seconds"])
            x, z = local([float(row["longitude_e"]), float(row["latitude_n"])], meta["originLonLat"])
            assert (round(x, 3), round(z, 3)) == (float(row["x_m"]), float(row["z_m"]))
            assert not points or t > points[-1][0]
            points.append([t, x, z, int(row["visible"])])
        assert len(points) == count
        assert clock["roverSeconds"] + clock["roverZeroGET"] == clock["dialogueSeconds"] + clock["dialogueZeroGET"]
        tracks.append({"points": points})
    assert tracks[0]["points"][0][-1] == 0
    assert get_time(tracks[2]["points"][-1][0]) == "167:35:24"
    assert coverage(meta["layers"][0], tracks) == [1363, 2290, 1445]
    assert coverage(meta["layers"][1], tracks) == [1363, 2089, 1445]


def test_height_encoding():
    h = np.array([-2240.497, -1927.64, -378.415])
    decoded = np.frombuffer(heights(h).tobytes(), "<u2") * HEIGHT_STEP + HEIGHT_BASE
    assert np.max(abs(h - decoded)) <= HEIGHT_STEP/2
    with pytest.raises(ValueError):
        heights(np.array([-3.4e38]))


def test_register():
    assert any(m == "15" for m, _ in read_issues())


def test_gate(tmp_path):
    file = tmp_path / "MISSION_DATA/15/review/issues.tsv"
    file.parent.mkdir(parents=True)
    def save(status, proof):
        file.write_text("\t".join(FIELDS) + "\n" +
                        f"ID\ta,b\t{status}\tgap\tdata\tact\tcheck\t{proof}\n", newline="\n")
    for status in ["open", "blocked"]:
        save(status, "-")
        assert review(("15", "b"), tmp_path) == 1
    save("verified", "-")
    with pytest.raises(ValueError):
        review(("15", "a"), tmp_path)
    save("verified", "independent replay checked")
    assert review(("15", "a"), tmp_path) == 0
    with pytest.raises(ValueError):
        review(("15", "typo"), tmp_path)
