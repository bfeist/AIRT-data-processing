"""Choose the dominant matched signal where direct signed IRIG row evidence is mixed."""

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import soundfile as sf
from irig_rows import RATE, WINDOW, key, withheld
from scipy import signal
from tape_metadata import encoded, put, read


def component(target, peer, lag):
    """RMS of the peer's coherent contribution on this target, in linear units."""
    shift = round(lag * RATE)
    a = target[max(0, -shift) :]
    b = peer[max(0, shift) :]
    size = RATE // 4
    n = min(len(a), len(b)) // size * size
    a, b = a[:n].reshape(-1, size), b[:n].reshape(-1, size)
    xy = (a * b).sum(axis=1)
    xx, yy = (a * a).sum(axis=1), (b * b).sum(axis=1)
    # Suppress accidental matches within unrelated overlapping conversations.
    good = xy**2 > 0.25**2 * xx * yy
    return float(np.sqrt(np.sum(xy[good] ** 2 / yy[good]) / n))


def requests(data, rows, events, gap):
    """Use the initial independent row estimates, never propagate an inference."""
    groups = defaultdict(list)
    step = next(iter(rows.values()))[0]["stop"]
    uncertain = {int(c) for c, parts in rows.items() if any(p["row"] == "?" for p in parts)}
    for at, a, b, lag, score, db, rival, other, words in events:
        if withheld(at):
            continue
        k = int((at + WINDOW / 2) / step)
        for c, p, delta in ((a, b, lag), (b, a, -lag)):
            if c not in uncertain:
                continue
            peer = rows[str(p)][k]
            if peer["confidence"] != "high":
                continue
            if abs(delta) < 0.012 and (not words or abs(p - c) == 1):
                continue
            center = peer.get("family_gap_s", gap)
            if center is None:
                continue
            advance = (center if peer["row"] == "L" else 0) - delta
            if min(abs(advance), abs(advance - center)) <= 0.012:
                groups[at].append([c, p, k, "L" if advance > center / 2 else "E", delta, bool(words)])
    return groups


def projections(root, data, channels, groups, workers, status):
    identity = key([key(data), sorted(groups.items()), "projection-1"])
    path = root / f"component-{identity[:16]}.json"
    if not path.exists():
        by_id = {c["channel"]: c for c in channels}
        filt = signal.butter(4, [450, 2850], fs=RATE, btype="bandpass", output="sos")

        def window(at):
            waves = {}
            result = []
            for c, p, k, side, lag, text in groups[at]:
                for ch in (c, p):
                    if ch not in waves:
                        rec = by_id[ch]
                        start = round((at - rec["origin_s"]) * RATE)
                        if start < 0:
                            waves[ch] = None
                            continue
                        x = sf.read(rec["wav"], start=start, frames=WINDOW * RATE)[0]
                        waves[ch] = signal.sosfilt(filt, x) if len(x) == WINDOW * RATE else None
                if waves[c] is None or waves[p] is None:
                    continue
                amp = component(waves[c], waves[p], lag)
                if amp > 0:
                    result.append([at, c, p, k, side, lag, text, round(amp, 10)])
            return result

        records = []
        if status:
            status.stage("07 matched signal levels")
        with ThreadPoolExecutor(max_workers=min(workers, 8)) as pool:
            for i, batch in enumerate(pool.map(window, sorted(groups)), 1):
                records.extend(batch)
                if status and (i % 40 == 0 or i == len(groups)):
                    status.progress(i, len(groups), "mixed channels", "windows")
        put(path, encoded({"identity": identity, "records": records, "checksum": key(records)}))
    saved = read(path)
    if saved["identity"] != identity or saved["checksum"] != key(saved["records"]):
        raise ValueError("Changed matched level evidence")
    return saved["records"]


def strength(records):
    # Multiple monitors of one window must not inflate its weight.
    peak = defaultdict(float)
    for at, _, _, _, _, _, _, amp in records:
        peak[at] = max(peak[at], amp)
    values = list(peak.values())
    return {
        "windows": len(peak),
        "peers": sorted({r[2] for r in records}),
        "speech": len({r[0] for r in records if r[6]}),
        "signed": len({r[0] for r in records if abs(r[5]) > 0.5}),
        "median_rms": float(np.median(values)) if peak else 0.0,
        "energy": sum(v * v for v in values),
    }


def winner(stats):
    """Require signed support and either a clear energy lead or stronger typical matches."""
    supported = [
        s
        for s, level in stats.items()
        if level["windows"] >= 4 and level["signed"] >= 2 and len(level["peers"]) >= 2 and level["speech"]
    ]
    if not supported:
        return None
    best = max(supported, key=lambda s: stats[s]["energy"])
    a, b = stats[best], stats["E" if best == "L" else "L"]
    if a["energy"] > 2 * b["energy"] or (
        a["energy"] > b["energy"] and a["median_rms"] > 1.5 * b["median_rms"]
    ):
        return best
    return None


