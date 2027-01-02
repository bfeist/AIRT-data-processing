"""Move held working WAVs between F and D under one machine-wide transfer lock."""

import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
from uuid import uuid4

from _bootstrap import install

install()
from flutter_plan_store import planning_lock
from processing_files import AUDIO
from tape_finalize import identity, journal, unlink_checked
from tape_metadata import ROOT, Tape, digest, encoded, put, read, rows


STORE = Path("D:/30-track-parking")
GIB = 1 << 30
ORIGINAL = "orig_concatenated"


def marker(tape):
    return tape.processing / "parking" / (tape.name + ".json")


def inventory(tape, work):
    """Only registered originals and standard channel outputs. Leave receipts in place."""
    files = {}
    for item in rows(tape.path / "originals.tsv"):
        name = item["archived_wav"]
        if not re.fullmatch(re.escape(tape.name) + r"_[^/\\:]+[.]wav", name):
            raise ValueError(f"Invalid registered WAV {name}")
        key = f"{ORIGINAL}/{name}"
        if key in files:
            raise ValueError(f"Duplicate original {name}")
        files[key] = [int(item["bytes"]), item["sha256"]]
    if not files or journal(tape).exists() or (tape.path / "channels.tsv").exists():
        raise ValueError("Parking requires an undelivered, registered tape")
    for stage, template in AUDIO.items():
        for folder in tape.audio(work, stage).glob("CH[0-9][0-9]"):
            wav = folder / template.format(ch=folder.name)
            if wav.exists():
                files[f"{stage}/{folder.name}/{wav.name}"] = [identity(wav)[2], digest(wav)]
    return files


def checked(root, key):
    parts = key.split("/")
    if not (len(parts) == 2 and parts[0] == ORIGINAL and re.fullmatch(r"[^/\\:]+[.]wav", parts[1])
            or len(parts) == 3 and parts[0] in AUDIO and re.fullmatch(r"CH[0-9]{2}", parts[1])
            and parts[2] == AUDIO[parts[0]].format(ch=parts[1])):
        raise ValueError(f"Unsafe parking member {key}")
    path = root.joinpath(*parts)
    if path.resolve() != path.absolute():
        raise ValueError(f"Redirected parking path {path}")
    return path


def restore_bytes(tape, work, record):
    """Reserve only missing destinations on resume. transfer still checks every hash."""
    needed = 0
    for key, (size, _) in record["files"].items():
        stage, name = key.split("/", 1)
        checked(STORE / tape.name, key)
        path = tape.audio(work, stage) / name
        if not path.is_file():
            needed += size
    return needed


