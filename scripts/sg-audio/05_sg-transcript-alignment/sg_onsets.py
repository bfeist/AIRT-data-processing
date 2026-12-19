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
        re.findall("[a-z0-9]+", text.lower().replace("'", "").replace("â€™", ""))
    )


def opening(text):
    return tokens(text)[:4]


def collect(events, final, heads=(), exclusions=None):
    """Collect only openings close enough to check, including minute errors."""
    index = defaultdict(list)
    clauses = defaultdict(list)
    for e in events:
        if e["who"] != "PAO":
            index[opening(e["text"])].append((int(e["baseline"]), e["event_id"]))
            # Recognition can miss an opening interjection. Keep a separate
            # index for long matching phrases inside a confirmed minute slip.
            phrase = tokens(e["text"])
            if len(phrase) >= 7:
                clauses[phrase[2:7]].append((int(e["stamp"]), e["event_id"]))
    hits = defaultdict(lambda: defaultdict(list))
    for r in read(final / "tape_channel_key.tsv"):
        if heads and not r["head"].startswith(tuple(heads)):
            continue
        track = re.fullmatch(r"CH(\d+)", r.get("mapped_track", ""))
        blocked = (
            (exclusions or {}).get(str(int(track[1])), ())
            if track and r["head"].startswith("HR1")
            else ()
        )
        path = (final / r["final_wav"]).with_name("timed_transcript.tsv")
        with path.open("rb") as src:
            for line in src:
                if not line.startswith(b"segment\t"):
                    continue
                row = line.decode().rstrip("\r\n").split("\t")
                if "aligned" not in row[13].split(",") or not row[8]:
                    continue
                t = float(row[8])
                if blocked and any(t < b and a < float(row[9]) for a, b in blocked):
                    continue
                phrase = tokens(row[3])
                words = phrase[:4]
                for stamp, event in clauses.get(phrase[2:7], ()):
                    if 55 <= abs(t - stamp) <= 65:
                        hits[("clause", event)][r["tape"]].append(
                            (t, r["delivered_channel"])
                        )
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
        if s["kind"] == "sg" and s.get("timing") != "replay":
            reel = s.get("reel") or re.sub(r"^A\d+_SG_", "", Path(s["file"]).stem)
            clips[reel].append(s)
    return clips


def scheduled(clips, reel, file_s):
    for s in clips[reel]:
        t = s["start"] + file_s - s["offset"]
        if s["start"] <= t < s["end"]:
            yield t


def allowed_run(r, plan):
    # The scanner uses two-second windows. Drop a run if even its edge
    # overlaps either a replay on the reel or a headset rebroadcast.
    name = r["source"].removeprefix("255-PAOa-")
    a, b = float(r["first_center"]) - 1, float(r["last_center"]) + 1
    offset = float(r["offset"])
    return not (
        any(a < y and x < b for x, y in plan.get("exclude_file_s", {}).get(name, ()))
        or any(
            a + offset < y and x < b + offset
            for x, y in plan.get("exclude_capcom_get", {}).get(r.get("channel"), ())
        )
    )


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
                expected = int(e["stamp"]) + (a + b) / 2
                support = [
                    (t + d, count)
                    for t, _, count in clusters(hits.get(("clause", key), {}))
                    for lo, hi, name, d in waves.get(math.floor(t), ())
                    if count >= 4
                    and name == reel
                    and lo <= t < hi
                    and abs(t + d - expected) < 1
                ]
                if (
                    support
                    and max(t for t, _ in support) - min(t for t, _ in support) < 0.5
                ):
                    result[key] = (
                        round(median(t for t, _ in support), 3),
                        reel,
                        max(n for _, n in support),
                        False,
                    )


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


