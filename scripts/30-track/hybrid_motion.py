"""Compose independent IRIG islands and qualified shared tones on the stage 02 clock."""
import json
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import soundfile as sf
from scipy import ndimage

import irig_motion
import irig_samples
import irig_timing
import irig_waveform as wave
import shared_tape as shared
from tape_metadata import digest, encoded, put, read

METHOD = "irig-tone-v1"
# Keep exact markers in preference to a grid tick within half an audio
# sample. Differencing tape-length float64 times across sub-microsecond
# cells otherwise loses the safety margin on the 5% speed limit.
MARKER_RADIUS = .5 / wave.SR


def required(path, inv):
    import one_tape

    rec = read(path)
    if not rec.get("frames"):
        return False
    rows = inv["channels"]
    row = next(r for r in rows if r["channel"] == rec["channel"])
    frames = [[f["t"] + row["start_seconds"], f["clock"], f["quality"]] for f in rec["frames"]]
    return one_tape.irig_coverage(dict(rec, frames=frames), min(r["start_seconds"] for r in rows),
                                  max(r["end_seconds"] for r in rows)) in ("gap", "uncovered")


def islands(rec, origin):
    t = np.array([f["t"] for f in rec["frames"]]) + origin
    g = np.array([f["clock"] for f in rec["frames"]])
    curve = irig_timing.IrigCurve(t, g)
    if len(curve.segments) != 1:
        raise ValueError("Review discontinuous IRIG chains")
    segment = curve.segments[0]
    t, g = t[segment["idx"]], g[segment["idx"]]
    for a, b in segment["covered"]:
        keep = (t >= a) & (t <= b)
        yield t[keep], g[keep]


def reviewed_split(tape, survey, rec, spans):
    """Exclude a documented bridge without changing either bounding label."""
    import one_tape

    number = str(int(tape.split("_")[0][1:]))
    path = one_tape.MISSIONS / number / "catalog/timing" / tape / "motion_gap.json"
    if not path.is_file():
        return spans, None
    gap = read(path)
    if (gap["tape"] != tape or gap["channel"] != rec["channel"] or not gap["source"]
            or gap["survey_sha256"] != digest(survey) or gap["wav_sha256"] != rec["sha256"]):
        raise ValueError("Motion gap review does not match this IRIG survey")
    for i, (times, labels) in enumerate(spans):
        stop = int(np.searchsorted(labels, gap["right_clock"]))
        if (2 <= stop <= len(labels)-2 and labels[stop-1] == gap["left_clock"]
                and labels[stop] == gap["right_clock"]):
            parts = [(times[:stop], labels[:stop]), (times[stop:], labels[stop:])]
            return spans[:i] + parts + spans[i+1:], gap
    raise ValueError("Motion gap needs adjacent labels and independent spans on both sides")


def confirm_interval(channel, checks, lo, hi, first, last):
    """Check slow passages against raw carrier cycles and interior IRIG labels."""
    import interval_timing

    if channel is None:
        return False
    frames, diagnostic = interval_timing.carrier_frames(channel, lo, hi, last-first)
    if diagnostic.get("review") or len(frames) < 12:
        return False
    # Independently resolve every step, including both margins. Never fit the
    # carrier to the endpoints or insert these diagnostics into the seed.
    times = np.array([lo, *(f[0] for f in frames), hi])
    clocks = np.array([first, *(f[1] for f in frames), last])
    steps = np.diff(clocks)
    if (np.any(steps <= 0) or np.any(steps > 4) or np.any(np.diff(times) <= 0)
            or np.any(abs(np.diff(times)-steps) >= .45)):
        return False
    checks.append(dict(input_s=[float(lo), float(hi)], frames=frames,
                       decoder_sha256=digest(Path(interval_timing.__file__)), **diagnostic))
    return True


