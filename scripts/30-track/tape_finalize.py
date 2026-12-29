"""Publish a delivered tape and reclaim only proven working files."""
import json
import os
from pathlib import Path
import re
import time

import mission_catalog
from processing_files import AUDIO, remove_empty, stage_receipts
from tape_metadata import Tape, archive, digest, encoded, put, read, rows


def journal(tape):
    return tape.processing / "jobs" / tape.name / "cleanup.json"


def restoration_journal(tape):
    return journal(tape).with_name("restoration-cleanup.json")


def restoration_record(tape, channels):
    return dict(tape=tape.name, plan=digest(tape.path / "flutter/plan.json"),
                channels={f"CH{ch:02}": {
                    name: digest(tape.path / f"channels/CH{ch:02}/{name}.json")
                    for name in ("denoised", "crosstalk", "flutter")
                } for ch in sorted(channels)})


def resume_restoration_cleanup(tape, work, status):
    """Finish a journaled 05b cleanup before the next scheduled stage."""
    if not restoration_journal(tape).is_file():
        return
    for stage in ("denoised", "crosstalk_removed"):
        if any(tape.audio(work, stage).glob("CH[0-9][0-9]/" + AUDIO[stage].format(ch="CH[0-9][0-9]"))):
            reclaim_restoration(tape, work, status)
            return


def reclaim_restoration(tape, work, status):
    """Run under the tape lock after 05b has returned its sidecars."""
    from mission_evidence import channel_receipts

    status.stage("05b verify restoration")
    plan = read(tape.path / "flutter/plan.json")
    inventory = plan["inventory"]["channels"]
    channels = [row["channel"] for row in inventory]
    originals = {r["archived_wav"]: r for r in rows(tape.path / "originals.tsv")}
    if (not channels or len(set(channels)) != len(channels) or len(channels) != len(originals)
            or any(type(ch) is not int or not 1 <= ch <= 30 for ch in channels)
            or {r["path"] for r in inventory} != originals.keys()
            or plan["inventory"]["tape"] != tape.name or plan["cleanup_version"] != "v2"
            or not all(plan[k] for k in ("qualified", "complete", "tape_level", "full_tape"))
            or plan["map"]["file"] != "tape_map.npy"
            or digest(tape.path / "flutter/tape_map.npy") != plan["map"]["sha256"]):
        raise ValueError("Incomplete restoration inventory or shared map")
    proof = restoration_record(tape, channels)
    done = channel_receipts(tape, work, channels, originals, plan)
    if any(done.get(stage) != channels for stage in ("denoise", "crosstalk", "flutter")):
        raise ValueError("Incomplete restoration receipts")
    checked = {}
    remove = []
    for index, row in enumerate(inventory):
        ch = row["channel"]
        stem = f"CH{ch:02}"
        status.progress(index, len(channels), stem, unit="channels")
        folder = tape.path / "channels" / stem
        den = read(folder / "denoised.json")
        cross = read(folder / "crosstalk.json")
        render = read(folder / "flutter.json")
        name = row["path"]
        if (Path(name).name != name or den["source"]["path"] != name
                or cross["sources"][str(ch)]["audio_sha256"] != den["audio"]["sha256"]
                or render["source_audio_sha256"] != cross["audio"]["sha256"]):
            raise ValueError(f"Different restoration inputs for {stem}")
        files = [(tape.audio(work, "orig_concatenated") / name, originals[name]["sha256"])]
        for generation, audio in (("defluttered_shared", render["audio"]["deflutter"]),
                                  ("denoised", den["audio"]), ("crosstalk_removed", cross["audio"])):
            path = tape.audio(work, generation) / stem / AUDIO[generation].format(ch=stem)
            if generation != "defluttered_shared":
                if not path.exists() and restoration_journal(tape).is_file():
                    continue
                remove.append(path)
            files.append((path, audio["sha256"]))
        for path, expected in files:
            checked[path] = identity(path)
            if digest(path) != expected:
                raise ValueError(f"Changed restoration file {path}")
    if (proof != restoration_record(tape, channels)
            or any(identity(path) != before for path, before in checked.items())):
        raise ValueError("Restoration changed during verification")
    put(restoration_journal(tape), encoded(proof))
    status.stage("05b reclaim denoise and crosstalk")
    reclaimed = 0
    for index, path in enumerate(remove, 1):
        unlink_checked(path, checked[path])
        remove_empty(path.parent)
        reclaimed += checked[path][2]
        status.publish(done=index, total=len(remove), detail=path.name, unit="files", reclaimed=reclaimed)


def verify_archive(tape, target, destination, receipt, status=None):
    import final_storage

    if read(target.path / "archive.json") != receipt:
        raise ValueError("Changed archive receipt")
    if (receipt["original"] != read(tape.path / "source.json")["zip"]
            or receipt["final"] != tape.name):
        raise ValueError("Wrong tape in archive receipt")
    count = 0
    total = len(receipt["files"]) + len(receipt["delivery_receipts"])
    working = final_storage.delivered(destination, target, receipt, verify=True, status=status, local=tape)
    for key, folder in (("files", working),
                        ("delivery_receipts", target.path / "delivery")):
        for name, expected in receipt[key].items():
            if status:
                status.progress(count, total, name, unit="files")
            count += 1
            path = folder / name
            if (not path.resolve().is_relative_to(folder) or path.resolve() != path.absolute()
                    or digest(path) != expected):
                raise ValueError(f"Archive verification failed at {path}")
            if key == "delivery_receipts" and working != destination / "final" / tape.name:
                if digest(working / name) != expected:
                    raise ValueError(f"Working receipt verification failed at {working / name}")
                retained = tape.receipts("final") / name
                if retained.resolve() != retained.absolute() or digest(retained) != expected:
                    raise ValueError(f"Retained receipt verification failed at {retained}")
    if status:
        status.stage("Verify archived metadata")
    for folder in (tape.path, tape.base / "shared"):
        for path in folder.rglob("*"):
            if not path.is_file() or (folder == tape.base / "shared" and
                    tape.is_catalog_file(path.name)):
                continue
            copy = target.base / path.relative_to(tape.base)
            if digest(path) != digest(copy):
                raise ValueError(f"Archived metadata differs at {copy}")


