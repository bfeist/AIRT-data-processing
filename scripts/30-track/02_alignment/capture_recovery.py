"""Recover capture registration when the ordinary blind searches are inconclusive.

Test the file-end hypothesis using independent audio. Never infer a delay from
file length alone. Keep the earlier measurements and all acquisition times.
"""
from pathlib import Path

import numpy as np
from scipy import fft, ndimage, signal
import soundfile as sf

import flutter_alignment as audit
from tape_metadata import digest, encoded, portable, put, read

FRACTIONS = (.025, .155, .29, .375, .48, .565, .675, .755, .865, .975)
LONG = (.095, .545, .89)
METHOD = "boundary-audio-v1"


def proposed(inv, parent):
    if parent["source_key"] != audit.source_key(inv) or parent["tape"] != inv["tape"]:
        raise ValueError("Changed capture recovery inputs")
    reference_ends = [r["end_seconds"]-parent["channels"][str(r["channel"])]["end_delta_seconds"]
                      for r in inv["channels"]]
    if np.ptp(reference_ends) > 1e-6 or parent["action"] != "review":
        raise ValueError("Inconsistent capture boundary evidence")
    rows = []
    for row in inv["channels"]:
        item = parent["channels"][str(row["channel"])]
        frames = item["delayed_frames"]
        if frames is None:
            frames = round(item["end_delta_seconds"] * row["sample_rate"])
        delay = frames / row["sample_rate"]
        rows.append(dict(row, start_seconds=row["start_seconds"]-delay,
                         end_seconds=row["end_seconds"]-delay, proposed_frames=frames))
    return rows


def epochs(rows):
    first = max(r["start_seconds"] for r in rows)
    last = min(r["end_seconds"] for r in rows)
    if last-first < 3000 or any(r["sample_rate"] != 8000 for r in rows):
        raise ValueError("Need separate alignment review for short or non-8 kHz originals")
    starts = [round(first + (last-first)*f) for f in FRACTIONS]
    long = [round(first + (last-first-640)*f) for f in LONG]
    return starts, long


def broadband(rows, parent, windows):
    starts, _ = epochs(rows)
    if [w["start_seconds"] for w in windows] != starts:
        raise ValueError("Wrong capture recovery epochs")
    # Use a single, common reference group even if no group had a majority.
    # Require distinct audio and direct matches back to the group at zero.
    refs = {}
    for i, row in enumerate(rows):
        if not row["proposed_frames"]:
            refs.setdefault(tuple(w["fingerprints"][i] for w in windows), row["channel"])
    anchors = set(refs.values())
    decisions = {k: dict(v) for k, v in parent["channels"].items()}
    for row in rows:
        ch = row["channel"]
        if ch not in parent["unresolved"]:
            continue
        votes = []
        for w in windows:
            offsets = [d if ch == j else -d for i, j, d, _ in w["edges"]
                       if (ch == j and i in anchors) or (ch == i and j in anchors)]
            votes.append(audit.mode(offsets))
        good = [v is not None and abs(v) <= audit.TOL for v in votes]
        if (sum(good) >= 6 and all(any(good[i:j]) for i, j in ((0, 3), (3, 7), (7, 10)))
                and sum(v is not None and abs(v) > .012 for v in votes) <= 1):
            accept(decisions[str(ch)], row, "independent broadband epochs", votes)
    return decisions


def accept(item, row, method, residuals):
    frames = row["proposed_frames"]
    item.update(state="offset" if frames else "aligned", delayed_frames=frames,
                confirmation=method, residuals_s=residuals)


def spectrum(row, start, weights):
    first = round((start-row["start_seconds"])*8000)
    x, sr = sf.read(row["path"], start=first, frames=64*8000, dtype="float32")
    if sr != 8000 or len(x) != 64*8000 or not np.isfinite(x).all():
        raise ValueError("Invalid capture confirmation samples")
    window, mask = weights
    v = fft.rfft(x*window)
    return v*mask/np.maximum(abs(v), ndimage.uniform_filter1d(abs(v), 511)+1e-9)


