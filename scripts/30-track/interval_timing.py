"""Independent clock evidence and reviewable GET maps for partially coded tapes."""
from pathlib import Path

import numpy as np

import irig_rows
import irig_timing
from tape_metadata import digest, encoded, put, read, validate_heads


def selected(tape):
    path = tape.path / "flutter/plan.json"
    return path.exists() and read(path).get("qualification_method") == "irig-tone-v1"


def verify(frames, records, launch):
    """Use only physically redecoded seconds. Never extrapolate across a gap."""
    intervals, reports = [], []
    if not frames:
        return [], [dict(review="No corrected frames")]
    t, g, _ = np.asarray(frames, float).T
    for rec in records:
        zero = rec["clock_at_output_zero_s"]
        a, b = rec["first_clock"], rec["stop_clock"]
        if b-a > 1800 and not rec.get("check_whole"):
            whole, checks = verify(frames, [dict(rec, check_whole=True)], launch)
            if whole:
                intervals.extend(whole)
                reports.extend(checks)
                continue
            # Validate fixed half-hour windows separately so a localized loss
            # cannot disqualify an entire shift. Retain only redecoded bounds.
            labels = np.asarray(rec["decoded_clocks"])
            parts = []
            for lo in range(a, b, 1800):
                hi = min(lo+1800, b)
                parts.append(dict(first_clock=lo, stop_clock=hi, clock_at_output_zero_s=zero,
                                  decoded_clocks=labels[(labels >= lo) & (labels <= hi)]))
            sub, checks = verify(frames, parts, launch)
            intervals.extend(sub)
            reports.extend(checks)
            continue
        mask = (t+zero >= a-.05) & (t+zero <= b+.05)
        x, labels = t[mask], g[mask]
        report = dict(first=a, last=b, accepted=len(x))
        reports.append(report)
        if len(x) < max(3, .9*len(rec["decoded_clocks"])) or x[-1]-x[0] < 1:
            report["review"] = "Insufficient corrected frames"
            continue
        # Reject spurious isolated labels using the same chain logic as the original survey.
        try:
            chain = irig_timing.IrigCurve(x, labels)
        except ValueError:
            report["review"] = "Inconsistent corrected chain"
            continue
        if len(chain.segments) != 1:
            report["review"] = "Discontinuous corrected chain"
            continue
        used = chain.segments[0]["idx"]
        x, labels = x[used], labels[used]
        report["accepted"] = len(x)
        if (len(x) < max(3, .9*len(rec["decoded_clocks"])) or labels[0] > a+60 or labels[-1] < b-60
                or np.any(labels != np.rint(x+zero)) or np.any(np.diff(labels) <= 0)):
            report["review"] = "Insufficient coverage or conflicting second slots"
            continue
        residual = labels-x-zero
        p99 = float(np.percentile(abs(residual), 99)*1000)
        ppm = float(np.polyfit(x-x[0], residual, 1)[0]*1e6)
        report.update(p99_ms=p99, rate_ppm=ppm)
        if not np.isfinite([p99, ppm]).all() or p99 > 1 or abs(ppm) > 1:
            report["review"] = "Corrected placement outside tolerance"
            continue
        offset = float(zero+np.median(residual)-launch)
        for start, stop in chain.segments[0]["covered"]:
            intervals.append([start, stop, offset])
    return intervals, reports


def folder(tape):
    return tape.path / "irig/intervals"


