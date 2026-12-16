"""Build and check the Apollo 11 and provisional Apollo 17 surface catalogs."""

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import median
import sys

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/airt15"))
from surface import DEG, HEIGHT_STEP, build_layer, coverage, get_time, local, write_json
from surface_audit import words
from surface_check import check_layers
from surface_sources import acquire, sha256

# Layer, terrain, orthophoto, northwest corner, tile counts, span and contrast.
LAYERS = {
    "11": [("detail", "E008N0234", "M150361817_50CM",
            (-2048, -1536), (6, 6), 512, (120, 15))],
    "17": [("valley", "E203N0308", "MOSAIC_120CM",
            (-7680, -3840), (12, 8), 960, (330, 110)),
           ("detail", "2M_E201N0307", "2M_MOSAIC_60CM",
            (-1440, -1920), (9, 11), 240, (330, 110))],
}


def read(path):
    return json.loads(path.read_bytes())


def tsv(path, rows):
    with path.open("w", encoding="utf8", newline="") as f:
        csv.writer(f, delimiter="\t", lineterminator="\n").writerows(rows)


def audit(mission, cat, sources, indexes):
    dialogue = defaultdict(list)
    photos = defaultdict(list)
    for kind in ("utterance", "photo"):
        # Public indexes include legacy single-byte captions. Match ASCII only.
        for line in (indexes / (kind + "Data.csv")).read_bytes().splitlines():
            fields = line.decode("latin1").split("|")
            if not fields[0].isdigit():
                continue
            t = int(fields[0])
            seconds = t // 10000 * 3600 + t // 100 % 100 * 60 + t % 100
            if kind == "photo":
                photos[fields[1]].append(seconds)
            elif len(words(fields[2])) >= 18:
                dialogue[words(fields[2])].append(seconds)

    clocks = []
    rows = [["eva", "photographer", "photo_id", "surface_seconds", "lroc_get",
             "airt_get", "airt_minus_lroc_s", "comparison_id"]]
    for eva, zero in enumerate(sources["launchToEvaSeconds"].values(), 1):
        prefix = f"apollo_{mission}_eva{eva}_"
        transcript, = (cat / "raw").glob(prefix + "full*.json")
        offsets = []
        for line in read(transcript):
            matches = dialogue[words(line["message"])]
            if len(matches) == 1:
                offsets.append(matches[0] - zero - line["surface_seconds"])
        if len(offsets) < 100:
            raise ValueError("Insufficient dialogue matches")
        clocks.append(dict(eva=eva, lrocZeroGET=zero, matchedLines=len(offsets),
                           medianAiRTMinusLrocSeconds=median(offsets),
                           within5sOfSource=sum(abs(d) <= 5 for d in offsets)))
        for frame in read(cat / "raw" / (prefix + "images.json")):
            key = frame["image_id"]
            seconds = frame["surface_seconds"]
            t = seconds + zero
            comparison = key
            if (key, seconds) == ("AS11-40-5966", 8407):
                # The image index repeats 5966. Armstrong's activity names 5966A.
                activity = read(cat / "raw/apollo_11_eva1_cdr_armstrong_point.geojson")
                event, = [f["properties"] for f in activity["features"]
                          if f["properties"]["surface_seconds"] == seconds]
                if event["description"] != "takes AS11-40-5966A":
                    raise ValueError("Review 5966A identification")
                comparison = "AS11-40-5966A"
            times = photos[comparison.removeprefix("AS17-")]
            rows.append([eva, frame["photographer"], key, seconds, get_time(t),
                         ",".join(map(get_time, times)), ",".join(str(v-t) for v in times), comparison])
    tsv(cat / "photo_times.tsv", rows)
    write_json(cat / "clocks.json", clocks, True)


def tracks(cat, sources, east):
    crew, rover, paths = [], [], []
    rows = [["eva", "id", "surface_seconds", "get_seconds", "get", "visible",
             "longitude_e", "latitude_n", "x_m", "z_m"]]
    for name in sources["files"]:
        if not name.endswith("_point.geojson"):
            continue
        data = read(cat / "raw" / name)
        if data["crs"]["properties"]["name"] != "IAU2000:30100":
            raise ValueError(name)
        eva = int(name.split("_")[2][3:])
        zero = sources["launchToEvaSeconds"][f"EVA {eva}"]
        points = []
        person = data["features"][0]["properties"]["person"]
        for feature in data["features"]:
            p = feature["properties"]
            ll = feature["geometry"]["coordinates"]
            x, z = local(ll, sources["originLonLat"], east).round(3).tolist()
            sec, visible = p["surface_seconds"], p["show_position"]
            t = zero + sec
            # Apollo 16 has two identical rover fixes at 1832 s. Keep both source IDs.
            repeated = (name == "apollo_16_eva1_lrv_rover_point.geojson"
                        and sec == 1832 and points and points[-1] == [t, x, z, visible])
            if p["person"] != person or (points and t <= points[-1][0] and not repeated):
                raise ValueError(name)
            points.append([t, x, z, visible])
            if person == "Rover":
                rows.append([eva, p["id"], sec, t, get_time(t), int(visible), *ll, x, z])
            else:
                crew.append(dict(eva=eva, person=person, get=t, surfaceSeconds=sec,
                                 lonLat=ll, visible=visible, basis="source",
                                 station=p["station"], sourceId=p["id"], x=x, z=z))
        track = dict(eva=eva, zeroGET=zero, points=points)
        if person == "Rover":
            rover.append(track)
        else:
            paths.append(dict(track, person=person))
    if rover:
        tsv(cat / "rover.tsv", rows)
    write_json(cat / "crew.json", crew)
    return paths, rover


