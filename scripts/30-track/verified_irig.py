"""Independent clock checks on stage 04 audio after shared waveform correction."""
import hashlib
import json
from pathlib import Path

import numpy as np

import irig_timing as irig
from irig_samples import METHOD
from tape_metadata import digest, encoded, put, read


def selected(tape):
    path = tape.path / "flutter/plan.json"
    return path.exists() and read(path).get("qualification_method") == METHOD


def check_frames(rec, evidence, *, include_bounds=False):
    """Compare physical seconds with the original clock, including skipped labels."""
    if rec["strict"] != len(rec["frames"]) or rec["strict"] < irig.MIN_STRICT:
        raise ValueError("Insufficient corrected IRIG frames to verify restoration")
    times, labels, _ = np.asarray(rec["frames"], float).T
    curve = irig.IrigCurve(times, labels)
    if len(curve.segments) != 1 or len(curve.segments[0]["covered"]) != 1:
        raise ValueError("Corrected IRIG discontinuity or coverage gap needs separate review")
    zero = evidence["clock_at_output_zero_s"]
    expected = np.rint(times + zero)
    used = curve.segments[0]["idx"]
    if np.any(labels[used] != expected[used]) or np.any(np.diff(expected[used]) <= 0):
        raise ValueError("Corrected IRIG clock placement or second sequence disagrees with original")
    residual = labels[used] - times[used] - zero
    first, last = evidence["first_clock"], evidence["stop_clock"]
    if (len(used) < .9 * len(evidence["decoded_clocks"])
            or labels[used[0]] > first + irig.BRIDGE_S or labels[used[-1]] < last - irig.BRIDGE_S):
        raise ValueError("Partial corrected IRIG does not verify original coverage")
    p99 = float(np.percentile(abs(residual), 99))
    ppm = float(np.polyfit(times[used] - times[used[0]], residual, 1)[0] * 1e6)
    if not np.isfinite([p99, ppm]).all() or p99 > .001 or abs(ppm) > 1:
        raise ValueError(f"Corrected IRIG needs review (p99 {p99*1000:.3f} ms, {ppm:.4f} ppm)")
    report = dict(accepted=len(used), rejected=curve.rejected,
                label_mismatches=int(np.sum(labels != expected)),
                rate_error_ppm=ppm, placement_p99_ms=p99*1000,
                clock_zero_s=float(zero + np.median(residual)))
    if include_bounds:
        report.update(first_clock=int(labels[used[0]]), last_clock=int(labels[used[-1]]))
    return report


def review_inputs(rec, plan):
    # File locations and elapsed runtime can change on restore. The receipt
    # binds the audio, and every decoded label and timestamp must reproduce.
    data = {k: v for k, v in rec.items() if k not in ("seconds", "source")}
    return dict(tape=rec["tape"], channel=rec["channel"], review=rec["review_sha256"],
                map=plan["map"]["sha256"], evidence=plan["evidence"]["sha256"],
                survey=plan["irig_survey_sha256"], decoder=irig.code_sha(),
                decode=hashlib.sha256(encoded(data)).hexdigest())


def measured_markers(rec, evidence):
    """Test original physical markers and independently check intervening seconds."""
    if rec["strict"] != len(rec["frames"]):
        raise ValueError("Incomplete corrected clock")
    times, labels, _ = np.asarray(rec["frames"], float).T
    curve = irig.IrigCurve(times, labels)
    if len(curve.segments) != 1 or len(curve.segments[0]["covered"]) != 1:
        raise ValueError("Discontinuous corrected clock")
    idx = curve.segments[0]["idx"]
    residual = labels[idx] - times[idx] - evidence["clock_at_output_zero_s"]
    if (not np.isfinite(residual).all() or np.any(abs(residual) > .050)
            or np.any(np.diff(labels[idx]) <= 0)):
        raise ValueError("Conflicting corrected second slots")
    # Membership is fixed by stage 05 before the corrected decode. Never
    # select individual frames on the basis of the size of their residual.
    original = set(evidence["decoded_clocks"]) | {evidence["terminal_anchor"]}
    frames = [f for f in rec["frames"] if f[1] in original]
    held = residual[~np.isin(labels[idx], list(original))]
    if len(held) < 100 or np.percentile(abs(held), 99) > .025:
        raise ValueError("Insufficient or inconsistent intervening seconds")
    summary = dict(strict=rec["strict"], accepted=len(idx), rejected=curve.rejected,
                   p99_ms=float(np.percentile(abs(residual), 99)*1000),
                   max_ms=float(np.max(abs(residual))*1000), held_out=len(held),
                   held_out_p99_ms=float(np.percentile(abs(held), 99)*1000))
    selected = dict(rec, frames=frames, strict=len(frames), full_decode=summary,
                    selection="Strict corrected labels also measured in the original frame seed")
    # Apply the unmodified placement, continuity, coverage and drift tests.
    return selected, check_frames(selected, evidence)


