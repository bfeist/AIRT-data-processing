"""Survey staged Hasselblad scans. Cache disposable intermediates for pose tests."""
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib

import cv2
import numpy as np

from panorama import CAT, DESIGN, MEDIA, ROOT, measure

CACHE = ROOT / ".local/spatial/survey"


def inspect(photo):
    target = CACHE / (photo + ".npz")
    if target.exists():
        with np.load(target) as prior:
            if "retry" in prior or prior["count"] >= 8:
                return
    source = (MEDIA / "images/flight/4175" / (photo + ".jpg")).read_bytes()
    gray = cv2.imdecode(np.frombuffer(source, np.uint8), cv2.IMREAD_GRAYSCALE)
    # Preserve normalized scan coordinates for all aspect ratios. The fitted
    # affine transform absorbs the change in pixel scale on each axis.
    image = cv2.resize(gray, (4000, 4000))
    try:
        grid, points, _, use = measure(image)
        errors = np.linalg.norm(DESIGN @ grid - points, axis=1)[use]
        rms = np.sqrt(np.mean(errors**2))
    except ValueError:
        grid, errors, rms = np.zeros((3, 2)), [], -1.
    original = len(errors)
    if original < 8:
        try:
            alt, points, _, use = measure(image, robust=True)
            check = np.linalg.norm(DESIGN @ alt - points, axis=1)[use]
            if len(check) >= 8 and np.sqrt(np.mean(check**2)) < 1.6:
                grid, errors, rms = alt, check, np.sqrt(np.mean(check**2))
        except ValueError:
            pass
    np.savez(target, grid=grid, count=len(errors), rms=rms, size=gray.shape, retry=original,
             sha=hashlib.sha256(source).hexdigest(),
             image=cv2.resize(image, (1000, 1000), interpolation=cv2.INTER_AREA))


def photo_ids():
    with (CAT.parent / "A15_photos.csv").open(encoding="utf8") as f:
        return [r["photo_id"] for r in csv.DictReader(f, delimiter="|")
                if "104:42:29" <= r["GET_taken"] < "171:37:23"
                and r["photo_id"][5:7] in {"82", "84", "85", "86", "87", "88", "89", "90", "92"}]


if __name__ == "__main__":
    cv2.setNumThreads(1)
    CACHE.mkdir(parents=True, exist_ok=True)
    ids = photo_ids()
    print(len(ids), flush=True)
    with ThreadPoolExecutor(6) as pool:
        for i, _ in enumerate(pool.map(inspect, ids)):
            if i % 100 == 0:
                print(i, flush=True)
