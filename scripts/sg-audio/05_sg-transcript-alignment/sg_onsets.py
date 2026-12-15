"""Align mission transcript times with the scheduled space-to-ground audio.

Use direct reel observations and/or aligned openings from final tapes. A matching CAPCOM
waveform in the programme maps the opening to the exact file being played.
Keep each channel separate until repeated calls have been disambiguated.
"""

import argparse
import csv
import itertools
import json
import math
import re
from collections import defaultdict
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[3]


def read(path, delimiter="\t"):
    with path.open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f, delimiter=delimiter)


def tokens(text):
    return tuple(
        re.findall("[a-z0-9]+", text.lower().replace("'", "").replace("’", ""))
    )


def opening(text):
    return tokens(text)[:4]


def collect(events, final, heads=()):
    """Collect only openings close enough to check, including minute errors."""
    index = defaultdict(list)
    for e in events:
        if e["who"] != "PAO":
            index[opening(e["text"])].append((int(e["baseline"]), e["event_id"]))
    hits = defaultdict(lambda: defaultdict(list))
    for r in read(final / "tape_channel_key.tsv"):
        if heads and not r["head"].startswith(tuple(heads)):
            continue
        path = (final / r["final_wav"]).with_name("timed_transcript.tsv")
        with path.open("rb") as src:
            for line in src:
                if not line.startswith(b"segment\t"):
                    continue
                row = line.decode().rstrip("\r\n").split("\t")
                if "aligned" not in row[13].split(",") or not row[8]:
                    continue
                t = float(row[8])
                words = opening(row[3])
                if words not in index or not words:
                    continue
                if float(row[9]) - t > max(1.5, 1.1 * len(words)) and len(words) < 4:
                    continue
                for stamp, event in index[words]:
                    if abs(t - stamp) <= 75:
                        hits[event][r["tape"]].append((t, r["delivered_channel"]))
    return hits


def programme(segments):
    clips = defaultdict(list)
    for s in segments:
        if s["kind"] == "sg":
            reel = s.get("reel") or re.sub(r"^A\d+_SG_", "", Path(s["file"]).stem)
            clips[reel].append(s)
    return clips


def scheduled(clips, reel, file_s):
    for s in clips[reel]:
        t = s["start"] + file_s - s["offset"]
        if s["start"] <= t < s["end"]:
            yield t


def waveform_index(clips, runs):
    """Index only continuous high-scoring runs that survive the playback edit."""
    by_second = defaultdict(set)
    for r in runs:
        if float(r["peak"]) < 0.68:
            continue
        reel = r["source"]
        if reel not in clips:
            reel = reel.removeprefix("255-PAOa-")
        offset = float(r["offset"])
        for s in clips[reel]:
            delta = s["start"] - s["offset"] - offset
            if abs(delta) > 12:
                continue  # don't transfer clocks across long replays or uncertain tape ends
            lo = max(float(r["first_center"]) - 0.75 + offset, s["start"] - delta)
            hi = min(float(r["last_center"]) + 0.75 + offset, s["end"] - delta)
            for second in range(math.floor(lo), math.ceil(hi)):
                by_second[second].add((lo, hi, reel, round(delta, 3)))
    return by_second


def direct_index(clips, observations):
    """Use only identified openings that survive the final playback edit."""
    by_id = defaultdict(set)
    for r in observations:
        reel = r["reel"]
        phrase = opening(r["asr_text"])
        if r.get("irig_get_s") not in (None, ""):
            t = float(r["irig_get_s"])
            if any(
                s.get("timing") == "irig" and s["start"] <= t < s["end"]
                for s in clips[reel]
            ):
                by_id[r["event_id"]].add((t, reel, phrase))
        else:
            for t in scheduled(clips, reel, float(r["file_s"])):
                by_id[r["event_id"]].add((t, reel, phrase))
    return by_id


def clusters(hits):
    """One vote per recorded channel. Reject poorly localized openings."""
    for tape, rows in hits.items():
        rows.sort()
        i = 0
        while i < len(rows):
            j = i + 1
            while j < len(rows) and rows[j][0] - rows[i][0] <= 0.5:
                j += 1
            times = {ch: t for t, ch in rows[i:j]}
            if len(times) >= 3:
                yield median(times.values()), tape, len(times)
            i = j


