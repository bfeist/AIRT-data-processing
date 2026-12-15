"""Refit the original SG source -> mission-time map with 30-track evidence.

The first-pass polynomial supplies the coordinate system of the spectral scan.
Render IA once from its source WAV. For a time-coded flight tape retain the
archive's IRIG respeed and derive only a communications mix from that master.
"""

import argparse
import csv
import hashlib
import itertools
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d, maximum_filter1d

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import _bootstrap  # noqa: F401
import sg_respeed
from sg_onsets import allowed_run, read


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def clock_intervals(metadata, heads):
    """Map the actual IRIG-covered parts of the selected tape banks to GET."""
    intervals = []
    for r in read(metadata / "tapes.tsv"):
        if "IRIG" not in r["timing"] or r["tape"] not in heads:
            continue
        folder = metadata / "tapes" / r["tape"] / "timing"
        plan = json.loads((folder / "plan.json").read_bytes())
        with np.load(folder / "timing_map.npz") as grid:
            for lo, hi in plan["support"]["covered_intervals_s"]:
                for seg in plan["get_placement"]["segments"]:
                    a, b = max(lo, seg["tape_start_s"]), min(hi, seg["tape_end_s"])
                    if b > a:
                        t = np.interp(
                            [a, b], grid["input_seconds"], grid["output_seconds"]
                        )
                        x, y = t + seg["get_equals_output_plus_s"]
                        intervals.append(
                            [round(float(x), 4), round(float(y), 4), r["tape"]]
                        )
    return sorted(intervals)


def supported_groups(segment, runs):
    """Pool simultaneous matches; two copies of one instant count only once."""
    c = segment["start"] - segment["offset"]
    rows = []
    for r in runs:
        a = max(segment["start"], float(r["first_center"]) + c)
        b = min(segment["end"], float(r["last_center"]) + c)
        d = float(r["offset"]) - c
        if b > a and abs(d) <= 12 and float(r["peak"]) >= 0.68:
            rows.append((a, b, d))
    # Split at feed delay steps and gaps. A lone transient is insufficient.
    groups = []
    for a, b, d in sorted(rows):
        if (
            not groups
            or a > groups[-1][1] + 90
            or abs(d - np.median(groups[-1][2][-9:])) > 0.28
            or abs(d - groups[-1][2][0]) > 0.5
        ):
            groups.append([a, b, [d], b - a])
        else:
            g = groups[-1]
            g[3] += max(0, b - max(g[1], a))
            g[1] = max(g[1], b)
            g[2].append(d)
    for a, b, shifts, span in groups:
        if span >= 6:
            yield a, b, float(np.median(shifts)), span


def fit_blocks(segment, runs, calls, intervals, joint):
    """Estimate CAPCOM minus reel time in distinct continuous stretches.

    Anchor the scale with direct IRIG wherever possible. A derived 30-track
    clock is correlated with SG and cannot outvote its own transcript inputs.
    Use a local median to estimate that clock's bias against source stamps.
    """
    blocks = list(supported_groups(segment, runs))
    previous = segment["start"]
    origin = segment["start"] - segment["offset"]
    for a, b, d, span in blocks:
        timed = any(lo <= a + d and b + d <= hi for lo, hi, _ in intervals)
        nara = segment["timing"] == "irig"
        checks = []
        for t, stamp in calls:
            if (
                not a - (900 if nara else 360) <= t <= b + (900 if nara else 360)
                or abs(t - stamp) > 12
            ):
                continue
            if any(x - 1 <= t <= y + 1 and abs(v - d) < 0.6 for x, y, v, _ in blocks):
                checks.append(stamp + 0.31 - t)
        center = float(np.median(checks)) if checks else None
        target = 0.0
        reason = "insufficient independent evidence"
        if timed:
            target, reason = d, "30-track IRIG"
        elif nara:
            # Small differences do not displace a recorder clock. A delayed
            # programme needs waveform continuity AND corroborating calls.
            if (
                len(checks) >= 3
                and abs(d) > 1.2
                and abs(center - d) + 0.5 < abs(center)
            ):
                target, reason = d, "broadcast delay"
        elif len(checks) >= 4:
            if abs(center - d) < 0.75 and abs(center - d) < abs(center):
                target, reason = d, "clock and dialogue"
            elif (
                center * d > 0
                and abs(center) > 0.65
                and abs(d) > 0.65
                and np.median(abs(np.asarray(checks) - center)) < 1.2
            ):
                target, reason = min((center, d), key=abs), "dialogue consensus"
            else:
                reason = "disputed clock"
        elif joint is not None and abs(joint - d) < 0.4 and abs(d) < 1.0:
            target, reason = d, "joint fit"
        # Short runs cannot establish an adjustment. They can veto extending
        # one backwards over an earlier exchange with opposite timing.
        if abs(target) > 0.75 and a - previous > 10:
            contrary = set()
            for r in runs:
                u = origin + float(r["first_center"])
                lag = float(r["offset"]) - origin
                if (
                    max(previous, a - 120) < u < a
                    and lag * target < 0
                    and 1 < abs(lag) <= 12
                    and float(r["peak"]) > 0.75
                ):
                    contrary.add(u)
            if len(contrary) >= 3 and max(contrary) - min(contrary) > 10:
                yield (
                    min(contrary),
                    max(contrary),
                    0.0,
                    0.0,
                    0.0,
                    "opposing short runs",
                    0,
                    None,
                )
        yield a, b, d, span, round(target, 4), reason, len(checks), center
        previous = b


