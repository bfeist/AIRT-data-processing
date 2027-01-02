"""Measure relative record-head delays on synchronized 8 kHz Hansen audio."""

import hashlib
import itertools
import json
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import genus_jobs
import numpy as np
import soundfile as sf
from scipy import fft, signal
from tape_metadata import digest, encoded, put, read

RATE = 8000
WINDOW = 8
BLOCK = 40  # windows per checkpoint
SCAN = "irig-gcc-1"


def inventory(tape, channels, *, relative=False):
    if relative:
        flutter = read(tape.path / "flutter/plan.json")
        plan = dict(targets=[dict(channel=c["channel"], flutter_map_sha256=flutter["map"]["sha256"])
                             for c in flutter["inventory"]["channels"]],
                    evidence=dict(timecode_channel=flutter.get("interval_clock_channel")),
                    input_duration_seconds=max(c["origin_s"]+c["duration_s"] for c in channels),
                    artifacts={"timing_map.npz": flutter["map"]["sha256"]})
    else:
        plan, _ = tape.timing()
    targets = {r["channel"]: r for r in plan["targets"]}
    inputs = {}
    for c in channels:
        ch = c["channel"]
        path = tape.path / f"channels/CH{ch:02}/transcript.json"
        if not path.exists():
            raise ValueError(f"Need completed aligned transcript {path}")
        tr = read(path)
        ident, state = tr["identity"], tr["state"]
        review = read(Path(c["review_path"]))
        if (
            ident["key"] != f"tape/{tape.name}/CH{ch:02}"
            or ident["sample_rate"] != RATE
            or ident["content_sha256"] != review["audio"]["deflutter"]["sha256"]
            or ident["canonical_origin_s"] != c["origin_s"]
            or ident["map_sha256"] != review["map_sha256"]
            or ident["map_sha256"] != targets[ch]["flutter_map_sha256"]
            or not state["chunks"]
            or state["aligned_chunks"] != state["chunks"]
        ):
            raise ValueError(f"Wrong audio edition or incomplete alignment {path}")
        inputs[str(ch)] = {"identity": ident, "transcript": digest(path), "review": c["review_sha256"]}
    clock = plan["evidence"]["timecode_channel"]
    if set(map(int, inputs)) != set(targets) or (not relative and str(clock) not in inputs):
        raise ValueError("Incomplete IRIG row inventory")
    return {
        "scan": SCAN,
        "tape": tape.name,
        "channels": inputs,
        "clock": clock,
        "duration": plan["input_duration_seconds"],
        "timing": plan["artifacts"]["timing_map.npz"],
    }


def peaks(x, ids):
    # Linear GCC within +/-2 seconds. Limit spectral lines and suppress hum.
    n = RATE * (WINDOW + 2)
    f = fft.rfftfreq(n, 1 / RATE)
    band = (f > 330) & (f < 2900) & (abs((f + 30) % 60 - 30) > 4) & (abs(f - 1000) > 30)
    z = fft.rfft(x * signal.windows.tukey(x.shape[1], 0.15).astype("f"), n=n)
    z[:, ~band] = 0
    amp = abs(z)
    floor = np.median(amp[:, band], axis=1)[:, None] + 1e-9
    level = 10 * np.log10((np.minimum(amp, 8 * floor) ** 2).sum(axis=1) + 1e-20)
    z /= np.maximum(amp, floor)
    norm = np.sqrt((abs(z) ** 2).sum(axis=1) * (2 / n))
    a, b = np.triu_indices(len(ids), 1)
    for start in range(0, len(a), 12):
        u, v = a[start : start + 12], b[start : start + 12]
        cc = fft.irfft(z[u].conj() * z[v])
        cc /= np.maximum(norm[u] * norm[v], 1e-6)[:, None]
        q = np.concatenate((abs(cc[:, -2 * RATE :]), abs(cc[:, : 2 * RATE + 1])), axis=1)
        for j in np.flatnonzero(q.max(axis=1) >= 0.045):
            k = q[j].argmax() - 2 * RATE
            y, m, w = (abs(float(cc[j, i])) for i in (k - 1, k, k + 1))
            frac = 0.5 * (w - y) / max(2 * m - y - w, 1e-15)
            i = k + 2 * RATE
            q[j, max(0, i - 80) : i + 81] = 0
            other = q[j].argmax()
            yield [
                ids[u[j]],
                ids[v[j]],
                round((k + frac) / RATE, 9),
                round(float(cc[j, k]), 5),
                round(float(level[v[j]] - level[u[j]]), 2),
                round(float(q[j, other]), 5),
                (int(other) - 2 * RATE) / RATE,
            ]