def join(tones, grid, speed, amp, spans, *, channel=None):
    """Integrate only within each island. Carry displacement through every bypass."""
    grid_points = tones[:, 0]
    anchors = np.concatenate([t for t, _ in spans])
    keep_grid = np.ones(len(grid_points), bool)
    nearest = np.searchsorted(grid_points, anchors)
    for ids in (nearest, nearest-1):
        ids = ids.clip(0, len(grid_points)-1)
        keep_grid[ids[abs(grid_points[ids]-anchors) < MARKER_RADIUS]] = False
    keep_grid[[0, -1]] = True
    x = np.unique(np.concatenate([grid_points[keep_grid], anchors]))
    y = np.interp(x, tones[:, 0], tones[:, 1])
    seed = np.asfortranarray(np.column_stack((x, y)))
    records = []
    shift = 0.
    cursor = 0
    for t, g in spans:
        a, b = t[0], t[-1]
        lo, hi = np.searchsorted(x, [a, b])
        seed[cursor:lo, 1] += shift
        left, right = np.searchsorted(grid, [a, b])
        sl = slice(left, right)
        local = grid[sl] - a
        v = speed[sl].copy()
        ratio = np.median(np.diff(g) / np.diff(t))
        ok = (amp[sl] > .15 * np.median(amp[sl])) & np.isfinite(v) & (abs(1 + v - ratio) < .05)
        ok = ndimage.binary_opening(ndimage.minimum_filter1d(ok, 21), np.ones(shared.RATE, bool))
        v[~ok] = 0
        # A marker can coincide with a grid point to within floating-point
        # precision. Keep the exact marker and discard the near-zero grid cell.
        keep = np.ones(len(local), bool)
        nearby = np.searchsorted(local, t-a)
        for indices in (nearby, nearby-1):
            ids = indices.clip(0, len(local)-1)
            keep[ids[abs(local[ids]-(t-a)) < MARKER_RADIUS]] = False
        fitted, limited, _ = irig_motion.synchronize(local[keep], v[keep], ok[keep], t-a, g, b-a,
                                                      fade_to_unity=True)
        start = y[lo] + shift
        seed[lo:hi+1, 1] = start + np.interp(x[lo:hi+1]-a, fitted[:, 0], fitted[:, 1])
        shift = seed[hi, 1] - y[hi]
        cursor = hi + 1
        zero = float(g[0] - start)
        checks = []
        valid = wave.checked_clock(t, g, np.interp(t, seed[lo:hi+1, 0], seed[lo:hi+1, 1]),
                                   zero, ratio, g[0], g[-1],
                                   carrier_check=partial(confirm_interval, channel, checks))
        records.append(dict(input_s=[float(a), float(b)], first_tick=round(start * wave.SR),
                            first_clock=int(g[0]), stop_clock=int(g[-1]), decoded_clocks=valid.tolist(),
                            clock_at_output_zero_s=zero, limited=limited))
        if checks:
            records[-1]["carrier_checks"] = checks
    seed[cursor:, 1] += shift
    return seed, records


def recover_markers(source, origin, seed, records):
    """A first inverse often exposes additional strict labels on weak clocks.

    Refine only inside an existing chain. Retain the original marker slots and
    bound the residual so a misread cannot shift the map by a whole cycle of code.
    """
    import nara_irig

    envelope = nara_irig.Envelope(wave.SR)
    with sf.SoundFile(source) as src:
        for rec in records:
            zero = rec["clock_at_output_zero_s"]
            first, last = rec["first_clock"], rec["stop_clock"]
            offsets = dict.fromkeys(rec["decoded_clocks"], 0.)
            for start in range(first, last, 60):
                left = rec["first_tick"] + max(0, start-first-2)*wave.SR
                end = rec["first_tick"] + min(last-first, start-first+62)*wave.SR
                samples = wave.seed_samples(src, seed, left, end, origin)
                symbols = nara_irig.symbols(*envelope(samples, left/wave.SR))
                for frame in nara_irig.frames_from_symbols(*symbols):
                    delta = frame.clock - zero - frame.t
                    if (frame.strict and start <= frame.clock < min(start+60, last)
                            and abs(delta) <= .012):
                        offsets.setdefault(int(frame.clock), float(delta))
            clocks = sorted(offsets)
            added = [[g, offsets[g]] for g in clocks if offsets[g]]
            rec["additional_markers"] = added
            if not added:
                continue
            delta = np.array([offsets[g] for g in clocks])
            t = np.asarray(clocks)-zero-delta
            lo, hi = np.searchsorted(seed[:, 1], [t[0], t[-1]])
            x = seed[lo:hi, 1]
            # Linear interpolation keeps the extra rate bounded and never
            # carries a residual beyond the two original endpoints.
            x += np.interp(x, t, delta)
            rec["fit_clocks"] = clocks


def refinements(source, origin, seed, records, workers):
    cursor = 0
    for rec in records:
        first = rec["first_tick"]
        clocks = np.arange(rec["first_clock"], rec["stop_clock"])
        if len(clocks) < 6:
            rec["refinement"] = "carrier only"
            continue
        with sf.SoundFile(source) as src:
            try:
                phase, coherence = wave.calibrate(src, seed, origin, first, len(clocks))
            except ValueError as exc:
                if "Uncertain fixed carrier phase" not in str(exc):
                    raise
                rec["refinement"] = str(exc)
                continue
        rec.update(phase=phase, coherence=coherence, optional_ones=[])
        while cursor < first:
            size = min(first-cursor, 10*wave.SR)
            yield np.zeros(size), np.array([], int), 0., np.zeros(4)
            cursor += size
        for block, bits, trust, costs in wave.fit_blocks(
                source, seed, origin, first, clocks, np.array(rec.get("fit_clocks", rec["decoded_clocks"])), phase, workers):
            rec["optional_ones"].extend(bits.tolist())
            yield block, bits, trust, costs
            cursor += len(block)