def reviewed_sg(tape):
    """A reviewed SG edition may lend only the independently checked output spans."""
    import one_tape

    number = str(int(tape.base.name.split("_")[1]))
    path = one_tape.MISSIONS / number / "catalog/timing" / tape.name / "reference.json"
    if not path.exists():
        return None
    approval = read(path)
    plan, (x, y, _) = tape.timing()
    calibration = tape.base / "shared/range-zero.json"
    timing = digest(tape.path / "timing/plan.json")
    if (plan["method"] != "sg_text_audio_pspline" or not approval.get("source")
            or approval.get("tape") != tape.name or approval.get("independent") is not True
            or approval["timing_sha256"] != timing or "head_rows.json" not in plan["artifacts"]
            or approval["calibration_sha256"] != digest(calibration)
            or read(calibration)["mission"] != tape.base.name):
        raise ValueError("Wrong independent SG reference edition")
    support = plan["support"]
    intervals = []
    for a, b in approval["intervals_s"]:
        if not support["first_anchor_s"] <= a < b <= support["last_anchor_s"]:
            raise ValueError("Extrapolated SG reference")
        for lo, hi in support["intervals_600_s"]:
            for segment in plan["get_placement"]["segments"]:
                left, right = max(a, lo, segment["tape_start_s"]), min(b, hi, segment["tape_end_s"])
                if right > left:
                    intervals.append([float(np.interp(left, x, y)), float(np.interp(right, x, y)),
                                      segment["get_equals_output_plus_s"]])
    if not intervals:
        raise ValueError("No reviewed SG coverage")
    return dict(tape=tape.name, authority="independent-sg", intervals=intervals,
                verification=digest(path), timing=timing, calibration=digest(calibration))


def reference(tape):
    """Recheck the evidence. No derived speech fit can become a new clock."""
    root = folder(tape)
    path = root / "clock.json"
    if not path.exists():
        return reviewed_sg(tape)
    clock = read(path)
    plan = read(tape.path / "flutter/plan.json")
    evidence = tape.path / "flutter/evidence.json"
    calibration = tape.base / "shared/range-zero.json"
    zero = read(calibration)
    decode = read(root / "decode.json")
    ch = plan["interval_clock_channel"]
    if (plan["qualification_method"] != "irig-tone-v1" or clock["tape"] != tape.name
            or zero["mission"] != tape.base.name or not zero.get("source")
            or clock["authority"] != "native" or clock["calibration"] != digest(calibration)
            or clock["waveform"] != digest(tape.path / "flutter/plan.json")
            or digest(evidence) != plan["evidence"]["sha256"]
            or clock["decode"] != digest(root / "decode.json")
            or clock["rows"] != digest(root / "head_rows.json")
            or decode["tape"] != tape.name or decode["channel"] != ch
            or decode["review_sha256"] != clock["review"]
            or not any(digest(p) == plan["irig_survey_sha256"]
                       for p in (tape.path / "irig/original").rglob(f"CH{ch:02}.json"))):
        raise ValueError("Changed partial clock evidence")
    intervals, reports = verify(decode["frames"], read(evidence)["intervals"], zero["range_zero_s"])
    if (intervals != clock["intervals"] or len(reports) != len(clock["checks"])
            or digest(root / "verification.json") != clock["verification"]
            or read(root / "verification.json") != dict(intervals=intervals, checks=clock["checks"])):
        raise ValueError("Changed partial verification")
    return clock


MAX_UNSUPPORTED_EDGE_S = 20 * 60


def short_edges(clock, duration):
    """Only a single verified native span may leave short, untimed ends."""
    if (clock["authority"] != "native" or len(clock["intervals"]) != 1
            or any(check.get("review") for check in clock["checks"])):
        return False
    start, stop, _ = clock["intervals"][0]
    return 0 <= start < stop <= duration and duration - (stop - start) <= MAX_UNSUPPORTED_EDGE_S + 1e-6


def recovered_groups(tape, clock, duration, groups, channel):
    extra, checks = recovery(tape, clock, duration)
    groups = sorted(groups + extra)
    details = dict(corrected_frames=checks)
    if channel is not None and not any(c.get("review") == "Inconsistent clock chain" for c in checks):
        zero = read(tape.base / "shared/range-zero.json")["range_zero_s"]
        inserts, reports = carrier_groups(channel, zero, groups, duration)
        groups = sorted(groups + inserts)
        details["carrier"] = reports
    return groups, details