def cleanup_files(tape, work, final, delivery):
    """Derive the allowlist from selected evidence, never from a directory sweep."""
    original = tape.audio(work, "orig_concatenated")
    for item in rows(tape.path / "originals.tsv"):
        name = item["archived_wav"]
        if Path(name).name != name or not name.lower().endswith(".wav"):
            raise ValueError(f"Unexpected original {name}")
        yield original / name, item["sha256"], False
    for row in rows(tape.path / "channels.tsv"):
        ch = row["delivered_channel"]
        if not re.fullmatch(r"CH[0-9]{2}", ch):
            raise ValueError(f"Unexpected channel {ch}")
        records = tape.path / "channels" / ch
        for stage, record in (("denoised", "denoised"), ("crosstalk_removed", "crosstalk"),
                              ("defluttered_shared", "flutter"), ("retimed", "retime")):
            path = tape.audio(work, stage) / ch / AUDIO[stage].format(ch=ch)
            if path.exists():
                audio = read(records / (record + ".json"))["audio"]
                if stage == "defluttered_shared":
                    audio = audio["deflutter"]
                decoded = stage == "retimed"
                yield path, audio["decoded_float32_sha256" if decoded else "sha256"], decoded
    for name, expected in delivery.items():
        if not re.fullmatch(r"channels[.]tsv|summary[.]md|CH[0-9]{2}/([^/\\]+[.]wav|timed_transcript[.]tsv|transcript_times[.]tsv)", name):
            raise ValueError(f"Unexpected archive member {name}")
        yield final / tape.name / name, expected, False


def identity(path):
    if path.resolve() != path.absolute() or not path.is_file() or path.is_symlink():
        raise ValueError(f"Unsafe cleanup path {path}")
    stat = path.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def unlink_checked(path, before):
    """Give Windows readers time to release a verified WAV. Recheck it on every attempt."""
    delays = iter((.25, .5, 1, 2, 4, 8))
    while True:
        if identity(path) != before:
            raise ValueError(f"Working file changed during cleanup {path}")
        try:
            path.unlink()
            return
        except OSError as exc:
            delay = next(delays, None)
            if getattr(exc, "winerror", None) not in (32, 33) or delay is None:
                raise
            time.sleep(delay)


def reclaim(tape, work, final, delivery, status):
    from quindar_retime import verify_audio

    checked = {}
    candidates = list(cleanup_files(tape, work, final, delivery))
    for index, (path, expected, decoded) in enumerate(candidates):
        status.progress(index, len(candidates), path.name, unit="files")
        if not path.exists():
            continue
        before = identity(path)
        actual = verify_audio(path)["decoded_float32_sha256"] if decoded else digest(path)
        if actual != expected or identity(path) != before:
            raise ValueError(f"Changed working file {path}")
        checked[path] = before
    status.stage("Cleanup")
    reclaimed = 0
    for index, (path, before) in enumerate(checked.items(), 1):
        unlink_checked(path, before)
        if path.parent.name != tape.name:
            remove_empty(path.parent)
        reclaimed += before[2]
        status.publish(done=index, total=len(checked), detail=path.name, unit="files", reclaimed=reclaimed)
    for stage in ("orig_concatenated", *AUDIO, "final"):
        remove_empty(tape.audio(work, stage, final))
    print(f"Reclaimed {len(checked)} verified files ({sum(v[2] for v in checked.values()) / 2**30:.2f} GiB)")


def finalize(tape, work, final, source, root, status, *, keep=False):
    destination = root.resolve() / (tape.base.name + "_30-Track")
    target = Tape(destination / "metadata", tape.name)
    for path in (destination / "final", target.path, target.base / "shared"):
        if path.resolve() != path:
            raise ValueError(f"Redirected archive path {path}")
    marker = journal(tape)
    locations = dict(work=str(work.resolve()), final=str(final.resolve()), archive=str(destination))
    if marker.exists():
        saved = read(marker)
        if saved["locations"] != locations:
            raise ValueError("Cleanup belongs to different working or archive roots")
        receipt = saved["receipt"]
    else:
        status.stage("Archive")
        with stage_receipts(tape, work, "archive", final):
            archive(tape, source, final, root, status)
        receipt = read(target.path / "archive.json")
    status.stage("Verify archive")
    verify_archive(tape, target, destination, receipt, status)
    status.stage("Archive catalog")
    mission_catalog.publish(target, destination / "final", archived=True)
    if keep and os.environ.get('AIRT_MISSION_STAGE') != 'archive':
        return
    # Persist before the first unlink. A retry verifies the same archive again
    # and can continue even if the working delivery is now incomplete.
    data = json.dumps(dict(locations=locations, receipt=receipt), indent=2) + "\n"
    put(marker, data.encode())
    if not keep:
        status.stage("Verify working files")
        reclaim(tape, work, final, receipt["files"], status)
