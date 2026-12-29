"""Replay a catalogued native timing review after ASR and measured rows arrive."""
from tape_metadata import check_timing, digest, read


def record(tape):
    import one_tape

    number = str(int(tape.base.name.split("_")[1]))
    return one_tape.MISSIONS / number / "catalog/timing" / tape.name / "intervals.json"


def fingerprint(plan):
    """The reviewed map and its evidence are independent of the later row job."""
    data = plan["evidence"]
    clock = data["native"]
    if (clock["authority"] != "native" or data["companions"] or data["sg"]
            or plan["method"] != "interval_timing_v1" or clock["tape"] != plan["tape"]):
        raise ValueError("Expected a native-only timing candidate")
    return dict(tape=plan["tape"], waveform=clock["waveform"], calibration=clock["calibration"],
                decode=clock["decode"], verification=clock["verification"], solver=data["solver"],
                recovery_code=data["recovery_code"], timing_map=plan["artifacts"]["timing_map.npz"],
                placement=plan["get_placement"], support=plan["support"])


def replay(tape, work, workers, status):
    import interval_timing
    import one_tape

    status.stage("07 verify reviewed native intervals")
    reviewed = read(record(tape))
    clock = interval_timing.reference(tape)
    channels = list(one_tape.post_channels(tape, work))
    root = interval_timing.candidate(tape, channels, clock, None, None, workers, [])
    plan, _ = check_timing(root, tape.name)
    rows = root / "head_rows.json"
    if (not reviewed.get("source") or reviewed["candidate"] != fingerprint(plan)
            or digest(rows) != clock["rows"]
            or read(rows)["timecode_channel"] != plan["evidence"]["inputs"]["clock"]):
        raise ValueError(f"Changed native timing review. Check {root}")
    tape.publish_timing(root, rows)
