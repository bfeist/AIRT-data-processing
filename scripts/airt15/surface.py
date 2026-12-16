"""Build north-up lunar terrain, orthophotos and GET tracks for the Apollo 15 map."""

import argparse
import json
import math
import re
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates

from surface_sources import CATALOG, LOCK, RAW, acquire

STAGE = Path("N:/Projects/Apollo/media.apolloinrealtime.org/A15/surface")
DEG = math.pi * 1737400 / 180
EAST = DEG * math.cos(math.radians(26))
HEIGHT_BASE = -2500
HEIGHT_STEP = 0.05


def local(lonlat, origin, east=EAST):
    return (np.asarray(lonlat) - origin) * [east, -DEG]


def write_json(path, data, pretty=False):
    body = json.dumps(data, indent=2 if pretty else None, allow_nan=False,
                      separators=None if pretty else (",", ":"))
    path.write_text(body + "\n", encoding="utf8", newline="\n")


class Raster:
    """Only the pinned PDS3 equirectangular, single-band LROC products."""

    def __init__(self, name, origin, *, raw=RAW, parallel=26):
        self.name = name
        path = raw / name
        with path.open("rb") as stream:
            header = stream.read(5600).decode("ascii", errors="ignore")
        labels = dict(re.findall(r"(?m)^\s*([\w^]+)\s*=\s*(\S+)", header))
        if (labels["MAP_PROJECTION_TYPE"] != "EQUIRECTANGULAR"
                or labels["POSITIVE_LONGITUDE_DIRECTION"] != "EAST"
                or float(labels["CENTER_LATITUDE"]) != parallel
                or float(labels["A_AXIS_RADIUS"]) != 1737.4
                or labels["BANDS"] != "1"):
            raise ValueError(f"Unexpected projection or band count in {name}")
        dtype = {("PC_REAL", "32"): "<f4", ("LSB_INTEGER", "16"): "<i2",
                 ("LSB_UNSIGNED_INTEGER", "16"): "<u2"}[
            labels["SAMPLE_TYPE"], labels["SAMPLE_BITS"]
        ]
        shape = int(labels["LINES"]), int(labels["LINE_SAMPLES"])
        stride = int(labels["RECORD_BYTES"])
        offset = (int(labels["^IMAGE"]) - 1) * stride
        if shape[1] * np.dtype(dtype).itemsize != stride or path.stat().st_size != offset + stride * shape[0]:
            raise ValueError(f"Unexpected raster layout in {name}")
        self.pixels = np.memmap(path, dtype, "r", offset, shape)
        self.step = round(float(labels["MAP_SCALE"]), 6)
        # The PDS projection offsets refer to the first pixel's center.
        east = DEG * math.cos(math.radians(parallel))
        self.lm = local(origin, [float(labels["CENTER_LONGITUDE"]), 0], east) / self.step + [
            float(labels["SAMPLE_PROJECTION_OFFSET"]), float(labels["LINE_PROJECTION_OFFSET"])
        ]

    def window(self, col, row, width, height):
        data = self.pixels[row:row + height, col:col + width]
        if (col < 0 or row < 0 or data.shape != (height, width)
                or not np.isfinite(data).all() or np.abs(data).max() > 1e10
                or (data.dtype.kind == "i" and (data.min() <= -32752 or data.max() >= 32766))
                or (data.dtype.kind == "u" and (data.min() < 10 or data.max() >= 65534))):
            raise ValueError(f"Missing data in {self.name} at {col}, {row}")
        return data

    def photo(self, x, z, size, stretch):
        # Texture samples lie half a texel inside the boundary vertices.
        col, row = self.lm + np.array([x, z]) / self.step + 0.5
        block = self.window(math.floor(col), math.floor(row), size + 1, size + 1)
        grid = np.indices((size, size), dtype=np.float32)
        grid[0] += row % 1
        grid[1] += col % 1
        samples = map_coordinates(block, grid, order=1, output=np.float32)
        center, scale = stretch
        gray = 124 + 58 * np.arcsinh((samples - center) / scale)
        return Image.fromarray(gray.clip(0, 255).astype("uint8"))


def heights(metres, base=HEIGHT_BASE):
    codes = np.rint((metres.astype(float) - base) / HEIGHT_STEP)
    if not np.all((codes >= 0) & (codes <= 65535)):
        raise ValueError("Height out of range")
    return codes.astype("<u2")