def envelope(pcm, start, end):
    """0.1 s blocks. Reserve fast delay transitions for quiet room tone."""
    i, j = round(start * 8000), round(end * 8000)
    n = (j - i) // 800
    x = start + np.arange(n + 1) * 0.1
    level = np.empty(n)
    for k in range(0, n, 5000):
        z = pcm[i + k * 800 : i + min(n, k + 5000) * 800].astype("f").reshape(-1, 800)
        level[k : k + len(z)] = 10 * np.log10(0.01 + np.mean(z * z, axis=1))
    quiet = maximum_filter1d(level, 5) < np.percentile(level, 97) - 17
    return x, quiet


def fit_curve(segment, blocks, pcm):
    """Smooth, monotone respeed. Protect both sides of every recorder cut."""
    start, end = (
        segment["offset"],
        segment["offset"] + segment["end"] - segment["start"],
    )
    c = segment["start"] - start
    if (
        end - start < 15
        or sum(span for _, _, _, span, v, *_ in blocks if abs(v) >= 1.0) < 20
    ):
        return []
    x, quiet = envelope(pcm, start, end)
    # Work in cumulative available movement. The instantaneous additional
    # speed error is limited to 0.6% on speech. Quiet pauses absorb larger
    # jumps in feed delay without removing or duplicating any utterance.
    capacity = np.where(quiet, 0.045, 0.0006)
    distance = np.r_[0, np.cumsum(capacity)]
    control = np.full(len(x), np.nan)
    for a, b, d, span, v, *_ in blocks:
        lo, hi = np.searchsorted(x, [a - c, b - c])
        if hi <= lo:
            continue
        # A waveform plateau can end in a long quiet pause. Put controls
        # on active audio there, leaving room for the transition.
        idx = np.flatnonzero(~quiet[lo:hi]) + lo
        control[idx] = v
    control[:11] = control[-11:] = 0
    # Don't carry a measured displacement through long unsupported tails.
    active = np.flatnonzero(np.isfinite(control))
    for i in np.flatnonzero(np.diff(active) > 2400):
        control[active[i] + 1200 : active[i + 1] - 1199] = 0
    ok = np.isfinite(control)
    target = np.interp(distance, distance[ok], control[ok])
    # Use quiet intervals around each transition, including on both sides
    # of a step. Rate limits are applied in both directions.
    bound = np.minimum(distance, distance[-1] - distance)
    target = np.clip(target, -bound, bound)
    grow = np.where(quiet, 0.125, 0.0006)

    # Project each sign separately, approaching a step from both sides.
    # A short delay cannot drag the following live speech along with it.
    def limited(values, up, down):
        for arr, limits in ((values, up), (values[::-1], down[::-1])):
            np.minimum.accumulate(arr - np.r_[0, np.cumsum(limits)], out=arr)
            arr += np.r_[0, np.cumsum(limits)]
        return values

    target = limited(np.maximum(target, 0), grow, capacity) - limited(
        np.maximum(-target, 0), capacity, grow
    )
    # A sign reversal must also respect the total speed limit.
    target = limited(target, grow, capacity)
    target = gaussian_filter1d(target, 1.4, mode="constant")
    target[:2] = target[-2:] = 0
    if max(abs(target)) < 0.75:
        return []
    keep = {0, len(x) - 1}
    stack = [(0, len(x) - 1)]
    while stack:
        i, j = stack.pop()
        if j - i < 2:
            continue
        diff = abs(target[i : j + 1] - np.linspace(target[i], target[j], j - i + 1))
        k = i + int(diff.argmax())
        if diff[k - i] > 0.003:
            keep.add(k)
            stack.extend([(i, k), (k, j)])
    return [[round(float(x[k]), 5), round(float(target[k]), 5)] for k in sorted(keep)]


