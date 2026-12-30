"""Terrain profiles at photo clusters, with per-exposure coordinates kept separately."""
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import json
import numpy as np
from exposure_catalog import PANORAMA
from scan_survey import CACHE
from station7 import CAT, MEDIA, skyline

MAP = json.loads((CAT / 'surface/map.json').read_bytes())
# Representative observer points for angular search, in LM-relative metres.
SITES = [(0, 0, 7), (0, 0, 5), (0, 0, 1.4), (-70, -40, 1.4),
         (916, 4526, 1.4), (1300, 4700, 1.4), (-1300, 3600, 1.4),
         (-1200, 3600, 1.4), (-1900, 40, 1.4), (-2013, -126, 1.4),
         (-1700, 0, 1.4), (800, 3100, 1.4), (1000, 4700, 1.4),
         (-740, 3100, 1.4), (658, 3213, 1.4), (80, 0, 1.4),
         (-400, 1800, 1.4), (-570, -241, 1.4),
         (-757, 3096, 1.4), (-1246, 3629, 1.4), (-1248, 3646, 1.4),
         (1287, 4740, 1.4), (1259, 4743, 1.4), (1028, 4734, 1.4),
         (765, 3121, 1.4), (-10, -1, 1.4), (4, -9, 1.4), (5, 9, 1.4),
         (-1655, 41, 1.4), (-1895, 34, 1.4), (-2018, -113, 1.4),
         (127, 26, 1.4), (-67, -42, 1.4),
         (916, 4506, 1.4), (896, 4526, 1.4), (936, 4526, 1.4), (916, 4546, 1.4)]


# Only the Station 7 turn uses the panorama fit. Keep it out of the
# nearest-site search for unrelated exposures and traverse points.
PAN_SITE = len(SITES)
SITES.append((*PANORAMA, 1.4))


def nearest(p):
    if p["mount"] == "panorama":
        return PAN_SITE
    if p["mount"] in ("window", "hatch"):
        return 0 if p["mount"] == "hatch" else 1
    return min(range(2, PAN_SITE), key=lambda i:
               (p["x"]-SITES[i][0])**2 + (p["z"]-SITES[i][1])**2)


@lru_cache(None)
def profile(i):
    return profile_at(SITES[i])


def profile_at(site):
    x, z, height = site
    path = CACHE / f"sky_{x}_{z}_{height}.npy"
    if not path.exists():
        observer = np.array(MAP["originLonLat"]) + [x, z] / np.array(MAP["metresPerDegreeXZ"])
        np.save(path, skyline(MEDIA, origin=observer, lens_height=height))
    return np.load(path)


if __name__ == "__main__":
    CACHE.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        for i, sky in enumerate(pool.map(profile, range(len(SITES)))):
            print(i, sky.min(), sky.max(), flush=True)
