"""Rebuild the overlap caches from staged flight scans and the sky review."""

import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout

import cv2
import numpy as np
import scale_survey
from exposure_catalog import EVIDENCE, table
from fit_survey import CACHE
from hatch_survey import collect, features, grid
from overlap_survey import features as small_features
from panorama import match


def num(key):
    return int(key[8:].rstrip("a"))


def collect_pairs(pairs, filename, extract, minimum):
    keys = sorted({k for pair in pairs for k in pair})
    with ThreadPoolExecutor(7) as pool:
        scans = dict(zip(keys, pool.map(extract, keys)))

        def compare(pair):
            a, b = pair
            if scans[a] and scans[b]:
                m = match(scans[a], scans[b])
                if len(m) >= minimum:
                    return a, b, m.tolist()

        with (CACHE.parent / filename).open("w", newline="\n") as f:
            for row in pool.map(compare, sorted(pairs)):
                if row:
                    print(json.dumps(row, separators=(",", ":")), file=f)


def collect_hatch():
    with (CACHE.parent / "hatch_ties.jsonl").open("w", newline="\n") as f, redirect_stdout(f):
        collect()


def collect_references(chosen, trials, lens):
    cv2.setNumThreads(1)
    targets = {
        r["id"]
        for r in table(EVIDENCE / "sky_review.tsv")
        if r["skyline"] != "no" and r["id"] not in chosen
    }
    valid = [a for a in trials if np.linalg.det(grid(a)[:2]) != 0]
    pairs = [
        (a, b)
        for a in valid
        for b in valid
        if a < b
        and a[:8] == b[:8]
        and lens[a] == lens[b]
        and abs(num(a) - num(b)) <= 4
        and (a in targets or b in targets)
    ]
    collect_pairs(pairs, "ridge_ties.jsonl", features, 0)

    # Repeated subjects: North Complex, Trophy Point, Mt Hadley, rille wall.
    def between(a, b):
        return [k for k in trials if a <= num(k) <= b and trials[k]["crosses"] > 4]

    pairs = set()
    for x, y, z, w in [
        (11204, 11217, 12249, 12256),
        (11238, 11243, 12249, 12261),
        (11254, 11265, 11269, 11284),
        (11292, 11315, 11316, 11330),
        (11331, 11335, 11331, 11335),
        (12015, 12027, 12028, 12080),
        (12098, 12116, 12117, 12163),
        (12028, 12096, 12028, 12096),
        (12117, 12163, 12117, 12163),
        (11318, 11330, 11318, 11330),
        (11204, 11217, 11242, 11245),
    ]:
        pairs.update(
            (a, b) for a in between(x, y) for b in between(z, w) if a < b and abs(num(a) - num(b)) > 2
        )
    collect_pairs(pairs, "strip_ties.jsonl", small_features, 14)
    with (CACHE.parent / "scale.jsonl").open("w", newline="\n") as f, redirect_stdout(f):
        scale_survey.run(chosen, trials)
