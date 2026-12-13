"""Measure one shared, frame-anchored speed correction from original IRIG-B.

The decoder supplies clock continuity and independent pulse timing checks. The
modulated carrier supplies sub-frame motion. No other tone selection is run.
"""

import json
import math
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import ndimage, signal

import irig_timing
import shared_tape as shared
from tape_metadata import digest, encoded, put, read


def trace(path, origin, duration):
    """Complex demodulation with overlap. All output samples are on the canonical grid."""
    rate = shared.RATE
    sr = 8000
    count = math.ceil(duration * rate) + 1
    grid = np.arange(count) / rate
    speed = np.zeros(count)
    amplitude = np.zeros(count)
    lowpass = signal.butter(4, 110, fs=sr, output="sos")
    # Demodulation at 1 kHz, followed by sampling the analytic signal at 1 kHz.
    mixer = np.exp(-2j * np.pi * np.arange(8) / 8)
    with sf.SoundFile(path) as source:
        if source.samplerate != sr or source.channels != 1:
            raise ValueError("Expected a mono 8 kHz time-code source")
        for start in range(0, len(source), 60 * sr):
            left = max(0, start - sr)
            right = min(len(source), start + 61 * sr)
            source.seek(left)
            x = source.read(right-left)
            z = signal.sosfiltfilt(lowpass, x * np.resize(mixer, len(x)))[::8]
            phase = np.unwrap(np.angle(z)) / (2 * np.pi)
            # Cycles per millisecond of residual phase equal fractional speed error.
            v = ndimage.gaussian_filter1d(np.gradient(phase), 5.)
            t = origin + left / sr + np.arange(len(v)) / 1000
            lo, hi = np.searchsorted(grid, origin + np.array([start, min(len(source), start+60*sr)]) / sr)
            speed[lo:hi] = np.interp(grid[lo:hi], t, v)
            amplitude[lo:hi] = np.interp(grid[lo:hi], t, abs(z))
    return grid, speed, amplitude


def pulse_check(times, clock, nominal, supported):
    """Compare consecutive decoded pulse spacings before/after, removing mean playback rate."""
    dt = np.diff(times)
    valid = (np.diff(clock) == 1) & (dt > .9) & (dt < 1.1) & supported[:-1] & supported[1:]
    before, after = dt[valid], np.diff(nominal)[valid]

    def stats(x):
        med = np.median(x)
        return dict(median_s=float(med), rms_ms=float(np.std(x)*1000),
                    p95_ms=float(np.percentile(abs(x-med), 95)*1000))

    if len(before) < 100:
        raise ValueError("Too few consecutive pulse intervals on supported carrier")
    return dict(pairs=len(before), original=stats(before), mapped=stats(after))


