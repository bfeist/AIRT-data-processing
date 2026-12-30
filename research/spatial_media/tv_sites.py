"""A15 TV pivots in the same east/south metre frame as surfacePhotos.json."""

import csv
import itertools
from concurrent.futures import ThreadPoolExecutor

from sky_survey import profile_at
from tv_scan import CAT

# Start of stationary LROC holds. The end of a TV session is the last
# available frame there, which may precede departure by several minutes.
HOLDS = {
    434253: "Falcon",
    439846: "Station 1",
    441327: "Station 2",
    447964: "ALSEP",
    518036: "Station 6",
    523593: "Station 7",
    530490: "Station 8",
    588002: "Falcon",
    590784: "Station 8",
    594119: "Station 9",
    595166: "Station 9A",
    598598: "Station 10",
    600279: "Falcon",
}


def positions():
    with (CAT / "surface/rover.tsv").open() as file:
        rows = list(csv.DictReader(file, delimiter="\t"))
    # Early camera moves are independent of the rover. See tv.md.
    result = [
        (431570, 432404, "Falcon ladder", -3.5, -2.0),
        (432678, 434418, "Tripod", -8.6, -2.6),
        (434426, 435300, "Tripod", -8.5, -2.4),
    ]
    for a, b in itertools.pairwise(rows):
        t = int(a["get_seconds"])
        if t in HOLDS:
            x, z = float(a["x_m"]), float(a["z_m"])
            assert x == float(b["x_m"]) and z == float(b["z_m"])
            result.append((max(435939 - 1, t), int(b["get_seconds"]), HOLDS[t], x, z))
    result.append((534879, 537189, "Falcon", -4.391, -7.938))
    return sorted(result)


if __name__ == "__main__":
    with ThreadPoolExecutor(3) as pool:
        for row, sky in zip(
            positions(), pool.map(profile_at, [(x, z, 1.6) for *_, x, z in positions()])
        ):
            print(row, sky.min(), sky.max())