def preview(cat, out, layer, paths):
    image = Image.open(out / layer["name"] / "overview.jpg").convert("RGB")
    x0, z0 = layer["northWestXZ"]
    scale = 160 / layer["tileMetres"]
    if not paths[0].get("person"):
        colors = ["#ffce40", "#32eaff", "#ff678b"]
    else:
        # Zoom into the full-resolution tile imagery around Eagle.
        mosaic = Image.new("RGB", (2048, 2048))
        for i in range(2):
            for j in range(2):
                with Image.open(out / layer["name"] / f"{3+i}_{2+j}.jpg") as tile:
                    mosaic.paste(tile, (1024*i, 1024*j))
        x0 += 3*512 + 920*0.5
        z0 += 2*512 + 924*0.5
        image = mosaic.crop((920, 924, 1190, 1124)).resize((1080, 800))
        scale = 8
        colors = ["#ffce40", "#32eaff"]
    draw = ImageDraw.Draw(image)
    for path, color in zip(paths, colors, strict=True):
        label = path.get("person", f"EVA {path['eva']}")
        y = 15 + colors.index(color)*32
        draw.text((18, y), label, fill=color, stroke_width=2, stroke_fill="black", font_size=22)
        for _, x, z, visible in path["points"]:
            if visible:
                draw.circle(((x-x0)*scale, (z-z0)*scale), 3, fill=color, outline="black")
    draw.circle((-x0*scale, -z0*scale), 6, fill="white", outline="black", width=2)
    image.save(cat / "traverse.jpg", quality=94)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mission", choices=LAYERS)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--indexes", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    m = args.mission
    cat = ROOT / "MISSION_DATA" / m / "catalog/surface"
    out = args.out or ROOT / ".local" / f"a{m}map/build"
    sources = read(cat / "sources.json")
    acquire(sources, args.offline or args.check, cat / "raw")
    origin = sources["originLonLat"]
    parallel, base = (1, -2500) if m == "11" else (20, -3000)
    projection = dict(raw=cat / "raw", parallel=parallel)
    east = DEG * math.cos(math.radians(parallel))
    if not args.check:
        audit(m, cat, sources, args.indexes or ROOT.parent / "AiRT2/public" / m / "indexes")
        crew, rover = tracks(cat, sources, east)
        layers = []
        prefix = f"NAC_DTM_APOLLO{m}_"
        for name, dem, photo, corner, counts, span, stretch in LAYERS[m]:
            layer = build_layer(out, origin, name, prefix+dem, prefix+photo, corner,
                                counts, span, stretch, base=base, **projection)
            layer["coveredCrewPoints"] = coverage(layer, crew)
            layer["coveredRoverPoints"] = coverage(layer, rover)
            layers.append(layer)
        for key, group in [("coveredCrewPoints", crew), ("coveredRoverPoints", rover)]:
            if layers[0][key] != [len(t["points"]) for t in group]:
                raise ValueError(f"Incomplete {key}")
        meta = dict(credit="NASA/GSFC/Arizona State University, LROC", traverse=sources["page"],
                    originLonLat=origin, metresPerDegreeXZ=[east, -DEG], layers=layers,
                    heightFormat="uint16 little-endian", heightBaseMetres=base,
                    heightScaleMetres=HEIGHT_STEP, provisionalTiming=m == "17",
                    crewTracks=[[t["eva"], t["person"]] for t in crew])
        if rover:
            meta["roverColumns"] = ["getSeconds", "xEastMetres", "zSouthMetres", "visible"]
            write_json(out / "rover.json", rover)
        (out / "crew.json").write_bytes((cat / "crew.json").read_bytes())
        write_json(out / "map.json", meta, True)
        write_json(cat / "map.json", meta, True)
        preview(cat, out, layers[0], rover or crew)

    meta = read(cat / "map.json")
    for name in ("map.json", "crew.json"):
        if (out / name).read_bytes() != (cat / name).read_bytes():
            raise ValueError(name)
    check_layers(out, meta, read(out / "rover.json") if m == "17" else [], **projection)
    files = sorted(p for p in out.rglob("*") if p.is_file())
    if len(files) != 2 + (m == "17") + sum(2+2*l["columns"]*l["rows"] for l in meta["layers"]):
        raise ValueError("Unexpected media inventory")
    manifest = "".join(f"{sha256(p)}  {p.relative_to(out).as_posix()}\n" for p in files)
    lock = cat / "media.sha256"
    if args.check:
        if lock.read_bytes() != manifest.encode():
            raise ValueError("Media differs from catalog")
    else:
        lock.write_bytes(manifest.encode())
    print("Verified", len(files), "files in", out)


if __name__ == "__main__":
    main()
