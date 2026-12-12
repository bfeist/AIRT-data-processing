"""Run a selected tape locally. Resume by repeating the same command and inputs."""

import argparse
import json
import tempfile
from importlib import import_module
from pathlib import Path

from _bootstrap import install

install()
from tape_metadata import ROOT, Tape, digest, encoded, protect_history, put, read

# These reporting limits are the delivered v2 quality settings. They never affect DSP.
LIMITS = {
    kind: {
        "minimum_established_floor_db": 15.0,
        "minimum_residual_floor_db": 12.0,
        "maximum_reinforcement_db": 3.0,
        "maximum_residual_floor_db": limit,
        "minimum_attenuation_db": -6.0,
    }
    for kind, limit in [("quiet", 18.18), ("active", 18.77)]
}


def recover(folder, receipt):
    # An interrupted renderer owns its unfinished scratch. Preserve it for
    # inspection outside CHnn discovery and restart only this channel.
    if folder.exists() and not (folder / receipt).exists() and any(folder.iterdir()):
        known = {
            "plan.json": {"tape_map.npy", "selection.json", "evidence.json"},
            "crosstalk.json": {"evidence.json"},
        }
        if any(
            p.name not in known.get(receipt, set()) and not p.name.endswith(".partial")
            for p in folder.iterdir()
        ):
            raise ValueError(f"Unrecognized work folder {folder}")
    if folder.exists() and (
        not (folder / receipt).exists()
        or read(folder / receipt).get("status") in ("preflight", "running", "failed")
    ):
        target = Path(tempfile.mkdtemp(prefix=".interrupted-", dir=folder.parent))
        folder.rename(target / folder.name)


def denoise(tape, work, inv):
    from channel_review import cleanup_results
    from denoise_archive import ALL_NUMBERED, CHANNEL_WAV, MARKER
    from denoise_v2 import ALGORITHM, configuration
    from denoise_v2_gain import configuration as gain
    from denoise_v2_production import verify_completed, write_channel

    root = work / "denoised"
    settings = {
        "run_id": "production-v2",
        "algorithm": ALGORITHM,
        "channel_policy": ALL_NUMBERED,
        "settings": configuration(),
        "normalization": gain(),
        "audio_naming": CHANNEL_WAV,
    }
    put(root / MARKER, encoded({"cleanup_version": "v2", "run_id": settings["run_id"], "frozen": settings}))
    hints = work / "hints"
    for row in inv["channels"]:
        ch = row["channel"]
        key = Path(tape.name) / f"CH{ch:02d}"
        hint = hints / key / "cleanup.jsonl"
        # Same contextual blocks as v1. Only the frequency log is needed.
        source_hash = digest(Path(row["path"]))
        put(hint.with_suffix(".source"), (source_hash + "\n").encode())
        if not hint.exists():
            hint.parent.mkdir(parents=True, exist_ok=True)
            tmp = hint.with_suffix(".partial")
            with tmp.open("w", encoding="utf8", newline="\n") as out:
                for _, _, record in cleanup_results(row, 0, row["frames"], 30 * row["sample_rate"], 1):
                    out.write(json.dumps(record) + "\n")
            tmp.replace(hint)
        job = {
            "tape": tape.name,
            "channel": ch,
            "source": row,
            "action": "denoise_v2",
            "source_frame_interval": [0, row["frames"]],
            "hints": {"available": True, "sha256": digest(hint)},
        }
        write_channel(
            job,
            settings,
            root,
            work / "checkpoints",
            hints,
            LIMITS,
            resume=True,
            originals=Path(inv["input"]).parent,
        )
        result = verify_completed(root / key, job, settings, full=True)
        tape.channel(ch, "denoised", dict(result, original_sha256=source_hash))