def resolve(rows, records):
    """Choose dominant rows once, with separate labels for sparse and mixed spans."""
    lookup = defaultdict(list)
    for record in records:
        lookup[str(record[1]), record[4]].append(record)
    for ch, parts in rows.items():
        levels = {s: strength(lookup[ch, s]) for s in "EL"}
        main = winner(levels)
        clean = [i for i, p in enumerate(parts) if p["row"] != "?"]
        for k, p in enumerate(parts):
            p.update(direct_row=p["row"], basis="timecode" if p["confidence"] == "clock" else "measured")
            if levels["E"]["windows"] + levels["L"]["windows"]:
                p["levels"] = {s: strength([r for r in lookup[ch, s] if r[3] == k]) for s in "EL"}
                p["channel_dominance"] = {"row": main, "support": levels}
        if len(clean) == len(parts):
            continue
        if not main and clean and len({parts[i]["row"] for i in clean}) == 1:
            main = parts[clean[0]]["row"]
        for k, p in enumerate(parts):
            direct = p["direct_row"]
            side = direct
            if "levels" in p:
                local = winner(p["levels"])
                # An isolated, much fainter opposite feed amid a run is a poor
                # indication of a switch. Keep sustained independent changes.
                if direct != "?" and main and main != direct:
                    adjacent = any(abs(j - k) == 1 and parts[j]["direct_row"] == direct for j in clean)
                    if not adjacent and p["levels"][direct]["median_rms"] < 0.5 * levels[main]["median_rms"]:
                        side = main
                        p["basis"] = "held-weaker-opposite"
                elif direct == "?" and main and (local or len({parts[j]["direct_row"] for j in clean}) < 2):
                    side = main
                    p["basis"] = "mixed-dominant" if p["reason"] == "conflicting rows" else "inferred"
                    if (
                        local
                        and local != main
                        and any(
                            0 <= j < len(parts) and winner(parts[j]["levels"]) == local
                            for j in (k - 1, k + 1)
                        )
                    ):
                        side = local
                        p["basis"] = "sustained-dominant"
            if side == "?":
                if clean:
                    side = parts[min(clean, key=lambda j: abs(j - k))]["direct_row"]
                    p["basis"] = "held"
                else:
                    p["basis"] = "unresolved"
                    continue
            if side != direct:
                p.update(row=side, confidence="inferred")
                if side == "L":
                    signed = [r for r in lookup[ch, side] if abs(r[5]) > 0.5]
                    # Only use delays measured on this channel in the chosen direction.
                    local = [r for r in signed if r[3] == k]
                    if signed:
                        source = local if len({r[0] for r in local}) >= 4 else signed
                        delays = defaultdict(list)
                        for r in source:
                            delays[r[0]].append(abs(r[5]))
                        p["applied_gap_s"] = float(np.median([np.median(v) for v in delays.values()]))
                        p["gap_basis"] = "interval" if source is local else "channel"
                    else:
                        chosen = min(
                            (j for j in clean if parts[j]["direct_row"] == "L"), key=lambda j: abs(j - k)
                        )
                        p["applied_gap_s"] = parts[chosen]["dominant_gap_s"]
                        p["gap_basis"] = f"held from {chosen}"


def assess(rows, gap, audit, warnings):
    """Keep local exceptions visible. Block a missing family or broad validation failure."""
    issues = {}
    if gap is None:
        issues["tape"] = ["no isolated stagger family"]
    complete = [ch for ch, parts in rows.items() if all(p["row"] != "?" for p in parts)]
    if len(complete) * 2 <= len(rows):
        issues["tape"] = ["insufficient resolved channels"]
    checks = defaultdict(list)
    parts = next(iter(rows.values()))
    variable = "family_gap_s" in parts[0]
    for at, a, b, lag, residual, *_ in audit:
        center = parts[int((at + WINDOW / 2) / parts[0]["stop"])]["family_gap_s"] if variable else gap
        if residual is not None and center and abs(abs(lag) - center) < 0.012:
            checks[at].append(abs(residual))
    if len(checks) < 2 or np.median([np.median(v) for v in checks.values()]) > 0.025:
        issues["validation"] = ["insufficient or inconsistent independent stagger verification"]
    if variable:
        passing = 0
        for part in parts:
            values = [np.median(v) for at, v in checks.items() if part["start"] <= at + WINDOW / 2 < part["stop"]]
            if len(values) >= 2 and np.median(values) <= .025:
                passing += 1
        if passing < .8 * len(parts):
            issues["validation"] = ["insufficient independent interval verification"]
    for ch, parts in rows.items():
        for i, p in enumerate(parts):
            if p["basis"] not in ("measured", "timecode"):
                warnings.setdefault(ch, []).append(
                    f"{i} {p['basis']}: {p['reason'] or 'weak opposing signal'}"
                )
    return issues