def bounded_recovery(tape, clock, duration, channel=None):
    """Select only independently tested, continuous native time. Never lend the fit."""
    import companion_fit as fit

    if clock["authority"] != "native" or len(clock["intervals"]) < 2:
        return False
    groups, _ = joint_groups(tape.name, duration, clock["intervals"], None, {}, [])
    groups, details = recovered_groups(tape, clock, duration, groups, channel)
    if not any("held_out_ms" in c for c in details["corrected_frames"]) and not details.get("carrier"):
        return False
    if any("review" in c for c in details.get("carrier", [])):
        return False
    if any(a[-1] != b[0] for a, b in zip(groups, groups[1:])):
        return False
    left, right = groups[0][0][0], groups[-1][-1][0]
    if not 0 <= left < right <= duration or left + duration - right > MAX_UNSUPPORTED_EDGE_S:
        return False
    # A successful carrier pass can supersede a sparse set of original
    # labels only if it independently agrees with those same observations.
    for check in details["corrected_frames"]:
        if "review" not in check:
            continue
        if check["review"] != "Sparse second slots" or not any(
                c["start"] <= check["start"] and c["stop"] >= check["stop"]
                for c in details.get("carrier", [])):
            return False
        x, y, _, segments = fit.map_arrays(dict(groups=groups), duration, review=True)
        slot, label = np.asarray(check["slots"]).T
        errors = np.interp(slot, x, y) + segments[0]["get_equals_output_plus_s"] - label
        if np.max(np.abs(errors)) > .025:
            return False
    return True


def prepare(tape, work, args, status):
    import one_tape

    root = folder(tape)
    channels = list(one_tape.post_channels(tape, work))
    data = irig_rows.inventory(tape, channels, relative=True)
    if not (root / "clock.json").exists():
        status.stage("07i verify corrected intervals")
        calibration = tape.base / "shared/range-zero.json"
        zero = one_tape.mission_reference(tape, args.calibration or calibration)
        row = next(c for c in channels if c["channel"] == data["clock"])
        plan = read(tape.path / "flutter/plan.json")
        evidence = tape.path / "flutter/evidence.json"
        if digest(evidence) != plan["evidence"]["sha256"]:
            raise ValueError("Changed mixed waveform evidence")
        decode = one_tape._decode(row, tape.name, tape.processing / "retiming/irig")
        intervals, checks = verify(decode["frames"], read(evidence)["intervals"], zero["range_zero_s"])
        put(root / "decode.json", encoded({k: v for k, v in decode.items() if k != "seconds"}))
        put(root / "verification.json", encoded(dict(intervals=intervals, checks=checks)))
        status.stage("07 measure interval head rows")
        path = args.head_rows or irig_rows.measure(tape, channels, args.workers, status, relative=True)
        heads = read(path)
        validate_heads(dict(tape=tape.name, targets=channels), heads)
        if heads.get("timecode_channel") != data["clock"]:
            raise ValueError("Need the measured earlier IRIG row")
        put(root / "head_rows.json", encoded(heads))
        clock = dict(tape=tape.name, authority="native", intervals=intervals, checks=checks,
                     calibration=digest(calibration), waveform=digest(tape.path / "flutter/plan.json"),
                     decode=digest(root / "decode.json"), verification=digest(root / "verification.json"),
                     review=row["review_sha256"],
                     rows=digest(root / "head_rows.json"), inputs=irig_rows.key(data))
        put(root / "clock.json", encoded(clock))
    clock = reference(tape)
    if clock["inputs"] != irig_rows.key(data):
        raise ValueError("Changed interval transcripts or audio")
    if args.stage == "irig-rows":
        return
    status.stage("07 interval timing")
    if short_edges(clock, data["duration"]) or (
            not getattr(args, "sg_reference", None) and bounded_recovery(
                tape, clock, data["duration"], next(c for c in channels if c["channel"] == data["clock"]))):
        # Preserve unity rate and no GET at unsupported ends.
        root = candidate(tape, channels, clock, None, None, args.workers, [])
        tape.publish_timing(root, root / "head_rows.json")
        return
    raise ValueError(propose(tape, channels, clock, args.sg_reference, args.prior, args.workers, []))