def check_clocks(events, measured, clips, hits, waves, plan):
    """Check the rendered dialogue against the Mission Control clock.

    A recording may carry the right words late. Retain the original placement
    on disagreement. A match to the historical stamp may undo a bad previous
    automatic adjustment even without an independent Mission Control clock.
    """
    corrected, clocks, reasons = {}, {}, {}
    for key, (raw, reel, count, direct) in measured.items():
        # The onset scan uses first-pass file seconds. Only the WAV renderer
        # applies the correction to the audio. Here we project a measurement.
        position = next((s for s in clips[reel] if s["start"] <= raw < s["end"]), None)
        if position is None:
            continue
        onset = raw
        if reel in plan.get("reels", {}):
            from sg_refit import displacement

            u = position["offset"] + raw - position["start"]
            onset += float(displacement(plan["reels"][reel]["knots"], u))
        if not position["start"] <= onset < position["end"]:
            reasons[key] = "outside edit"
            continue
        corrected[key] = (round(onset, 3), reel, count, direct)
        if not count:
            continue
        matches = {
            (t, tape)
            for channel_hits in (hits[key], hits.get(("clause", key), {}))
            for t, tape, n in clusters(channel_hits)
            if n == count
            for a, b, name, d in waves.get(math.floor(t), ())
            if a <= t < b and name == reel and abs(t + d - raw) <= 0.851
        }
        timed = {
            (t, tape)
            for t, tape in matches
            if any(a <= t <= b and tape == ref for a, b, ref in plan.get("irig", ()))
        }
        if matches:
            clocks[key] = (median(t for t, _ in (timed or matches)), bool(timed))
    candidates = select(events, corrected)
    accepted = {}
    adjacent = {}
    for e in events:
        key = e["event_id"]
        if key not in candidates:
            continue
        old, stamp = int(e["baseline"]), int(e["stamp"])
        t, _, count, direct = corrected[key]
        clock, irig = clocks.get(key, (None, False))
        if count == 0 and not direct:
            reasons[key] = "interpolation only"
            continue
        if clock is not None and abs(clock - t) <= 0.65:
            second = math.floor(clock)
            if not irig and not direct and count < 4:
                reasons[key] = "weak clock match"
                continue
            reason = "30-track IRIG" if irig else "matching speech"
        elif not irig and abs(t - stamp - 0.31) < 0.8 and (direct or count >= 4):
            second = stamp
            reason = "restore source"
        else:
            reasons[key] = "unconfirmed or conflicting clocks"
            continue
        prior = e.get("irig_get_s")
        if prior is not None and abs(second - math.floor(prior)) > 1:
            reasons[key] = "conflicting IRIG measurements"
            continue
        if abs(second - old) < 2:
            if (
                abs(second - old) == 1
                and clock is not None
                and abs(clock - t) <= 0.65
                and count >= 4
            ):
                adjacent[key] = (second, reason)
            reasons[key] = "within one second"
            continue
        accepted[key] = second
        reasons[key] = reason
    # Leave rounding differences alone, except when a verified adjacent
    # reply needs its own measured second to preserve the exchange.
    ordered = sorted(
        (int(e["baseline"]), e["event_id"]) for e in events if e["who"] != "PAO"
    )
    for (x, i), (y, j) in itertools.pairwise(ordered):
        if x == y:
            continue
        if i in accepted and j in adjacent and y <= accepted[i] < adjacent[j][0]:
            accepted[j], reasons[j] = adjacent[j]
        if j in accepted and i in adjacent and adjacent[i][0] < accepted[j] <= x:
            accepted[i], reasons[i] = adjacent[i]
    protect_order(events, accepted)
    for k in candidates:
        if k not in accepted and reasons.get(k) in (
            "30-track IRIG",
            "matching speech",
            "restore source",
        ):
            reasons[k] = "order conflict"
    return accepted, corrected, clocks, reasons


def reviewed_openings(events, clips, sources):
    """Bind reviewed openings to the scheduled file, including simultaneous feeds."""
    speakers = {e["event_id"]: e["who"] for e in events}
    result = {}
    for reel, source in sources.items():
        for field, label in (("pao_openings_s", "PAO"), ("crew_openings_s", "crew"),
                             ("concurrent_openings_s", "concurrent PAO")):
            for key, offset in source.get(field, {}).items():
                # A simultaneous announcement can be dated from the same tape
                # while the edit plays the other track carrying the crew.
                active = [reel]
                if field == "concurrent_openings_s":
                    active = [name for name, other in sources.items()
                              if other.get("source_tape") == reel
                              and other["metadata_sha256"] == source["metadata_sha256"]]
                times = [t for name in active for t in scheduled(clips, name, offset)]
                valid = key in speakers and (speakers[key] == "PAO") == (label != "crew")
                if not valid or key in result or len(times) != 1:
                    raise ValueError(f"Check reviewed {label} opening {key} on {reel}")
                if source.get("clock") != "schedule" and abs(times[0] - source["get_zero_s"] - offset) > .001:
                    raise ValueError(f"Check reviewed {label} opening {key} on {reel}")
                result[key] = (times[0], reel)
    return result