def displacement(rows, u):
    if not rows:
        return np.zeros_like(u, dtype=float)
    return np.interp(u, *zip(*rows), left=0, right=0)


def inverse_map(reel, duration, rows):
    """Compose the fitted residual with the base rate before any resampling."""
    t, u = sg_respeed.inverse_map(reel, duration)
    out = u + displacement(rows, u)
    # The 8 kHz analysis grid can end a fraction of a frame beyond the
    # full-resolution source. Snap only sub-microsecond endpoint residue.
    if abs(out[-1] - u[-1]) < 1e-6:
        out[-1] = u[-1]
    if (
        not np.isfinite(out).all()
        or out[0] != 0
        or out[-1] != u[-1]
        or np.any(np.diff(out) < 0.48 * np.diff(t))
        or np.any(np.diff(out) > 2.4 * np.diff(t))
    ):
        raise ValueError("invalid refit map")
    return t, out


def replay_inputs(catalog):
    """Require a reviewed exclusion list, even if it is empty for this mission."""
    return {
        name: digest(catalog / name)
        for name in ("sg_web/replays.tsv", "sg_refit/exclusions.json")
    }


def check_replays(plan, catalog):
    if plan.get("replay_inputs") != replay_inputs(catalog):
        raise ValueError("Replay review changed. Refit the SG timing map.")


def replay_guards(catalog, ia, voice, audio):
    """Translate original reel and GET exclusions to first-pass file time."""
    path = catalog / "sg_refit/exclusions.json"
    masks = json.loads(path.read_bytes())
    guards = defaultdict(list)
    for r in read(catalog / "sg_web/replays.tsv"):
        guards[r["reel"] + "-AAA"].append(
            (float(r["file_start_s"]), float(r["file_end_s"]))
        )
    for key, ranges in masks.get("ia_source_seconds", {}).items():
        reel = ia[key]
        for a, b in ranges:
            guards[key].append(
                (a + sg_respeed.drift(reel, a), b + sg_respeed.drift(reel, b))
            )
    for key, ranges in masks.get("flight_get_seconds", {}).items():
        record = audio / "nara_retimed" / ("255-PAOa-" + key) / (key + ".json")
        for seg in json.loads(record.read_bytes())["segments"]:
            c = seg["get_equals_output_plus_s"] - voice[key]["voice_late_s"]
            guards[key].extend((a - c, b - c) for a, b in ranges)
    for key, spans in guards.items():
        merged = []
        for a, b in sorted(spans):
            if merged and merged[-1][1] >= a:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        guards[key] = merged
    return dict(guards), masks.get("capcom_get_seconds", {})


def clean_rate(reel, anchors):
    """Re-estimate the fixed-degree base using live rows only, keeping the
    original segment identities even if a replay had its own intercept."""
    from sg_drift_fit import Fit

    segments = sorted({int(r["segment"]) for r in anchors})
    if not segments:
        raise ValueError("No live anchors remain")
    t, y, w, k = np.array(
        [
            [
                float(r["source_s"]),
                float(r["offset_s"]),
                float(r["weight"]),
                segments.index(int(r["segment"])),
            ]
            for r in anchors
        ]
    ).T
    model = Fit(t, y, w, k.astype(int), reel["degree"], reel["duration_s"], None)
    return model.poly, dict(zip(segments, model.constants, strict=True))


