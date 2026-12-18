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


def test_irwin_eva2():
    meta = json.loads((CATALOG / "map.json").read_bytes())
    crew = json.loads((CATALOG / "crew.json").read_bytes())
    track = [p for p in crew if p["eva"] == 2 and p["person"] == "Irwin"]
    points = [[p["get"], *local(p["lonLat"], meta["originLonLat"]), p["visible"]]
              for p in track]
    assert coverage(meta["layers"][0], [{"points": points}]) == [len(track)]
    assert all(p["basis"].startswith("estimated_") for p in track)
    assert all(a[0] < b[0] for a, b in zip(points, points[1:]))
    assert [t - 512576 for t, _, _, visible in points if not visible] == [
        2680, 9123, 10750, 13812, 15615, 24109]

    # Compare complete polylines, including bends and the four repeated IDs.
    features = json.loads((CATALOG / "irwin_eva2_path.geojson").read_bytes())["features"]
    missing = {tuple(map(tuple, f["geometry"]["coordinates"][0])) for f in features}
    assert len(missing) == 200
    with (CATALOG / "irwin_eva2.tsv").open() as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            if row["path"].isalpha():
                continue
            start, end = int(row["depart_s"]), int(row["arrive_s"])
            line = tuple(tuple(p["lonLat"]) for p in track if start <= p["get"]-512576 <= end)
            missing.discard(line[::-1] if row["path"].startswith("-") else line)
    assert not missing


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


@pytest.mark.parametrize("mission,counts,frames", [
    ("11", [236, 220], 122),
    ("17", [169, 213, 232, 270, 327, 394], 1092),
])
def test_surface_tracks(mission, counts, frames):
    cat = ROOT / "MISSION_DATA" / mission / "catalog/surface"
    meta = json.loads((cat / "map.json").read_bytes())
    sources = json.loads((cat / "sources.json").read_bytes())
    crew = json.loads((cat / "crew.json").read_bytes())
    assert meta["provisionalTiming"] == (mission == "17")
    assert len(crew) == sum(counts)
    assert meta["layers"][0]["coveredCrewPoints"] == counts
    for (eva, person), count in zip(meta["crewTracks"], counts, strict=True):
        track = [p for p in crew if (p["eva"], p["person"]) == (eva, person)]
        assert len(track) == count
        assert all(a["get"] < b["get"] for a, b in zip(track, track[1:]))
        for p in track:
            assert p["get"] == sources["launchToEvaSeconds"][f"EVA {eva}"] + p["surfaceSeconds"]
            xyz = (np.array(p["lonLat"]) - meta["originLonLat"]) * meta["metresPerDegreeXZ"]
            assert np.allclose(xyz, [p["x"], p["z"]], atol=.00051, rtol=0)
    with (cat / "photo_times.tsv").open() as f:
        photos = list(csv.DictReader(f, delimiter="\t"))
    assert len(photos) == frames
    if mission == "11":
        assert [p["comparison_id"] for p in photos if p["photo_id"] == "AS11-40-5966"] == [
            "AS11-40-5966", "AS11-40-5966A"]
    else:
        assert meta["layers"][0]["coveredRoverPoints"] == [787, 1990, 1333]
        with (cat / "rover.tsv").open() as f:
            rows = list(csv.DictReader(f, delimiter="\t"))
        assert len(rows) == 4110
        for row in rows:
            zero = sources["launchToEvaSeconds"]["EVA " + row["eva"]]
            assert zero + int(row["surface_seconds"]) == int(row["get_seconds"])