def gaps(intervals, duration):
    cursor = 0.
    for a, b, *_ in sorted(intervals):
        if a > cursor:
            yield cursor, a
        cursor = max(cursor, b)
    if cursor < duration:
        yield cursor, duration


def frame_groups(frames, launch, native, duration):
    """Fit residual transport from strict 05b labels outside verified native spans.

    Keep the original verification immutable. These fits cannot lend a clock
    to another tape. Validate the actual 07 interpolator against unused labels.
    """
    import companion_fit as fit

    groups, checks = [], []
    if not frames or not native:
        return groups, checks
    times, labels, _ = np.asarray(frames, float).T
    labels -= launch
    if (not np.isfinite([times, labels]).all() or np.any(np.diff(times) <= 0)
            or np.any(labels != np.rint(labels))):
        raise ValueError("Invalid corrected timecode frame order or labels")
    ends = {t: t+offset for a, b, offset in native for t in (a, b)}
    for lo, hi in gaps(native, duration):
        mask = (times > lo) & (times < hi)
        x, y = times[mask], labels[mask]
        if len(x) < 4:
            continue
        # Reject isolated day/second misreads. A run on a different clock
        # remains visible and must agree with the adjoining native clock.
        votes = np.zeros(len(x), int)
        for step in range(1, 6):
            dt = x[step:] - x[:-step]
            match = (dt <= irig_timing.BRIDGE_S) & (abs(y[step:] - y[:-step] - dt) <= .05*dt)
            votes[step:] += match
            votes[:-step] += match
        x, y = x[votes >= 3], y[votes >= 3]
        if not len(x):
            continue
        dt = np.diff(x)
        if (np.any(abs(np.diff(y)-dt) > .05*dt)
                or lo in ends and abs(y[0]-ends[lo]-(x[0]-lo)) > .05*(x[0]-lo)
                or hi in ends and abs(ends[hi]-y[-1]-(hi-x[-1])) > .05*(hi-x[-1])):
            checks.append(dict(start=lo, stop=hi, review="Inconsistent clock chain"))
            continue
        for ids in np.split(np.arange(len(x)), np.flatnonzero(dt > irig_timing.BRIDGE_S)+1):
            a, b = x[ids], y[ids]
            check = dict(start=float(a[0]), stop=float(a[-1]), frames=len(a))
            checks.append(check)
            if len(a) < 12:
                check.update(review="Sparse second slots", slots=np.column_stack((a, b)).tolist())
                continue
            # Use alternate strict frames. Both endpoints are knots.
            train = np.arange(len(a)) % 2 == 0
            train[-1] = True
            # Preserve both sides of sparse runs. Otherwise leave-one-out
            # can double a gap or discard a rate change beside a dropout.
            sparse = np.flatnonzero(np.diff(a) > 10)
            train[sparse] = train[sparse+1] = True
            if (~train).sum() < 5:
                check["review"] = "Insufficient held-out slots"
                continue
            knots = np.column_stack((a[train], b[train])).tolist()
            if lo in ends and a[0]-lo <= irig_timing.BRIDGE_S:
                knots.insert(0, [lo, ends[lo]])
            if hi in ends and hi-a[-1] <= irig_timing.BRIDGE_S:
                knots.append([hi, ends[hi]])
            if np.diff(np.asarray(knots)[:, 0]).max() > irig_timing.BRIDGE_S:
                check["review"] = "Sparse training slots"
                continue
            # The same unity end slopes and sample grid are used in the final map.
            try:
                grid, output, rate, segments = fit.map_arrays(
                    dict(groups=[knots]), knots[-1][0], review=True)
            except ValueError as exc:
                check["review"] = str(exc)
                continue
            offset = segments[0]["get_equals_output_plus_s"]
            errors = np.interp(a[~train], grid, output) + offset - b[~train]
            residual = fit.stats(errors)
            check.update(held_out_ms=residual, max_rate_change=float(np.max(abs(rate-1))))
            if residual["p99"] > 25 or residual["max"] > 50:
                check["review"] = "Held-out clock disagreement"
                continue
            groups.append(knots)
    return groups, checks


