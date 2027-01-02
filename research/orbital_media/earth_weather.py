"""Archive Apollo 15 ERA5 total cloud fractions. Run with uv run --with numcodecs."""

import hashlib
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen

import numpy as np
from numcodecs import blosc

from export_app import ARCHIVE, CATALOG, stage

ROOT = "https://storage.googleapis.com/gcp-public-data-arco-era5/ar/full_37-1h-0p25deg-chunk-1.zarr-v3/"
FIRST = 627312  # 1971-07-26 00 UTC in hours since 1900-01-01
DIR = ARCHIVE / "era5"


def fetch(key):
    path = DIR / key.replace("/", "_")
    if path.exists():
        return path.read_bytes()
    for attempt in range(4):
        try:
            with urlopen(ROOT + key, timeout=50) as response:
                data = response.read()
            stage(path, data)
            return data
        except OSError:
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)


def field(i):
    data = fetch(f"total_cloud_cover/{FIRST+i}.0.0")
    grid = np.frombuffer(blosc.decompress(data), "<f4").reshape(721, 1440)
    if not (grid.min() >= -0.001 and grid.max() <= 1.001):
        raise ValueError(f"Invalid cloud fraction at hour {i}")
    # Area samples centred on half-degree cells. Longitude wraps at Greenwich.
    mid = (grid[::2][:-1] + 2 * grid[1::2] + grid[2::2]) / 4
    cells = (mid[:, ::2] + 2 * mid[:, 1::2] + np.roll(mid[:, ::2], -1, axis=1)) / 4
    packed = np.rint(np.roll(cells, 360, axis=1).clip(0, 1) * 255).astype("u1").tobytes()
    return packed, (
        f"{FIRST+i}\t{len(data)}\t{hashlib.sha256(data).hexdigest()}\t"
        f"{hashlib.sha256(packed).hexdigest()}\n"
    )


def main():
    DIR.mkdir(parents=True, exist_ok=True)
    for key in ("time", "latitude", "longitude", "total_cloud_cover"):
        for meta in (".zattrs", ".zarray"):
            fetch(key + "/" + meta)
    hours = np.frombuffer(blosc.decompress(fetch("time/9")), "<i8")
    np.testing.assert_array_equal(hours, np.arange(609354, 677060))
    for axis, values in [
        ("latitude", np.arange(90, -90.25, -0.25)),
        ("longitude", np.arange(0, 360, 0.25)),
    ]:
        axis_data = np.frombuffer(blosc.decompress(fetch(axis + "/0")), "<f4")
        np.testing.assert_array_equal(axis_data, values)
    expected = (CATALOG / "earth_weather.tsv").read_text(encoding="utf8").splitlines()[1:]
    if len(expected) != 312:
        raise ValueError("Missing ERA5 source hashes")
    with ThreadPoolExecutor(5) as pool:
        for i, (packed, record) in enumerate(pool.map(field, range(len(expected)))):
            if record.rstrip() != expected[i]:
                raise ValueError(f"Check archived ERA5 hour {FIRST+i} against manifest")
            stage(DIR / f"{i}.bin", packed)
    print("Checked", len(expected), "hourly grids")


if __name__ == "__main__":
    main()