def live_curve(reel, rate, index, left, right, control):
    """Apply the live-only polynomial in the existing file coordinates.
    The first pass remains the coordinate system for cuts and scan matches."""
    poly, constants = rate
    if index not in constants or right - left < 1:
        return control
    s = reel["segments"][index]
    a, b = s["source_start_s"], s["source_end_s"]
    t = np.linspace(a, b, max(2, int(np.ceil((b - a) / 30)) + 1))
    old = sg_respeed.drift(reel, t)
    u = t + old
    delta = (
        sg_respeed.drift({**reel, "drift_coefficients_s": poly}, t)
        - old
        + constants[index]
        - s["constant_s"]
    )
    # Keep the actual clip edges fixed. Limit the transition to 0.3% rate.
    width = min((right - left) / 2, max(2.0, float(max(abs(delta))) / 0.003))
    x = np.unique(
        [
            left,
            right,
            left + width,
            right - width,
            *u[(u > left) & (u < right)],
            *[p[0] for p in control],
        ]
    )
    y = np.interp(x, u, delta) * np.minimum(1, np.minimum(x - left, right - x) / width)
    y += displacement(control, x)
    return [[round(float(a), 5), round(float(b), 6)] for a, b in zip(x, y, strict=True)]


def fit(catalog, work, cache, metadata, key, audio, report):
    maps = catalog / "sg_drift/sg_drift_maps.json"
    old = json.loads(maps.read_bytes())
    revisions = metadata / "shared/timing/space-to-ground/ia_segment_revision.json"
    joint = json.loads(revisions.read_bytes())
    if joint["drift_maps_sha256"] != digest(maps):
        raise ValueError("30-track fit refers to a different SG edition")
    offsets = {s["key"]: -s["offset_s"] for s in joint["segments"]}
    anchors = work / "sg_drift_residuals.tsv"
    intervals = clock_intervals(
        metadata, {r["tape"] for r in read(key) if r["head"].startswith("HR1")}
    )
    runs = cache / "pause-scan/runs.csv"
    ia = {r["reel"]: r for r in old["reels"]}
    late = catalog / "sg_web/late_maps.json"
    if late.exists():
        ia.update(json.loads(late.read_bytes()))
    voice_file = catalog / "nara_voice/nara_voice_offsets.json"
    voice = json.loads(voice_file.read_bytes())["tapes"]
    guards, capcom = replay_guards(catalog, ia, voice, audio)
    masks = {"exclude_file_s": guards, "exclude_capcom_get": capcom}
    by = defaultdict(list)
    for row in read(runs, ","):
        if allowed_run(row, masks):
            by[row["source"].removeprefix("255-PAOa-")].append(row)
    live = defaultdict(list)
    removed = defaultdict(int)
    calls = defaultdict(set)
    for r in read(anchors):
        if r["status"] not in ("ok", "flagged"):
            continue
        reel = r["reel"]
        t = float(r["source_s"])
        drift = sg_respeed.drift(ia[reel], t)
        constant = ia[reel]["segments"][int(r["segment"])]["constant_s"]
        if abs(drift + constant - float(r["fitted_s"])) > 0.0011:
            raise ValueError("anchor does not match source map")
        if any(a <= t + drift < b for a, b in guards.get(reel, ())):
            removed[reel] += 1
            continue
        live[reel].append(r)
        calls[reel].add((t + drift, int(r["get_seconds"])))
    nara = work / "nara_transcript_check.tsv"
    exclusions = catalog / "sg_refit/exclusions.json"
    blocked = json.loads(exclusions.read_bytes()).get("flight_get_seconds", {})
    for r in read(nara):
        if any(
            lo <= float(r["heard_get_s"]) < hi for lo, hi in blocked.get(r["tape"], ())
        ):
            continue
        if float(r["follow"]) >= 0.75 and r["source"] != "PAO":
            calls[r["tape"]].add((float(r["heard_get_s"]), float(r["get_s"])))
    rates = {key: clean_rate(ia[key], live[key]) for key in removed}
    results = {}
    inputs = {
        "base": digest(maps),
        "joint": digest(revisions),
        "anchors": digest(anchors),
        "runs": digest(runs),
        "nara": digest(nara),
        "voice": digest(voice_file),
    }
    with report.open("w", encoding="utf8", newline="") as out:
        writer = csv.writer(out, delimiter="\t", lineterminator="\n")
        writer.writerow(
            [
                "reel",
                "start",
                "end",
                "capcom_minus_reel",
                "matched_s",
                "target",
                "reason",
                "calls",
                "dialogue_s",
            ]
        )
        for reel in sorted(set(by) | set(removed)):
            flight = reel in voice
            if reel not in live and not flight:
                continue
            name = ("255-PAOa-" if flight else "") + reel
            file = cache / (name + ".s16")
            pcm = np.memmap(file, dtype="<i2", mode="r")
            length = len(pcm) / 8000
            if flight:
                v = voice[reel]
                if v["voice_late_s"] is None:
                    continue
                record = audio / "nara_retimed" / name / (reel + ".json")
                mix = json.loads(record.read_bytes())
                sha = mix["outputs"]["mix"]["decoded_int24_sha256"]
                segments = mix["segments"]
            else:
                sha = ia[reel]["sha256"]
                segments = sg_respeed.output_segments(ia[reel])
            curve = []
            for k, s in enumerate(segments):
                origin = s["get_equals_output_plus_s"]
                overrides = voice[reel].get("intervals", []) if flight else []
                transitions = [
                    iv[key] - origin
                    for iv in overrides
                    for key in ("get_from_s", "get_to_s")
                ]
                lo, hi = s["output_start_s"], min(length, s["output_end_s"])
                cuts = sorted(
                    {
                        lo,
                        hi,
                        *(u for u in transitions if lo < u < hi),
                        *(
                            u
                            for pair in guards.get(reel, ())
                            for u in pair
                            if lo < u < hi
                        ),
                    }
                )
                for left, right in itertools.pairwise(cuts):
                    if any(a <= left < b for a, b in guards.get(reel, ())):
                        continue
                    lag = next(
                        (
                            iv["voice_late_s"]
                            for iv in overrides
                            if iv["get_from_s"] <= origin + left < iv["get_to_s"]
                        ),
                        voice[reel]["voice_late_s"] if flight else 0,
                    )
                    c = origin - lag
                    segment = {
                        "offset": left,
                        "start": left + c,
                        "end": right + c,
                        "timing": "irig" if flight else "ia",
                    }
                    observations = [
                        (u if flight else u + c, stamp) for u, stamp in calls[reel]
                    ]
                    blocks = list(
                        fit_blocks(
                            segment,
                            by[reel],
                            observations,
                            intervals,
                            None if reel in guards else offsets.get(f"ia:{reel}:{k}"),
                        )
                    )
                    for row in blocks:
                        writer.writerow(
                            [
                                reel,
                                *[
                                    round(v, 4) if isinstance(v, float) else v
                                    for v in row
                                ],
                            ]
                        )
                    control = fit_curve(segment, blocks, pcm)
                    if reel in rates:
                        control = live_curve(
                            ia[reel], rates[reel], k, left, right, control
                        )
                    curve.extend(control)
            if curve:
                results[reel] = {
                    "source_sha256": sha,
                    "kind": "flight_mix" if flight else "ia",
                    "knots": [list(pair) for pair in dict.fromkeys(map(tuple, curve))],
                }
    return {
        "version": "sg-refit-v1",
        "inputs": inputs,
        "irig": intervals,
        "reels": results,
        "replay_inputs": replay_inputs(catalog),
        "excluded_anchors": dict(removed),
        **masks,
    }