def carrier_frames(channel, lo, hi, elapsed):
    """Use measured carrier phase to recover strict symbols in a bounded dropout.

    This inverse is solely for decoding. Return physical frame times on the
    original 05b grid. Never scale phase to meet the expected duration.
    """
    import soundfile as sf
    from scipy import signal, ndimage

    decoder, _ = irig_timing._nara()
    sr = 8000
    origin = channel["origin_s"]
    first = round((lo-origin-2)*sr)
    count = round((hi-lo+4)*sr)
    with sf.SoundFile(channel["wav"]) as source:
        if source.channels != 1 or source.samplerate != sr or first < 0 or first+count > len(source):
            return [], dict(review="Unavailable carrier margins")
        source.seek(first)
        pcm = source.read(count)
    # Same 1 kHz demodulation and 110 Hz passband as stage 05 IRIG.
    mixer = np.exp(-2j*np.pi*np.arange(8)/8)
    carrier = signal.sosfiltfilt(signal.butter(4, 110, fs=sr, output="sos"),
                                 pcm * np.resize(mixer, len(pcm)))[::8]
    t = origin + first/sr + np.arange(len(carrier))/1000
    phase = np.unwrap(np.angle(carrier))/(2*np.pi*1000)
    measured = np.interp([lo, hi], t, t+phase)
    error = float(measured[1]-measured[0]-elapsed)
    diagnostics = dict(endpoint_ms=error*1000)
    if not np.isfinite(phase).all() or abs(error) > .001:
        return [], dict(diagnostics, review="Carrier disagrees with bounding labels")
    grid = t + ndimage.gaussian_filter1d(phase, 10)
    if np.any(np.diff(grid) <= 0):
        return [], dict(diagnostics, review="Nonmonotonic carrier phase")
    source_times = np.interp(np.arange(0, grid[-1]-grid[0], 1/sr), grid-grid[0], t)
    audio = np.interp((source_times-origin)*sr-first, np.arange(len(pcm)), pcm)
    times, envelope = decoder.Envelope(sr)(audio, 0.)
    symbols = decoder.symbols(times, envelope)
    frames = [[float(np.interp(f.t + grid[0], grid, t)), f.clock, f.quality]
              for f in decoder.frames_from_symbols(*symbols) if f.strict]
    # Exclude repeated decodes of the two known bounding seconds.
    return [f for f in frames if lo+.5 < f[0] < hi-.5], diagnostics


def carrier_groups(channel, launch, groups, duration):
    """Only fill internal gaps whose entire extent passes a fresh strict decode."""
    extra, checks = [], []
    for left, right in zip(groups, groups[1:]):
        lo, start = left[-1]
        hi, stop = right[0]
        if not irig_timing.BRIDGE_S < hi-lo <= 600:
            continue
        frames, check = carrier_frames(channel, lo, hi, stop-start)
        check.update(start=lo, stop=hi, strict=len(frames))
        checks.append(check)
        if not frames:
            check.setdefault("review", "No strict frames")
            continue
        # Give the fit only the two bounding positions and the fresh labels.
        bounds = [[0., lo, start-lo], [hi, duration, stop-hi]]
        recovered, tests = frame_groups(frames, launch, bounds, duration)
        check["tests"] = tests
        if (len(recovered) != 1 or recovered[0][0][0] != lo or recovered[0][-1][0] != hi
                or any("review" in test for test in tests)):
            check["review"] = "Incomplete carrier recovery"
            continue
        # Preserve the exact endpoints, including their floating-point
        # representation after conversion from absolute GMT.
        recovered[0][0], recovered[0][-1] = left[-1], right[0]
        extra.extend(recovered)
    return extra, checks