def crosstalk(tape, work, inv, aligned):
    import numpy as np
    from crosstalk_stage import (
        denoised_source,
        prepared_crosstalk,
        render_channel,
        tape_key,
    )
    from repeat_catalog import direction_for, selected_reviews, write_catalog
    from repeat_scan import scan
    from repeat_validate import validate
    from shared_tape import bound

    roots = work / "denoised"
    paths, entries = {}, {}
    for row in inv["channels"]:
        ch = row["channel"]
        path, saved = denoised_source(row, roots / tape.name / f"CH{ch:02d}")
        if digest(path) != saved["audio"]["sha256"]:
            raise ValueError("Changed denoised audio")
        paths[ch] = path
        entries[ch] = {"row": row, "signature": saved["signature"], "audio": saved["audio"]}
    shifts = {
        str(r["channel"]): round((r["start_seconds"] - r["acquisition_start_seconds"]) * r["sample_rate"])
        for r in aligned["channels"]
    }
    alignment = bound(Path(aligned["alignment"]["path"]))
    spec = {
        "tape": tape.name,
        "channels": list(entries.values()),
        "clock_shift_frames": shifts,
        "alignment": alignment,
    }
    hashes = {str(k): v["audio"]["sha256"] for k, v in entries.items()}
    for ch, source in paths.items():
        stem = f"CH{ch:02d}"
        output = work / "crosstalk_removed" / tape.name / stem
        catalog = work / "catalog" / tape.name / stem
        selected = tape.path / "channels" / stem / "repeat-windows.json"
        if selected.exists():
            data = read(selected)
            if data["audio"] != hashes or data["clock_shift_frames"] != shifts:
                raise ValueError("Repeat measurements require identical denoised audio and registration")
            chosen, reviews = data["direction"], data["reviews"]
            for review in reviews:
                for k in review["sources"]:
                    review["sources"][k]["signature"] = entries[int(k)]["signature"]
        else:
            with tempfile.TemporaryDirectory(dir=work) as tmp:
                file = Path(tmp) / "hits.npy"
                np.save(file, scan(source), allow_pickle=False)
                result = validate(source, file, spec=spec, paths=paths)
            prior = tape.direction(ch)
            chosen = direction_for(result["events"], {"remove": prior} if prior else None)
            reviews = selected_reviews(spec, ch, result["events"], chosen, [])
            data = {
                "audio": hashes,
                "clock_shift_frames": shifts,
                "direction": chosen,
                "counts": result["counts"],
                "reviews": reviews,
            }
            with tape.update():
                put(selected, encoded(data))
        payload = {
            "tape": tape.name,
            "channel": ch,
            "bindings": [alignment],
            "counts": data["counts"],
            "reviews": reviews,
        }
        key = f"{tape_key(tape.name)}/{stem}"
        write_catalog(catalog, payload, {key: chosen} if chosen else {}, [])
        recover(output, "crosstalk.json")
        if not output.exists():
            render_channel(inv, ch, roots, output, catalog)
        path, record = prepared_crosstalk(entries[ch]["row"], output)
        if digest(path) != record["audio"]["sha256"] or record["direction"] != (chosen or {}).get("remove"):
            raise ValueError("Inconsistent stage 04 output")
        tape.channel(ch, "crosstalk", record)


def flutter(tape, work, aligned, qualification):
    from shared_render import render_shared_channel
    from shared_tape import build_tape_plan

    if not (tape.path / "flutter").exists():
        if not qualification:
            raise ValueError("Need the stage 05 qualified census for this tape")
        plan = work / "deflutter_maps" / tape.name
        recover(plan, "plan.json")
        if not (plan / "plan.json").exists():
            build_tape_plan(None, None, plan, qualification_root=qualification, inventory=aligned)
        tape.publish_flutter(plan)
    loaded = tape.flutter(aligned)
    for row in aligned["channels"]:
        ch = row["channel"]
        key = Path(tape.name) / f"CH{ch:02d}"
        source = work / "crosstalk_removed" / key
        output = work / "defluttered_shared" / key
        recover(output, "review.json")
        if not output.exists():
            render_shared_channel(loaded[0], ch, source, output, loaded_plan=loaded)
        record = read(output / "review.json")
        if (
            record["source"] != row
            or record["map_sha256"] != loaded[1]["map"]["sha256"]
            or record["source_audio_sha256"] != digest(source / "crosstalk.wav")
            or record["audio"]["deflutter"]["sha256"] != digest(output / "deflutter.wav")
        ):
            raise ValueError("Changed flutter inputs or render")
        tape.channel(ch, "flutter", record)