def verify(tape, work, channels, decoder, status=None):
    if status:
        status.stage("07i verify corrected IRIG")
    folder = tape.path / "flutter"
    plan = read(folder / "plan.json")
    evidence = read(folder / "evidence.json")
    if (plan["qualification_method"] != METHOD or evidence["method"] != METHOD
            or digest(folder / "evidence.json") != plan["evidence"]["sha256"]):
        raise ValueError("Changed waveform evidence")
    key = plan["map"]["sha256"]
    for channel in channels:
        review = read(Path(channel["review_path"]))
        if (review["map_sha256"] != key or not review.get("irig_frame_anchored")
                or not review.get("crosstalk_removed")):
            raise ValueError("Expected one waveform map applied to all stage 04 outputs")
    row = next(c for c in channels if c["channel"] == evidence["channel"])
    # Leave space for atomic writes under the Windows path limit.
    code = irig.code_sha()
    root = tape.processing / "retiming" / "waveform" / key[:20] / code[:20]
    put(root / "identity.json", encoded(dict(map_sha256=key, code_sha256=code)))
    rec = decoder(row, tape.name, root / "irig")
    review_path = (Path(__file__).resolve().parents[2] / "MISSION_DATA" /
                   str(int(tape.base.name.split("_")[1])) / "catalog/timing" / tape.name / "markers.json")
    raw = None
    if review_path.is_file():
        review = read(review_path)
        if (not review.get("source") or review.get("inputs") != review_inputs(rec, plan)
                or rec["tape"] != tape.name or rec["review_sha256"] != row["review_sha256"]):
            raise ValueError("Changed reviewed marker inputs")
        raw = rec
        rec, report = measured_markers(raw, evidence)
        if rec["full_decode"] != review["full_decode"] or report != review["placement"]:
            raise ValueError("Changed reviewed marker verification")
        report.update(full_decode=rec["full_decode"], marker_review_sha256=digest(review_path))
        # Preserve the unfiltered cache. Give the identity-rate fitter a
        # separate edition so resume cannot confuse the two observations.
        root = root.parent / ("markers-" + digest(review_path)[:20])
        rec.pop("seconds", None)
        put(irig.decode_path(tape.name, row["channel"], root / "irig"),
            (json.dumps(rec, separators=(",", ":"), allow_nan=False) + "\n").encode())
    else:
        report = check_frames(rec, evidence)
    report.update(channel=row["channel"], map_sha256=key, review_sha256=row["review_sha256"],
                  survey_sha256=plan["irig_survey_sha256"])
    put(root / tape.name / "verification.json", encoded(report))
    # Preserve the measurement even if there is no mission reference yet.
    # The portable decode omits workstation paths and survives cache removal.
    with tape.update():
        folder = tape.path / "irig/verified" / row["review_sha256"]
        if raw is not None:
            put(folder / "full-decode.json", encoded({k: v for k, v in raw.items() if k != "seconds"}))
            put(folder / "markers.json", encoded(review))
        decode = {k: v for k, v in rec.items() if k != "seconds"}
        put(folder / f"CH{row['channel']:02}.json", encoded(decode))
        put(folder / "verification.json", encoded(report))
    print("Verified corrected IRIG", report, flush=True)
    return root, report


def validate_selection(tape, report, reference):
    plan, (x, y, speed) = tape.timing()
    segments = plan["get_placement"]["segments"]
    if (plan["method"] != "irig_timecode_frame_anchored"
            or plan["evidence"]["timecode_channel"] != report["channel"]
            or any(r["flutter_map_sha256"] != report["map_sha256"] for r in plan["targets"])
            or not np.array_equal(x, y) or not np.all(speed == 1)
            or len(segments) != 1
            or abs(segments[0]["get_equals_output_plus_s"] + reference["range_zero_s"]
                   - report["clock_zero_s"]) > .00001):
        raise ValueError("Selected timing differs from verified identity-rate IRIG placement")
