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
LEGACY = "boundary-audio-v1"
V2 = "boundary-audio-v2"
METHOD = "boundary-audio-v3"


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
        if consistent(votes):
            accept(decisions[str(ch)], row, "independent broadband epochs", votes)
    return decisions


def consistent(votes):
    good = [v is not None and abs(v) <= audit.TOL for v in votes]
    return (sum(good) >= 6 and all(any(good[i:j]) for i, j in ((0, 3), (3, 7), (7, 10)))
            and sum(v is not None and abs(v) > .012 for v in votes) <= 1)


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


def coherent(target, donors, start, seconds=640):
    """Stack independent cross spectra per donor, then pool peak energy."""
    size = 64*8000
    hz = fft.rfftfreq(size, 1/8000)
    mask = (hz > 220) & (hz < 3500) & (abs(hz-60*np.round(hz/60)) > 4)
    weights = signal.windows.tukey(size, .15).astype("f"), mask
    cross = np.zeros((len(donors), len(mask)), np.complex64)
    for t in range(start, start+seconds, 64):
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


def confirmed_donors(rows, decisions, windows):
    """Use every independent first-pass confirmation on its measured clock."""
    donors = []
    for row in independent_donors(rows, decisions, windows):
        delay = decisions[str(row["channel"])]["delayed_frames"]
        adjustment = (row["proposed_frames"]-delay)/8000
        donors.append(dict(row, start_seconds=row["start_seconds"]+adjustment,
                           end_seconds=row["end_seconds"]+adjustment, proposed_frames=delay))
    return donors


def boundary_votes(row, delay, donors, windows):
    """Convert residual edges from the original endpoint test to a new hypothesis."""
    ch = row["channel"]
    votes = []
    for w in windows:
        offsets = {}
        for i, j, d, _ in w["edges"]:
            if ch not in (i, j):
                continue
            other, lag = (i, d) if j == ch else (j, -d)
            if other in donors:
                offsets[other] = lag + (row["proposed_frames"]-delay+donors[other])/8000
        votes.append(audit.mode(list(offsets.values())))
    return votes


def alternate_boundaries(rows, decisions, windows, stacks):
    """Replay signed edges on actual alternative endpoints, using only verified donors.

    A group of files can end slightly before the majority, yet start in sync.
    A different group may share that earlier end and have a real start offset.
    Test each candidate against both the original blind search and ten new epochs.
    """
    anchors = independent_donors(rows, decisions, windows)
    refs = {r["channel"]: r for r in anchors if decisions[str(r["channel"])]["delayed_frames"] == 0}
    if len(refs) <= len(rows)/2:
        return
    signatures = {r["channel"]: tuple(w["fingerprints"][i] for w in windows) for i, r in enumerate(rows)}
    groups = {}
    for r in rows:
        if decisions[str(r["channel"])]["delayed_frames"] != 0:
            end = round(r["end_seconds"]*8000)+r["proposed_frames"]
            groups.setdefault(end, []).append(r)
    for end, group in groups.items():
        if not any(decisions[str(r["channel"])]["state"] == "unresolved" for r in group):
            continue
        # A nonzero alternative needs a repeated, independently aligned file boundary.
        ends = [round(r["end_seconds"]*8000) for r in refs.values()]
        candidates = {0} | {end-e for e in set(ends) if ends.count(e) >= 3}
        measured = {}
        for delay in candidates:
            donors = {ch: 0 for ch in refs}
            seen = {signatures[ch] for ch in refs}
            accepted = {}
            for _ in range(2):
                # First establish direct links to the zero group. Then allow one
                # hop through distinct, directly confirmed members of this bank.
                for row in group:
                    ch = row["channel"]
                    if ch in accepted:
                        continue
                    prior = decisions[str(ch)].get("epoch_lags_seconds", [])
                    residuals = [v-delay/8000 for v in prior if v is not None]
                    if (sum(abs(v) <= audit.TOL for v in residuals) < 2
                            or sum(abs(v) > audit.TOL for v in residuals) > 1):
                        continue
                    # A majority of strong independent stacks at a different
                    # delay contradicts this hypothesis even if speech matches.
                    contrary = [h for h in stacks.get(str(ch), []) if strong(h)
                                and abs(h["lag_samples"]+row["proposed_frames"]-delay) > 8000*audit.TOL]
                    if len(contrary) >= 2:
                        continue
                    votes = boundary_votes(row, delay, donors, windows)
                    if consistent(votes):
                        accepted[ch] = votes
                if len(accepted) == len(group) or not accepted:
                    break
                for r in group:
                    ch = r["channel"]
                    if ch in accepted and signatures[ch] not in seen:
                        donors[ch] = delay-r["proposed_frames"]
                        seen.add(signatures[ch])
            if len(accepted) == len(group):
                measured[delay] = accepted
        if len(measured) == 1:
            delay, votes = measured.popitem()
            for row in group:
                ch = row["channel"]
                accept(decisions[str(ch)], dict(row, proposed_frames=delay),
                       "blind and broadband matches at a common alternative boundary", votes[ch])


def extended_epochs(rows):
    first = max(r["start_seconds"] for r in rows)
    last = min(r["end_seconds"] for r in rows)-1920
    if last-first < 8000:
        return []
    return [round(first+(last-first)*f) for f in (.15, .42, .80)]


def strong(hit):
    return hit["score"] >= 15 and hit["ratio"] >= 1.5 and hit["contributors"] >= 3


def can_extend(hits, times):
    return ([h["start"] for h in hits] == times and all(abs(h["lag_samples"]) <= 8 for h in hits)
            and np.ptp([h["lag_samples"] for h in hits]) <= 2)