def qualify(tape, work, original):
    import flutter_analysis as analysis
    import flutter_detection as detection
    import flutter_followup as followup
    import flutter_qualification as qualification

    folder, config = detection.open_run(
        root=work / "census", originals=original.parent, tag=tape.name, alignment_root=tape.base
    )
    result = detection.coordinate(
        detection.Session(folder, config), [original], local_workers=1, genus_workers=0, tape_limit=1
    )
    if result:
        raise ValueError("Census unfinished")
    bundle = analysis.assess(folder, root=work / "analysis", originals=original.parent, progress=print)
    analysis_dir = bundle["dir"]
    if (
        not (analysis_dir / "qualification/summary.json").exists()
        and not followup.run_followup(analysis_dir, workers=1, progress=print)["complete"]
    ):
        raise ValueError("Flutter follow-up unfinished")
    qualification.qualify(analysis_dir, progress=print)
    report = qualification.validate(analysis_dir)
    # The archive's train/validation split cannot require an entire validation
    # mission for a single tape. Retain its actual held-out measurements.
    with tape.update():
        put(tape.path / "flutter-validation.json", encoded(report))
    if not report["qualification_complete"]:
        raise ValueError("Incomplete flutter qualification")
    for partition in report["partitions"].values():
        checks = partition["checks"]
        if not checks["no_leaks"] or checks["enough_events"] and not partition["passed"]:
            raise ValueError("Flutter validation requires review")
    return analysis_dir


def post_channels(tape, work):
    for path in sorted((work / "defluttered_shared" / tape.name).glob("CH[0-9][0-9]/review.json")):
        review = read(path)
        audio = path.parent / "deflutter.wav"
        if (
            review["status"] != "complete"
            or review["tape"] != tape.name
            or review["audio"]["deflutter"]["sha256"] != digest(audio)
        ):
            raise ValueError(f"Incomplete or changed stage 05b output {path}")
        yield {
            "channel": review["channel"],
            "review_path": str(path),
            "review_sha256": digest(path),
            "origin_s": review["start_seconds"],
            "duration_s": review["duration_seconds"],
            "wav": str(audio),
            "problem": None,
        }


def transcribe(tape, work):
    from sg_inputs import TranscriptStore
    from timed_transcript import transcript_identity
    from transcript_read import identity_chunks, identity_rows, identity_state

    root = work / "timing_transcripts"
    evidence = work / "asr_sessions"
    channels = list(post_channels(tape, work))
    if not channels:
        raise ValueError("No verified stage 05b channels")
    pending = [
        c for c in channels if not (tape.path / f"channels/CH{c['channel']:02d}/transcript.json").exists()
    ]
    if not pending:
        return
    cmd = import_module("06_transcribe")
    result = cmd.main(
        [
            "run",
            "--tape",
            tape.name,
            "--tape-root",
            str(work),
            "--transcript-root",
            str(root),
            "--evidence-root",
            str(evidence),
        ]
    )
    for channel in pending:
        matches = []
        for settings in root.glob("*/settings.json"):
            store = TranscriptStore("tape", root, evidence, settings.parent.name)
            identity = transcript_identity(channel["review_path"], store)
            if identity:
                matches.append((settings, identity))
        if len(matches) != 1:
            raise ValueError("Expected one matching ASR edition")
        settings, identity = matches[0]
        source = read(identity / "source.json")["identity"]
        state = identity_state(identity)
        cursor = 0
        for folder, receipt in identity_chunks(identity):
            start, end = receipt["nominal_frames"]
            if (
                start != cursor
                or end <= start
                or digest(folder / "segments.jsonl.gz") != receipt["segments_sha256"]
            ):
                raise ValueError("Incomplete or corrupt ASR chunks")
            cursor = end
        if cursor != source["frames"] or state["chunks"] != state["aligned_chunks"]:
            raise ValueError("Finish alignment before publishing the transcript")
        tape.channel(
            channel["channel"],
            "transcript",
            {
                "identity": source,
                "settings": read(settings),
                "state": state,
                "segments": identity_rows(identity),
            },
        )
    if result:
        raise ValueError("Stage 06 stopped")


