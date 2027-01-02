"""Offline checks for the station-wide survey and timed TV evidence."""
import csv
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np

SURVEY = Path(__file__).resolve().parents[1]/"research/gaussian_splatting/apollo15/station7/survey"


def read(name):
    return json.loads((SURVEY/(name+".json")).read_bytes())


def test_station_inventory():
    with (SURVEY.parent/"scans.tsv").open() as f:
        photos = {int(row["id"][-5:]) for row in csv.DictReader(f, delimiter="\t")}
    assert set(map(int, read("near"))) == photos and len(photos) == 69
    models = read("models")
    dense = {n for row in models.values() for n in row["frames"]}
    swept = set(map(int, read("directions")))
    assert len(models) == 12 and len(dense) == 50 and len(swept) == 22
    assert photos - (dense | swept) == {11685, 11694, *range(12223, 12233)}
    assert len(dense & swept) == 15 and len(dense | swept) == 57
    assert sum(row["points"] for row in models.values()) == 3158858
    owner = cv2.imread(str(SURVEY/"owner.png"), 0)
    assert owner.shape == (2250, 10800) and owner.any(0).all()
    assert set(np.unique(owner)) == set(range(23))
    for row in read("reserved"):
        assert all(row["held"] not in pair[:2] for pair in row["pairs"])
        assert row["held"] not in map(int, row["after"])
        assert row["test_before"][:2] == row["test_after"][:2]
        assert row["test_after"] == models[str(min(row["frames"]))]["after"]
    assert len(read("retry")) == 19


def test_spatial_tv():
    frames = read("timed")
    assert len(frames) == 1013 and len({r["clip"] for r in frames}) == 5
    assert len({(r["clip"], r["run"]) for r in frames}) == 26
    assert sum(r["flags"] == [1, 1] for r in frames) == 115
    assert np.all(np.diff([r["get"] for r in frames]) > 0)
    for row in read("near").values():
        for pair in row["candidates"]:
            assert abs(row["get"]-frames[pair["id"]]["get"]) <= 12
    ridge = read("ridge")
    assert all(frames[k]["flags"] == [1, 1] for k in ridge["train"])
    assert set(ridge["train"]).isdisjoint(map(int, ridge["test"]))
    assert ridge["film"] + ridge["added"] <= ridge["seen"]
    assert ridge["added"] == 1295
    manifest = (SURVEY/"archive.sha256").read_text().splitlines()
    assert len(manifest) == 55
    for line in manifest:
        sha, name = line.split("  ")
        if (SURVEY/name).is_file():
            assert sha == hashlib.sha256((SURVEY/name).read_bytes()).hexdigest()
