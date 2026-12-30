"""Recheck suspect census beep identities against the unwarped stage-02 originals.

A permissive 180–360 ms census detector admits non-Quindar transients. Use
the existing quindar_speed.quality_events duration range, measured at half
amplitude to avoid noise-floor dependent edges. Never filter on residual FM,
a corrected waveform, a channel vote or any measurement of map performance.
Retain the entire physical event if any measured copy has a compatible width.
"""
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import ndimage

import flutter_analysis as analysis
import flutter_qualification as qualification
import flutter_tracking as tracking
from shared_tape import identity
from tape_metadata import rows


def measure(pcm, sr):
    amp, freq = tracking.burst_track(pcm, sr)
    # Offset from first detection is at most 50 ms across copies. The
    # interval +55..145 ms is inside any detected 180..360 ms burst.
    peak = float(np.median(amp[255:345]))
    mask = ndimage.binary_closing(amp > .5 * peak, iterations=3)
    for lo, hi in tracking.spans(mask):
        if lo <= 300 < hi:
            width = int(hi - lo)
            frequency = round(float(np.mean(freq[lo+20:hi-20])), 2) if width > 40 else None
            return dict(width_ms=width, frequency_hz=frequency, confirmed=230 < width < 310)
    return dict(width_ms=None, frequency_hz=None, confirmed=False)


def measure_originals(events, inventory, originals):
    """Read each original in time order, on its own verified stage-02 origin."""
    expected = {r["archived_wav"]: r["sha256"] for r in rows(originals)}
    if len(expected) != len(inventory["channels"]):
        raise ValueError("Different original channel count")
    result = {e["id"]: [] for e in events}
    for row in inventory["channels"]:
        path = Path(row["path"])
        channel, sr = row["channel"], row["sample_rate"]
        if qualification.sha256(path) != expected.get(path.name):
            raise ValueError(f"Changed original {path}")
        with sf.SoundFile(path) as source:
            if source.channels != 1 or source.samplerate != sr or len(source) != row["frames"]:
                raise ValueError(f"Different original format {path}")
            for event in events:
                if channel not in event["channels"]:
                    continue
                first = round((event["start"] - row["start_seconds"] - .2) * sr)
                source.seek(first)
                pcm = source.read(round(.8 * sr))
                if len(pcm) != round(.8 * sr) or not np.isfinite(pcm).all():
                    raise ValueError(f"Incomplete burst excerpt {event['id']} CH{channel}")
                result[event["id"]].append(dict(channel=channel, first_frame=first, **measure(pcm, sr)))
    return result


def families(frequencies):
    """Require two plausible raw tone families on the decision half alone.

    Use the robust two-centre initialization and separation/speed limits
    from quindar_speed.fit_events. No family assignment removes an event.
    """
    f = np.asarray(frequencies)
    if len(f) < 30:
        return None
    centers = np.percentile(f, [25, 75])
    for _ in range(30):
        lower = f <= np.mean(centers)
        if min(lower.sum(), (~lower).sum()) < 10:
            return None
        centers = np.array([np.median(f[lower]), np.median(f[~lower])])
    ratios = centers / [2475., 2525.]
    if not 35 < centers[1] - centers[0] < 70 or not np.all((ratios > .94) & (ratios < 1.06)):
        return None
    return dict(centers_hz=centers.tolist(), counts=[int(lower.sum()), int((~lower).sum())])


