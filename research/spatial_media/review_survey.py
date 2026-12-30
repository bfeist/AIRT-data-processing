"""Select supported directions and keep the unsuccessful trials alongside them."""
import csv
import json
import math
from collections import Counter, defaultdict

import cv2
import numpy as np

from exposure_catalog import catalog, EVIDENCE, ROOT
from fit_survey import CACHE, fit, survey, upper_limb
from overlap_survey import recover
from horizon_survey import arcs, paths, refine
from narrow import narrow
from sky_audit import complete
from sky_survey import nearest, profile, SITES


def angle(a,b):
    return abs((a-b+180)%360-180)


def plausible(a):
    return (a["train"] < .085 and a["test"][0] < .075 and a["test"][1] < .16
            and a["count"] >= 78 and all(q > a["train"] + .048
            for yaw,q in a["alternatives"] if angle(yaw,a["pose"][0]) > 5))


def direct(row):
    choices = sorted(row["candidates"], key=lambda a: a["train"])
    if not choices or not plausible(choices[0]):
        return
    a = choices[0]
    if any(plausible(b) and angle(a["pose"][0],b["pose"][0])>3 for b in choices[1:]):
        return
    return dict(basis="skyline",**a)


def clipped_skyline(row):
    """Check a reviewed, top-clipped skyline against three brightness cuts."""
    with np.load(CACHE / (row["id"] + ".npz")) as scan:
        assert str(scan["sha"]) == row["sha256"]
        image, grid = scan["image"], scan["grid"]
    checks = []
    row["upper_limb"] = checks
    for level in (75, 95, 115):
        points = upper_limb(image, grid, level)
        if len(points) < 78 or np.ptp(points[:, 0]) < 24:
            continue
        solution = fit(points, profile(row["site"]))
        if solution:
            checks.append(dict(method=level, **solution))
    if len(checks) != 3 or not all(map(plausible, checks)):
        return
    if all(angle(r["pose"][0], checks[1]["pose"][0]) < .1 for r in checks):
        return dict(basis="clipped skyline", **checks[1])


def write_tsv(path, fields, rows):
    with path.open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(fields.split())
        w.writerows(rows)


def supported_arc(tests):
    """Require broad held-out support and a separated solution."""
    first = tests[0]
    yaw = first["pose"][0]
    others = [r for r in tests if angle(r["pose"][0], yaw) > 4]
    return (first["count"] >= 75 and first["span_mm"] >= 16
            and min(first["train_inliers"], first["test_inliers"]) >= .61
            and first["median"] < .022 and first["score"] < .055
            and bool(others) and min(r["score"] for r in others) > first["score"] + .012)


def extend(positions, chosen, trials, pairs, horizons):
    """Resolve new wide views before using them as neighbouring anchors."""
    for key, row in trials.items():
        ridge = horizons[key]
        assert ridge["site"] == row["site"] and ridge["sha256"] == row["sha256"]
        assert ridge["crosses"] == row["crosses"]
        # Keep the six independently calibrated pilot poses. Recheck the
        # other Station 7 frames together at the common panorama site.
        pan = positions[key]["mount"] == "panorama"
        if key in chosen and (not pan or chosen[key]["basis"] == "pilot"):
            continue
        options = [(name, sol) for name, sol in paths(ridge) if plausible(sol)]
        if options:
            name, sol = min(options, key=lambda item: item[1]["train"])
            if all(angle(sol["pose"][0], other["pose"][0]) < 1 for _, other in options):
                chosen[key] = dict(basis="contrast skyline", path=name, **sol)

    neighbours(chosen, trials, pairs)
    for key, row in trials.items():
        if key not in chosen and (tests := arcs(key, horizons[key])):
            row["arcs"] = tests
            if supported_arc(tests):
                chosen[key] = dict(basis="partial skyline", **tests[0])
    neighbours(chosen, trials, pairs)


def neighbours(chosen, trials, pairs):
    for depth in (1, 2):
        updates = {}
        for key, links in pairs.items():
            if key in chosen:
                continue
            tests = []
            for ref, ties in links:
                if ref not in chosen or chosen[ref].get("depth", 0) != depth - 1:
                    continue
                seed = recover(chosen[ref]["pose"], ties)
                if not seed:
                    continue
                fit = refine(key, trials[key]["site"], seed["pose"])
                if fit:
                    tests.append(dict(basis="overlap skyline", reference=ref, depth=depth,
                                      seed=seed, **fit))
                elif seed["inliers"] >= 25 and seed["test"] < .05:
                    tests.append(dict(basis="overlap", reference=ref, depth=depth, **seed))
            if tests:
                trials[key]["neighbours"] = tests
                best = min(tests, key=lambda t: ("seed" not in t, -t.get("seed", t)["inliers"]))
                if all(angle(best["pose"][0], t["pose"][0]) < 1 for t in tests):
                    updates[key] = best
        chosen.update(updates)


