"""Reconcile the complete Apollo 15 flight inventory with the surface sequences."""
import csv
import json
from collections import defaultdict
from bisect import bisect_right

import numpy as np

from station7 import CAT, ROOT

EVIDENCE = CAT / "spatial_media"
SURFACE = CAT / "surface"
# Shared terrain fit for the Station 7 turn. See placements.md for the
# original track point, the rover constraint and the site comparisons.
PANORAMA = (916, 4519)


def seconds(stamp):
    h, m, s = map(int, stamp.split(":"))
    return 3600*h + 60*m + s


def exposure_position(track, get):
    """Match tracks.ts, interpolating only between visible fixes of one walker."""
    i = bisect_right(track, get, key=lambda row: row["get"])
    if not i or not track[i-1]["visible"] or get > track[-1]["get"]:
        return None
    a = track[i-1]
    xy = np.array(a["lonLat"])
    if i < len(track) and track[i]["visible"]:
        b = track[i]
        xy += (np.array(b["lonLat"])-xy) * ((get-a["get"])/(b["get"]-a["get"]))
    return xy


def table(path, delimiter="\t"):
    with path.open(encoding="utf8") as f:
        return list(csv.DictReader(f, delimiter=delimiter))


def film_brackets(audit):
    """Find neighbouring located exposures on the same physical magazine."""
    rolls = defaultdict(list)
    for r in audit:
        rolls[r["id"][:7]].append(r)
    brackets = {}
    for roll in rolls.values():
        roll.sort(key=lambda r: r["id"])
        previous = None
        pending = []
        for r in roll:
            if not r["xy"]:
                pending.append(r)
                continue
            for p in pending:
                brackets[p["id"]] = [previous["id"] if previous else "", r["id"]]
            pending.clear()
            previous = r
        for p in pending:
            brackets[p["id"]] = [previous["id"] if previous else "", ""]
        for a, b in zip(roll, roll[1:]):
            if a["stamp"] > b["stamp"]:
                raise ValueError(f"Film order reversed at {a['id']} and {b['id']}")
    return brackets


def catalog(indexes):
    raw = (SURFACE / "crew.json").read_bytes()
    if raw != (indexes / "surfaceCrew.json").read_bytes():
        raise ValueError("Recheck the AiRT2 crew edition")
    tracks = defaultdict(list)
    for row in json.loads(raw):
        tracks[row["eva"], row["person"]].append(row)
    for row in table(SURFACE / "rover.tsv"):
        tracks[int(row["eva"]), "rover"].append(dict(
            get=int(row["get_seconds"]), visible=row["visible"] == "1",
            lonLat=[float(row[k]) for k in ("longitude_e", "latitude_n")]))
    projection = json.loads((SURFACE / "map.json").read_bytes())
    with (indexes / "photoData.csv").open(encoding="utf8") as f:
        web = {r[1]: r[0] for r in csv.reader(f, delimiter="|") if len(r) > 1}
    master = table(CAT.parent / "A15_photos.csv", "|")
    ids = [r["photo_id"] for r in master]
    assert sorted(ids) == sorted(r["photo_id"] for r in table(CAT / "flight_photos.tsv") if r["kind"] == "flight")
    groups = table(EVIDENCE / "assignments.tsv")
    events = defaultdict(list)
    for r in table(SURFACE / "photo_times.tsv"):
        events[r["photo_id"]].append(r)
    placements, review, audit = [], [], []
    for r in master:
        photo = r["photo_id"]
        magazine, number = photo.split("-")[1:]
        stamp = r["GET_taken"]
        matches = [a for a in groups if a["first"] <= number <= a["last"]]
        if not matches:
            if photo in events or ("104:42:29" <= stamp < "171:37:23" and magazine not in ("96", "97", "99")):
                raise ValueError("Unreviewed surface candidate " + photo)
            if magazine == "84" and number in ("11350", "11351", "11352"):
                review.append([photo, r["GET_taken"], web.get(photo, ""), "post-rendezvous orbit", "", "", "", ""])
            continue
        a, = matches
        eva, person, mount = int(a["eva"]), a["person"], a["mount"]
        get = seconds(stamp)
        display = web.get(photo, "")
        if display != stamp.replace(":", ""):
            raise ValueError("Unreviewed Photography mismatch " + photo)
        # The three LM sequences have observed sides of Falcon. A track
        # transition through another side during one sweep is not a camera fix.
        anchor = get
        if "AS15-85-11422" <= photo <= "AS15-85-11438":
            # Irwin point 569 marks the pan site. The next fix is his
            # return to the boulder, not motion during the sweep.
            anchor = seconds("122:38:47")
        if magazine == "87":
            for lo, hi, fix in [(11781,11804,"147:20:50"), (11805,11821,"147:24:53"),
                                (11822,11840,"147:27:05")]:
                if lo <= int(number) <= hi:
                    anchor = seconds(fix)
        if magazine == "88":
            # Sample the flag pose and the three trench sides at the corresponding
            # route fixes. The animations interpolate between these stops early.
            for lo, hi, fix in [(11864,11866,"163:59:15"), (11872,11873,"164:21:50"),
                                (11874,11875,"164:22:17"), (11876,11877,"164:23:00"),
                                (11878,11881,"164:23:13")]:
                if lo <= int(number) <= hi:
                    anchor = seconds(fix)
        roles = {e["photographer"] for e in events[photo] if int(e["eva"]) == eva}
        if roles and ("CDR" if person == "Scott" else "LMP") not in roles:
            raise ValueError("Check camera handover " + photo)
        where = []
        if mount in ("window", "hatch"):
            where = [0., 0.]
        elif "AS15-82-11047" <= photo <= "AS15-82-11064":
            where = json.loads((EVIDENCE / "rover_fix.json").read_bytes())["xy"]
            mount = "wheelbase"
        elif "AS15-90-12201" <= photo <= "AS15-90-12222":
            where = list(PANORAMA)
            mount = "panorama"
        elif mount == "disputed":
            review.append([photo, stamp, display, "Falcon, traverse or Station 8",
                           r["earliest_GET"], r["latest_GET"]])
        else:
            track = tracks[eva, "rover" if mount == "rover" else person]
            xy = exposure_position(track, anchor)
            if xy is None:
                raise ValueError("No position for " + photo)
            where = ((xy-projection["originLonLat"])*projection["metresPerDegreeXZ"]).round(3).tolist()
        audit.append(dict(id=photo, eva=eva, person=person, mount=mount, lens=int(a["lens_mm"]),
                          stamp=stamp, app=display, events=len(events[photo]), xy=where))
        if where:
            entry = dict(id=photo, eva=eva, get=get, person=person, mount=mount,
                         x=where[0], z=where[1])
            if anchor != get:
                entry["positionGet"] = anchor
            if mount in ("hatch", "window"):
                entry["height"] = 7 if mount == "hatch" else 5
            placements.append(entry)
    brackets = film_brackets(audit)
    for row in review:
        if row[0] in brackets:
            row.extend(brackets[row[0]])
    return sorted(placements, key=lambda p: (p["get"], p["id"])), review, audit


if __name__ == "__main__":
    rows, review, audit = catalog(ROOT.parent / "AiRT2/public/15/indexes")
    print(len(rows), len(review), len(audit))