def recovery(tape, clock, duration):
    """Use only the exact decode and range zero previously checked by reference()."""
    path = folder(tape) / "decode.json"
    calibration = tape.base / "shared/range-zero.json"
    if digest(path) != clock["decode"] or digest(calibration) != clock["calibration"]:
        raise ValueError("Changed interval recovery evidence")
    return frame_groups(read(path)["frames"], read(calibration)["range_zero_s"], clock["intervals"], duration)


def sg_evidence(tape, channels, reference_path, prior, workers):
    import tape_sg

    root = tape.processing / "retiming"
    stage, anchors = tape_sg.prepare(tape, root, channels, reference_path, read(prior))
    manifest = read(anchors / "manifest.json")
    if manifest["result"] != "curve":
        return None, {}, dict(result=manifest["result"])
    # Portable manifests retain filenames only. Resolve audio on the private
    # stage module using the operator's original reference, never a CWD match.
    ref = read(reference_path / "manifest.json")
    sources, audio = [], {}
    for r in ref.get("source_records", []):
        if r["kind"] == "ia" and not ref.get("reels"):
            continue
        path = reference_path / r["audio"]
        if path.is_file():
            sources.append(dict(r, audio=str(path.resolve())))
            audio[r["name"]] = digest(path)
    if sources:
        local = root / "sg_reference/mission/manifest.json"
        reader = stage.read_json
        stage.read_json = lambda p: dict(ref, source_records=sources) if Path(p) == local else reader(p)
        stage.build_refine(tape.name, anchors, root=root, workers=workers)
    events, _, used = stage.tape_evidence(tape.name, anchors)
    return events, stage.bprior_of(ref["segments"]), dict(anchors=anchors.name, evidence=used,
        manifest=digest(anchors / "manifest.json"), reference=ref["reference_sha256"], audio=audio)


