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
    if short_edges(clock, data["duration"]):
        # Use only the redecoded span. Preserve unity rate and no GET at both ends.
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
    unsupported = list(gaps([(g[0][0], g[-1][0]) for g in groups], duration))
    binding = dict(native=clock, inputs=data, rows=clock["rows"], sg=info, companions=peers,
                   solver=digest(Path(__file__)))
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