def locate(e, hits, waves, direct):
    before = int(e["baseline"])
    phrase = opening(e["text"])
    n = len(phrase)
    candidates = []
    for key in {e.get("key"), e["event_id"]}:
        for t, reel, heard in direct.get(key, ()):
            if abs(t - before) <= 75 and phrase == heard:
                candidates.append((t, reel, 0))
    for t, _, count in clusters(hits):
        if n < 3 and count < 4:
            continue
        if abs(t - before) > (4 if n < 3 else 10 if n == 3 else 75):
            continue
        for lo, hi, reel, delta in waves.get(math.floor(t), ()):
            if lo <= t < hi:
                candidates.append((t + delta, reel, count))
    if not candidates:
        return
    # Agreement of the source ASR and a transferred onset can disambiguate
    # multiple recognized copies, even in the presence of a misprinted minute.
    confirmed = [
        c
        for c in candidates
        if any(
            (c[2] == 0) != (v[2] == 0) and c[1] == v[1] and abs(c[0] - v[0]) <= 0.6
            for v in candidates
        )
    ]
    if confirmed:
        candidates = confirmed
    if len({c[1] for c in candidates}) > 1:
        return
    center = median(c[0] for c in candidates)
    if max(c[0] for c in candidates) - min(c[0] for c in candidates) > 0.85:
        return
    channels = max(c[2] for c in candidates)
    direct_hit = any(c[2] == 0 for c in candidates)
    if abs(center - before) > 10 and not (confirmed and n == 4):
        return
    if not channels and (n < 4 or abs(center - before) > 5):
        return
    return round(center, 3), candidates[0][1], channels, direct_hit


def measure(events, hits, waves, direct):
    result = {}
    for e in events:
        key = e["event_id"]
        value = locate(e, hits[key], waves, direct)
        if value:
            result[key] = value
    minute_errors(events, result, hits, waves)
    return result


def protect_order(events, chosen):
    """Do not introduce inversions or ties with a stationary, unverified line.

    The earlier export already resorted some exchanges. If both onsets are
    measured, the recordings determine their order.
    """
    dialogue = sorted(
        (e for e in events if e["who"] != "PAO"), key=lambda e: int(e["baseline"])
    )
    while True:
        reject = set()
        for a, b in itertools.pairwise(dialogue):
            i, j = a["event_id"], b["event_id"]
            x, y = int(a["baseline"]), int(b["baseline"])
            if (i in chosen) == (j in chosen) or x == y:
                continue
            if chosen.get(i, x) >= chosen.get(j, y) and int(a["stamp"]) < int(
                b["stamp"]
            ):
                reject.add(i if i in chosen else j)
        if not reject:
            return
        for k in reject:
            del chosen[k]


def minute_errors(events, result, hits, waves):
    """Test nearby calls only where two long, independently timed lines
    agree on a minute error in the original transcript.
    """
    dialogue = sorted(
        (e for e in events if e["who"] != "PAO"), key=lambda e: int(e["stamp"])
    )
    anchors = []
    for i, e in enumerate(dialogue):
        value = result.get(e["event_id"])
        if value:
            t, reel, channels, direct = value
            shift = t - int(e["stamp"])
            if direct and channels and 56 <= abs(shift) <= 64:
                anchors.append((i, reel, shift))
    for (i, reel, a), (j, other, b) in itertools.pairwise(anchors):
        if (
            reel != other
            or abs(a - b) > 1
            or int(dialogue[j]["stamp"]) - int(dialogue[i]["stamp"]) > 30
        ):
            continue
        for k in range(i - 1, -1, -1):
            e = dialogue[k]
            key = e["event_id"]
            if int(dialogue[i]["stamp"]) - int(e["stamp"]) > 8 or key in result:
                break
            expected = int(e["stamp"]) + (a + b) / 2
            near = [
                (t + d, count)
                for t, _, count in clusters(hits[key])
                for lo, hi, name, d in waves.get(math.floor(t), ())
                if name == reel and lo <= t < hi and abs(t + d - expected) < 1
            ]
            if not near:
                break
            result[key] = (
                round(median(t for t, _ in near), 3),
                reel,
                max(c for _, c in near),
                False,
            )
        for e in dialogue[i + 1 : j]:
            key = e["event_id"]
            if key not in result and e["baseline"] == e["stamp"]:
                # Preserve the position within the bracket. This is an
                # estimate, distinguishable by zero channels and no direct hit.
                result[key] = (round(int(e["stamp"]) + (a + b) / 2, 3), reel, 0, False)


def select(events, result):
    """Guard against reusing one call for multiple rows or shifting a lone 'Roger'."""
    nearby = defaultdict(list)
    for e in events:
        if e["event_id"] in result:
            t, reel, _, _ = result[e["event_id"]]
            nearby[reel].append((int(e["stamp"]), t, opening(e["text"]), e["event_id"]))
    chosen = {}
    for e in events:
        key = e["event_id"]
        if key not in result:
            continue
        t, reel, channels, direct = result[key]
        before, stamp = int(e["baseline"]), int(e["stamp"])
        phrase = opening(e["text"])
        neighbors = [
            (s, u, p) for s, u, p, k in nearby[reel] if k != key and abs(t - u) < 90
        ]
        if any(
            p == phrase and abs(u - t) < 0.8 and abs(s - t) <= abs(stamp - t)
            for s, u, p in neighbors
        ):
            continue
        consistent = any(
            p != phrase and abs((u - s) - (t - stamp)) < 1.6 and abs(u - t) > 1
            for s, u, p in neighbors
        )
        if (
            abs(t - before) > 10
            and abs(t - stamp) > 5
            and not (consistent and 56 <= abs(t - stamp) <= 64)
        ):
            continue
        if len(phrase) < 3 and not consistent:
            continue
        if (
            not (direct and channels)
            and not consistent
            and (channels < 4 or abs(t - before) > 4)
        ):
            continue
        chosen[key] = math.floor(t)
    protect_order(events, chosen)
    return chosen