def check_matches(events, duration, native):
    """Check associations on coded overlap before fitting individual uncoded regions."""
    import companion_fit as fit

    overlap = []
    for t, g, *_ in events:
        offset = next((v for a, b, v in native if a <= t <= b), None)
        if offset is not None:
            overlap.append((t, g-t-offset))
    agreement = fit.stats([r for _, r in overlap])
    minutes = len({int(t//60) for t, _ in overlap})
    trusted = not overlap or (minutes >= 3 and agreement["p99"] <= 25 and agreement["max"] <= 50)
    groups, checks = [], []
    for lo, hi in gaps(native, duration):
        subset = [e for e in events if lo < e[0] < hi]
        if not subset:
            continue
        try:
            result = fit.solve(subset, duration, raw=True)
        except ValueError as exc:
            checks.append(dict(start=lo, stop=hi, review=str(exc)))
            continue
        checks.append(result)
        if trusted and result["validated"]:
            groups.extend(result["groups"])
    return dict(groups=groups, checks=checks, overlap_ms=agreement, overlap_minutes=minutes,
                validated=bool(groups), anchors=sum(map(len, groups)),
                coverage_s=sum(g[-1][0]-g[0][0] for g in groups))


def joint_groups(name, duration, native, sg, priors, speech):
    """Fit SG and validated speech with native positions. Keep exact native rate and offset."""
    import sg_curve
    from companion_fit import MAX_GAP

    # Adjacent half-hour checks can both include the same decoded second.
    # Keep the knot once, only for touching windows with identical offsets.
    groups = []
    previous = None
    for a, b, offset in sorted(native):
        if previous == (a, offset) and b > a:
            groups[-1].append([b, b+offset])
        else:
            groups.append([[a, a+offset], [b, b+offset]])
        previous = (b, offset)
    details = {}
    # A sharp change from unity to the transport rate at a boundary can
    # bias a global spline by seconds. Keep measured speech knots exactly.
    known = list(native)
    for group in speech:
        if any(max(a, group[0][0]) < min(b, group[-1][0]) for a, b, _ in known):
            raise ValueError("Overlapping speech fits need agreement review")
        groups.append(group)
        known.append([group[0][0], group[-1][0], None])
    if sg is None:
        return sorted(groups), details
    positions = [(t, t+offset, irig_timing.IRIG_SIGMA_S, None, "nara", "irig")
                 for a, b, offset in native for t in np.r_[np.arange(a, b, 30.), b]]
    positions.extend((t, g, .025, None, "nara", "audio") for group in speech for t, g in group)
    positions.extend(zip(sg.t, sg.g, sg.sigma, sg.bkey, sg.ref_kind, sg.kind))
    options = dict(rate_t=sg.rate_t, rate_r=sg.rate_r, rate_sigma=sg.rate_sigma,
                   cuts=[c for c in sg.cuts if not any(a <= c <= b for a, b, _ in known)])
    ev = sg_curve.TapeEvidence(name, duration, *zip(*positions), **options)
    lam, sol, validation, _ = sg_curve.choose_lambda(ev, priors)
    curve = sol.curves[name]
    details.update(heldout=validation["heldout"], offsets=sol.b, smoothing=lam)
    # Limit the proposed curve to observed clusters. No extrapolated ends or interpolation over cuts.
    for lo, hi in gaps(known, duration):
        times = np.unique(ev.t[(ev.t > lo) & (ev.t < hi) & (sol.weights[name] > 0)])
        splits = np.flatnonzero((np.diff(times) > MAX_GAP) | (np.diff(curve.segment(times)) != 0))+1
        for part in np.split(times, splits):
            if len(part) < 3:
                continue
            x = np.r_[np.arange(part[0], part[-1], 5.), part[-1]]
            groups.append(np.column_stack((x, curve.get(x))).tolist())
    return sorted(groups), details


def candidate(tape, channels, clock, sg_path, prior, workers, attempts):
    """Produce an immutable candidate, never an automatic release or a reference clock."""
    import companion_fit as fit

    data = irig_rows.inventory(tape, channels, relative=True)
    if clock["inputs"] != irig_rows.key(data):
        raise ValueError("Stale interval inputs")
    duration = data["duration"]
    sg, priors, info = None, {}, {}
    if sg_path:
        if not prior or not Path(prior).is_file():
            info = dict(review="Missing SG search prior")
        else:
            sg, priors, info = sg_evidence(tape, channels, Path(sg_path), Path(prior), workers)
    speech, peers = [], []
    for result, binding, *_ in attempts:
        if binding["clock"]["calibration"] != clock["calibration"] or binding["rows"] != clock["rows"]:
            raise ValueError("Different mission calibration or head rows")
        peers.append(dict(binding=binding, validation=result))
        if result["validated"]:
            speech.extend(result["groups"])
    native = clock["intervals"]
    groups, details = joint_groups(tape.name, duration, native, sg, priors, speech)
    if native and not sg_path and not speech and not short_edges(clock, duration):
        channel = next(c for c in channels if c["channel"] == data["clock"])
        groups, diagnostics = recovered_groups(tape, clock, duration, groups, channel)
        details.update(diagnostics)
    unsupported = list(gaps([(g[0][0], g[-1][0]) for g in groups], duration))
    binding = dict(native=clock, inputs=data, rows=clock["rows"], sg=info, companions=peers,
                   solver=digest(Path(__file__)))
    if "corrected_frames" in details:
        binding["recovery_code"] = dict(interpolation=digest(Path(fit.__file__)),
                                        decoder=irig_timing.code_sha())
    root = tape.processing / "interval_candidates" / tape.name / irig_rows.key(binding)[:20]
    review = dict(groups=groups, unsupported=unsupported, fit=details, binding=binding)
    put(root / "review.json", encoded(review))
    if groups:
        fit.solution(tape, review, binding, folder(tape) / "head_rows.json", channels, candidate=root)
    return root


def propose(tape, channels, clock, sg_path, prior, workers, attempts):
    root = candidate(tape, channels, clock, sg_path, prior, workers, attempts)
    unsupported = read(root / "review.json")["unsupported"]
    native = clock["intervals"]
    return (f"Interval timing retained for review. {len(native)} verified IRIG spans, "
            f"{sum(b-a for a, b in unsupported):.1f}s unsupported. See {root}")