def fit_irig(tape, work, calibration, channels, anchors):
    import math

    import irig_timing as irig

    reference = read(calibration)
    if (
        reference["mission"] != tape.base.name
        or not reference.get("source")
        or not math.isfinite(reference["range_zero_s"])
        or not 0 <= reference["range_zero_s"] < 366 * 86400
    ):
        raise ValueError("Expected documented mission range zero in seconds since Jan 1 UTC")
    with tape.update():
        put(tape.base / "shared/range-zero.json", encoded(reference))
    root = work / "retiming"
    for row in channels:
        path = irig.decode_path(tape.name, row["channel"], root / "irig")
        if not irig.decode_current(path, row):
            irig._decode_job((tape.name, row, path))
    plan = irig.fit_tape(
        tape.name,
        root,
        use_sg=bool(anchors),
        channels=channels,
        launch=reference["range_zero_s"],
        selected_anchors=anchors,
    )
    if not plan:
        return None, None
    return plan.parent, root / "irig" / tape.name / "decode"


def timing(tape, work, args):
    import head_rows
    import tape_sg

    root = work / "retiming"
    selected = tape.path / "timing"
    if not selected.exists():
        solution, timecode, anchors = args.solution, args.timecode, args.anchors
        if not solution:
            channels = list(post_channels(tape, work))
            stage = None
            if args.sg_reference:
                if not args.prior:
                    raise ValueError("Supply --prior with the SG reference")
                stage, anchors = tape_sg.prepare(tape, root, channels, args.sg_reference, read(args.prior))
                if read(anchors / "manifest.json")["result"] != "curve":
                    anchors = None
            if args.calibration:
                solution, timecode = fit_irig(
                    tape, work, args.calibration, channels, anchors if stage else None
                )
            if not solution and stage and anchors:
                solution = tape_sg.fit(stage, tape, root, anchors)
            if not solution:
                raise ValueError(
                    "Tape-relative processing retained. Need qualified IRIG or SG evidence for GET."
                )
        tape.publish_timing(solution, None, anchors, timecode)
    plan, _ = tape.timing()
    if args.solution and digest(args.solution / "timing_map.npz") != plan["artifacts"]["timing_map.npz"]:
        raise ValueError("Another timing solution is already selected")
    if args.head_rows:
        tape.attach_rows(args.head_rows)
    elif "head_rows.json" not in plan["artifacts"]:
        anchors = selected / "anchors"
        if not (anchors / "stagger.tsv").exists():
            raise ValueError("Timing retained. Need measured --head-rows before application.")
        measured = head_rows.row_plan(
            tape.name,
            [r["channel"] for r in plan["targets"]],
            plan["input_duration_seconds"],
            timecode_channel=plan.get("evidence", {}).get("timecode_channel"),
            root=root,
            maps_root=args.maps or work / "maps",
            selected_anchors=anchors,
        )
        path = root / tape.name / "head_rows.json"
        put(path, encoded(measured))
        tape.attach_rows(path)