def decoded_hash(path):
    import soundfile as sf

    h = hashlib.sha256()
    for samples in sf.blocks(path, blocksize=524288, dtype="int32"):
        h.update((samples >> 8).tobytes())
    return h.hexdigest()


def map_id(plan, name):
    return hashlib.sha256(
        json.dumps(
            [plan["version"], plan["inputs"]["base"], plan["reels"][name]],
            sort_keys=True,
        ).encode()
    ).hexdigest()


def render(name, plan, source, folder, catalog):
    """Write a new full resolution WAV, keeping all previous editions immutable."""
    import soundfile as sf

    check_replays(plan, catalog)
    row = plan["reels"][name]
    flight = row["kind"] == "flight_mix"
    reel = {"reel": name, "drift_coefficients_s": [], "drift_scale_s": 1}
    maps = catalog / "sg_drift/sg_drift_maps.json"
    if digest(maps) != plan["inputs"]["base"]:
        raise ValueError("changed base map")
    if not flight:
        reel = next(
            r for r in json.loads(maps.read_bytes())["reels"] if r["reel"] == name
        )
    directory = folder / name
    directory.mkdir(parents=True, exist_ok=True)
    wav = directory / (name + ".wav")
    meta = wav.with_suffix(".json")
    identity = map_id(plan, name)
    if meta.exists() and wav.exists():
        old = json.loads(meta.read_bytes())
        if old["map_sha256"] == identity and digest(wav) == old["wav_sha256"]:
            return wav
        raise ValueError(f"Use a new edition directory for {name}")
    check = decoded_hash if flight else digest
    if check(source) != row["source_sha256"]:
        raise ValueError(f"Source hash mismatch for {source}")
    info = sf.info(source)
    t, u = inverse_map(reel, info.frames / info.samplerate, row["knots"])
    partial = wav.with_suffix(".partial.wav")
    stats = sg_respeed.render(
        source, partial, t, u, lambda m: print(name, m, flush=True)
    )
    if stats["decoded_int24_sha256"] != decoded_hash(partial):
        raise ValueError(f"PCM verification failed on {name}")
    partial.replace(wav)
    record = {
        "reel": name,
        "version": plan["version"],
        "map_sha256": identity,
        "source": source.name,
        "source_sha256": row["source_sha256"],
        "source_hash_basis": "decoded_int24" if flight else "file",
        "wav_sha256": digest(wav),
        "inputs": plan["inputs"],
        "stats": stats,
        "output_duration_s": stats["frames"] / stats["sample_rate"],
    }
    meta.write_text(json.dumps(record, indent=2) + "\n", encoding="utf8", newline="\n")
    print(name, stats["frames"], stats["seconds"], flush=True)
    return wav


