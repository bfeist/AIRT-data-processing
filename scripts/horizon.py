"""Compare curved lunar skylines with nested SLDEM2015 height grids, offline."""

import argparse
import csv
import gzip
import json
import math
from pathlib import Path
import sys

import numpy as np
from scipy.ndimage import map_coordinates

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/airt15"))
from surface import DEG, Raster, local, write_json
from surface_sources import acquire, sha256

CACHE = ROOT / ".local/horizon"
R = 1737400.
PPD = 512
AZIMUTH = np.arange(0, 360, 0.25)
# Radial spacing is independent of the elevation grid. Sample the foreground
# closely enough that small craters near the observer can occlude distant peaks.
RANGES = np.r_[np.arange(1, 500, 1), np.arange(500, 8000, 5),
               np.arange(8000, 96001, 30)]


def read(path):
    return json.loads(path.read_bytes())


def destination(observer, azimuth, distance):
    """Direct spherical geodesic. Azimuth clockwise from north, distances in m."""
    lon, lat = np.radians(observer)
    a, d = np.radians(azimuth), distance / R
    phi = np.arcsin(np.sin(lat)*np.cos(d) + np.cos(lat)*np.sin(d)*np.cos(a))
    lam = lon + np.arctan2(np.sin(a)*np.sin(d)*np.cos(lat),
                           np.cos(d) - np.sin(lat)*np.sin(phi))
    return np.degrees(lam), np.degrees(phi)


def elevation_angle(terrain, eye, distance):
    d = distance / R
    return np.degrees(np.arctan2((R+terrain)*np.cos(d) - (R+eye),
                                  (R+terrain)*np.sin(d)))


def pixel(lon, lat):
    # Signed row numbers continue north of the equator. The two images
    # meet between the last northern and first southern pixel centers.
    return lon*PPD - .5, -lat*PPD - .5


def region(origin, raw, column_shift=0, row_shift=0, size=2120):
    cx, cy = np.rint(pixel(*origin)).astype(int)
    cx += column_shift
    cy += row_shift
    grid = np.full((2*size+1, 2*size+1), np.nan, dtype=np.float32)
    for tile, top in [("00N_30N", -15360), ("30S_00S", 0)]:
        lo = max(top, cy-size)
        hi = min(top+15360, cy+size+1)
        if hi <= lo:
            continue
        # Negative columns west of the prime meridian belong to 315-360 E.
        for band, left in [("315_360", -23040), ("000_045", 0)]:
            start = max(left, cx-size)
            stop = min(left+23040, cx+size+1)
            if stop <= start:
                continue
            path = raw / f"SLDEM2015_512_{tile}_{band}_FLOAT.IMG"
            img = np.memmap(path, "<f4", "r", shape=(15360, 23040))
            grid[lo-cy+size:hi-cy+size, start-cx+size:stop-cx+size] = (
                img[lo-top:hi-top, start-left:stop-left])
    if not np.isfinite(grid).all() or np.max(np.abs(grid)) > 12:
        raise ValueError("Unexpected SLDEM elevation")
    return grid*1000, cx, cy


def sample(grid, x, y):
    return map_coordinates(grid, [y, x], order=1, output=np.float64, cval=np.nan)