def synchronize(grid, speed, reliable, times, clock, duration, *, fade_to_unity=False):
    """Integrate carrier motion subject to each exact IRIG frame interval.

    The low-frequency part comes from reliable code markers. Fade the carrier
    residual where it drops out. Limit only the ripple when a peak would exceed
    the shared renderer bound. The weighted mean is still the measured rate.
    """
    dt, dg = np.diff(times), np.diff(clock)
    if (np.any(dt <= 0) or np.any(dt > irig_timing.BRIDGE_S) or np.any(dg <= 0)
            or np.any(abs(dg/dt - 1) >= .05)):
        raise ValueError("IRIG discontinuity needs separate clock segments or adjacent evidence")
    # Use complete marker intervals spanning the nearest minute on each side.
    # Clock distance / recorded distance is the duration-weighted mean rate.
    left = min(len(times)-1, np.searchsorted(clock, clock[0]+60))
    right = max(0, np.searchsorted(clock, clock[-1]-60, side="right")-1)
    lead = (clock[left]-clock[0]) / (times[left]-times[0])
    tail = (clock[-1]-clock[right]) / (times[-1]-times[right])
    if fade_to_unity:
        lead = tail = 1.0
    anchor = times[0]*lead
    x = np.unique(np.r_[grid[grid < duration], duration, times])
    indices = np.searchsorted(x, times)
    carrier = np.interp(x, grid, speed)
    taper = shared.rising(ndimage.distance_transform_edt(reliable) / (.25 * shared.RATE))
    carrier *= np.interp(x, grid, taper)
    edge = shared.rising(np.minimum(x-times[0], times[-1]-x) / .2)
    y = x*lead
    y[indices[-1]:] = anchor + dg.sum() + (x[indices[-1]:]-times[-1])*tail
    limited = 0
    for i, (a, b) in enumerate(zip(indices, indices[1:])):
        sl = slice(a, b+1)
        step = np.diff(x[sl])
        weight = (edge[a:b]+edge[a+1:b+1]) / 2
        area = weight @ step
        if area <= 0:
            raise ValueError("No supported time within marker interval")
        outside = (lead if i == 0 else tail) - 1.
        base = (dg[i]-dt[i] - outside*(dt[i]-area)) / area
        wave = (carrier[a:b]+carrier[a+1:b+1]) / 2
        ripple = wave - ((wave*weight) @ step) / area
        if abs(base) >= .05:
            raise ValueError("Frame-anchored rate exceeds shared limit")
        scale = min(1., (.049999-base)/max(1e-12, ripple.max()),
                    (.049999+base)/max(1e-12, -ripple.min()))
        limited += int(scale < 1.)
        rate = 1 + weight * (base + scale*ripple) + (1-weight)*outside
        y[a+1:b+1] = anchor + (clock[i]-clock[0]) + np.cumsum(rate*step)
    residual = y[indices]-anchor-(clock-clock[0])
    if np.max(abs(residual)) > 1e-8 or np.any(np.diff(y) <= 0):
        raise ValueError("IRIG synchronization did not preserve frame anchors")
    derivative = np.r_[np.diff(y)/np.diff(x)-1, 0.]
    if np.max(abs(derivative)) > .05:
        raise ValueError("IRIG correction exceeds shared speed bound")
    support = np.ones(len(x))
    return np.asfortranarray(np.column_stack((x, y, derivative, support))), limited, dict(lead_rate=float(lead), tail_rate=float(tail),
        lead_window_s=float(clock[left]-clock[0]), tail_window_s=float(clock[-1]-clock[right]))