def retime(tape, work):
    from shutil import copyfile

    from quindar_retime import retime as render
    from timed_transcript import write_timed_transcript

    plan, _ = tape.timing()
    timing = tape.path / "timing"
    if "head_rows.json" not in plan["artifacts"]:
        raise ValueError("Missing measured head rows")
    heads = read(timing / "head_rows.json")
    output = work / "retimed" / tape.name
    put(output / "head_rows.json", encoded(heads))
    # Rebind only the current audio identities. The selected map, GET segments
    # and measured shifts stay unchanged. Historical reference audio is optional.
    local = work / "selected_timing" / tape.name
    local.mkdir(parents=True, exist_ok=True)
    for name in plan["artifacts"]:
        if name not in ("timing_map.npz", "curve.json", "head_rows.json"):
            raise ValueError("Unknown timing artifact")
        if not (local / name).exists():
            copyfile(timing / name, local / name)
        if digest(local / name) != plan["artifacts"][name]:
            raise ValueError("Changed local timing artifact")
    targets = {r["channel"]: r for r in plan["targets"]}
    channels = list(post_channels(tape, work))
    if not channels or len(targets) != len(plan["targets"]):
        raise ValueError("Missing channels or duplicate timing targets")
    for c in channels:
        review = read(Path(c["review_path"]))
        row = targets[c["channel"]]
        source = review["source"]
        if (
            row["flutter_map_sha256"] != review["map_sha256"]
            or Path(row["path"]).name != Path(source["path"]).name
            or any(
                row.get(k) != source.get(k)
                for k in (
                    "channel",
                    "frames",
                    "sample_rate",
                    "start_seconds",
                    "acquisition_start_seconds",
                    "absolute_start",
                )
            )
        ):
            raise ValueError("Timing and current channel registration disagree")
        row.update(path=source["path"], mtime_ns=source["mtime_ns"], bytes=source["bytes"])
    plan.update(references=[], reference_count=0, clock_anchor_source=None)
    path = local / "plan.json"
    put(path, (json.dumps(plan, indent=2, allow_nan=False) + "\n").encode())
    for c in channels:
        ch = c["channel"]
        folder = f"CH{ch:02d}"
        knots = heads["channels"][str(ch)]["knots"]
        src = Path(c["wav"])
        recover(output / folder, "retime.json")
        record = render(src, output / folder, shared_plan=path, row_shift=knots)
        tape.channel(ch, "retime", record)
        write_timed_transcript(
            output / folder, src, selected=tape.path / "channels" / folder / "transcript.json"
        )


def deliver(tape, work, final):
    import final_cleanup
    import final_delivery
    from final_channel_key import delivery_name, load_tape_map
    from speech_normalization import Settings

    maps = tape.base / "tapes"
    mapping = load_tape_map(tape.name, maps)
    for source in sorted((work / "retimed" / tape.name).glob("CH[0-9][0-9]/retimed.wav")):
        folder = source.parent.name
        dest = final / tape.name / folder
        options = {
            "settings": Settings(),
            "hum_db": final_cleanup.HUM_DB,
            "presence_db": final_cleanup.PRESENCE_DB,
            "timing_only": False,
            "output_name": delivery_name(mapping, folder),
        }
        if not (source.parent / "timed_transcript.json").exists():
            raise ValueError("Missing timed transcript")
        if not final_delivery.matching(dest, source, options):
            final_delivery.finalize(source, dest, **options)
    tape.delivery(final)
    # Per-tape key travels with the audio even on an isolated worker.
    put(final / tape.name / "channels.tsv", (tape.path / "channels.tsv").read_bytes())