def coherent(target, donors, start):
    """Stack ten independent cross spectra per donor, then pool peak energy."""
    size = 64*8000
    hz = fft.rfftfreq(size, 1/8000)
    mask = (hz > 220) & (hz < 3500) & (abs(hz-60*np.round(hz/60)) > 4)
    weights = signal.windows.tukey(size, .15).astype("f"), mask
    cross = np.zeros((len(donors), len(mask)), np.complex64)
    for t in range(start, start+640, 64):
        x = spectrum(target, t, weights)
        for i, row in enumerate(donors):
            cross[i] += x*spectrum(row, t, weights).conj()
    limit = 15*8000
    c = fft.irfft(cross, axis=1)
    c = np.c_[c[:, -limit:], c[:, :limit+1]]
    power = np.square(c.astype(float))
    power /= np.maximum(power.mean(axis=1, keepdims=True), 1e-20)
    total = power.sum(axis=0)
    k = int(total.argmax())
    outside = total[abs(np.arange(len(total))-k) > 400]
    return dict(start=start, lag_samples=k-limit,
                score=round(float((total[k]-total.mean())/max(total.std(), 1e-9)), 2),
                ratio=round(float(total[k]/max(outside.max(), 1e-9)), 3),
                contributors=int((power[:, k] > 4).sum()))


def independent_donors(rows, decisions, windows):
    donors = {}
    for i, row in enumerate(rows):
        if decisions[str(row["channel"])]["state"] != "unresolved":
            donors.setdefault(tuple(w["fingerprints"][i] for w in windows), row)
    return list(donors.values())


def resolve(rows, parent, windows, stacks):
    decisions = broadband(rows, parent, windows)
    _, times = epochs(rows)
    donors = independent_donors(rows, decisions, windows)
    for row in rows:
        key = str(row["channel"])
        item = decisions[key]
        if item["state"] != "unresolved" or key not in stacks:
            continue
        hits = stacks[key]
        # Weak-signal confirmation cannot override repeated contrary audio.
        contrary = 0
        for w in windows:
            lag = audit.mode([d if j == row["channel"] else -d for i, j, d, _ in w["edges"]
                              if row["channel"] in (i, j)])
            contrary += lag is not None and abs(lag) > audit.TOL
        if (not contrary and len(donors) > len(rows)/2 and [h["start"] for h in hits] == times
                and all(abs(h["lag_samples"]) <= 8 and h["score"] >= 15 and h["ratio"] >= 1.5
                        and h["contributors"] >= 3 for h in hits)
                and np.ptp([h["lag_samples"] for h in hits]) <= 2):
            accept(item, row, "coherent broadband energy at independent epochs",
                   [h["lag_samples"]/8000 for h in hits])
    held = [int(k) for k, v in decisions.items() if v["state"] == "unresolved"]
    action = "review" if held else "retrace" if any(v["delayed_frames"] for v in decisions.values()) else "reuse"
    return dict(channels=decisions, unresolved=held, action=action)


def verify(inv, report):
    if (report["recovery_method"] != METHOD or report["source_key"] != audit.source_key(inv)
            or report["tape"] != inv["tape"]):
        raise ValueError("Wrong capture recovery edition")
    rows = proposed(inv, report["prior"])
    result = resolve(rows, report["prior"], report["recovery_windows"], report["stacks"])
    if any(report[k] != v for k, v in result.items()):
        raise ValueError("Capture recovery decisions disagree with measurements")


def recover(inv, parent, root):
    parent = portable(parent)
    rows = proposed(inv, parent)
    starts, times = epochs(rows)
    key = digest(Path(__file__))
    folder = root / "recovery" / inv["tape"] / parent["source_key"][:20]
    path = folder / (key[:20]+".json")
    if path.is_file():
        report = read(path)
        if report["prior"] != parent or report["implementation"] != key:
            raise ValueError("Changed capture recovery evidence")
        verify(inv, report)
        return report
    windows = [audit.measurements(rows, start) for start in starts]
    decisions = broadband(rows, parent, windows)
    donors = independent_donors(rows, decisions, windows)
    stacks = {}
    if len(donors) > len(rows)/2:
        for row in rows:
            if decisions[str(row["channel"])]["state"] == "unresolved":
                stacks[str(row["channel"])] = [coherent(row, donors, t) for t in times]
    if audit.source_key(audit.inventory(inv["input"])) != parent["source_key"]:
        raise ValueError("Originals changed during capture recovery")
    report = dict(tape=inv["tape"], source_key=parent["source_key"], prior=parent,
                  recovery_method=METHOD, implementation=key, recovery_windows=windows, stacks=stacks,
                  **resolve(rows, parent, windows, stacks))
    put(path, encoded(report))
    return report
