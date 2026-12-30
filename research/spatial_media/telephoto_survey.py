"""Test angular uniqueness on the narrow-field images separately."""
import json
from concurrent.futures import ThreadPoolExecutor
import cv2
import numpy as np
from exposure_catalog import catalog, ROOT
from fit_survey import edges, fit, CACHE, nearest, profile


def trial(p):
    q = np.load(CACHE / (p['id']+".npz"))
    site = nearest(p)
    result = dict(id=p["id"], site=site, candidates=[])
    if q["count"]>=8 and q["rms"]<1.6:
        for method, xy in edges(q["image"], q["grid"]):
            sol = fit(xy, profile(site), 500.)
            if sol:
                result["candidates"].append(dict(method=method,**sol))
    return result


if __name__=="__main__":
    cv2.setNumThreads(1)
    photos, _, audit = catalog(ROOT.parent/"AiRT2/public/15/indexes")
    narrow = {r["id"] for r in audit if r["lens"]==500}
    with ThreadPoolExecutor(4) as pool:
        for row in pool.map(trial,[p for p in photos if p["id"] in narrow]):
            print(json.dumps(row,separators=(",",":")),flush=True)
