"""Corroborate one native Apollo 8 clock against the Flight Journal.

This check can release a native map with long unplaced ends. It never
uses a text match to extrapolate time or to construct a reference clock.
"""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from tape_metadata import check_timing, digest, encoded, put, read, validate_heads


def manifest(tape):
    import reviewed_intervals

    return reviewed_intervals.record(tape).parent.parent / "journal.json"


def report_path(tape, root):
    import irig_rows

    version = dict(catalog=digest(manifest(tape)), checker=digest(Path(__file__)))
    return root / f"journal-{irig_rows.key(version)[:20]}.json", version


def eligible(tape, clock, duration):
    import interval_timing

    if (tape.base.name != "Apollo_08" or clock["authority"] != "native"
            or len(clock["intervals"]) != 1 or not clock["checks"]
            or any(c.get("review") for c in clock["checks"])):
        return False
    a, b, _ = clock["intervals"][0]
    return (0 <= a < b <= duration and b - a >= duration / 2
            and not interval_timing.short_edges(clock, duration) and manifest(tape).is_file())


def compare(hits, interval):
    """Use the same one-vote-per-GET, first-word test as the mission review."""
    start, end, offset = interval
    outside = 0
    calls = []
    for t, get, word, _ in hits:
        if not start <= t <= end:
            outside += 1
        elif word == 0 and abs(t + offset - get) <= 25:
            calls.append((t, get, t + offset - get))
    good = [t for t, _, error in calls if abs(error) <= 3]
    passed = (not outside and len(good) >= 20 and len(good) >= .95 * len(calls)
              and max(good) - min(good) >= (end - start) / 2)
    return dict(passed=passed, outside=outside, agreed=len(good), calls=calls)


def speech_outside(tape, inputs, interval):
    """Check every loop, including unresolved rows omitted by the matcher."""
    a, b, _ = interval
    for ch, record in inputs["channels"].items():
        path = tape.path / f"channels/CH{int(ch):02}/transcript.json"
        if digest(path) != record["transcript"]:
            raise ValueError(f"Changed transcript {path}")
        tr = read(path)
        origin = tr["identity"]["canonical_origin_s"]
        rate = tr["identity"]["sample_rate"]
        isolated = 0
        for s in tr["segments"]:
            if origin + s["sf"]/rate < a - 30 or origin + s["ef"]/rate > b + 30:
                isolated += 1
                if len(s["text"].split()) > 1 or isolated > 3:
                    return True
    return False


def review(tape, work, workers, status, clock):
    import interval_timing
    import one_tape
    import reviewed_intervals

    status.stage("07 check native interval against Flight Journal")
    channels = list(one_tape.post_channels(tape, work))
    root = interval_timing.candidate(tape, channels, clock, None, None, workers, [])
    plan, _ = check_timing(root, tape.name)
    rows = root / "head_rows.json"
    heads = read(rows)
    validate_heads(plan, heads)
    inputs = plan["evidence"]["inputs"]
    interval, = clock["intervals"]
    a, b, offset = interval
    candidate = reviewed_intervals.fingerprint(plan)
    segment, = candidate["placement"]["segments"]
    if (not eligible(tape, clock, inputs["duration"]) or plan["evidence"]["native"] != clock
            or digest(rows) != clock["rows"] or heads["timecode_channel"] != inputs["clock"]
            or candidate["support"]["covered_intervals_s"] != [[a, b]]
            or [segment["tape_start_s"], segment["tape_end_s"], segment["get_equals_output_plus_s"]] != interval
            or read(root / "review.json")["groups"] != [[[a, a + offset], [b, b + offset]]]):
        raise ValueError(f"Expected unchanged native interval. Check {root}")

    # Keep the original hash-bound T199/T209 reader intact. Only use its
    # indexing and matching functions, never the reel-specific speed fits.
    report, version = report_path(tape, root)
    catalog = read(manifest(tape))
    reader = Path(__file__).resolve().parents[2] / "research/apollo8_speech_review.py"
    if digest(reader) != catalog["reader"]:
        raise ValueError("Changed Apollo 8 journal reader")
    spec = spec_from_file_location("apollo8_speech_review", reader)
    afj = module_from_spec(spec)
    spec.loader.exec_module(afj)
    phrases, chapters = afj.index()
    if not chapters or chapters != catalog["chapters"]:
        raise ValueError("Changed Apollo 8 Flight Journal chapters")
    hits = afj.matches(tape, phrases, heads)
    result = compare(hits.tolist(), interval)
    result["edge_speech"] = speech_outside(tape, inputs, interval)
    result["passed"] = result["passed"] and not result["edge_speech"]
    put(report, encoded(dict(candidate=candidate, **version, result=result)))
    if not result["passed"]:
        raise ValueError(f"Interval timing retained for review. Check {report}")
    tape.publish_timing(root, rows)