def transfer(tape, work, store, action, reason="", reserve=64 * GIB, *, status=None):
    if action not in ("park", "restore"):
        raise ValueError("Unknown transfer direction")
    if tape.base.name == "Apollo_15":
        raise ValueError("Historical Apollo 15 is protected")
    if not store.parent.is_dir() or not work.is_dir():
        raise ValueError("Parking or working drive unavailable")
    path = marker(tape)
    cold = store / tape.name
    if path.exists():
        record = read(path)
        if record["tape"] != tape.name or record["state"] not in (action, "parked"):
            raise ValueError("Finish the interrupted transfer first")
        if record["state"] == "parked" and action == "park":
            return
    elif action == "park" and not cold.exists():
        # Review messages may include a full path to the mission's evidence.
        # Keep the edition and filename portable in the parking journal.
        reason = reason.replace("\\", "/")
        for root in (tape.processing, tape.base):
            reason = reason.replace(root.as_posix() + "/", "")
        record = dict(tape=tape.name, state=action, reason=reason, files=inventory(tape, work),
                      token=uuid4().hex)
    else:
        raise ValueError("Missing parking record or conflicting parking directory")

    parking = action == "park"
    if not re.fullmatch("[a-f0-9]{32}", record["token"]):
        raise ValueError("Invalid transfer token")
    originals = {f"{ORIGINAL}/{r['archived_wav']}": [int(r["bytes"]), r["sha256"]]
                 for r in rows(tape.path / "originals.tsv")}
    if not originals or originals != {k: v for k, v in record["files"].items() if k.startswith(ORIGINAL + "/")}:
        raise ValueError("Changed original registration")
    pairs = []
    for key, (size, sha) in record["files"].items():
        stage, name = key.split("/", 1)
        remote = checked(cold, key)
        local = tape.audio(work, stage) / name
        if local.resolve() != local.absolute():
            raise ValueError(f"Redirected working path {local}")
        src, dst = (local, remote) if parking else (remote, local)
        if src == dst or not (src.exists() or dst.exists()):
            raise ValueError(f"Missing or overlapping WAV {key}")
        pairs.append((src, dst, size, sha))
    needed = sum(size for _, dst, size, _ in pairs if not dst.exists())
    if not pairs or shutil.disk_usage(store.parent if parking else work).free < needed + reserve:
        raise ValueError(f"Insufficient transfer space including reserve ({needed + reserve} bytes)")
    record["state"] = action
    put(path, encoded(record), replace=True)
    remove = []
    total = sum(size for _, _, size, _ in pairs)
    verified = 0
    for src, dst, size, sha in pairs:
        if status:
            status.progress(verified, total, f"Verifying {dst.parent.name}/{dst.name}", unit="bytes")
        if src.exists():
            stamp = identity(src)
            if stamp[2] != size or (dst.exists() and digest(src) != sha):
                raise ValueError(f"Source mismatch {src}")
            remove.append((src, stamp))
        if not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp = dst.with_name(record["token"] + ".parking-part")
            if tmp.exists():
                identity(tmp)
                tmp.unlink()
            with src.open("rb") as reader, tmp.open("xb") as writer:
                checksum = hashlib.sha256()
                while chunk := reader.read(8 * 1024 * 1024):
                    checksum.update(chunk)
                    writer.write(chunk)
                writer.flush()
                os.fsync(writer.fileno())
            if checksum.hexdigest() != sha:
                tmp.unlink()
                raise ValueError(f"Source mismatch {src}")
            if digest(tmp) != sha:
                tmp.unlink()
                raise ValueError(f"Copy mismatch {tmp}")
            shutil.copystat(src, tmp)
            tmp.rename(dst)
        elif identity(dst)[2] != size or digest(dst) != sha:
            raise ValueError(f"Destination mismatch {dst}")
        verified += size
    if status:
        status.progress(verified, total, "Removing verified source copies", unit="bytes")
    # No source removal until every destination file has passed readback.
    for src, stamp in remove:
        if identity(src) != stamp:
            raise ValueError(f"Changed during transfer {src}")
        unlink_checked(src, stamp)
    if parking:
        put(path, encoded(dict(record, state="parked")), replace=True)
    else:
        folders = {parent for src, *_ in pairs for parent in src.parents if parent.is_relative_to(cold)}
        for folder in sorted(folders, key=lambda p: len(p.parts), reverse=True):
            if folder.exists() and not any(folder.iterdir()):
                folder.rmdir()
        path.unlink()


def main():
    import one_tape

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("park", "restore"))
    parser.add_argument("tape")
    parser.add_argument("--reason", default="")
    args = parser.parse_args()
    tape = Tape(ROOT, args.tape)
    jobs = tape.processing / "jobs"
    from contextlib import ExitStack

    with ExitStack() as stack:
        if os.environ.get("AIRT_MISSION_STAGE") != args.action:
            stack.enter_context(planning_lock(jobs / "mission-queue"))
        for target in (jobs / tape.name, jobs / (tape.name + "-census"), ROOT / "_processing/parking-drive"):
            stack.enter_context(planning_lock(target))
        reserve = int(os.environ.get("AIRT_PARKING_RESERVE", 64 * GIB))
        from pipeline_status import Job

        status = Job(tape.processing, tape.name, args.action)
        with status.monitor(args.action):
            transfer(tape, tape.default_work(one_tape.WORK_ROOT), STORE, args.action, args.reason,
                     reserve=reserve, status=status)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError) as error:
        raise SystemExit(f"HOLD {error}")
