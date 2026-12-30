"""Compare full-resolution elevation products along the Station 7 photo sightlines."""

import argparse
import csv
import json
from pathlib import Path
import shutil
from urllib.request import urlopen

import cv2
import numpy as np
from scipy.optimize import least_squares

from station7 import CAT, MEDIA, ROOT, angles, digest, edge_samples, fit, h, skyline

EVIDENCE = CAT / "spatial_media"
RAW = ROOT / ".local/spatial"
OBSERVER = (3.666879029093831, 25.983093463594397)
EAST = h.DEG * np.cos(np.radians(26))


def sources(fetch):
    RAW.mkdir(exist_ok=True, parents=True)
    with (EVIDENCE / "terrain_sources.tsv").open() as f:
        for row in csv.DictReader(f, delimiter="\t"):
            path = RAW / row["url"].split("/")[-1]
            if fetch and not path.exists():
                tmp = path.with_suffix(path.suffix+".partial")
                with urlopen(row["url"], timeout=120) as src, tmp.open("wb") as out:
                    shutil.copyfileobj(src, out, 1024*1024)
                digest(tmp, row["sha256"])
                tmp.replace(path)
            digest(path, row["sha256"])
    files = h.read(ROOT / "scripts/horizon_sources.json")["files"]
    h.acquire({"files": {k: v for k, v in files.items() if "00N_30N_000_045" in k}},
              offline=not fetch, raw=h.CACHE / "raw")
    return np.memmap(h.CACHE / "raw/SLDEM2015_512_00N_30N_000_045_FLOAT.IMG",
                     "<f4", "r", shape=(15360, 23040))


class Stereo:
    def __init__(self, name, suffix):
        base = f"NAC_DTM_{name}_"
        file = base+suffix+".IMG"
        raw = RAW if name == "MONSHADLEY1" else CAT / "surface/raw"
        if raw != RAW:
            digest(raw/file, h.read(CAT / "surface/sources.json")["files"][file]["sha256"])
        self.grid = h.Raster(file, OBSERVER, raw=raw)
        rows, cols = self.grid.pixels.shape
        # These three pinned CONF labels share their DTM projection and use two label rows.
        path = RAW / (base+"CONF.IMG")
        if path.stat().st_size != (rows+2)*cols:
            raise ValueError(path)
        self.conf = np.memmap(path, "u1", "r", 2*cols, (rows, cols))

    def heights(self, lon, lat):
        x = (lon-OBSERVER[0])*EAST/self.grid.step + self.grid.lm[0]
        y = (OBSERVER[1]-lat)*h.DEG/self.grid.step + self.grid.lm[1]
        inside = (x >= 0) & (y >= 0) & (x < self.conf.shape[1]-1) & (y < self.conf.shape[0]-1)
        z = np.full(x.shape, np.nan)
        quality = np.zeros(x.shape, bool)
        i, j = x[inside].astype(int), y[inside].astype(int)
        ok = np.ones(len(i), bool)
        for dx, dy in [(0, 0), (0, 1), (1, 0), (1, 1)]:
            q = self.conf[j+dy, i+dx]
            ok &= (q >= 10) & (q <= 14)
        quality[inside] = ok
        z[inside] = h.sample(self.grid.pixels, x[inside], y[inside])
        z[abs(z) > 12000] = np.nan
        return z, quality & np.isfinite(z)


