"""Read back every staged tile and test it against the source terrain and rover."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from surface import CATALOG, LOCK, STAGE, Raster, coverage, heights, local, read_track
from surface_sources import acquire, sha256


def check_jpeg(path, size):
    with Image.open(path) as im:
        im.load()
        if im.size != tuple(size) or im.format != "JPEG" or im.mode != "L":
            raise ValueError(f"Unexpected texture {path}")


def check_layers(out, meta, tracks, **projection):
    origin = meta["originLonLat"]
    for layer in meta["layers"]:
        folder = out / layer["name"]
        n = layer["heightSide"] - 1
        dem = Raster(layer["dem"], origin, **projection)
        xz = np.array(layer["northWestXZ"])
        start = np.rint(dem.lm + xz / dem.step).astype(int)
        grid = heights(dem.window(*start, n*layer["columns"]+1, n*layer["rows"]+1), meta["heightBaseMetres"])
        # Both sides of each shared edge must match the same original posts.
        for r in range(layer["rows"]):
            for c in range(layer["columns"]):
                path = folder / f"{c}_{r}.u16"
                if path.read_bytes() != grid[r*n:r*n+n+1, c*n:c*n+n+1].tobytes():
                    raise ValueError(f"Unexpected height data in {path}")
                check_jpeg(path.with_suffix(".jpg"), [layer["textureSide"]]*2)
        if (folder / "overview.u16").read_bytes() != grid[::4, ::4].tobytes():
            raise ValueError(f"Bad overview in {folder}")
        check_jpeg(folder / "overview.jpg", layer["overviewTextureSize"])
        if tracks and coverage(layer, tracks) != layer["coveredRoverPoints"]:
            raise ValueError(f"Wrong coverage in {folder}")
        print(layer["name"], layer["rows"]*layer["columns"], "tiles", coverage(layer, tracks))


def check(out):
    sources = json.loads(LOCK.read_bytes())
    acquire(sources, offline=True)
    if (out / "map.json").read_bytes() != (CATALOG / "map.json").read_bytes():
        raise ValueError("Staged metadata differs from catalog")
    meta = json.loads((out / "map.json").read_bytes())
    origin = meta["originLonLat"]
    tracks = json.loads((out / "rover.json").read_bytes())
    if [t["eva"] for t in tracks] != [1, 2, 3]:
        raise ValueError("Expected all three EVAs")
    for t in tracks:
        eva = t["eva"]
        zero = sources["launchToEvaSeconds"][f"EVA {eva}"]
        for row, f in zip(t["points"], read_track(eva, "lrv_rover"), strict=True):
            x, z = local(f["geometry"]["coordinates"], origin).round(3)
            p = f["properties"]
            if row != [p["surface_seconds"]+zero, x, z, p["show_position"]]:
                raise ValueError(f"Bad rover point {row}")

    check_layers(out, meta, tracks)

    files = sorted(p for p in out.rglob("*") if p.is_file())
    if len(files) != 490:
        raise ValueError(f"Unexpected inventory of {len(files)} files")
    return "".join(f"{sha256(p)}  {p.relative_to(out).as_posix()}\n" for p in files)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=STAGE)
    parser.add_argument("--record", action="store_true", help="Record a reviewed new build")
    args = parser.parse_args()
    digests = check(args.out)
    record = CATALOG / "media.sha256"
    if args.record:
        record.write_text(digests, encoding="utf8", newline="\n")
    elif record.read_bytes() != digests.encode():
        raise ValueError("Media differs from catalog")
    print("Verified 490 files")
