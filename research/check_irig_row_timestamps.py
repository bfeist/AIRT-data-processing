"""Exercise both row hypotheses on real transcripts in isolated temporary directories."""

import argparse
import json
import sys
import tempfile
from pathlib import Path
from shutil import copyfile

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
import irig_rows
import one_tape as ot
from quindar_tape import target_map
from timed_transcript import write_timed_transcript


def check(folder, tape, work):
    evidence = ot.read(folder / "decisions.json")
    channels = list(ot.post_channels(tape, work))
    if irig_rows.key(irig_rows.inventory(tape, channels)) != evidence["inputs"]:
        raise ValueError("Changed input")
    plan, (x, y, speed) = tape.timing()
    assert np.array_equal(x, y) and np.all(speed == 1)
    plan.update(references=[], clock_anchor_source=None)
    get = plan["get_placement"]["segments"][0]["get_equals_output_plus_s"]
    results = {}
    for c in channels:
        ch = str(c["channel"])
        review = ot.read(Path(c["review_path"]))
        target = next(r for r in plan["targets"] if r["channel"] == int(ch))
        target.update({k: review["source"][k] for k in ("path", "bytes", "mtime_ns")})
        transcript = tape.path / f"channels/CH{int(ch):02}/transcript.json"
        with tempfile.TemporaryDirectory(dir=tape.processing) as tmp:
            root = Path(tmp)
            source = Path(copyfile(c["wav"], root / "deflutter.wav"))
            copyfile(c["review_path"], root / "review.json")
            for name in plan["artifacts"]:
                copyfile(tape.path / "timing" / name, root / name)
            path = root / "plan.json"
            ot.put(path, json.dumps(plan).encode())
            results[ch] = {}
            duration = plan["input_duration_seconds"]
            hypotheses = {"zero": [[0.0, 0.0], [duration, 0.0]]}
            if int(ch) != plan["evidence"]["timecode_channel"]:
                hypotheses["late"] = [[0.0, evidence["gap_s"]], [duration, evidence["gap_s"]]]
            item = evidence["channels"][ch]
            if "?" not in item["rows"] and "L" in item["rows"]:
                hypotheses["varying"] = item["knots"]
            for label, knots in hypotheses.items():
                dest = root / label
                dest.mkdir()
                _, local, output, _, shared = target_map(path, source, knots)
                np.savez(dest / "timing_map.npz", input_seconds=local, output_seconds=output)
                ot.put(
                    dest / "retime.json", json.dumps({"status": "complete", "shared_plan": shared}).encode()
                )
                meta = write_timed_transcript(
                    dest, source, selected=transcript, compare=False, progress=lambda *_: None
                )
                records = ot.rows(dest / "timed_transcript.tsv")
                assert sum(meta["counts"].values()) == len(records)
                errors = []
                for end in ("start", "end"):
                    values = [
                        [float(r[f"{k}{end}_s"]) for k in ("source_", "", "tape_", "get_")]
                        for r in records
                        if r[f"source_{end}_s"]
                    ]
                    if not values:
                        continue
                    inp, out, placed, mission = np.array(values).T
                    expected = np.interp(inp, local, output)
                    errors.extend(
                        np.maximum.reduce(
                            [
                                abs(expected - out),
                                abs(placed - expected - shared["output_start_seconds"]),
                                abs(mission - placed - get),
                            ]
                        )
                    )
                assert max(errors, default=0) < 0.000111
                results[ch][label] = {
                    **meta["counts"],
                    "boundaries": len(errors),
                    "max_error_s": float(max(errors, default=0)),
                }
        print(ch, results[ch]["zero"], flush=True)
    script = ot.digest(Path(__file__))
    ot.put(
        folder / f"timestamp-controls-{script[:12]}.json",
        ot.encoded({"script": script, "decisions": irig_rows.key(evidence), "controls": results}),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--metadata-root", type=Path, default=ot.ROOT)
    parser.add_argument("--work", type=Path)
    args = parser.parse_args()
    name = ot.read(args.folder.parent / "identity.json")["tape"]
    tape = ot.Tape(args.metadata_root, name)
    check(args.folder, tape, args.work or tape.default_work(ot.WORK_ROOT))
