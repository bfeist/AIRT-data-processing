"""Reconcile the independent sky review with all measurable directions."""

import json
from collections import defaultdict

import cv2
import numpy as np
from exposure_catalog import EVIDENCE, table
from fit_survey import CACHE
from ground_survey import apply, edges, sweeps
from hatch_survey import grid, hatch
from ridge_survey import fragments, strips
from shadow_survey import shadows


def detect(image, ridge):
    """Measure sky evidence independently of lens, position and fit success."""
    # Remove the scan margins. Count contiguous spans of near-black sky
    # and smooth graded sky above a coherent local-contrast edge.
    top = image[22:70, 32:-32].astype(np.float32)
    strip = cv2.blur(top, (7, 3))
    dark = np.percentile(strip[:16], 80, axis=0) < 36
    quiet = np.mean(np.abs(strip - cv2.blur(strip, (7, 7))), axis=0) < 0.35

    def span(mask):
        return int(np.max(np.diff(np.flatnonzero(~np.r_[False, mask, False]))) - 1)

    width = span(dark)
    smooth = int(quiet.sum())
    if width >= 40 and ridge["count"] >= 12:
        flag = "dark"
    elif smooth > 190 and ridge["count"] >= 45 and ridge["span"] >= 195:
        flag = "graded"
    elif ridge["count"] >= 30 and ridge["span"] >= 120:
        # Strong local transitions can survive flare where neither a
        # darkness threshold nor a smooth top strip survives.
        flag = "edge"
    else:
        flag = "weak"
    return flag, width, smooth


def wide_references(chosen, trials):
    results = defaultdict(list)
    for line in (CACHE.parent / "scale.jsonl").read_text().splitlines():
        ref, key, (p, n, e) = json.loads(line)
        results[key].append(dict(source=ref, pose=p, inliers=n, median=e))
    for key, rows in results.items():
        rows.sort(key=lambda r: -r["inliers"])
        trials[key]["wide_checks"] = rows
        if key not in chosen and rows[0]["inliers"] >= 12:
            chosen[key] = dict(basis="wide reference", estimated=True, **rows[0])


def propagate(chosen, trials, positions, graph, lens):
    # Fill vertical strips, overlapping sweeps and repeated views on
    # different magazines. Insist on the same site and session.
    for level in range(8):
        updates = {}
        for key in sorted(graph):
            if key in chosen or lens[key] != 500:
                continue
            options = []
            for ref, link in graph[key].items():
                if ref not in chosen or trials[ref]["site"] != trials[key]["site"]:
                    continue
                if positions[ref]["eva"] != positions[key]["eva"]:
                    continue
                if link["inliers"] < 15 or link["held"] < 5 or link["median"] > 0.032:
                    continue
                p = apply(link, chosen[ref]["pose"])
                if p:
                    options.append(
                        dict(
                            reference=ref,
                            pose=p,
                            depth=chosen[ref].get("depth", 0) + 1,
                            **{k: link[k] for k in ("inliers", "held", "median")},
                        )
                    )
            if options:
                options.sort(key=lambda a: -a["inliers"])
                trials[key]["strip_checks"] = options
                best = options[0]
                if all(abs((o["pose"][0] - best["pose"][0] + 180) % 360 - 180) < 0.55 for o in options):
                    updates[key] = dict(basis="strip overlap", estimated=True, **best)
        if not updates:
            break
        chosen.update(updates)


def complete(chosen, trials, positions, horizons, audit, rebuild=False):
    lens = {row["id"]: row["lens"] for row in audit}
    keys = {int(k[8:]): k for k in trials if k[8:].isdigit()}
    if rebuild:
        from collect_ridges import collect_hatch, collect_references

        collect_hatch()
    hatch(chosen, trials)
    if rebuild:
        collect_references(chosen, trials, lens)
    graph = edges(lens)
    sweeps(chosen, trials, graph)
    fragments(chosen, trials, keys)
    strips(chosen, trials, keys, graph)
    wide_references(chosen, trials)
    propagate(chosen, trials, positions, graph, lens)
    shadows(chosen, trials)
    for k, v in chosen.items():
        if "reference" in v and "depth" not in v:
            v["depth"] = 1 + chosen[v["reference"]].get("depth", 0)
        if not np.any(trials[k]["grid"]):
            trials[k].update(grid=grid(k).round(6).tolist(), grid_from="adjacent magazine frames")
            assert np.any(trials[k]["grid"])
            v["estimated"] = True

    review = {r["id"]: r for r in table(EVIDENCE / "sky_review.tsv")}
    if set(review) != set(horizons):
        raise ValueError("Sky review does not cover this inventory")
    for k, r in horizons.items():
        with np.load(CACHE / (k + ".npz")) as scan:
            if review[k]["sha256"] != r["sha256"] or str(scan["sha"]) != r["sha256"]:
                raise ValueError("Scan changed", k)
            flag, dark, quiet = detect(scan["image"], r)
        r["audit"] = [flag, dark, quiet, review[k]["skyline"], chosen.get(k, {}).get("basis", "")]
    missing = [k for k, r in review.items() if r["skyline"] != "no" and k not in chosen]
    if missing:
        raise ValueError("Unlocated sky candidates", missing)