def build(inv, survey, qualification, output, workers):
    rec = read(survey)
    row = next(r for r in inv["channels"] if r["channel"] == rec["channel"])
    source = Path(row["path"])
    if rec["sha256"] != digest(source) or row["sample_rate"] != wave.SR:
        raise ValueError("Changed IRIG source")
    origin, duration = row["start_seconds"], inv["duration_seconds"]
    spans, gap = reviewed_split(inv["tape"], survey, rec, list(islands(rec, origin)))
    if not spans:
        raise ValueError("No supported IRIG intervals")
    candidate, exclusions, bindings, census = shared.qualified_candidates(qualification, inv)
    bounds = [(float(t[0]), float(t[-1])) for t, _ in spans]
    # Mask IRIG before the tone compiler computes its support-weighted DC correction.
    selections = shared.select_intervals([candidate], 0., duration, [*exclusions, *bounds])
    output.mkdir(parents=True)
    with TemporaryDirectory(dir=output.parent) as scratch:
        path = Path(scratch) / "tones.npy"
        stats = shared.compile_map(path, [candidate], selections, 0., duration)
        grid, speed, amp = irig_motion.trace(source, origin, duration)
        # A failed join keeps its arguments alive in the traceback. Detach
        # both columns so Windows can unlink scratch even on that path.
        tones = np.array(np.load(path, mmap_mode="r")[:, :2], order="F", copy=True)
        seed, records = join(tones, grid, speed, amp, spans, channel=dict(wav=source, origin_s=origin))
        del tones, grid, speed, amp
    selection = [dict(start_seconds=a, end_seconds=b, selected=f"irig-b/CH{rec['channel']:02}")
                 for a, b in bounds]
    for s in selections:
        if not s.get("excluded"):
            selection.append(s)
            continue
        a, b = s["start_seconds"], s["end_seconds"]
        for lo, hi in bounds:
            if lo > a and lo < b:
                selection.append(dict(s, start_seconds=a, end_seconds=lo))
            if hi > a and lo < b:
                a = hi
        if a < b:
            selection.append(dict(s, start_seconds=a))
    selection.sort(key=lambda s: s["start_seconds"])
    path = output / "tape_map.npy"
    recover_markers(source, origin, seed, records)
    blocks = refinements(source, origin, seed, records, workers)
    packed, _ = wave.compile_map(path, seed, 0, blocks)
    if not np.isfinite(packed["high_confidence_fraction"]):
        packed["high_confidence_fraction"] = 0.
    seconds = sum(b-a for a, b in bounds)
    supported = min(duration, seconds + stats["supported_seconds"])
    packed.update(frame_anchored=True, duration_anchored=False, format="linear64-int16",
                  output_duration_seconds=float(seed[-1, 1]), irig_seconds=seconds,
                  tone_seconds=supported-seconds, supported_seconds=supported,
                  bypass_seconds=duration-supported, coverage=supported/duration)
    put(output / "selection.json", encoded(selection))
    put(output / "evidence.json", encoded(dict(method=METHOD, channel=rec["channel"], intervals=records,
                                              **({"reviewed_gap": gap} if gap else {}),
                                              tone=candidate, tone_stats=stats)))

    def spec(name):
        return dict(file=name, sha256=digest(output / name))

    plan = dict(schema=3, kind="shared_tape_map", methodology=shared.METHODOLOGY, complete=True,
                source_validation="verified", tape_level=True, selection_depends_on_output_channel=False,
                inventory=inv, full_tape=True, start_seconds=0., end_seconds=duration, cleanup_version="v2",
                map=dict(**spec("tape_map.npy"), **packed), selection=spec("selection.json"),
                evidence=spec("evidence.json"), sources=bindings + [shared.bound(source), shared.bound(survey),
                shared.bound(Path(inv["alignment"]["path"]))], census=census, qualified=True,
                qualification_method=METHOD, interval_clock_channel=rec["channel"], irig_survey_sha256=digest(survey),
                samples_sha256=digest(Path(irig_samples.__file__)), listening_approved=False,
                production_accepted=False, implementations={Path(m).name: digest(Path(m)) for m in
                (__file__, wave.__file__, irig_motion.__file__, shared.__file__)})
    put(output / "plan.json", (json.dumps(plan, indent=2, allow_nan=False)+"\n").encode())