def run(args):
    from capture_highband import check
    from flutter_planning import inventory
    from hansen_zip import ARCHIVE, inspect_zip
    from hansen_zip import inventory as zip_inventory

    work = args.work.resolve()
    if args.zip:
        match = ARCHIVE.fullmatch(args.zip.name)
        if not match:
            raise ValueError("Expected Hansen-Audio-<tape>.zip")
        args.tape = match[1].upper()
    tape = Tape(args.metadata_root.resolve(), args.tape)
    if work == tape.base or work in tape.base.parents or tape.base in work.parents:
        raise ValueError("Choose separate working and metadata folders")
    protect_history(tape.base)
    protect_history(args.final or work / "final")
    original = work / "orig_concatenated" / tape.name
    if args.stage == "archive":
        from tape_metadata import archive

        if not args.archive_root or not args.zip:
            raise ValueError("Archiving requires --zip and --archive-root")
        return archive(tape, args.zip, args.final or work / "final", args.archive_root)
    if args.maps and args.assessments:
        raise ValueError("Choose --maps or --assessments")
    if args.stage == "mapping" and not (args.maps or args.assessments):
        raise ValueError("Supply --maps or --assessments")
    if args.stage in ("run", "ingest"):
        if not original.exists():
            if not args.zip:
                raise ValueError("Supply the source ZIP")
            inspect_zip(args.zip, original.parent)
        if args.zip:
            manifest = read(original / "ingest.json")
            if Path(manifest["zip"]).name != args.zip.name or manifest["bytes"] != args.zip.stat().st_size:
                raise ValueError("Different ZIP from the existing ingest")
            import zipfile

            with zipfile.ZipFile(args.zip) as archive:
                grouped, _ = zip_inventory(archive, tape.name)
                expected = {
                    k: [(r["member"], r["crc32"]) for r in v["sources"]]
                    for k, v in manifest["outputs"].items()
                }
                if {k: [(i.filename, f"{i.CRC:08x}") for i in v] for k, v in grouped.items()} != expected:
                    raise ValueError("ZIP member order or checksums changed")
        tape.ingest(original, ([args.zip] if args.zip else []) + args.records)
        if args.stage == "ingest":
            return
    if args.stage in ("run", "align", "denoise", "crosstalk", "flutter"):
        if not (tape.path / "originals.tsv").is_file():
            tape.ingest(original, args.records)
        inv = inventory(original)
        if (
            not (tape.path / "capture-offsets.json").exists()
            or read(tape.path / "capture-offsets.json")["action"] == "review"
        ):
            _, report = check(original, work / "deflutter_alignment")
            tape.capture(inv, report)
        aligned = tape.aligned(inv)
        if args.stage in ("run", "denoise"):
            denoise(tape, work, inv)
        if args.stage in ("run", "crosstalk"):
            crosstalk(tape, work, inv, aligned)
        if args.stage in ("run", "flutter"):
            qualification = args.qualification
            if not qualification and not (tape.path / "flutter").exists():
                qualification = qualify(tape, work, original)
            flutter(tape, work, aligned, qualification)
    if args.stage in ("run", "transcribe"):
        transcribe(tape, work)
    if args.maps:
        tape.mapping(args.maps, args.label)
    if args.stage in ("run", "timing"):
        timing(tape, work, args)
    if args.assessments:
        from channelid_shared import identify_selected

        identify_selected(tape, work, args.assessments)
    if args.stage in ("run", "retime"):
        retime(tape, work)
    if args.stage in ("run", "deliver"):
        if not (tape.path / "channel-map.json").exists():
            raise ValueError("Need --maps or --assessments before delivery")
        deliver(tape, work, args.final or work / "final")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "stage",
        choices=[
            "run",
            "ingest",
            "align",
            "denoise",
            "crosstalk",
            "flutter",
            "transcribe",
            "timing",
            "retime",
            "mapping",
            "deliver",
            "archive",
        ],
    )
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--zip", type=Path)
    source.add_argument("--tape")
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--metadata-root", type=Path, default=ROOT)
    p.add_argument("--archive-root", type=Path)
    p.add_argument("--records", type=Path, action="append", default=[])
    for option in (
        "qualification",
        "maps",
        "assessments",
        "label",
        "solution",
        "sg-reference",
        "prior",
        "anchors",
        "timecode",
        "head-rows",
        "calibration",
        "final",
    ):
        p.add_argument("--" + option, type=Path)
    args = p.parse_args()
    try:
        from flutter_plan_store import planning_lock

        # One local owner per working tape. Parallel tapes have independent locks.
        key = args.tape or args.zip.stem.removeprefix("Hansen-Audio-").upper()
        protect_history(args.work)
        protect_history(Tape(args.metadata_root, key).base)
        with planning_lock(args.work / "jobs" / key):
            run(args)
    except (ValueError, OSError, KeyError, RuntimeError) as error:
        p.exit(2, f"HOLD {error}\n")


if __name__ == "__main__":
    main()