def source_path(name, row, audio):
    if row["kind"] == "flight_mix":
        return audio / "nara_retimed" / ("255-PAOa-" + name) / (name + "_mix.wav")
    return audio / "Internet Archive" / (name + ".wav")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("fit", "render"))
    p.add_argument("--mission", type=int, required=True)
    p.add_argument("--audio", type=Path, required=True)
    p.add_argument(
        "--work",
        type=Path,
        help="Directory containing the initial SG residuals and NARA checks",
    )
    p.add_argument("--cache", type=Path, help="First-pass PCM and pause-scan directory")
    p.add_argument("--metadata", type=Path, help="Mission 30-track metadata")
    p.add_argument("--key", type=Path, help="Final tape_channel_key.tsv")
    p.add_argument("--plan", type=Path)
    p.add_argument(
        "--output",
        type=Path,
        required=True,
        help="New edition directory for WAVs and review tables",
    )
    p.add_argument("--reel", action="append", help="Render just this reel (repeatable)")
    args = p.parse_args()
    catalog = (
        Path(__file__).resolve().parents[3]
        / "MISSION_DATA"
        / str(args.mission)
        / "catalog"
    )
    path = args.plan or catalog / "sg_refit" / "map.json"
    args.output.mkdir(parents=True, exist_ok=True)
    if args.action == "fit":
        if not all([args.work, args.cache, args.metadata, args.key]):
            p.error("fit requires --work, --cache, --metadata and --key")
        plan = fit(
            catalog,
            args.work,
            args.cache,
            args.metadata,
            args.key,
            args.audio,
            args.output / "source-fit.tsv",
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(plan, indent=1) + "\n", encoding="utf8", newline="\n"
        )
        print(path, len(plan["reels"]), "reels selected")
    else:
        plan = json.loads(path.read_bytes())
        for name in args.reel or plan["reels"]:
            source = source_path(name, plan["reels"][name], args.audio)
            render(name, plan, source, args.output, catalog)


if __name__ == "__main__":
    main()