def align(
    events, manifest, *, observations=(), runs=None, final=None, heads=(), audit=None
):
    """Return accepted GET seconds by stable event ID. Keep the baseline elsewhere."""
    if (runs is None) != (final is None):
        raise ValueError(
            "Waveform runs and the matching final tape directory go together"
        )
    if len({e["event_id"] for e in events}) != len(events):
        raise ValueError("Duplicate transcript event ID")
    clips = programme(json.loads(manifest.read_bytes())["segments"])
    direct = direct_index(clips, observations)
    waves = waveform_index(clips, read(runs, ",")) if runs is not None else {}
    if not waves and not direct:
        raise ValueError("No alignment evidence overlaps the scheduled SG reels")
    hits = collect(events, final, heads) if waves else defaultdict(dict)
    measured = measure(events, hits, waves, direct)
    selected = select(events, measured)
    if audit is not None:
        audit.parent.mkdir(parents=True, exist_ok=True)
        with audit.open("w", encoding="utf8", newline="") as stream:
            writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
            writer.writerow(
                (
                    "event_id",
                    "stamp",
                    "baseline",
                    "heard",
                    "reel",
                    "channels",
                    "direct",
                    "selected",
                    "who",
                    "text",
                )
            )
            for e in events:
                k = e["event_id"]
                writer.writerow(
                    (
                        k,
                        e["stamp"],
                        e["baseline"],
                        *measured.get(k, ("",) * 4),
                        selected.get(k, ""),
                        e["who"],
                        e["text"],
                    )
                )
    return selected


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mission", required=True, type=int, help="Apollo mission number"
    )
    parser.add_argument(
        "events", type=Path, help="Transcript events or AFJ ground table (TSV)"
    )
    parser.add_argument("output", type=Path, help="Aligned events (TSV)")
    parser.add_argument(
        "--manifest", type=Path, help="Override the mission's sg_web/manifest.json"
    )
    parser.add_argument("--direct", type=Path, help="Reel opening observations (TSV)")
    parser.add_argument("--runs", type=Path, help="CAPCOM waveform runs (CSV)")
    parser.add_argument(
        "--final", type=Path, help="Final 30-track directory with tape_channel_key.tsv"
    )
    parser.add_argument(
        "--head",
        action="append",
        help="Include recorder head prefix (repeatable, default all)",
    )
    parser.add_argument(
        "--timing-audit", type=Path, help="Write baseline, evidence and decisions (TSV)"
    )
    args = parser.parse_args(argv)
    manifest = (
        args.manifest
        or ROOT / "MISSION_DATA" / str(args.mission) / "catalog/sg_web/manifest.json"
    )
    if not args.direct and not args.runs:
        parser.error("supply --direct and/or --runs with --final")
    inputs = {p.resolve() for p in (args.events, args.direct, args.runs, manifest) if p}
    outputs = [p.resolve() for p in (args.output, args.timing_audit) if p]
    if inputs.intersection(outputs) or len(outputs) != len(set(outputs)):
        parser.error("use separate paths for inputs, aligned events and audit")
    events = []
    for row in read(args.events):
        stamp = int(row.get("stamp") or row["get_seconds"])
        events.append(
            {
                "event_id": row.get("event_id") or row["block_key"],
                "key": row.get("key") or row.get("block_key"),
                "stamp": stamp,
                "baseline": int(row.get("baseline") or stamp),
                "who": row.get("who") or row.get("speaker_label", ""),
                "text": row["text"],
            }
        )
    selected = align(
        events,
        manifest,
        observations=read(args.direct) if args.direct else (),
        runs=args.runs,
        final=args.final,
        heads=args.head,
        audit=args.timing_audit,
    )
    for e in events:
        e["get_seconds"] = selected.get(e["event_id"], e["baseline"])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf8", newline="") as f:
        fields = ("event_id", "key", "stamp", "baseline", "get_seconds", "who", "text")
        out = csv.DictWriter(f, fields, delimiter="\t", lineterminator="\n")
        out.writeheader()
        out.writerows(sorted(events, key=lambda e: e["get_seconds"]))
    changed = sum(e["get_seconds"] != e["baseline"] for e in events)
    print(f"Apollo {args.mission}: {changed} of {len(events)} transcript times changed")


if __name__ == "__main__":
    main()
