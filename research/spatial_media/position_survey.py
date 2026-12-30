"""Check whether alternative locations distinguish the same observed skyline."""
import json
import numpy as np
from scipy.optimize import least_squares
from station7 import residual
from scan_survey import CACHE
from sky_survey import profile, SITES
from fit_survey import edges
from review_survey import EVIDENCE, write_tsv


def comparisons():
    # Groups use their own candidate and alternatives from the same scene.
    cases = [(11472,11480,[14,11,5]), (11481,11497,[21,22,23,4]),
             (12201,12222,[4,33,34,35,36,23]), (11785,11804,[25,26,27]),
             (11805,11821,[25,26,27]), (11822,11840,[25,26,27]),
             (11047,11064,[32,2,31]), (11110,11127,[29,28,30])]
    for line in (EVIDENCE/"trials.jsonl").read_text().splitlines():
        row=json.loads(line)
        key=row["id"]
        if not row["candidates"] or row["candidates"][0]["pose"][3] > 100:
            continue
        sol=min(row["candidates"], key=lambda a:a["train"])
        if sol["train"]>.085 or sol["test"][1]>.16 or sol["count"]<78:
            continue
        for first,last,sites in cases:
            if not first <= int(key[8:]) <= last:
                continue
            q=np.load(CACHE/(key+".npz"))
            xy=dict(edges(q["image"],q["grid"]))[sol["method"]]
            hold=np.arange(len(xy))%4==1
            seed=np.array(sol["pose"][:3])
            focal=sol["pose"][3]
            for site in sites:
                sky=profile(site)
                fit=least_squares(lambda p: residual([*p,focal],*xy[~hold].T,sky),seed,
                                  bounds=(seed-3,seed+3),loss="soft_l1",f_scale=.055)
                errors=abs(residual([*fit.x,focal],*xy[hold].T,sky))
                yield [first,key,site,*SITES[site],len(errors),
                       round(float(np.median(errors)),5),round(float(np.percentile(errors,85)),5)]


if __name__=="__main__":
    write_tsv(EVIDENCE/"location_tests.tsv",
              "group id site east_m south_m height_m held median_deg p85_deg", comparisons())