def scan_block(channels, duration, block, remote_root=None):
    start = block * BLOCK * WINDOW
    count = min(BLOCK, int((duration - start) // WINDOW))
    samples = np.zeros((len(channels), count * WINDOW * RATE), "f")
    for row, c in zip(samples, channels):
        offset = round((start - c["origin_s"]) * RATE)
        with sf.SoundFile(c["wav"]) as src:
            if src.samplerate != RATE or src.channels != 1:
                raise ValueError("Need mono 8 kHz 05b")
            if -len(row) < offset < len(src):
                src.seek(max(0, offset))
                src.read(out=row[max(0, -offset) :], fill_value=0)
    ids = [c["channel"] for c in channels]
    if remote_root is not None:
        import tempfile

        with tempfile.TemporaryDirectory(dir=remote_root) as tmp:
            path = Path(tmp) / "samples.npy"
            np.save(path, samples, allow_pickle=False)
            with genus_jobs.run(Path(tmp), "rows", {"samples.npy": path}, start=start, ids=ids) as folder:
                rows = read(folder / "rows.json")
                if any(len(r) != 8 or r[1] not in ids or r[2] not in ids
                       or r[0] not in range(start, start + count * WINDOW, WINDOW) for r in rows):
                    raise ValueError("Wrong Genus row block")
                return rows
    return block_peaks(samples, start, ids)


def block_peaks(samples, start, ids):
    result = []
    count = samples.shape[1] // (WINDOW * RATE)
    for i, x in enumerate(np.split(samples, count, axis=1)):
        at = start + i * WINDOW
        result.extend([[at, *p] for p in peaks(x, ids)])
    return result


def key(obj):
    return hashlib.sha256(encoded(obj)).hexdigest()


def survey(tape, channels, workers, status=None, *, relative=False):
    data = inventory(tape, channels, relative=True) if relative else inventory(tape, channels)
    root = tape.processing / "irig_rows" / tape.name / key(data)[:20]
    put(root / "identity.json", encoded(data))
    total = (int(data["duration"] // WINDOW) + BLOCK - 1) // BLOCK

    def checkpoint(i, remote):
        path = root / f"{i:04}.json"
        if not path.exists():
            rows = scan_block(channels, data["duration"], i, root) if remote else scan_block(channels, data["duration"], i)
            put(
                path,
                json.dumps(
                    {"identity": key(data), "rows": rows, "checksum": key(rows), "block": i},
                    separators=(",", ":"),
                ).encode()
                + b"\n",
            )
        obj = read(path)
        if obj["identity"] != key(data) or obj["block"] != i or key(obj["rows"]) != obj["checksum"]:
            raise ValueError(f"Changed row evidence {path}")
        return obj["rows"]

    blocks = {}
    started = time.monotonic()
    def submit(pool, i, remote):
        return pool.submit(checkpoint, i, remote)

    for i, rows, active, pending in genus_jobs.distribute(range(total), min(workers, 8), submit):
        blocks[i] = rows
        n = len(blocks)
        detail = f"ETA {(time.monotonic() - started) * (total - n) / n:.0f}s"
        if genus_jobs.slots:
            detail += f" Genus {active}/{genus_jobs.slots}"
        print(f"IRIG rows {n}/{total} {detail}", flush=True)
        if status:
            status.progress(n, total, detail, "blocks")
    return root, data, [row for i in range(total) for row in blocks[i]]


def phrases(tape, data):
    """Unique aligned trigrams wholly within the measurement window."""
    import re

    index = defaultdict(dict)
    for ch, record in data["channels"].items():
        ident = record["identity"]
        tr = read(tape.path / f"channels/CH{int(ch):02}/transcript.json")
        words = [
            (re.sub("[^a-z0-9]", "", w["w"].lower()), w["sf"] / RATE + ident["canonical_origin_s"])
            for seg in tr["segments"]
            for w in seg["words"]
            if w.get("sf") is not None
        ]
        for a, b, c in zip(words, words[1:], words[2:]):
            at = int(a[1] // WINDOW) * WINDOW
            if not (a[0] and b[0] and c[0] and a[1] <= b[1] <= c[1] < at + WINDOW and c[1] - a[1] <= 2):
                continue
            phrase = " ".join((a[0], b[0], c[0]))
            bucket = index[at, int(ch)]
            bucket[phrase] = None if phrase in bucket else a[1]
    return index


def shared(index, at, a, b, lag):
    left, right = index.get((at, a), {}), index.get((at, b), {})
    for phrase in sorted(left.keys() & right.keys()):
        if left[phrase] is not None and right[phrase] is not None:
            delta = right[phrase] - left[phrase]
            if abs(delta - lag) < 0.25:
                return [phrase, left[phrase], right[phrase]]
    return None


def levels(root, channels, data, workers):
    """Check absolute activity too. Quiet tracks can reproduce a loud neighbour."""
    path = root / "levels.json"
    if not path.exists():

        def measure(c):
            n = int(data["duration"] // WINDOW)
            power = []
            with sf.SoundFile(c["wav"]) as src:
                for i in range(n):
                    start = round((i * WINDOW - c["origin_s"]) * RATE)
                    if start < 0 or start + WINDOW * RATE > len(src):
                        power.append(-200.0)
                        continue
                    src.seek(start)
                    x = src.read(WINDOW * RATE, dtype="float32")
                    power.append(round(float(10 * np.log10(np.mean(x * x) + 1e-20)), 2))
            return str(c["channel"]), power

        with ThreadPoolExecutor(max_workers=min(4, workers)) as pool:
            values = dict(pool.map(measure, channels))
        put(path, encoded({"identity": key(data), "values": values, "checksum": key(values)}))
    result = read(path)
    if result["identity"] != key(data) or result["checksum"] != key(result["values"]):
        raise ValueError("Changed row activity evidence")
    return result["values"]


def withheld(at):
    return (at // WINDOW) % 5 == 2


def classify(raw, index, power):
    """Keep rejected peaks in the scan. Positive lag means b follows a."""
    floor = {
        int(c): min(
            -42,
            float(np.percentile([v for i, v in enumerate(x) if not withheld(i * WINDOW)] or [-200], 15)) + 6,
        )
        for c, x in power.items()
    }
    candidates = []
    for at, a, b, lag, score, db, rival, other in raw:
        if abs(score) < 0.12 or abs(score) < 1.8 * rival:
            continue
        words = shared(index, at, a, b, lag)
        if not words and abs(score) < 0.20:
            continue
        if abs(db) > (18 if words else 15):
            continue
        if any(power[str(c)][at // WINDOW] < floor[c] for c in (a, b)):
            continue
        candidates.append([at, a, b, lag, score, db, rival, other, words])
    return candidates


def cluster(events):
    # Require a repeatable nonzero family, independent of the verification fold.
    shifts = [abs(e[3]) for e in events if not withheld(e[0]) and 0.5 < abs(e[3]) < 1.95]
    if not shifts:
        return None
    mode = Counter(round(x, 2) for x in shifts).most_common(1)[0][0]
    near = [x for x in shifts if abs(x - mode) < 0.015]
    if len(near) < max(5, 0.8 * len(shifts)):
        return None
    return float(np.median(near))


def decision(events, gap):
    """One vote per time and sign, even when many loops monitor the same voice."""
    sides = {"E": {}, "L": {}}
    peers = {"E": set(), "L": set()}
    texts = {"E": set(), "L": set()}
    outliers = defaultdict(set)
    for at, peer, lag, text in events:
        if gap is None or abs(abs(lag) - gap) > 0.012:
            if abs(lag) > 0.012 and text:
                outliers[at].add(peer)
            continue
        side = "E" if lag > 0 else "L"
        sides[side].setdefault(at, []).append(abs(lag))
        peers[side].add(peer)
        if text:
            texts[side].add(at)
    # A single delayed feed can disagree with every other loop in the window.
    # Attribute the anomaly only where several peers independently see it.
    outliers = sorted(at for at, others in outliers.items() if len(others) >= 3)
    counts = {s: len(v) for s, v in sides.items()}
    best = max(counts, key=counts.get)
    n, minority = counts[best], min(counts.values())
    x = [float(np.median(v)) for v in sides[best].values()]
    center = float(np.median(x)) if x else None
    mad = float(np.median(abs(np.array(x) - center))) if x else None
    bad = sorted(sides["L" if best == "E" else "E"])
    flag = None
    if minority >= 2 and (minority >= n * 0.15 or any(b - a <= 24 for a, b in itertools.pairwise(bad))):
        flag = "conflicting rows"
    elif len(outliers) >= max(3, 0.1 * n) or (mad is not None and mad > 0.004):
        flag = "off-family delay"
    elif n < 4 or len(peers[best]) < 2 or not texts[best]:
        flag = "insufficient independent speech"
    return {
        "row": "?" if flag else best,
        "reason": flag,
        "windows": counts,
        "peers": {s: sorted(v) for s, v in peers.items()},
        "trigrams": {s: len(v) for s, v in texts.items()},
        "disagreement_s": bad,
        "anomalous_s": sorted(outliers),
        "dominant_gap_s": center,
        "mad_s": mad,
        "confidence": "unresolved"
        if flag
        else "high"
        if n >= 10 and len(texts[best]) >= 3 and minority <= 0.05 * n
        else "moderate",
    }


def local_gaps(data, events):
    """Look for a slowly changing stagger only when the global family failed."""
    from head_rows import INTERVAL_S

    count = max(1, round(data["duration"] / INTERVAL_S))
    step = data["duration"] / count
    bins = [[] for _ in range(count)]
    for e in events:
        if not withheld(e[0]) and 0.5 < abs(e[3]) < 1.95:
            bins[int((e[0] + WINDOW / 2) / step)].append(e)
    gaps = []
    for group in bins:
        center = cluster(group)
        near = [e for e in group if center and abs(abs(e[3]) - center) <= .012]
        if len({e[0] for e in near}) < 5 or len({tuple(e[1:3]) for e in near}) < 2:
            center = None
        gaps.append(center)
    # A lone mode separated by unsupported intervals cannot establish continuity.
    gaps = [g if any(neighbor is not None for neighbor in (left, right)) else None
            for left, g, right in zip([None] + gaps, gaps, gaps[1:] + [None])]
    measured = [g for g in gaps if g is not None]
    if (len(measured) < max(3, .8 * count)
            or any(abs(a-b) > .025 for a, b in itertools.pairwise(measured))):
        return None
    return gaps


def intervals(data, events, gap, *, gaps=None):
    from head_rows import INTERVAL_S

    # Equal bins avoid a very short final sliver.
    count = max(1, round(data["duration"] / INTERVAL_S))
    step = data["duration"] / count
    votes = defaultdict(list)
    for at, a, b, lag, *_, words in events:
        if withheld(at):
            continue
        k = int((at + WINDOW / 2) / step)
        votes[a, k].append((at, b, lag, words))
        votes[b, k].append((at, a, -lag, words))
    rows = {}
    for ch in data["channels"]:
        parts = []
        for k in range(count):
            item = decision(votes[int(ch), k], gaps[k] if gaps else gap)
            if gaps:
                item["family_gap_s"] = gaps[k]
            if int(ch) == data["clock"]:
                item.update(row="E", reason="verified IRIG", confidence="clock")
            item.update(start=k * step, stop=(k + 1) * step)
            parts.append(item)
        rows[ch] = parts
    return rows


def check_window(at, channels, index):
    """Blind to row predictions. Match trigrams first, then bandpassed local NCC."""
    from itertools import combinations

    heard = {c["channel"]: c for c in channels if index.get((at, c["channel"]))}
    waves = {}
    filt = signal.butter(4, [550, 2850], fs=RATE, btype="bandpass", output="sos")

    def wave(c):
        if c not in waves:
            rec = heard[c]
            start = round((at - rec["origin_s"]) * RATE)
            with sf.SoundFile(rec["wav"]) as src:
                if start < 0 or start + WINDOW * RATE > len(src):
                    waves[c] = None
                else:
                    src.seek(start)
                    waves[c] = signal.sosfilt(filt, src.read(WINDOW * RATE))
        return waves[c]

    for a, b in combinations(sorted(heard), 2):
        left, right = index[at, a], index[at, b]
        pairs = [
            (p, left[p], right[p])
            for p in sorted(left.keys() & right.keys())
            if left[p] is not None and right[p] is not None and abs(left[p] - right[p]) <= 2
        ]
        if not pairs or wave(a) is None or wave(b) is None:
            continue
        p, ta, tb = min(pairs, key=lambda v: abs(v[1] + v[2] - 2 * at - 7))
        i, j = [int(np.clip(round((t - at) * RATE), RATE // 2, 6 * RATE)) for t in (ta, tb)]
        x = wave(a)[i : i + RATE]
        y = wave(b)[j - RATE // 2 : j + RATE + RATE // 2]
        energy = np.r_[0.0, np.cumsum(y * y)]
        cc = signal.correlate(y, x, mode="valid", method="fft")
        cc /= np.sqrt(np.maximum((energy[RATE:] - energy[:-RATE]) * np.sum(x * x), 1e-20))
        q = abs(cc)
        k = int(q.argmax())
        if k == 0 or k == RATE or q[k] < 0.35:
            continue
        lo, mid, hi = q[k - 1 : k + 2]
        frac = 0.5 * (hi - lo) / max(2 * mid - hi - lo, 1e-15)
        lag = (j - i + k - RATE // 2 + frac) / RATE
        q[max(0, k - 80) : k + 81] = 0
        if abs(lag - (tb - ta)) < 0.3 and mid > 1.4 * q.max():
            yield [at, a, b, float(lag), float(cc[k]), float(q.max()), p, ta, tb]


def checks(root, data, channels, index, workers):
    path = root / "speech-v1.json"
    if not path.exists():
        times = [at for at in range(0, int(data["duration"]) - WINDOW + 1, WINDOW) if withheld(at)]
        with ThreadPoolExecutor(max_workers=min(8, workers)) as pool:
            matches = [
                m
                for batch in pool.map(lambda t: list(check_window(t, channels, index)), times)
                for m in batch
            ]
        put(path, encoded({"identity": key(data), "matches": matches, "checksum": key(matches)}))
    record = read(path)
    if record["identity"] != key(data) or record["checksum"] != key(record["matches"]):
        raise ValueError("Changed withheld speech")
    return record["matches"]


def proposal(parts):
    """Interpolate measured variation only within consecutive resolved runs."""
    from head_rows import RAMP_S

    knots = []
    for i, item in enumerate(parts):
        if item["row"] == "?":
            continue
        shift = item.get("applied_gap_s", item["dominant_gap_s"]) if item["row"] == "L" else 0.0
        start, end = item["start"], item["stop"]
        if not i or parts[i - 1]["row"] == "?":
            knots.append([start, shift])
        elif parts[i - 1]["row"] != item["row"]:
            half = min(RAMP_S / 2, (end - start) / 3)
            knots.extend([[start - half, knots[-1][1]], [start + half, shift]])
        knots.append([(start + end) / 2, shift])
        if i + 1 == len(parts) or parts[i + 1]["row"] == "?":
            knots.append([end, shift])
    return knots


def stats(pairs):
    if not pairs:
        return {"matches": 0}
    before, after = np.array(pairs).T
    return {
        "matches": len(pairs),
        "before_median_s": float(np.median(before)),
        "after_median_s": float(np.median(after)),
        "before_abs_p95_s": float(np.percentile(abs(before), 95)),
        "after_abs_p95_s": float(np.percentile(abs(after), 95)),
        "large": int(np.sum(abs(after) > 0.05)),
    }


def validate(rows, matches, duration):
    from head_rows import shift_at

    knots = {c: proposal(parts) for c, parts in rows.items()}
    audit = []
    summary = {}
    by_channel = defaultdict(list)
    observed = defaultdict(list)
    count = len(next(iter(rows.values())))
    step = duration / count
    for at, a, b, lag, score, rival, phrase, ta, tb in matches:
        k = int((at + WINDOW / 2) / step)
        ca, cb = str(a), str(b)
        observed[ca].append(-lag)
        observed[cb].append(lag)
        after = None
        if all(rows[c][k]["row"] != "?" for c in (ca, cb)):
            after = float(lag + shift_at(knots[ca], ta) - shift_at(knots[cb], ta + lag))
            by_channel[ca, k].append((at, -lag, -after))
            by_channel[cb, k].append((at, lag, after))
        audit.append([at, a, b, lag, after, score, rival, phrase, ta, tb])
    for ch, parts in rows.items():
        all_pairs = []
        for k, item in enumerate(parts):
            values = by_channel[ch, k]
            pairs = [(x, y) for _, x, y in values]
            all_pairs.extend(pairs)
            item["validation"] = dict(**stats(pairs), windows=len({v[0] for v in values}))
        summary[ch] = dict(
            **stats(all_pairs),
            rows="".join(p["row"] for p in parts),
            raw_speech={
                "leading": sum(x < -0.5 for x in observed[ch]),
                "trailing": sum(x > 0.5 for x in observed[ch]),
                "near": sum(abs(x) <= 0.5 for x in observed[ch]),
            },
            covered_s=sum(p["stop"] - p["start"] for p in parts if p["row"] != "?"),
            knots=knots[ch],
        )
    return summary, audit


def qualify(data, rows, gap):
    issues = {}
    if gap is None:
        issues["tape"] = ["no isolated stagger family"]
    for ch, parts in rows.items():
        if int(ch) == data["clock"]:
            continue
        flags = []
        for i, part in enumerate(parts):
            v = part["validation"]
            if part["row"] == "?":
                flags.append(f"{i} {part['reason']}")
            elif i and parts[i - 1]["row"] not in ("?", part["row"]):
                flags.append(f"{i} transition needs review")
            elif v["windows"] < 2:
                flags.append(f"{i} insufficient withheld speech")
            elif v["after_abs_p95_s"] > 0.025 or v["large"]:
                flags.append(f"{i} withheld disagreement")
        if flags:
            issues[ch] = flags
    return issues


def measure(tape, channels, workers, status=None, *, relative=False):
    import irig_dominance as dominance
    from head_rows import RAMP_S, VERSION

    root, data, raw = (survey(tape, channels, workers, status, relative=True) if relative
                       else survey(tape, channels, workers, status))
    if status:
        status.stage("07 rows speech validation")
    index = phrases(tape, data)
    power = levels(root, channels, data, workers)
    events = classify(raw, index, power)
    gap = cluster(events)
    gaps = local_gaps(data, events) if gap is None else None
    if gaps:
        gap = float(np.median([v for v in gaps if v is not None]))
    rows = intervals(data, events, gap, gaps=gaps)
    groups = dominance.requests(data, rows, events, gap) if gap else {}
    records = dominance.projections(root, data, channels, groups, workers, status) if groups else []
    dominance.resolve(rows, records)
    matches = checks(root, data, channels, index, workers)
    summary, audit = validate(rows, matches, data["duration"])
    warnings = qualify(data, rows, gap)
    issues = dominance.assess(rows, gap, audit, warnings)
    evidence = {
        "inputs": key(data),
        "algorithm": digest(Path(__file__)),
        "dominance": digest(Path(dominance.__file__)),
        "policy": "dominant-signal-v1",
        "checkpoints": {p.name: digest(p) for p in sorted(root.glob("*.json"))},
        "gap_s": gap,
        "intervals": rows,
        "channels": summary,
        "holds": issues,
        "warnings": warnings,
    }
    edition = key(evidence)
    folder = root / edition[:20]
    put(folder / "decisions.json", encoded(evidence))
    for name, values in (("candidates", [e for e in events if not withheld(e[0])]), ("withheld", audit)):
        put(
            folder / (name + ".jsonl"),
            b"".join(
                (json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n").encode() for row in values
            ),
        )
    print(f"Measured gap {gap} s. Evidence {folder}", flush=True)
    if relative and data["clock"] is None and any(p["row"] == "?" for parts in rows.values() for p in parts):
        issues["unresolved"] = ["Need measured recipient rows"]
    if issues:
        labels = ", ".join(f"CH{int(c):02}" if c.isdigit() else c for c in issues)
        raise ValueError(f"Review rows for {labels} in {folder}/decisions.json")
    heads = {
        "version": VERSION,
        "tape": tape.name,
        "anchors": edition,
        "inputs": key(data),
        "method": "irig-speech-v1",
        "policy": evidence["policy"],
        "stagger_groups_s": [0.0, gap],
        "late_row_gap_s": gap,
        "interval_s": next(iter(rows.values()))[0]["stop"],
        "ramp_s": RAMP_S,
        "timecode_channel": data["clock"],
        "real_time_row": "earlier measured row" if relative else "verified IRIG",
        "channels": {
            c: {
                "rows": s["rows"],
                "knots": s["knots"] or [[0.0, 0.0], [data["duration"], 0.0]],
                "flags": warnings.get(c, []),
                "basis": [p["basis"] for p in rows[c]],
                "late_stagger_s": float(np.median([v for _, v in s["knots"] if v]))
                if "L" in s["rows"]
                else None,
            }
            for c, s in summary.items()
        },
    }
    if relative:
        heads["method"] = "companion-speech-v1"
    put(folder / "head_rows.json", encoded(heads))
    print(f"Dominant signal placement. Review {len(warnings)} flagged channels in {folder}", flush=True)
    with tape.update():
        put(tape.path / "irig/rows" / edition[:20] / "decisions.json", encoded(evidence))
        put(tape.path / "irig/rows" / edition[:20] / "identity.json", encoded(data))
    if relative:
        return folder / "head_rows.json"
    tape.attach_rows(folder / "head_rows.json")