def pack(grid, half, stride, out, inner_half=None):
    """Concentric square grids, omit redundant interiors but keep a seam collar."""
    center = len(grid)//2
    encoded, levels = [], []
    regular_half = half
    previous = 0
    for step in (stride, 2*stride, 4*stride, 8*stride, 16*stride):
        half = inner_half if step == stride and inner_half else regular_half
        width = half * step
        codes = np.rint(grid[center-width:center+width+1:step,
                             center-width:center+width+1:step]*2).astype("<i2")
        y, x = np.ogrid[-half:half+1, -half:half+1]
        inner = max(0, previous//2-2)
        previous = half
        keep = np.maximum(abs(x), abs(y)) >= inner
        encoded.append(codes[keep].tobytes())
        levels.append(dict(step=step, half=half, inner=inner, count=int(keep.sum())))
    out.write_bytes(gzip.compress(b"".join(encoded), compresslevel=6, mtime=0))
    # Evaluate the exact decoded payload, including quantization and seam collars.
    data = np.frombuffer(gzip.decompress(out.read_bytes()), "<i2")
    result = []
    for level in levels:
        half = level["half"]
        y, x = np.ogrid[-half:half+1, -half:half+1]
        a = np.full((2*half+1, 2*half+1), np.nan, dtype=np.float32)
        mask = np.maximum(abs(x), abs(y)) >= level["inner"]
        a[mask] = data[:level["count"]] * .5
        data = data[level["count"]:]
        result.append((level["step"], a))
    if len(data):
        raise ValueError("Trailing height data")
    return result, dict(file=out.name, sha256=sha256(out), bytes=out.stat().st_size,
                        vertices=sum(l["count"] for l in levels), levels=levels)


def reduced(levels, x, y):
    radius = np.maximum(abs(x), abs(y))
    result = np.full_like(radius, np.nan)
    for step, grid in levels:
        half = len(grid)//2
        use = (radius <= half*step) & np.isnan(result)
        result[use] = sample(grid, x[use]/step+half, y[use]/step+half)
    if not np.isfinite(result).all():
        raise ValueError("Incomplete regional coverage")
    return result


class Site:
    def __init__(self, mission):
        self.mission = mission
        self.cat = ROOT / "MISSION_DATA" / mission / "catalog/horizon"
        surface = self.cat.parent / "surface"
        self.out = CACHE / mission
        self.out.mkdir(parents=True, exist_ok=True)
        if mission == "16":
            self.origin = [15.5011, -8.9734]
            parallel = -9
            raw = self.cat / "raw"
            name = "NAC_DTM_APOLLO16_E091S0155.IMG"
            self.nw = np.array([-6000., -6000.])
            self.se = -self.nw
            files = sorted(raw.glob("*point.geojson"))
            route = np.array([f["geometry"]["coordinates"] for path in files
                              for f in read(path)["features"]])
            if len(route) != 4478:
                raise ValueError("Unexpected Apollo 16 traverse")
        else:
            meta = read(surface / "map.json")
            self.origin = meta["originLonLat"]
            parallel = {"11": 1, "15": 26, "17": 20}[mission]
            raw = surface / "raw"
            layer = meta["layers"][0]
            name = layer["dem"]
            self.nw = np.array(layer["northWestXZ"])
            self.se = self.nw + layer["tileMetres"] * np.array([layer["columns"], layer["rows"]])
            if mission == "11":
                route = np.array([p["lonLat"] for p in read(surface / "crew.json")])
            else:
                with (surface / "rover.tsv").open() as f:
                    route = np.array([[float(p["longitude_e"]), float(p["latitude_n"])]
                                      for p in csv.DictReader(f, delimiter="\t")])
            if sha256(raw / name) != read(surface / "sources.json")["files"][name]["sha256"]:
                raise ValueError(name)
        self.dem = Raster(name, self.origin, raw=raw, parallel=parallel)
        self.east = DEG*math.cos(math.radians(parallel))
        xy = local(route, self.origin, self.east)
        if not ((xy >= self.nw) & (xy <= self.se)).all():
            raise ValueError("Traverse outside foreground")
        self.views = {"LM": self.origin}
        for i, label in enumerate(("east", "south")):
            self.views[label] = route[np.argmax(xy[:, i])].tolist()
            self.views[("west", "north")[i]] = route[np.argmin(xy[:, i])].tolist()
        # Armstrong's northernmost point is also the westernmost.
        if self.views["north"] == self.views["west"]:
            del self.views["west"]
        # Keep both long traverses inside the finest grid. At Hadley a
        # 1920-post radius covers all rays without crossing 30 degrees north.
        shift = (self.nw+self.se)*.5*PPD / [self.east, DEG]
        dx = round(shift[0]) if mission in ("15", "17") else 0
        dy = round(shift[1]) if mission == "15" else 0
        half_width = 120 if mission == "15" else 128
        self.grid, self.cx, self.cy = region(
            self.origin, CACHE / "raw", dx, dy, size=1940 if mission == "15" else 2120)
        self.center = len(self.grid)//2
        self.original = self.grid.copy()
        self.screen()
        self.bias, self.scatter = self.register()
        self.models = {}
        self.payloads = {}
        for label, half, stride in [("fine", half_width, 1), ("small", half_width//2, 2)]:
            self.models[label], self.payloads[label] = pack(
                self.grid, half, stride, self.out / (label+".i16.gz"),
                inner_half=192 if mission in ("15", "17") and label == "fine" else None)

    def near(self, lon, lat):
        x = (lon-self.origin[0])*self.east
        z = (self.origin[1]-lat)*DEG
        edge = np.minimum(np.minimum(x-self.nw[0], self.se[0]-x),
                          np.minimum(z-self.nw[1], self.se[1]-z))
        h = sample(self.dem.pixels, x/self.dem.step+self.dem.lm[0],
                   z/self.dem.step+self.dem.lm[1])
        if np.any((edge >= 0) & (~np.isfinite(h) | (abs(h) > 10000))):
            raise ValueError("Missing local terrain")
        return h, edge

    def screen(self):
        # Only screen single-pixel extrema. Retain the original for a second
        # skyline calculation and report every provisional substitution.
        from scipy.ndimage import maximum_filter, minimum_filter
        neighbors = np.ones((3, 3), bool)
        neighbors[1, 1] = False
        a = self.grid
        flagged = ((a > maximum_filter(a, footprint=neighbors)+60)
                   | (a < minimum_filter(a, footprint=neighbors)-60))
        y, x = np.where(flagged)
        x, y = x.astype(int), y.astype(int)
        dx, dy = np.where(neighbors)
        estimate = np.median(a[y[:, None]+dy-1, x[:, None]+dx-1], axis=1)
        lon = (self.cx+x-self.center+.5)/PPD
        lat = -(self.cy+y-self.center+.5)/PPD
        h, _ = self.near(lon, lat)
        with (self.cat / "spikes.tsv").open("w", newline="", encoding="utf8") as f:
            writer = csv.writer(f, delimiter="\t", lineterminator="\n")
            writer.writerow(["lon", "lat", "source_m", "median_m", "nac_m"])
            for i, value in enumerate(estimate):
                writer.writerow([lon[i], lat[i], a[y[i], x[i]], value,
                                 round(h[i], 2) if abs(h[i]) < 10000 else ""])
        a[y, x] = estimate

    def register(self):
        # Estimate one vertical bias on overlapping pixel centers, without
        # attempting to correct lateral registration or alter the source DEM.
        y, x = np.mgrid[-160:161, -160:161]
        h, edge = self.near((self.cx+x+.5)/PPD, -(self.cy+y+.5)/PPD)
        use = edge >= 100
        residual = (h-self.grid[self.center+y, self.center+x])[use]
        bias = np.median(residual)
        return float(bias), float(np.median(abs(residual-bias)))

    def profiles(self, observer):
        ground = self.near(*np.array(observer)[:, None])[0].item()
        chunks = {eye: [] for eye in (1.6, 32)}
        # A southwest ridge at Hadley continues past 96 km. Trace to the
        # edge of the available mesh in every bearing there.
        ranges = np.r_[RANGES, np.arange(RANGES[-1]+30, 185000, 30)] if self.mission == "15" else RANGES
        for az in np.array_split(AZIMUTH, 30):
            lon, lat = destination(observer, az[:, None], ranges)
            x, y = pixel(lon, lat)
            x -= self.cx
            y -= self.cy
            valid = np.maximum(abs(x), abs(y)) <= self.payloads["fine"]["levels"][-1]["half"]*16
            if not valid[:, :len(RANGES)].all():
                raise ValueError("Incomplete 96 km sightline")
            # Clip each extended ray at the square perimeter. Keep invalid
            # points out of interpolation and the subsequent angle maxima.
            x[~valid] = y[~valid] = 0
            h, edge = self.near(lon, lat)
            native = sample(self.grid, x+self.center, y+self.center)
            if not np.isfinite(native).all():
                raise ValueError("Regional sample outside source")
            # Hand over within 100 m of the foreground boundary.
            weight = np.clip(edge/100, 0, 1)
            near = np.where(edge >= 0, h, 0)
            models = [native] + [reduced(levels, x, y) for levels in self.models.values()]
            models.append(sample(self.original, x+self.center, y+self.center))
            blended = [near*weight + (far+self.bias)*(1-weight) for far in models]
            for eye, parts in chunks.items():
                angles = [elevation_angle(a, ground+eye, ranges) for a in blended]
                for angle in angles:
                    angle[~valid] = -np.inf
                native_angle = angles[0]
                index = native_angle.argmax(axis=1)
                clipped = elevation_angle(np.where(edge >= 0, h, -1e6), ground+eye, ranges)
                parts.append(np.column_stack([az, clipped.max(axis=1),
                                              *[a.max(axis=1) for a in angles],
                                              ranges[index], native_angle[:, ranges <= 30000].max(axis=1)]))
        return {eye: np.vstack(parts) for eye, parts in chunks.items()}

    def run(self):
        stats = []
        with (self.cat / "profiles.tsv").open("w", newline="", encoding="utf8") as f:
            f.write("view\teye_m\taz_deg\tlocal_deg\tregional_deg\tfine_deg\tsmall_deg\tunscreened_deg\tpeak_m\tlimit30_deg\n")
            for name, observer in self.views.items():
                print(self.mission, name, flush=True)
                for eye, rows in self.profiles(observer).items():
                    np.savetxt(f, rows, fmt=f"{name}\t{eye}\t%.2f\t%.5f\t%.5f\t%.5f\t%.5f\t%.5f\t%d\t%.5f")
                    _, near, ref, fine, small, original, distance, limit = rows.T
                    delta = ref-near
                    record = dict(view=name, eye=eye, maxScreeningChangeDeg=round(float(abs(ref-original).max()), 4), maxPeakKm=distance.max()/1000,
                                  raisedOverPointOnePct=round(100*np.mean(delta > .1), 2),
                                  maxRiseDeg=round(float(delta.max()), 4),
                                  beyond30GainDeg=round(float((ref-limit).max()), 4))
                    for key, curve in [("fine", fine), ("small", small)]:
                        record[key+"AbsDegP95Max"] = np.percentile(abs(curve-ref), [95, 100]).round(5).tolist()
                    stats.append(record)
        write_json(self.cat / "results.json", dict(
            origin=self.origin, dem=self.dem.name, northWest=self.nw.tolist(), southEast=self.se.tolist(),
            views=self.views, centerPixel=[int(self.cx), int(self.cy)],
            biasMetres=self.bias, medianAbsoluteDeviationMetres=self.scatter,
            payloads=self.payloads, measurements=stats), True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("missions", nargs="*", default=["15", "16", "17", "11"])
    args = parser.parse_args()
    sources = read(ROOT / "scripts/horizon_sources.json")
    bands = {"00N_30N_000_045"}
    if "11" in args.missions or "16" in args.missions:
        bands.add("30S_00S_000_045")
    if "15" in args.missions:
        bands.add("00N_30N_315_360")
    sources["files"] = {k: v for k, v in sources["files"].items()
                        if any(band in k for band in bands)}
    acquire(sources, args.offline, CACHE / "raw")
    for mission in args.missions:
        if mission not in ("11", "15", "16", "17"):
            parser.error("Choose 11, 15, 16 or 17")
        if mission == "16":
            folder = ROOT / "MISSION_DATA/16/catalog/horizon"
            acquire(read(folder / "sources.json"), args.offline, folder / "raw")
        Site(mission).run()
