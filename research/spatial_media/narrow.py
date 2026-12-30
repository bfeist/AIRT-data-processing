"""Resolve 500 mm pointing only with independently matched neighbours."""
import json
from collections import defaultdict

import numpy as np
from scan_survey import CACHE
from horizon_survey import paths
from panorama import world, separation, transfer

# ALSJ / master target families bound the search. Require adjacent exposures
# to independently predict the same features before using a skyline as a seed.
TARGETS = [
    (11244,11246,315,350), (11252,11253,150,185), (11254,11291,280,330),
    (11292,11330,20,55), (11331,11335,300,350),
    (12015,12099,245,315), (12100,12172,245,315),
]


def narrow(positions, chosen, trials, horizons):
    links=defaultdict(list)
    for line in (CACHE.parent/"tele_ties.jsonl").read_text().splitlines():
        a,b,matches=json.loads(line)
        p,q=positions[a],positions[b]
        if p["eva"]!=q["eva"] or p["person"]!=q["person"] or abs(p["get"]-q["get"])>120:
            continue
        if np.hypot(p["x"]-q["x"],p["z"]-q["z"])>12:
            continue
        links[a].append((b,np.array(matches)))
        links[b].append((a,np.array(matches)[:,::-1]))
    seeds={}
    for line in (CACHE.parent/"tele.jsonl").read_text().splitlines():
        r=json.loads(line)
        key=r["id"]
        q=np.load(CACHE/(key+".npz"))
        trials[key]=dict(r,grid=q["grid"].round(6).tolist(),sha256=str(q["sha"]),
                         crosses=int(q["count"]),rms=round(float(q["rms"]),4))
        # Keep the original seed when supported. A local-contrast ridge
        # can propose a seed but still needs a second image and target sector.
        choices = sorted(r["candidates"], key=lambda sol: sol["train"])
        choices.extend(dict(path=name, **sol) for name, sol in paths(horizons[key]))
        for sol in choices:
            if sol["test"][1] > .025 or sol["count"] < 95:
                continue
            if any(first <= int(key[8:].rstrip("a")) <= last and lo <= sol["pose"][0] <= hi
                   for first, last, lo, hi in TARGETS):
                seeds[key] = sol
                break
    for key,sol in seeds.items():
        support=[]
        for ref,m in links[key]:
            if ref not in seeds:
                continue
            errors=separation(world(sol["pose"],m[:,0]),world(seeds[ref]["pose"],m[:,1]))
            if (errors<.12).sum()>=10 and np.median(errors)<.115:
                support.append([ref,len(m),round(float(np.median(errors)),5)])
        if support:
            chosen[key]=dict(basis="telephoto",checks=support,**sol)
    for depth in range(1,5):
        updates={}
        for key,pairs in links.items():
            if key in chosen or trials[key]["rms"]>=1.6:
                continue
            candidates=[]
            for ref,m in pairs:
                if ref not in chosen or len(m)<26:
                    continue
                a=chosen[ref]["pose"]
                test=np.arange(len(m))%4==1
                # Robust fit on three quarters. Check the remaining points
                # and require inliers distributed over the image.
                pose=transfer(a,m[~test])
                pose[0]%=360
                errors=separation(world(pose,m[:,0]),world(a,m[:,1]))
                keep=errors<.035
                if keep.sum()<22 or keep[test].sum()<5 or np.median(errors[test])>.025:
                    continue
                if min(np.ptp(m[keep,0],axis=0))<5:
                    continue
                candidates.append(dict(basis="telephoto overlap", reference=ref, depth=depth,
                                       pose=pose.round(6).tolist(), inliers=int(keep.sum()),
                                       total=len(m), test=round(float(np.median(errors[test])),6)))
            if candidates:
                candidates.sort(key=lambda a:-a["inliers"])
                trials[key]["transfer"]=candidates
                if all(abs(r["pose"][0]-candidates[0]["pose"][0])<.3 for r in candidates):
                    updates[key]=candidates[0]
        chosen.update(updates)
