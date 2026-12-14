"""Read-only leave-replays-out checks against retained Apollo 15 timing evidence."""

import csv
import json
import sys
from pathlib import Path

import numpy as np
from sg_replay import HERE, WINDOWS, output_time

sys.path.insert(0, str(HERE / "scripts/sg-audio/03_sg-internetarchive-respeed"))
sys.path.insert(0, str(HERE / "scripts/30-track/07_retime"))
import sg_curve
import sg_drift_fit as drift

META = Path("F:/30-track-processing-metadata/Apollo_15")
LATE = HERE / ".local/mission_data/sg/ia_584_601/extended_drift_maps.json"


def rows(path):
    with path.open(encoding="utf-8-sig") as f:
        yield from csv.DictReader(f, delimiter="\t")


def sensitivity():
    maps = {int(r["reel"][:3]): r for r in json.loads(LATE.read_text())["reels"]}
    catalog = json.loads((drift.CATALOG / "sg_drift_maps.json").read_text())
    assert all(maps[int(r["reel"][:3])] == r for r in catalog["reels"])
    anchors = list(rows(drift.ANCHORS))
    windows = {}
    for number, start, end, *_ in WINDOWS:
        # The acoustic searches deliberately extend a little into live programming.
        end = {
            (561, 1284): 1773.56,
            (566, 6734): 6766.84,
            (574, 1269): 1348.54,
            (574, 2103): 2180.55,
        }.get((number, start), end)
        windows.setdefault(number, []).append((start, end))
    times = {}
    for number, spans in windows.items():
        reel = maps[number]
        used = [
            a
            for a in anchors
            if a["reel"] == reel["reel"] and a["status"] in drift.WEIGHT
        ]
        clean = [
            a
            for a in used
            if not any(lo <= float(a["source_s"]) < hi for lo, hi in spans)
        ]
        base, test = [
            drift.fit_reel(reel, data, [], catalog["mission_rate_ppm"])
            for data in (used, clean)
        ]
        assert base["drift_coefficients_s"] == reel["drift_coefficients_s"]
        assert base["segments"] == reel["segments"]
        grid = np.linspace(0, reel["duration_s"], 1001)
        delta = output_time(test, grid) - output_time(base, grid)
        t, y, w, segment, *_ = test["_arrays"]
        fixed = drift.Fit(t, y, w, segment, base["degree"], reel["duration_s"], None)
        same_degree = output_time(
            dict(reel, drift_coefficients_s=fixed.poly), grid
        ) - output_time(base, grid)
        print(
            number,
            "removed",
            base["anchors"] - test["anchors"],
            "degree",
            base["degree"],
            test["degree"],
            "same degree change s",
            round(abs(same_degree).max(), 5),
            "max drift change s",
            round(abs(delta).max(), 4),
            "endpoint ppm changes",
            *[round(test[k] - base[k], 2) for k in ("rate_start_ppm", "rate_end_ppm")],
        )
        for s in reel["segments"]:
            for lo, hi in spans:
                a, b = max(lo, s["source_start_s"]), min(hi, s["source_end_s"])
                if a < b:
                    key = f"ia:{reel['reel']}:{s['segment']}"
                    times.setdefault(key, []).append(
                        (
                            output_time(reel, a) + s["constant_s"],
                            output_time(reel, b) + s["constant_s"],
                        )
                    )
    # Delayed PAO transmission on the time-coded 640 and 644 mixes. Allow for the PAO minute rounding.
    times["nara"] = [(695100, 696886), (218 * 3600 + 58 * 60, 219 * 3600 + 5 * 60)]
    return times


