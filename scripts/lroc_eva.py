"""Fetch pinned LROC EVA sources and build timed catalogs without terrain or AiRT indexes."""

import argparse
import math
from collections import Counter

from surface_catalog import ROOT, DEG, acquire, get_time, read, tracks, tsv


def build(mission, offline):
    cat = ROOT / "MISSION_DATA" / mission / "catalog/surface"
    sources = read(cat / "sources.json")
    raw = cat / "raw"
    acquire(sources, offline, raw)
    # A12 and A14 use west-negative GeoJSON but 0..360 site metadata.
    lon, lat = sources["originLonLat"]
    if lon > 180:
        sources["originLonLat"] = [lon - 360, lat]
    paths, rover = tracks(cat, sources, DEG * math.cos(math.radians(lat)))
    images = []
    lines = routes = 0
    for name in sources["files"]:
        if name.endswith("_route.geojson"):
            routes += len(read(raw / name)["features"])
        elif name.endswith(".json"):
            eva = int(name.split("_")[2][3:])
            zero = sources["launchToEvaSeconds"][f"EVA {eva}"]
            for item in read(raw / name):
                sec = item["surface_seconds"]
                if name.endswith("_images.json"):
                    images.append([eva, item["photographer"], item["image_id"], sec,
                                   get_time(zero + sec), item["orig_line_nbr"]])
                else:
                    lines += 1
    counts = Counter(row[2] for row in images)
    tsv(cat / "photo_times.tsv",
        [["eva", "photographer", "photo_id", "surface_seconds", "lroc_get",
          "orig_line_nbr", "records_for_id"]] + [row + [counts[row[2]]] for row in images])
    print(mission, len(read(cat / "crew.json")), "crew fixes,",
          sum(len(r["points"]) for r in rover), "rover fixes,",
          routes, "route features,", lines, "transcript entries,",
          len(images), "photo records,", len(counts), "distinct IDs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mission", choices=["12", "14", "16"])
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    build(args.mission, args.offline)