def build_layer(out, origin, name, dem, photo, corner, counts, span, stretch,
                *, base=HEIGHT_BASE, **projection):
    terrain = Raster(dem + ".IMG", origin, **projection)
    texture = Raster(photo + ".IMG", origin, **projection)
    cols, rows = counts
    n = round(span / terrain.step)
    size = round(span / texture.step)
    if n % 4 or not math.isclose(n * terrain.step, span) or not math.isclose(size * texture.step, span):
        raise ValueError("Tile dimensions must align with both rasters")
    start = np.rint(terrain.lm + np.array(corner) / terrain.step).astype(int)
    x0, z0 = (start - terrain.lm) * terrain.step
    grid = terrain.window(*start, cols * n + 1, rows * n + 1)
    codes = heights(grid, base)
    folder = out / name
    folder.mkdir(parents=True, exist_ok=True)
    overview = Image.new("L", (cols * 160, rows * 160))
    for r in range(rows):
        for c in range(cols):
            stem = folder / f"{c}_{r}"
            tile = codes[r*n:r*n+n+1, c*n:c*n+n+1]
            stem.with_suffix(".u16").write_bytes(tile.tobytes())
            image = texture.photo(x0 + c * span, z0 + r * span, size, stretch)
            image.save(stem.with_suffix(".jpg"), quality=92)
            overview.paste(image.resize((160, 160), Image.Resampling.LANCZOS), (160*c, 160*r))
    overview.save(folder / "overview.jpg", quality=93)
    (folder / "overview.u16").write_bytes(codes[::4, ::4].tobytes())
    return {
        "name": name, "dem": terrain.name, "ortho": texture.name,
        "northWestXZ": [round(float(x0), 6), round(float(z0), 6)], "columns": cols, "rows": rows,
        "tileMetres": span, "heightSide": n+1, "heightStepMetres": terrain.step,
        "textureSide": size, "textureStepMetres": texture.step,
        "overviewHeightSize": [cols*n//4+1, rows*n//4+1],
        "overviewTextureSize": list(overview.size),
        "elevationRangeMetres": [float(grid.min()), float(grid.max())],
    }


def get_time(t):
    return f"{t//3600:03d}:{t//60%60:02d}:{t%60:02d}"


def read_track(eva, who):
    data = json.loads((RAW / f"apollo_15_eva{eva}_{who}_point.geojson").read_bytes())
    if data["crs"]["properties"]["name"] != "IAU2000:30100":
        raise ValueError("Expected lunar geographic coordinates")
    return data["features"]


def rover_tracks(inventory):
    tracks = []
    lines = ["eva\tid\tsurface_seconds\tget_seconds\tget\tvisible\tlongitude_e\tlatitude_n\tx_m\tz_m"]
    for eva in (1, 2, 3):
        base = inventory["launchToEvaSeconds"][f"EVA {eva}"]
        points = []
        for f in read_track(eva, "lrv_rover"):
            p = f["properties"]
            lon, lat = f["geometry"]["coordinates"]
            x, z = local([lon, lat], inventory["originLonLat"]).round(3)
            sec = p["surface_seconds"]
            t = base + sec
            if points and t <= points[-1][0]:
                raise ValueError(f"Non-increasing rover clock on EVA {eva}")
            visible = p["show_position"]
            points.append([t, float(x), float(z), visible])
            lines.append("\t".join(map(str, [eva, p["id"], sec, t, get_time(t),
                                           int(visible), lon, lat, x, z])))
        tracks.append({"eva": eva, "zeroGET": base, "points": points})
    (CATALOG / "rover.tsv").write_text("\n".join(lines) + "\n", encoding="utf8", newline="\n")
    return tracks


def coverage(layer, tracks):
    x0, z0 = layer["northWestXZ"]
    width = layer["columns"] * layer["tileMetres"]
    height = layer["rows"] * layer["tileMetres"]
    return [sum(x0 <= x <= x0+width and z0 <= z <= z0+height
                for _, x, z, _ in track["points"]) for track in tracks]


def build(out, inventory):
    origin = inventory["originLonLat"]
    tracks = rover_tracks(inventory)
    layers = [
        build_layer(out, origin, "valley", "NAC_DTM_APOLLO15_2_E260N0036",
                    "NAC_DTM_APOLLO15_2_M1121209902_120CM",
                    (-7450, -3300), (12, 12), 960, (2600, 500)),
        build_layer(out, origin, "detail", "NAC_DTM_APOLLO15_E261N0036",
                    "NAC_DTM_APOLLO15_M111571816_50CM",
                    (-2560, -1024), (7, 14), 512, (345, 54)),
    ]
    for layer in layers:
        layer["coveredRoverPoints"] = coverage(layer, tracks)
    if layers[0]["coveredRoverPoints"] != [1363, 2290, 1445]:
        raise ValueError("Incomplete valley coverage")
    write_json(out / "rover.json", tracks)
    metadata = {
        "credit": "NASA/GSFC/Arizona State University, LROC",
        "traverse": inventory["page"], "originLonLat": origin,
        "metresPerDegreeXZ": [EAST, -DEG], "heightFormat": "uint16 little-endian",
        "heightBaseMetres": HEIGHT_BASE, "heightScaleMetres": HEIGHT_STEP,
        "roverColumns": ["getSeconds", "xEastMetres", "zSouthMetres", "visible"],
        "layers": layers,
    }
    write_json(out / "map.json", metadata, True)
    write_json(CATALOG / "map.json", metadata, True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=STAGE)
    args = parser.parse_args()
    sources = json.loads(LOCK.read_bytes())
    acquire(sources, offline=True)
    build(args.out, sources)
    print("Built", args.out)