def align(
    events,
    manifest,
    *,
    observations=(),
    runs=None,
    final=None,
    heads=(),
    audit=None,
    refit=None,
    reviewed=None,
):
    """Return accepted GET seconds by stable event ID. Keep the baseline elsewhere."""
    if (runs is None) != (final is None):
        raise ValueError(
            "Waveform runs and the matching final tape directory go together"
        )
    if len({e["event_id"] for e in events}) != len(events):
        raise ValueError("Duplicate transcript event ID")
    clips = programme(json.loads(manifest.read_bytes())["segments"])
    plan = json.loads(refit.read_bytes()) if refit else {}
    if plan and runs is not None:
        from sg_refit import digest

        if plan["inputs"]["runs"] != digest(runs):
            raise ValueError("The waveform scan differs from the source refit")

    def eligible(row):
        reel = row["reel"]
        if row.get("irig_get_s") not in ("", None):
            t = float(row["irig_get_s"])
            positions = [
                s["offset"] + t - s["start"]
                for s in clips[reel]
                if s["start"] <= t < s["end"]
            ]
        else:
            positions = [float(row["file_s"])]
        return not any(
            a <= u < b
            for a, b in plan.get("exclude_file_s", {}).get(reel, ())
            for u in positions
        )

    direct = direct_index(clips, (r for r in observations if eligible(r)))
    waves = (
        waveform_index(clips, (r for r in read(runs, ",") if allowed_run(r, plan)))
        if runs is not None
        else {}
    )
    if not waves and not direct:
        raise ValueError("No alignment evidence overlaps the scheduled SG reels")
    hits = (
        collect(events, final, heads, plan.get("exclude_capcom_get"))
        if waves
        else defaultdict(dict)
    )
    measured = measure(events, hits, waves, direct)
    selected, corrected, clocks, reasons = check_clocks(
        events, measured, clips, hits, waves, plan
    )
    for key, (t, reel) in reviewed_openings(events, clips, reviewed or {}).items():
        measured[key] = corrected[key] = (round(t, 3), reel, 0, True)
        selected[key] = math.floor(t)
        clocks.pop(key, None)  # No independent Mission Control clock implied.
        source = reviewed[reel]
        if key in source.get("concurrent_openings_s", {}):
            reasons[key] = "concurrent NARA PAO opening"
        elif key in source.get("crew_openings_s", {}):
            reasons[key] = "reviewed NARA crew opening"
        elif source.get("clock") == "schedule":
            reasons[key] = "reviewed IA PAO opening"
        else:
            reasons[key] = "reviewed NARA PAO opening"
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
                    "rendered",
                    "mission_control",
                    "timecode",
                    "decision",
                    "prior_irig",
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
                        corrected[k][0] if k in corrected else "",
                        *clocks.get(k, ("", "")),
                        reasons.get(k, ""),
                        e.get("irig_get_s", ""),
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
    parser.add_argument("--refit", type=Path, help="Stage 03 source timing map")
    args = parser.parse_args(argv)
    manifest = (
        args.manifest
        or ROOT / "MISSION_DATA" / str(args.mission) / "catalog/sg_web/manifest.json"
    )
    if not args.direct and not args.runs:
        parser.error("supply --direct and/or --runs with --final")
    inputs = {
        p.resolve()
        for p in (args.events, args.direct, args.runs, args.refit, manifest)
        if p
    }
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
                "irig_get_s": float(row["irig_get_s"])
                if row.get("irig_get_s")
                else None,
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
        refit=args.refit,
    )
    for e in events:
        e["get_seconds"] = selected.get(e["event_id"], e["baseline"])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf8", newline="") as f:
        fields = (
            "event_id",
            "key",
            "stamp",
            "baseline",
            "irig_get_s",
            "get_seconds",
            "who",
            "text",
        )
        out = csv.DictWriter(f, fields, delimiter="\t", lineterminator="\n")
        out.writeheader()
        out.writerows(sorted(events, key=lambda e: e["get_seconds"]))
    changed = sum(e["get_seconds"] != e["baseline"] for e in events)
    print(f"Apollo {args.mission}: {changed} of {len(events)} transcript times changed")


if __name__ == "__main__":
    main()
