"""Check neighbouring scans for distant features that can transfer pointing."""
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import json

import cv2
import numpy as np
from panorama import DESIGN, film, match, transfer, world, separation
from scan_survey import CACHE


@lru_cache(18)
def features(photo):
    q = np.load(CACHE / (photo + ".npz"))
    image = q["image"]
    grid = q["grid"]
    mask = np.zeros_like(image)
    mask[40:670, 40:-40] = 255
    for i, (x,y) in enumerate(DESIGN @ grid):
        r = 35 if i==12 else 25
        u,v = round(x/4), round(y/4)
        mask[v-r:v+r+1,u-r:u+r+1] = 0
    image = cv2.createCLAHE(3., (12,12)).apply(image)
    keys, desc = cv2.SIFT_create(nfeatures=2200,contrastThreshold=.012).detectAndCompute(image, mask)
    if len(keys) < 10:
        return
    return film(grid,np.array([k.pt for k in keys])*4+1.5), np.sqrt(desc/desc.sum(axis=1,keepdims=True))


def compare(pair):
    a,b = pair
    aa,bb = features(a),features(b)
    if aa and bb:
        pairs = match(aa,bb)
        if len(pairs) >= 10:
            return [a,b,pairs.tolist()]


def recover(reference, pairs):
    # Reference points near/above the horizontal plane. Exclude nearby ground.
    above = world(reference,pairs[:,1])[:,1] > np.sin(np.radians(-.5))
    pairs = pairs[above]
    if len(pairs)<12:
        return
    # Remove mismatches, then require a single angular rotation on held-out ties.
    train = np.arange(len(pairs))%4 != 1
    a,b = pairs[train].transpose(1,0,2)
    _, mask = cv2.findHomography(a,b,cv2.RANSAC,.14)
    if mask is None or mask.sum()<9:
        return
    use = pairs[train][mask.ravel()==1]
    if np.linalg.norm(np.ptp(use[:,0],axis=0)) < 6:
        return
    pose = transfer(reference,use)
    pose[0] %= 360
    errors = separation(world(pose,pairs[:,0]),world(reference,pairs[:,1]))
    support = errors<.135
    if support.sum()<12 or support[~train].sum()<3 or np.median(errors[~train])>.085:
        return
    return dict(pose=pose.round(6).tolist(), inliers=int(support.sum()),
                total=len(pairs), test=round(float(np.median(errors[~train])),5))


if __name__=="__main__":
    cv2.setNumThreads(1)
    data = [json.loads(line) for line in (CACHE.parent/"precise.jsonl").read_text().splitlines()]
    frames = sorted(r["id"] for r in data if r["crosses"]>=8 and r["rms"]<1.6)
    pairs = [(a,b) for i,a in enumerate(frames) for b in frames[i+1:i+3]
             if a[:8]==b[:8] and int(b[8:].rstrip("a"))-int(a[8:].rstrip("a"))<=2]
    with ThreadPoolExecutor(5) as pool:
        for row in pool.map(compare,pairs):
            if row:
                print(json.dumps(row,separators=(",",":")), flush=True)