def score(events, copies, accepted, partitions, name, report):
    part = partitions[name]
    confirmed = {"decision": [], "held_out": []}
    other = {"decision": [], "held_out": []}
    frequencies = {"decision": [], "held_out": []}
    evidence = []
    replay = []
    for event in events:
        measured = qualification.applied_measurement(event, accepted)
        key, split = event["id"], event["partition"]
        # Duration is measured on every physical copy across overlapping
        # windows. The frozen score comes from just one contributing window.
        channels = set(event["channels"])
        if not channels or sorted(c["channel"] for c in copies[key]) != sorted(channels):
            raise ValueError(f"Incomplete copies for {key}")
        if measured is None:
            # A neighbouring window can supply the curve without detecting the
            # decision beep. Keep its raw copies, never score the rejected fit.
            if split != "decision" or not event["windows"]:
                raise ValueError(f"Applied event lacks contributing measurement: {key}")
            evidence.append(dict(id=key, partition=split, copies=copies[key],
                                 confirmed=any(c["confirmed"] for c in copies[key]),
                                 measurement=None, reason="no contributing window measurement"))
            continue
        if not set(measured["channels"]) <= channels:
            raise ValueError(f"Incomplete copies for {key}")
        tones = [c["frequency_hz"] for c in copies[key] if c["confirmed"]]
        if tones:
            frequencies[split].append(float(np.median(tones)))
        (confirmed if tones else other)[split].append(measured)
        if split == "held_out":
            replay.append(measured)
        evidence.append(dict(id=key, partition=split, copies=copies[key], confirmed=bool(tones),
                             measurement=measured))
    if replay != part["applied"]:
        raise ValueError("Held-out measurement set changed")
    part["applied"] = confirmed["held_out"]
    part["transfer"] = [m["transfer"] for m in part["applied"] if "transfer" in m]
    qualification.score_validation(report, partitions)
    report["events"] = evidence
    report["confirmed_decision"] = qualification.event_table(confirmed["decision"])
    report["unconfirmed"] = {k: qualification.event_table(v) for k, v in other.items()}
    report["families"] = {k: families(v) for k, v in frequencies.items()}
    report["passed"] = report["families"]["decision"] is not None and report["partitions"][name]["passed"]
    report["record_sha256"] = qualification.digest(report)
    return report


def validate(analysis_dir, original, aligned, originals_path):
    """Replay the frozen single-tape audit before issuing a separate validation."""
    bundle = analysis.open_analysis(analysis_dir)
    summary = qualification.verify_qualification(bundle)
    analysis.check_code(bundle["config"])
    tape = aligned["tape"]
    if (not summary["complete"] or [r["tape"] for r in summary["tapes"]] != [tape]
            or original != qualification.read_frozen(bundle["dir"] / "validation.json", bundle)
            or original["qualification_sha256"] != summary["record_sha256"]
            or original["criteria"] != qualification.rules.POLICY["validation"]
            or not original["qualification_complete"]):
        raise ValueError("Different or incomplete flutter validation")
    decisions = qualification.read_json(bundle["dir"] / "qualification" / tape / "decisions.json")
    if (identity(decisions["inventory"]) != identity(aligned)
            or decisions["inventory"]["alignment"] != aligned["alignment"]):
        raise ValueError("Changed canonical timing or original inventory")
    name = decisions["partition"]
    partitions = {}
    qualification.collect_validation(bundle, summary, partitions)
    report = dict(schema=1, kind="quindar_duration_validation", tape=tape,
                  analysis_id=original["analysis_id"], qualification_sha256=summary["record_sha256"],
                  original_validation_sha256=original["record_sha256"],
                  originals_sha256=qualification.sha256(originals_path),
                  alignment_sha256=aligned["alignment"]["sha256"],
                  implementations={Path(p).name: qualification.sha256(p) for p in (__file__, tracking.__file__)},
                  criteria=original["criteria"], qualification_complete=True, partitions={})
    qualification.score_validation(report, partitions)
    checks = report["partitions"][name]["checks"]
    if (report["partitions"] != original["partitions"]
            or {k for k, v in checks.items() if not v} != {"degradation"}):
        raise ValueError("Expected a reproducible degradation-only validation failure")
    intervals = [(s["start_seconds"], s["end_seconds"]) for s in decisions["segments"]
                 if s["decision"] == "apply"]
    accepted = {d["window"]: d["valid"] for d in decisions["windows"] if d["decision"] == "apply"}
    events = qualification.inside(analysis.event_rows(bundle, tape), intervals)
    copies = measure_originals(events, aligned, originals_path)
    return score(events, copies, accepted, partitions, name, report)