def test_tape(folder, windows):
    table = folder / "anchors/events.tsv"
    if not table.exists():
        return
    matches = {(float(e["t"]), float(e["g"])): e for e in rows(table)}
    if not any(
        e["bkey"] in windows
        or (
            e["ref_kind"] == "nara"
            and any(a <= float(e["g"]) < b for a, b in windows["nara"])
        )
        for e in matches.values()
    ):
        return
    data = json.loads((folder / "curve.json").read_text())
    plan = json.loads((folder / "plan.json").read_text())
    if "curve" not in data:
        irig = data["anchors"]
        t = [r["input_seconds"] for r in irig]
        g = [r["get_s"] for r in irig]
        errors = [
            y - np.interp(x, t, g)
            for (x, y), e in matches.items()
            if any(a <= y < b for a, b in windows.get(e["bkey"], []))
        ]
        print(
            plan["tape"],
            plan["method"],
            "IRIG rms ms",
            [
                round(s["frame_residual_rms_ms"], 3)
                for s in plan["get_placement"]["segments"]
            ],
            "replay text candidates",
            len(errors),
            "vs IRIG seconds p10/50/90",
            np.round(np.percentile(errors, [10, 50, 90]), 3) if errors else "-",
        )
        return
    curve = data["curve"]
    offsets = plan["ia_segment_offsets_s"]
    # Use the actual retained positions, including audio and journal. Hold the fitted
    # reference offsets fixed. Quindar rate rows are absent from this archive.
    positions = []
    for row in data["anchors"]:
        t, g = row["input_seconds"], row["get_s"]
        kind = row["kind"]
        ref = row["ref_kind"]
        if kind == "text":
            event = matches[t, g]
            key = event["bkey"] or ref
            sigma = float(event["sigma_s"])
        elif kind == "journal":
            key, sigma = "journal:TEC", 0.5
        else:
            assert kind == "audio"
            key, sigma = ref, 0.02
            if ref == "ia":
                # Infer the segment from the delivered position and residual.
                offset = g - row["residual_s"] - delivered(t, curve)
                key = min(
                    (k for k in offsets if k.startswith("ia:")),
                    key=lambda k: abs(offset - offsets[k]),
                )
        remove = any(lo <= g < hi for lo, hi in windows.get(key, []))
        positions.append(
            (
                t,
                g - offsets.get(key, 0),
                sigma,
                remove,
                row["residual_s"],
                row["weight"],
            )
        )
    t, g, sigma, remove, residual, weight = np.array(positions).T
    mask = remove.astype(bool)
    tape = plan["tape"]
    for hours in (
        55.8,
        71.1,
        193.0,
        193.45,
        96.8,
        107.56,
        109.98,
        112.12,
        130,
        149.72,
        150.55,
        169.95,
        218.5,
    ):
        res = [
            r["residual_s"]
            for r in data["anchors"]
            if r["kind"] == "journal" and abs(r["get_s"] - hours * 3600) < 700
        ]
        if res:
            print(
                tape,
                hours,
                "journal",
                len(res),
                "median residual",
                round(float(np.median(res)), 3),
            )
    if not mask.any():
        return
    gaps = [(r["gap_start_s"], r["gap_end_s"]) for r in curve.get("level_ramps", [])]
    # Estimate the change about the delivered fit directly. Removing rows M
    # subtracts A_M.T W_M residual_M from the normal-equation RHS for the
    # perturbation. Keep the other weights, smoothing and offsets fixed.
    # Rate observations are unavailable, so omit their stiffness term.
    from scipy import sparse
    from scipy.sparse.linalg import spsolve

    basis = sg_curve.Basis(
        data["input_duration_seconds"], curve["knots"][1] - curve["knots"][0]
    )
    assert np.allclose(basis.knots, curve["knots"])

    def design(x, derivative=False):
        extra = []
        seg = np.searchsorted(curve["cuts_s"], x, side="right")
        for i in range(len(curve["cuts_s"])):
            extra.append(
                np.zeros_like(x) if derivative else (seg == i + 1).astype(float)
            )
        for a, b in gaps:
            u = np.clip((x - a) / (b - a), 0, 1)
            extra.append(
                6 * u * (1 - u) / (b - a) if derivative else u * u * (3 - 2 * u)
            )
        return sparse.hstack(
            [
                basis.deriv(x) if derivative else basis.value(x),
                *(v[:, None] for v in extra),
            ],
            format="csr",
        )

    A = design(t)
    w = weight / sigma**2
    scale = max(1.0, np.sum(1 / sigma**2) / basis.n)
    penalty = sparse.block_diag(
        [
            basis.penalty(sg_curve.FIT["penalty_order"]) * (curve["lam"] * scale),
            sparse.eye(A.shape[1] - basis.n) * 1e-9,
        ]
    )
    H = A.T @ sparse.diags(w * (~mask)) @ A + penalty
    delta = spsolve(H.tocsc(), -(A.T @ (mask * w * residual)))
    grid = np.arange(t.min(), t.max(), 1.0)
    diff = design(grid) @ delta
    rate = design(grid, True) @ delta
    assert np.isfinite(diff).all()
    if tape.endswith(("098", "099")):
        clock = delivered(grid, curve)
        near = (clock >= 693900) & (clock < 696900)
        print(
            tape,
            "maximum at",
            clock[np.argmax(abs(diff))],
            "local max",
            abs(diff[near]).max(),
            "median",
            np.median(abs(diff[near])),
        )
    good = mask & (weight > 0)
    print(
        tape,
        "replay positions",
        mask.sum(),
        "positive",
        good.sum(),
        "median |resid|",
        round(float(np.median(abs(residual[good]))), 3) if good.any() else "-",
        "max difference s",
        round(abs(diff).max(), 4),
        "ppm",
        round(abs(rate).max() * 1e6, 2),
    )


def delivered(t, curve):
    result = sg_curve.Curve.from_json(curve).get(np.atleast_1d(t))
    if np.ndim(t) == 0:
        result = result[0]
    for r in curve.get("level_ramps", []):
        a, b = r["gap_start_s"], r["gap_end_s"]
        x = np.clip((t - a) / (b - a), 0, 1)
        result += r["level_step_s"] * x * x * (3 - 2 * x)
    return result


if __name__ == "__main__":
    windows = sensitivity()
    for folder in sorted(META.glob("tapes/*/timing")):
        test_tape(folder, windows)