def build(inv, survey, output):
    if (output / "plan.json").exists():
        _, previous, _ = shared.load_tape_plan(output)
        if previous.get("qualification_method") != "irig-b-frame-anchored-v2" or previous.get("irig_survey_sha256") != digest(survey) or previous["inventory"] != inv:
            raise ValueError("Existing map has different IRIG evidence or registration")
        return previous
    rec = read(survey)
    row = next(r for r in inv["channels"] if r["channel"] == rec["channel"])
    source = Path(row["path"])
    if (digest(source) != rec["sha256"] or rec["strict"] < irig_timing.MIN_STRICT
            or abs(rec["decoded_s"] - row["frames"]/row["sample_rate"]) > .001):
        raise ValueError("Insufficient or mismatched original IRIG evidence")
    origin = row["start_seconds"]
    frames = [f for f in rec["frames"] if f["strict"]]
    times = np.array([f["t"] for f in frames]) + origin
    clock = np.array([f["clock"] for f in frames])
    curve = irig_timing.IrigCurve(times, clock)
    duration = inv["duration_seconds"]
    grid, speed, amp = trace(source, origin, duration)
    allowed = np.zeros(len(grid), bool)
    spans = []
    for segment in curve.segments:
        for a, b in segment["covered"]:
            spans.append([a, b])
            allowed |= (grid >= a) & (grid <= b)
    # Restrict to common audio even for staggered files. Never anchor by output channel.
    allowed &= grid > max(r["start_seconds"] for r in inv["channels"]) + .02
    allowed &= grid < min(r["end_seconds"] for r in inv["channels"]) - .02
    if not allowed.any():
        raise ValueError("No continuous IRIG coverage")
    floor = .15 * np.median(amp[allowed])
    reliable = allowed & (amp > floor) & np.isfinite(speed)
    ratio = np.median(np.diff(clock)[np.diff(clock)==1] / np.diff(times)[np.diff(clock)==1])
    if not .95 < ratio < 1.05 or abs(np.median(speed[reliable])+1-ratio) > .005:
        raise ValueError("IRIG carrier and pulse rates disagree")
    if len(spans) != 1 or len(curve.segments) != 1:
        raise ValueError("Need adjacent IRIG review before fitting discontinuous time code")
    reliable &= abs((1+speed)/ratio - 1) < .05
    reliable = ndimage.minimum_filter1d(reliable, 21)
    reliable = ndimage.binary_opening(reliable, structure=np.ones(shared.RATE, bool))
    speed[~reliable] = 0.
    output.mkdir(parents=True, exist_ok=True)
    stream = output / "irig.f64"
    np.column_stack((speed, reliable)).astype("<f8").tofile(stream)
    used = curve.segments[0]["idx"]
    t = times[used]
    data, limited, edges = synchronize(grid, speed, reliable, t, clock[used], duration)
    key = f"irig-b/CH{rec['channel']:02d}"
    candidate = dict(id=key, curve=dict(path=str(stream), format="stream", dtype="<f8",
                     rate=shared.RATE, start_seconds=0., frames=len(grid), sha256=digest(stream)))
    selection = [
        dict(selected=key, start_seconds=0., end_seconds=float(t[0]), estimate="lead_rate"),
        dict(selected=key, start_seconds=float(t[0]), end_seconds=float(t[-1])),
        dict(selected=key, start_seconds=float(t[-1]), end_seconds=duration, estimate="tail_rate"),
    ]
    map_path = output / "tape_map.npy"
    np.save(map_path, data, allow_pickle=False)
    elapsed = float(t[-1]-t[0])
    stats = dict(rows=len(data), columns=["tape_seconds", "nominal_seconds", "speed", "support"],
                 start_seconds=0., end_seconds=duration, output_duration_seconds=float(data[-1,1]),
                 maximum_speed_correction=float(np.max(abs(data[:,2]))),
                 coverage=elapsed/duration, supported_seconds=elapsed, bypass_seconds=0.,
                 estimated_seconds=duration-elapsed, edges=edges,
                 carrier_seconds=float(reliable.sum()/shared.RATE), limited_intervals=limited,
                 duration_anchored=False, monotonic=True, finite=True, frame_anchored=True)
    if max(r["start_seconds"] for r in inv["channels"]) >= t[0]:
        raise ValueError("Time code starts before a channel origin. Review the common interval.")
    checks = pulse_check(t, clock[used], np.interp(t, data[:, 0], data[:, 1]),
                         np.interp(t, data[:, 0], data[:, 3]) > .99)
    print(stats, checks, flush=True)
    if (checks["mapped"]["rms_ms"] >= checks["original"]["rms_ms"]
            or checks["mapped"]["p95_ms"] >= checks["original"]["p95_ms"]):
        raise ValueError("IRIG carrier correction failed the pulse-spacing check")
    bindings = [shared.bound(source), shared.bound(survey), shared.bound(Path(inv["alignment"]["path"]))]
    evidence = dict(method="irig-b-frame-anchored-v2", channel=rec["channel"], original=rec["sha256"],
                    strict=rec["strict"], rejected=curve.rejected, covered=spans,
                    clock_at_output_zero_s=float(clock[used][0]-t[0]*edges["lead_rate"]),
                    carrier_min_magnitude=float(floor), pulse_rate=float(ratio), pulse_check=checks,
                    candidate=candidate, compiler_sha256=digest(Path(shared.__file__)))
    put(output / "selection.json", encoded(selection))
    put(output / "evidence.json", encoded(evidence))

    def spec(filename):
        return dict(file=filename, sha256=digest(output / filename))

    plan = dict(schema=3, kind="shared_tape_map", methodology=shared.METHODOLOGY,
                complete=True, source_validation="verified", tape_level=True,
                selection_depends_on_output_channel=False, inventory=inv, full_tape=True,
                start_seconds=0., end_seconds=duration, cleanup_version="v2",
                map=dict(**spec("tape_map.npy"), **stats), selection=spec("selection.json"),
                evidence=spec("evidence.json"), sources=bindings, census=None,
                qualified=True, qualification_method=evidence["method"], irig_survey_sha256=digest(survey),
                implementation_sha256=digest(Path(__file__)), listening_approved=False, production_accepted=False,
                limitations=["IRIG carrier only. Stage 07 verifies placement only. Outside decoded markers use the nearest minute mean rate."])
    put(output / "plan.json", (json.dumps(plan, indent=2) + "\n").encode())
    return plan
