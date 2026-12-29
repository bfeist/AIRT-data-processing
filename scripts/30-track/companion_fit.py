"""Estimate absolute placement from shared speech. No reference transport is loaded."""

from collections import defaultdict
from pathlib import Path
import re

import numpy as np
import soundfile as sf
from scipy import signal
from scipy.interpolate import PchipInterpolator

from tape_metadata import digest, encoded, put, read

RATE = 8000
BLOCK = 60
MAX_GAP = 180


def words(path):
    record = read(path)
    start = record["identity"]["canonical_origin_s"]
    return [
        (w["w"], start + w["sf"] / RATE)
        for seg in record["segments"]
        for w in seg["words"]
        if w.get("sf") is not None
    ]


def phrases(channels):
    index = defaultdict(list)
    for ch, tokens in channels.items():
        clean = [(re.sub("[^a-z0-9]", "", word.lower()), t) for word, t in tokens]
        for i in range(len(clean) - 3):
            group = clean[i : i + 4]
            phrase = tuple(k for k, _ in group)
            if (
                all(phrase)
                and group[-1][1] - group[0][1] < 4
                and len(index[phrase]) < 13
            ):
                index[phrase].append((ch, group[1][1]))
    return index


def leads(left, right):
    a, b = phrases(left), phrases(right)
    found = {}
    for phrase in sorted(a.keys() & b.keys()):
        if len(a[phrase]) * len(b[phrase]) > 36:
            continue
        for i, x in a[phrase]:
            for j, y in b[phrase]:
                found.setdefault((i, j, int(x // 3), int(y // 3)), (x, y, i, j))
    return list(found.values())


def clip(path, start, length):
    with sf.SoundFile(path) as src:
        at = round(start * RATE)
        if src.samplerate != RATE or src.channels != 1:
            raise ValueError("Expected mono 8 kHz speech")
        if at < 0 or at + length > len(src):
            return None
        src.seek(at)
        audio = src.read(length, dtype="float64")
    return signal.sosfiltfilt(
        signal.butter(4, [350, 2850], fs=RATE, btype="bandpass", output="sos"), audio
    )


def correlate(a, b, rate=1.0):
    """Normalized local correlation, with polarity and fractional peak refinement."""
    n = round(len(a) * rate)
    x = signal.resample(a, n)
    x -= x.mean()
    power = np.r_[0, np.cumsum(b * b)]
    norms = np.sqrt(np.maximum(0, power[n:] - power[:-n])) * np.linalg.norm(x)
    cc = abs(signal.correlate(b, x, mode="valid", method="fft")) / np.maximum(
        norms, 1e-10
    )
    k = int(cc.argmax())
    if not 0 < k < len(cc) - 1 or cc[k] < 0.32:
        return None
    l, m, r = cc[k - 1 : k + 2]
    cc[max(0, k - 100) : k + 101] = 0
    if m < 1.35 * cc.max():
        return None
    return float(
        (k + 0.5 * (r - l) / max(2 * m - l - r, 1e-12) + n / 2 - len(b) / 2) / RATE
    ), float(m)


def shift(heads, ch, t):
    knots = heads["channels"][str(ch)]["knots"]
    return float(np.interp(t, *np.array(knots).T))


def resolved(heads, ch, t):
    rows = heads["channels"][str(ch)].get("rows")
    if not rows or not heads.get("interval_s"):
        return True
    index = int(t // heads["interval_s"])
    return 0 <= index < len(rows) and rows[index] != "?"


def placement(clock, position):
    if "intervals" in clock:
        return next((position+offset for a, b, offset in clock["intervals"] if a <= position <= b), None)
    get = clock["offset"] + position
    return get if clock["start"] <= get <= clock["stop"] else None


def match(
    candidates, local, reference, heads, clock, rates=(1.0,), reference_heads=None
):
    """Recipient times are canonical post-05b. Reference times are local file seconds."""
    events = []
    for x, y, i, j in candidates:
        if not resolved(heads, i, x):
            continue
        path, origin = local[i]
        ref, offset = reference[j]
        a = clip(path, x - origin - 0.25, 4000)
        b = clip(ref, y - 1.75, 28000)
        if a is None or b is None:
            continue
        hits = [v for rate in rates if (v := correlate(a, b, rate))]
        if hits:
            lag, score = max(hits, key=lambda v: v[1])
            position = offset + y + lag
            if reference_heads is not None:
                if not resolved(reference_heads, j, position):
                    continue
                position -= shift(reference_heads, j, position)
            get = placement(clock, position)
            if get is not None:
                events.append([x - shift(heads, i, x), get, score, i, j])
    return events


def stats(errors):
    err = np.asarray(errors)
    if not len(err):
        return {}
    return dict(
        zip(
            ("median", "p95", "p99", "max"),
            np.percentile(abs(err) * 1000, [50, 95, 99, 100]).tolist(),
        ),
        drift_ms=float((err[-1] - err[0]) * 1000),
        count=len(err),
    )


def partition(events):
    train, test = [], []
    for event in sorted(events):
        x = event[0]
        # Guard both edges so no waveform window straddles a held-out minute.
        if 3 < x % BLOCK < BLOCK - 3:
            (test if int(x // BLOCK) % 5 == 2 else train).append(event)
    return train, test


def solve(events, duration, *, raw=False):
    train, test = partition(events)
    # One high quality observation per five seconds regardless of fan-out.
    bins = {}
    for e in train:
        if 0 <= e[0] <= duration and e[2] > bins.get(int(e[0] // 5), [0, 0, 0])[2]:
            bins[int(e[0] // 5)] = e
    selected = list(bins.values())
    if len(selected) < 4:
        raise ValueError("Insufficient independent speech anchors")
    x, y = np.array([e[:2] for e in selected]).T
    # Reject isolated coincidences before interpolating. The rate limit applies
    # to restored audio, not to raw pilot transports.
    nominal = 1.0
    if raw:
        from scipy.stats import theilslopes

        nominal = float(theilslopes(y, x).slope)
        if not 0.95 < nominal < 1.05:
            raise ValueError("No coherent transport trend")
    good = np.zeros(len(x), bool)
    for i, t in enumerate(x):
        near = (abs(x - t) <= MAX_GAP) & (
            abs((y - y[i]) - nominal * (x - t)) <= 0.04 + 0.005 * abs(x - t)
        )
        good[i] = near.sum() >= 3
    x, y = x[good], y[good]
    groups = []
    breaks = (
        np.flatnonzero(
            (np.diff(x) > MAX_GAP) | (abs(np.diff(y) / np.diff(x) - nominal) > 0.01)
        )
        + 1
    )
    for ids in np.split(np.arange(len(x)), breaks):
        if len(ids) >= 3:
            groups.append(np.column_stack((x[ids], y[ids])).tolist())
    if not groups:
        raise ValueError("No supported continuous overlap")
    gaps, errors, held, checks = [], [], [], []
    cursor = 0.0
    for group in groups:
        a, b = np.array(group).T
        if a[0] > cursor:
            gaps.append([cursor, float(a[0])])
        cursor = float(a[-1])
        from scipy.interpolate import CubicHermiteSpline

        derivative = PchipInterpolator(a, b).derivative()(a)
        derivative[[0, -1]] = nominal
        curve = CubicHermiteSpline(a, b, derivative)
        before = len(held)
        for event in test:
            t, g = event[:2]
            if a[0] <= t <= a[-1]:
                errors.append(float(curve(t) - g))
                held.append(event)
        checks.append(len({int(e[0] // BLOCK) for e in held[before:]}))
    if cursor < duration:
        gaps.append([cursor, duration])
    residual = stats(errors)
    return dict(
        nominal=nominal,
        groups=groups,
        unsupported=gaps,
        discontinuities=len(groups) - 1,
        anchors=sum(map(len, groups)),
        held=held,
        residual_ms=residual,
        coverage_s=sum(g[-1][0] - g[0][0] for g in groups),
        validation_blocks=checks,
        validated=min(checks) >= 3 and residual["p99"] <= 25 and residual["max"] <= 50,
    )


def map_arrays(result, duration, *, review=False):
    """Hold unity rate at unsupported edges. Never interpolate across a break."""
    if not review and (not result["validated"] or result.get("nominal", 1) != 1):
        raise ValueError("Unverified companion timing requires review")
    from scipy.interpolate import CubicHermiteSpline

    points = np.vstack(result["groups"])
    delta = np.diff(points, axis=0)
    # Adjacent interval fits can share an identical endpoint. Keep the
    # derivatives separate so a verified native span stays at unity rate.
    if review:
        delta = delta[np.any(delta != 0, axis=1)]
    if np.any(delta <= 0):
        raise ValueError("Conflicting companion anchors")
    ticks = np.arange(0, duration, 0.1)
    knots = np.r_[points[:, 0], duration]
    # A decimal second slot and arange's tick can differ by one ULP.
    # Keep the exact knot so the corresponding output samples stay ordered.
    near = np.clip(np.rint(knots * 10).astype(int), 0, len(ticks)-1)
    grid = np.unique(np.r_[np.delete(ticks, near[abs(ticks[near]-knots) < 1e-9]), knots])
    output = grid.copy()
    rate = np.ones_like(grid)
    segments = []
    displacement = 0.0
    for group in result["groups"]:
        x, y = np.asarray(group).T
        slope = PchipInterpolator(x, y).derivative()(x)
        slope[[0, -1]] = 1
        curve = CubicHermiteSpline(x, y, slope)
        offset = float(y[0] - x[0] - displacement)
        inside = (x[0] <= grid) & (grid <= x[-1])
        output[inside] = curve(grid[inside]) - offset
        rate[inside] = curve.derivative()(grid[inside])
        displacement = float(y[-1] - offset - x[-1])
        output[grid > x[-1]] = grid[grid > x[-1]] + displacement
        segments.append(
            dict(
                segment=len(segments),
                tape_start_s=float(x[0]),
                tape_end_s=float(x[-1]),
                get_equals_output_plus_s=offset,
                first_get_s=float(y[0]),
                last_get_s=float(y[-1]),
            )
        )
    limit = .05 if review else .02
    if not np.isfinite(output).all() or np.max(abs(rate-1)) > limit or np.any(np.diff(output) <= 0):
        raise ValueError("Unsafe companion rate")
    return grid, output, rate, segments


def combine(solutions):
    """Pool absolute anchors from separately verified references on a common recipient."""
    _, binding, heads, channels = solutions[0]
    if len(solutions) == 1:
        return solutions[0]
    events = []
    for result, other, _, _ in solutions:
        if (
            not result["validated"]
            or other["inputs"] != binding["inputs"]
            or other["rows"] != binding["rows"]
            or other["clock"]["calibration"] != binding["clock"]["calibration"]
        ):
            raise ValueError("Incompatible companion editions")
        events.extend(result["events"])
    combined = solve(events, binding["inputs"]["duration"])
    if not combined["validated"] or combined["coverage_s"] < max(
        s[0]["coverage_s"] for s in solutions
    ):
        raise ValueError("Combined references need review")
    combined["events"] = events
    return (
        combined,
        dict(binding, additional=[s[1] for s in solutions[1:]]),
        heads,
        channels,
    )


def guard(tape, clock):
    if (
        clock.get("authority") not in ("native", "independent-sg")
        or clock.get("reference")
        or clock["tape"] == tape.name
        or clock["tape"].split("_")[0] != tape.name.split("_")[0]
    ):
        raise ValueError("Circular or non-native reference")


def archived(reference, archive, clock):
    """Read small aligned word records first. Open only matched archive audio."""
    import csv
    from tape_metadata import Tape

    root = archive / (reference.base.name + "_30-Track")
    saved = Tape(root / "metadata", reference.name)
    receipt = read(saved.path / "archive.json")
    if (
        receipt["final"] != reference.name
        or digest(saved.path / "timing/plan.json") != clock["timing"]
    ):
        raise ValueError("Wrong archive timing edition")
    from final_storage import delivered
    folder = delivered(root, saved, receipt)
    plan, _ = reference.timing()
    if "head_rows.json" not in plan["artifacts"]:
        raise ValueError("Missing reference head rows")
    paths, tokens, hashes = {}, {}, {}
    for target in plan["targets"]:
        ch = target["channel"]
        name = f"CH{ch:02}"
        key = name + "/timed_transcript.tsv"
        path = folder / key
        if digest(path) != receipt["files"][key]:
            raise ValueError("Changed archived transcript")
        hashes[key] = receipt["files"][key]
        retime = reference.path / "channels" / name / "retime.json"
        record = read(retime)["settings"]["shared_plan"]
        offset = record["output_start_seconds"]
        if record["channel"] != ch or record["tape"] != reference.name:
            raise ValueError("Reference row placement mismatch")
        hashes[name + "/retime.json"] = digest(retime)
        with path.open(encoding="utf-8-sig") as stream:
            tokens[ch] = []
            for word in csv.DictReader(stream, delimiter="\t"):
                if word["kind"] == "word" and word["get_start_s"] and word["start_s"]:
                    t = float(word["start_s"])
                    expected = placement(clock, offset+t)
                    if expected is None:
                        continue
                    if abs(float(word["get_start_s"]) - expected) > 0.002:
                        raise ValueError(
                            "Archive transcript disagrees with reference clock"
                        )
                    tokens[ch].append((word["text"], t))
        (wav,) = [
            k
            for k in receipt["files"]
            if k.startswith(name + "/") and k.lower().endswith(".wav")
        ]
        if Path(wav).parts != (name, Path(wav).name):
            raise ValueError("Unsafe archive member")
        paths[ch] = (folder / wav, offset)
    return tokens, paths, hashes, receipt["files"]


def align(tape, work, reference, archive, workers, head_path=None):
    import one_tape
    import companions
    import irig_rows
    import interval_timing

    clock = interval_timing.reference(reference) or companions.native(reference)
    if not clock or ("intervals" in clock and not clock["intervals"]):
        raise ValueError("No verified reference")
    guard(tape, clock)
    import shutil

    if shutil.disk_usage(work).free < 2 * (1 << 30):
        raise ValueError(
            "Insufficient space for companion row measurements and match checkpoints"
        )
    channels = list(one_tape.post_channels(tape, work))
    duration = max(c["origin_s"] + c["duration_s"] for c in channels)
    data = irig_rows.inventory(tape, channels, relative=True)
    mixed = interval_timing.selected(tape)
    if mixed:
        head_path = interval_timing.folder(tape) / "head_rows.json"
    if not head_path:
        head_path = irig_rows.measure(tape, channels, workers, relative=True)
    heads = read(head_path)
    from tape_metadata import validate_heads

    if heads.get("method") == "companion-speech-v1" and heads.get(
        "inputs"
    ) != irig_rows.key(data):
        raise ValueError("Changed recipient row inputs")
    validate_heads(dict(tape=tape.name, targets=channels), heads)
    local = {c["channel"]: (Path(c["wav"]), c["origin_s"]) for c in channels}
    left = {i: words(tape.path / f"channels/CH{i:02}/transcript.json") for i in local}
    receipt = (
        archive
        / (reference.base.name + "_30-Track")
        / "metadata"
        / reference.base.name
        / "tapes"
        / reference.name
        / "archive.json"
    )
    reference_heads = None
    if receipt.exists() and "timing" in clock:
        right, paths, hashes, files = archived(reference, archive, clock)
    else:
        ref_channels = list(one_tape.post_channels(reference, work))
        if clock.get("authority") == "independent-sg":
            raise ValueError("Reviewed SG clock needs its verified retimed archive")
        if "intervals" in clock:
            ref_data = irig_rows.inventory(reference, ref_channels, relative=True)
            if irig_rows.key(ref_data) != clock["inputs"]:
                raise ValueError("Changed partial reference audio or transcripts")
            reference_heads = read(interval_timing.folder(reference) / "head_rows.json")
        else:
            ref_data = irig_rows.inventory(reference, ref_channels)
            reference_heads = read(reference.path / "timing/head_rows.json")
            if "head_rows.json" not in reference.timing()[0]["artifacts"]:
                raise ValueError("Missing selected reference rows")
        hashes = {
            "inventory": irig_rows.key(ref_data),
            "heads": irig_rows.key(reference_heads),
        }
        paths = {c["channel"]: (Path(c["wav"]), c["origin_s"]) for c in ref_channels}
        right = {
            ch: [
                (word, t - origin)
                for word, t in words(
                    reference.path / f"channels/CH{ch:02}/transcript.json"
                )
            ]
            for ch, (_, origin) in paths.items()
        }
        files = {
            f"CH{ch:02}/" + path.name: ref_data["channels"][str(ch)]["identity"][
                "content_sha256"
            ]
            for ch, (path, _) in paths.items()
        }
    candidates = leads(left, right)
    for j in sorted({r[3] for r in candidates}):
        path = paths[j][0]
        key = f"CH{j:02}/" + path.name
        if digest(path) != files[key]:
            raise ValueError("Changed reference WAV")
        hashes[key] = files[key]
    binding = dict(
        clock=clock,
        reference_files=hashes,
        inputs=data,
        rows=digest(head_path),
        solver=digest(Path(__file__)),
        interval_solver=digest(Path(interval_timing.__file__)) if mixed else None,
    )
    root = tape.processing / "companion" / tape.name / irig_rows.key(binding)[:20]
    checkpoint = root / "matches.json"
    if checkpoint.exists():
        saved = read(checkpoint)
        events = saved["events"]
        if saved["binding"] != binding or saved["checksum"] != irig_rows.key(events):
            raise ValueError("Stale companion matches")
    else:
        events = match(
            candidates, local, paths, heads, clock, reference_heads=reference_heads,
            rates=np.arange(.96, 1.041, .005) if mixed else (1.,)
        )
        put(
            checkpoint,
            encoded(
                dict(binding=binding, events=events, checksum=irig_rows.key(events))
            ),
        )
    if mixed:
        result = interval_timing.check_matches(events, duration, interval_timing.reference(tape)["intervals"])
    else:
        result = solve(events, duration)
    result["events"] = events
    put(root / "result.json", encoded(result))
    return result, binding, head_path, channels


def solution(tape, result, binding, head_path, channels, *, candidate=None):
    """Create a single stage 07 edition. The normal publisher checks every target."""
    import tempfile

    if candidate is None:
        for item in [binding, *binding.get("additional", [])]:
            guard(tape, item["clock"])
    duration = binding["inputs"]["duration"]
    x, y, rate, segments = map_arrays(result, duration, review=candidate is not None)
    targets, origins = [], set()
    for c in channels:
        review = read(Path(c["review_path"]))
        row = dict(review["source"], flutter_map_sha256=review["map_sha256"])
        targets.append(row)
        origins.add(
            row["absolute_start"]
            - row.get("acquisition_start_seconds", row["start_seconds"])
        )
    if len(origins) != 1 or digest(head_path) != binding["rows"]:
        raise ValueError("Changed registration")
    support = dict(
        covered_intervals_s=[[g[0][0], g[-1][0]] for g in result["groups"]],
        unsupported=result["unsupported"],
    )
    model = dict(
        method="interval_timing_v1" if candidate else "companion_speech_v1",
        anchors=[
            dict(input_seconds=t, get_s=g)
            for group in result["groups"]
            for t, g in group
        ],
        kernel_sigma_seconds=0,
        output_duration_seconds=float(y[-1]),
        chosen_validation=result.get("residual_ms", result.get("fit")),
        support=support,
        binding=binding,
        validation=result,
    )
    # Unplaced edges remain tape-relative. Do not publish a full GET segment across a gap.
    with tempfile.TemporaryDirectory(dir=tape.processing) as tmp:
        root = Path(tmp)
        np.savez_compressed(
            root / "timing_map.npz",
            input_seconds=x,
            output_seconds=y,
            recorded_speed_ratio=rate,
        )
        put(root / "curve.json", encoded(model))
        plan = dict(
            schema=2,
            status="complete",
            input_stage="defluttered",
            tape=tape.name,
            method=model["method"],
            evidence=binding,
            origin_filename_seconds=origins.pop(),
            input_duration_seconds=duration,
            complete_defluttered_coverage=True,
            references=[],
            reference_count=0,
            targets=targets,
            get_placement=dict(
                segments=segments,
                reference="earlier measured row",
                rule="GET is output tape time plus the supported segment offset",
            ),
            support=support,
            review_flags=dict(unsupported=result["unsupported"]),
            artifacts={k: digest(root / k) for k in ("curve.json", "timing_map.npz")},
        )
        put(root / "plan.json", encoded(plan))
        if candidate is None:
            tape.publish_timing(root, head_path)
        else:
            for name in ("timing_map.npz", "curve.json", "plan.json"):
                put(candidate / name, (root / name).read_bytes())
            put(candidate / "head_rows.json", head_path.read_bytes())


def cross_check(left, right, archive):
    """Check absolute agreement on independent 07b deliveries, including uncoded edges."""
    from companions import native

    a, b = native(left), native(right)
    guard(left, b)
    guard(right, a)
    u, x, hx, files_x = archived(left, archive, a)
    v, y, hy, files_y = archived(right, archive, b)
    # Both sides already received their own row shifts at 07b.
    shortlist = []
    for t, s, i, j in leads(u, v):
        first = t + x[i][1] + a["offset"]
        second = s + y[j][1] + b["offset"]
        if abs(first - second) < 4:
            shortlist.append((t, s, i, j))
    verified = set()
    matches = []
    for t, s, i, j in shortlist:
        for ch, (path, _), files, hashes in [
            (i, x[i], files_x, hx),
            (j, y[j], files_y, hy),
        ]:
            if path not in verified:
                name = f"CH{ch:02}/" + path.name
                if digest(path) != files[name]:
                    raise ValueError("Changed archived reference")
                hashes[name] = files[name]
                verified.add(path)
        p, q = clip(x[i][0], t - 0.25, 4000), clip(y[j][0], s - 1.75, 28000)
        if p is None or q is None:
            continue
        hit = correlate(p, q)
        if hit:
            first = t + x[i][1] + a["offset"]
            second = s + hit[0] + y[j][1] + b["offset"]
            matches.append([first, second, i, j, hit[1]])
    return dict(
        left=a,
        right=b,
        matches=sorted(matches),
        sources=[hx, hy],
        solver=digest(Path(__file__)),
    )


def agreement(check, side):
    """Extend confidence only where the other clock is native and the existing placement agrees."""
    a, b = (check[k] for k in (("left", "right") if side == 0 else ("right", "left")))
    overlap, edges = [], []
    for event in check["matches"]:
        t, s = event[side], event[1 - side]
        if b["start"] <= s <= b["stop"]:
            (overlap if a["start"] <= t <= a["stop"] else edges).append((t, s))
    residual = stats([t - s for t, s in overlap])
    ok = (
        len({int(t // 60) for t, s in overlap}) >= 3
        and residual["p95"] <= 25
        and residual["max"] <= 50
    )
    extra = []
    if ok:
        for part in (
            [r for r in edges if r[0] < a["start"]],
            [r for r in edges if r[0] > a["stop"]],
        ):
            if (
                len({int(t // 5) for t, s in part}) >= 3
                and max(abs(t - s) for t, s in part) <= 0.025
            ):
                extra.append([min(t for t, s in part), max(t for t, s in part)])
    return dict(
        verified=ok, anchors=len(overlap), residual=residual, companion_intervals=extra
    )