def profile(native, output, step):
    valley = Stereo("APOLLO15_2", "E260N0036")
    detail = Stereo("APOLLO15", "E261N0036")
    mons = Stereo("MONSHADLEY1", "E265N0040")
    for grid in (valley, detail, mons):
        i, j = grid.grid.lm.astype(int)
        print(grid.grid.name, "maximum confidence code", grid.conf.max())
        if grid is mons:
            continue
        print("rover confidence", grid.conf[j:j+2, i:i+2])
        z, conf = grid.heights(*np.array(OBSERVER)[:, None])
        quality = "unclassified" if grid is detail else str(conf.item())
        print(f"{grid.grid.step:g} m at rover {z.item():.3f} m, all four correlated {quality}")
    eye = valley.heights(*np.array(OBSERVER)[:, None])[0].item()+1.6
    jaxa = np.hstack([np.fromfile(RAW / f"DTM_MAP_01_N27E00{i}N26E00{i+1}SC.img",
                                  ">i2").reshape(4096, 4096) for i in [3, 4]])
    if jaxa.min() <= -9999:
        raise ValueError("Inspect JAXA missing posts")
    bias = h.read(CAT / "horizon/results.json")["biasMetres"]
    azimuth = np.linspace(10, 60, round(50/step)+1)
    ranges = np.r_[np.arange(1, 500), np.arange(500, 40000, 2), np.arange(40000, 96001, 30)]
    result = []
    for az in np.array_split(azimuth, int(np.ceil(len(azimuth)/18))):
        lon, lat = h.destination(OBSERVER, az[:, None], ranges)
        x, y = h.pixel(lon, lat)
        base = 1000*h.sample(native, x, y+15360)+bias
        v, good_v = valley.heights(lon, lat)
        m, good_m = mons.heights(lon, lat)
        tc = h.sample(jaxa, (lon-3)*4096, (27-lat)*4096)
        # Keep the immediate valley ground identical across comparisons. Further
        # out retain the native regional solution wherever stereo is unsupported.
        use_v = good_v | ((ranges < 1000) & np.isfinite(v))
        ref = np.where(use_v, v, base)
        japan = np.where(~use_v & np.isfinite(tc), tc, ref)
        merged = np.where(good_m, m, japan)
        if not np.isfinite(merged).all() or not np.isfinite(ref).all():
            raise ValueError("Ray outside regional coverage")
        grids = (ref, japan, merged, np.where(good_m, m, ref))
        angles = [h.elevation_angle(grid, eye, ranges) for grid in grids]
        win = angles[2].argmax(axis=1)
        idx = np.arange(len(win)), win
        source = np.where(good_m[idx], 3, np.where(use_v[idx], 5,
                          np.where(np.isfinite(tc[idx]), 7, 59)))
        result.append(np.column_stack([az, *(a.max(axis=1) for a in angles[:3]),
                                       ranges[win], lon[idx], lat[idx], angles[3].max(axis=1), source]))
    data = np.vstack(result)
    with (output / "ridge.tsv").open("w", encoding="utf8", newline="\n") as stream:
        np.savetxt(stream, data, delimiter="\t", comments="",
                   header="az_deg\tregional_deg\tjaxa_deg\tcombined_deg\tpeak_m\tlon_e\tlat_n\tmons_deg\tgrid_m",
                   fmt=["%.5f"]+["%.6f"]*3+["%d", "%.7f", "%.7f", "%.6f", "%d"])
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--media", type=Path, default=MEDIA)
    parser.add_argument("--out", type=Path, default=RAW / "ridge")
    parser.add_argument("--step", type=float, default=.025)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    data = profile(sources(args.fetch), args.out, args.step)
    for low, high in [(10, 60), (25, 45)]:
        subset = data[(data[:, 0] >= low) & (data[:, 0] <= high)]
        print(low, high, "sources", np.unique(subset[:, -1], return_counts=True))
        print("range m", subset[:, 4].min(), subset[:, 4].max())
        print("summit", subset[subset[:, 3].argmax()])
    # Measure the original camera first, then refit on the same training columns.
    sky = skyline(args.media)
    print("change vs viewer payload (median, p95, max)",
          np.percentile(abs(data[:, 3]-np.interp(data[:, 0], h.AZIMUTH, sky)), [50, 95, 100]))
    photo = args.media / "images/flight/1024/AS15-90-12208.jpg"
    row, = [r for r in h.read(EVIDENCE / "fits.json")["rows"] if r.get("id") == photo.stem]
    digest(photo, row["sha256"])
    samples = []
    result = fit(cv2.imread(str(photo)), sky, True, samples)
    if result["az"] != row["az"]:
        raise ValueError("Recheck baseline camera")
    az, el, train = np.array(samples).T
    if az.min() < 10 or az.max() > 60:
        raise ValueError("Image outside sector")
    # Recover the baseline pixel coordinates from the exact same training mask.
    x, y, mask = edge_samples(cv2.imread(str(photo)), True)
    if not np.array_equal(train, mask):
        raise ValueError("Inconsistent training mask")
    results = {}
    for name, axis, model in [("baseline", h.AZIMUTH, sky), ("regional", data[:, 0], data[:, 1]),
                              ("jaxa", data[:, 0], data[:, 2]), ("mons", data[:, 0], data[:, 7]),
                              ("combined", data[:, 0], data[:, 3])]:
        def errors(p):
            bearing, elevation = angles(p, x, y)
            if bearing.min() < axis.min() or bearing.max() > axis.max():
                raise ValueError("Fit left the comparison sector")
            return elevation - np.interp(bearing, axis, model)

        start = np.array([row[k] for k in ("az", "pitch", "roll", "f_px")])
        span = np.array([.5, .5, .5, 20])
        solution = least_squares(lambda p: np.radians(errors(p)[mask])*p[3], start,
                                 bounds=(start-span, start+span), loss="soft_l1", f_scale=2,
                                 x_scale="jac")
        if not solution.success:
            raise ValueError(solution.message)
        fixed = abs(el-np.interp(az, axis, model))
        adjusted = abs(errors(solution.x))
        results[name] = {
            "fixed_test_deg": np.percentile(fixed[~mask], [50, 95]).round(5).tolist(),
            "refit_test_deg": np.percentile(adjusted[~mask], [50, 95]).round(5).tolist(),
            "refit_params": solution.x.round(4).tolist(),
        }
        print(name, results[name])
    (args.out / "comparison.json").write_text(json.dumps(results, indent=2)+"\n",
                                               encoding="utf8", newline="\n")


if __name__ == "__main__":
    main()