def run(rebuild=False):
    cv2.setNumThreads(1)
    photos, review, audit = catalog(ROOT.parent / "AiRT2/public/15/indexes")
    positions = {r["id"]: r for r in photos}
    trials = {}
    for line in (CACHE.parent / "precise.jsonl").read_text().splitlines():
        row = json.loads(line)
        key = row["id"]
        if row["site"] != nearest(positions[key]):
            row = survey(positions[key])
        trials[key] = row
    assert set(trials) == {r["id"] for r in audit if r["lens"]==60 and r["xy"]}
    chosen = {k: sol for k,r in trials.items() if (sol:=direct(r))}
    previous = json.loads((EVIDENCE / "panorama.json").read_bytes())
    for frame, solution in previous["directions"].items():
        key = "AS15-90-" + frame
        assert trials[key]["sha256"] == previous["grids"][frame]["sha256"]
        chosen[key] = dict(basis="pilot", pose=solution["pose"])
    pairs = defaultdict(list)
    for line in (CACHE.parent / "ties.jsonl").read_text().splitlines():
        a,b,matches = json.loads(line)
        p,q = positions[a], positions[b]
        if (p["eva"]!=q["eva"] or p["person"]!=q["person"] or abs(p["get"]-q["get"])>180
                or math.hypot(p["x"]-q["x"],p["z"]-q["z"])>20):
            continue
        pairs[a].append((b,np.array(matches)))
        pairs[b].append((a,np.array(matches)[:,::-1]))
    for depth in (1,2):
        updates = {}
        for k, links in pairs.items():
            if k in chosen:
                continue
            tests = []
            for ref, ties in links:
                if ref in chosen:
                    solution = recover(chosen[ref]["pose"], ties)
                    if solution:
                        tests.append(dict(basis="overlap", reference=ref, depth=depth, **solution))
            if tests:
                tests.sort(key=lambda a:-a["inliers"])
                trials[k]["transfer"] = tests
                if all(angle(t["pose"][0],tests[0]["pose"][0])<1 for t in tests[1:]):
                    updates[k]=tests[0]
        chosen.update(updates)
    # Secondary wide-angle candidates in documented sweeps. Require
    # the observed order, a small held-out error and a separated minimum.
    for first,last,lo,hi in [(11463,11463,205,235),(12196,12198,215,279),
                             (12219,12221,208,265),(11803,11804,230,280),
                             (11820,11821,235,280),(11823,11824,230,270),
                             (11857,11858,226,278),(11114,11114,0,30)]:
        for k,r in trials.items():
            if k in chosen or not first<=int(k[8:].rstrip("a"))<=last or not r["candidates"]:
                continue
            a=min(r["candidates"],key=lambda v:v["train"])
            if (lo<=a["pose"][0]<=hi and a["test"][1]<.12 and a["count"]>=85
                    and a["train"]<.065 and all(q>a["train"]+.009 for yaw,q in a["alternatives"]
                    if angle(yaw,a["pose"][0])>6)):
                chosen[k]=dict(basis="sequence skyline",**a)
    # Station 6a down-Sun stereo pair. Retain the original search results
    # and test the narrow band at the very top of each scan independently.
    for key in ("AS15-90-12199", "AS15-90-12200"):
        if key not in chosen and (solution := clipped_skyline(trials[key])):
            chosen[key] = solution
    rows = (CACHE.parent / "horizons.jsonl").read_text().splitlines()
    horizons = {r["id"]: r for r in map(json.loads, rows)}
    assert len(rows) == len(horizons) == len(audit)
    extend(positions, chosen, trials, pairs, horizons)
    narrow(positions, chosen, trials, horizons)
    for key, row in trials.items():
        ridge = horizons[key]
        assert ridge["site"] == row["site"] and ridge["sha256"] == row["sha256"]
        row["contrast"] = {k: v for k, v in ridge.items() if k not in ("id", "site", "sha256", "crosses")}
    complete(chosen,trials,positions,horizons,audit,rebuild)
    write_tsv(EVIDENCE / "horizons.tsv", "id crosses samples span_px fit_samples upper_samples auto dark_span_px smooth_columns skyline pointing",
              ([key, r["crosses"], r["count"], r["span"], r.get("fit", {}).get("count", 0),
                r.get("upper", {}).get("count", 0), *r["audit"]] for key, r in sorted(horizons.items())))
    out = dict(sites=SITES, grids={}, directions=chosen)
    for key in chosen:
        r=trials[key]
        out["grids"][key] = dict(affine=r["grid"],sha256=r["sha256"],site=r["site"])
    def save(name,obj):
        (EVIDENCE / name).write_text(json.dumps(obj,sort_keys=True,allow_nan=False,
            separators=(",",":"))+"\n", encoding="utf8", newline="\n")
    save("directions.json",out)
    with (EVIDENCE/"trials.jsonl").open("w",encoding="utf8",newline="\n") as f:
        for k in sorted(trials):
            f.write(json.dumps(trials[k],separators=(",",":"),allow_nan=False)+"\n")
    def records():
        for r in audit:
            k=r["id"]
            p=positions.get(k,{})
            result=chosen.get(k,{})
            q=np.load(CACHE/(k+".npz"))
            if result:
                reason=result["basis"]
            elif not p:
                reason="contested location"
            elif r["lens"]==500:
                reason="narrow field"
            elif int(q["count"])<8 or float(q["rms"])>=1.6:
                reason="weak grid"
            elif not trials[k]["candidates"] and not paths(horizons[k]):
                reason="no reliable edge"
            else:
                reason="inconclusive fit"
            yield [k,r["stamp"],r["eva"],r["person"],r["mount"],r["lens"],r["events"],
                   p.get("x",""),p.get("z",""),p.get("positionGet",""),reason,
                   result["pose"][0] if result else "", int(q["count"]), str(q["sha"])]
    write_tsv(EVIDENCE/"exposures.tsv",
              "id get group photographer mount lens_mm lroc_events east_m south_m fix_get_s pointing bearing_deg crosses sha256",records())
    print(Counter(r["basis"] for r in chosen.values()))
    print(Counter(positions[k]["eva"] for k in chosen))


if __name__=="__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--rebuild-links", action="store_true", help="Recompute hatch, strip and cross-lens matches")
    run(parser.parse_args().rebuild_links)