def measured_boundary(row, rows, parent, windows, hits, times):
    """Test a small residual against independent native-rate and broadband evidence."""
    epochs = parent.get("epochs", [])
    if (len(epochs) != 5 or len({w["start_seconds"] for w in epochs}) != 5
            or [h["start"] for h in hits] != times or not all(strong(h) for h in hits)):
        return None
    residual = hits[0]["lag_samples"]
    if not 0 < abs(residual) <= audit.TOL*8000 or any(h["lag_samples"] != residual for h in hits):
        return None
    key = str(row["channel"])
    delay = row["proposed_frames"] + residual
    # Require a separately resolved channel with this same start offset and
    # file end. Never let a newly recovered channel confirm another one.
    donors = independent_donors(rows, parent["channels"], windows)
    anchors = {r["channel"] for r in donors if r["proposed_frames"] == 0}
    if len(anchors) <= len(rows)/2 or not any(
            r["proposed_frames"] == delay and
            abs((r["end_seconds"]-row["end_seconds"])*8000 + residual) < .5 for r in donors):
        return None
    for epoch in epochs:
        matches = {ch for ch, lag, _ in epoch["hits"].get(key, [])
                   if ch in anchors and round(lag*8000) == delay}
        if len(matches) <= len(anchors)/2:
            return None
    prior = parent["channels"][key]["epoch_lags_seconds"]
    if sum(v is not None and abs(v-delay/8000) > .012 for v in prior) > 1:
        return None
    votes = boundary_votes(row, delay, {r["channel"]: 0 for r in donors}, windows)
    if consistent(votes):
        return delay, votes


def resolve(rows, parent, windows, stacks, *, extended=None, measured=False):
    decisions = broadband(rows, parent, windows)
    _, times = epochs(rows)
    donors = independent_donors(rows, decisions, windows)
    if extended is not None:
        alternate_boundaries(rows, decisions, windows, stacks)
    for row in rows:
        key = str(row["channel"])
        item = decisions[key]
        if item["state"] != "unresolved" or key not in stacks:
            continue
        hits, expected = stacks[key], times
        if measured:
            match = measured_boundary(row, rows, parent, windows, hits, times)
            if match:
                delay, votes = match
                accept(item, dict(row, proposed_frames=delay),
                       "native-rate majority and coherent stacks at a confirmed boundary", votes)
                continue
        if extended is not None and key in extended:
            if not can_extend(hits, times):
                raise ValueError("Extended measurement lacks consistent initial peaks")
            hits, expected = extended[key], extended_epochs(rows)
        # Weak-signal confirmation cannot override repeated contrary audio.
        contrary = 0
        for w in windows:
            lag = audit.mode([d if j == row["channel"] else -d for i, j, d, _ in w["edges"]
                              if row["channel"] in (i, j)])
            contrary += lag is not None and abs(lag) > audit.TOL
        if (not contrary and len(donors) > len(rows)/2 and expected and can_extend(hits, expected)
                and all(strong(h) for h in hits)):
            accept(item, row, "coherent broadband energy at independent epochs",
                   [h["lag_samples"]/8000 for h in hits])
    held = [int(k) for k, v in decisions.items() if v["state"] == "unresolved"]
    action = "review" if held else "retrace" if any(v["delayed_frames"] for v in decisions.values()) else "reuse"
    return dict(channels=decisions, unresolved=held, action=action)


def verify(inv, report):
    if (report["recovery_method"] not in (LEGACY, V2, METHOD) or report["source_key"] != audit.source_key(inv)
            or report["tape"] != inv["tape"]):
        raise ValueError("Wrong capture recovery edition")
    rows = proposed(inv, report["prior"])
    extended = report.get("extended_stacks", {}) if report["recovery_method"] != LEGACY else None
    result = resolve(rows, report["prior"], report["recovery_windows"], report["stacks"],
                     extended=extended, measured=report["recovery_method"] == METHOD)
    if any(report[k] != v for k, v in result.items()):
        raise ValueError("Capture recovery decisions disagree with measurements")


def recover(inv, parent, root, *, previous=None):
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
    reuse = (previous and previous.get("recovery_method") in (LEGACY, V2) and previous.get("prior") == parent)
    if reuse:
        verify(inv, previous)
    windows = previous["recovery_windows"] if reuse else [audit.measurements(rows, start) for start in starts]
    decisions = broadband(rows, parent, windows)
    donors = independent_donors(rows, decisions, windows)
    stacks = previous["stacks"] if reuse else {}
    if not reuse and len(donors) > len(rows)/2:
        for row in rows:
            if decisions[str(row["channel"])]["state"] == "unresolved":
                stacks[str(row["channel"])] = [coherent(row, donors, t) for t in times]
    result = resolve(rows, parent, windows, stacks, extended={}, measured=True)
    # No extended result may feed another. Freeze the reference set after
    # the ordinary weak-signal and alternative-boundary checks have finished.
    donors = confirmed_donors(rows, result["channels"], windows)
    extended = {}
    for row in rows:
        ch = str(row["channel"])
        # More integration time only when the original three blind peaks
        # already agree, including weak signals on otherwise quiet tracks.
        if (row["channel"] in result["unresolved"] and len(donors) > len(rows)/2
                and can_extend(stacks.get(ch, []), times) and extended_epochs(rows)):
            extended[ch] = [coherent(row, donors, t, 1920) for t in extended_epochs(rows)]
    if audit.source_key(audit.inventory(inv["input"])) != parent["source_key"]:
        raise ValueError("Originals changed during capture recovery")
    report = dict(tape=inv["tape"], source_key=parent["source_key"], prior=parent,
                  recovery_method=METHOD, implementation=key, recovery_windows=windows, stacks=stacks,
                  extended_stacks=extended, **resolve(rows, parent, windows, stacks, extended=extended, measured=True))
    put(path, encoded(report))
    return report
