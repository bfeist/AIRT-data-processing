"""Cross-check LROC clocks against AiRT dialogue and recover supported crew geometry."""

import argparse
import csv
from collections import defaultdict
import json
from pathlib import Path
import re
from statistics import median

import numpy as np

from surface import CATALOG, LOCK, RAW, get_time, local, read_track, write_json

# Rover event, surface seconds, matching phrase in both transcripts.
STOPS = [
    ("Station 1", 8975, "first stop"),
    ("Station 6", 5460, "rover power is off"),
    ("Final parking", 15322, "good place for you"),
]


def words(s):
    return re.sub("[^a-z]", "", s.lower())


def photo_times(inventory):
    """Retain both estimates, including duplicates and cross-EVA conflicts."""
    with (CATALOG.parents[1] / "A15_photos.csv").open(encoding="utf8") as stream:
        airt = {r["photo_id"]: r["GET_taken"] for r in csv.DictReader(stream, delimiter="|")}
    with (CATALOG / "photo_times.tsv").open("w", encoding="utf8", newline="") as stream:
        out = csv.writer(stream, delimiter="\t", lineterminator="\n")
        out.writerow(["eva", "photographer", "photo_id", "surface_seconds", "lroc_get",
                      "airt_get", "airt_minus_lroc_s"])
        for eva in (1, 2, 3):
            zero = inventory["launchToEvaSeconds"][f"EVA {eva}"]
            for r in json.loads((RAW / f"apollo_15_eva{eva}_images.json").read_bytes()):
                t = zero + r["surface_seconds"]
                stamp = airt.get(r["image_id"], "")
                diff = ""
                if re.fullmatch(r"\d+:\d\d:\d\d", stamp):
                    h, m, s = map(int, stamp.split(":"))
                    diff = 3600*h + 60*m + s - t
                out.writerow([eva, r["photographer"], r["image_id"], r["surface_seconds"],
                              get_time(t), stamp, diff])


def clocks(path, inventory):
    dialogue = defaultdict(list)
    by_time = defaultdict(list)
    for line in path.read_text(encoding="utf8").splitlines():
        stamp, _, text, *_ = line.split("|")
        if not stamp.isdigit():
            continue
        t = int(stamp[:-4])*3600 + int(stamp[-4:-2])*60 + int(stamp[-2:])
        by_time[t].append(words(text))
        if len(words(text)) >= 18:
            dialogue[words(text)].append(t)

    result = []
    for eva, (stop, seconds, phrase) in enumerate(STOPS, 1):
        zero = inventory["launchToEvaSeconds"][f"EVA {eva}"]
        rows = json.loads((RAW / f"apollo_15_eva{eva}_fullTranscript.json").read_bytes())
        offsets = []
        for row in rows:
            matches = dialogue[words(row["message"])]
            if len(matches) == 1:
                offsets.append(matches[0] - row["surface_seconds"] - zero)
        delta = median(offsets)
        close = sum(abs(d - delta) <= 5 for d in offsets)
        times = [r["surface_seconds"] for r in rows if words(phrase) in words(r["message"])]
        event = zero + seconds
        hits = [t for t in range(event-5, event+6)
                if any(words(phrase) in line for line in by_time[t])]
        rover = read_track(eva, "lrv_rover")
        i = next(i for i, f in enumerate(rover) if f["properties"]["surface_seconds"] == seconds)
        parked = i == len(rover)-1 or rover[i]["geometry"] == rover[i+1]["geometry"]
        if (len(offsets) < 100 or close < .9 * len(offsets) or times != [seconds-delta]
                or not parked or len(hits) != 1):
            raise ValueError(f"Review {stop} and EVA {eva} clocks")
        result.append(dict(eva=eva, roverZeroGET=zero, dialogueZeroGET=zero+delta,
                           matchedLines=len(offsets), within5s=close, stop=stop,
                           roverSeconds=seconds, dialogueSeconds=times[0], get=get_time(event),
                           airtDialogueGET=get_time(hits[0])))
    write_json(CATALOG / "clocks.json", result, True)


def crew(inventory):
    origin = inventory["originLonLat"]
    tracks = []
    for eva in (1, 2, 3):
        for who in ("cdr_scott", "lmp_irwin"):
            features = read_track(eva, who)
            route = RAW / f"apollo_15_eva{eva}_{who}_route.geojson"
            if eva == 2 and who == "lmp_irwin":
                # One missing outer closing bracket in each MultiLineString.
                text = route.read_text(encoding="utf8")
                fixed = json.loads(text.replace('"coordinates": [ [', '"coordinates": ['))
                for f in fixed["features"]:
                    g = f["geometry"]
                    g["coordinates"] = [g["coordinates"]]
                if fixed["features"] != features or len(features) != 200:
                    raise ValueError("Revisit MAP-IRWIN, new path or timing data available")
                write_json(CATALOG / "irwin_eva2_path.geojson", fixed)
                continue
            zero = inventory["launchToEvaSeconds"][f"EVA {eva}"]
            for i, f in enumerate(features):
                p = f["properties"]
                geometry = f["geometry"]
                basis = "point"
                if geometry is None:
                    if (who, eva, p["surface_seconds"], p["id"]) != ("cdr_scott", 3, 12536, 1505):
                        raise ValueError("Unexpected missing geometry")
                    paths = {a["properties"]["id"]: a["geometry"]["coordinates"][0]
                             for a in json.loads(route.read_bytes())["features"]}
                    point = paths[1505][0]
                    following = features[i+1]
                    other = following["geometry"]["coordinates"]
                    if (point != paths[1500][-1] or following["properties"]["id"] != 1505
                            or following["properties"]["surface_seconds"] != 12537
                            or np.linalg.norm(local(point, other)) > .1):
                        raise ValueError("Revisit MAP-SCOTT")
                    basis = "derived_route_junction"
                else:
                    point = geometry["coordinates"]
                tracks.append(dict(eva=eva, person=p["person"], get=zero+p["surface_seconds"],
                                   lonLat=point, visible=p["show_position"], basis=basis,
                                   station=p["station"], sourceId=p["id"]))
    write_json(CATALOG / "crew.json", tracks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dialogue", type=Path, default=Path("../AiRT2/public/15/indexes/utteranceData.csv"))
    sources = json.loads(LOCK.read_bytes())
    clocks(parser.parse_args().dialogue, sources)
    crew(sources)
    photo_times(sources)
