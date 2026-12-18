"""Verified intermediate WAV cache. Never store originals, final files or receipts on D."""
from contextlib import ExitStack
import os
from pathlib import Path
import re
import shutil
import sys

from _bootstrap import install

install()
from flutter_plan_store import planning_lock
from processing_files import AUDIO
from tape_finalize import identity
from tape_metadata import ROOT, Tape, digest, encoded, put, read, rows
from tape_parking import checked

STORE = Path("D:/30-track-scratch")
GENERATIONS = {
    "denoise": ("denoised", "denoised"),
    "crosstalk": ("crosstalk_removed", "crosstalk"),
    "flutter": ("defluttered_shared", "flutter"),
    "retime": ("retimed", "retime"),
}
# Only these inputs leave F before ordinary verified cleanup.
RELEASE = {"crosstalk": "denoise", "retime": "retime"}


def marker(tape, stage):
    return tape.processing / "scratch" / tape.name / (stage + ".json")


def selection(tape, stage, channels):
    generation, receipt = GENERATIONS[stage]
    files = {}
    for ch in channels:
        if type(ch) is not int or not 1 <= ch <= 30:
            raise ValueError("Invalid scratch channel")
        stem = f"CH{ch:02}"
        path = tape.path / "channels" / stem / (receipt + ".json")
        result = read(path)
        if result["status"] != "complete":
            raise ValueError(f"Incomplete receipt {path}")
        audio = result["audio"]
        if stage == "flutter":
            audio = audio["deflutter"]
        name = f"{generation}/{stem}/" + AUDIO[generation].format(ch=stem)
        key = "decoded_float32_sha256" if stage == "retime" else "sha256"
        files[name] = dict(receipt=digest(path), expected=audio[key])
    if not files or len(files) != len(channels):
        raise ValueError("Incomplete or duplicate scratch inventory")
    return files


def saved(tape, stage, channels):
    rec = read(marker(tape, stage))
    expected = selection(tape, stage, channels)
    if (rec["tape"] != tape.name or rec["stage"] != stage or rec["selection"] != expected
            or rec["files"].keys() != expected.keys()):
        raise ValueError(f"Scratch edition changed for {tape.name} {stage}")
    for name, item in rec["files"].items():
        if (not re.fullmatch("[a-f0-9]{64}", item["sha256"]) or item["size"] <= 0
                or stage != "retime" and item["sha256"] != expected[name]["expected"]):
            raise ValueError(f"Invalid scratch manifest for {name}")
    return rec


def local_path(tape, work, key):
    generation, relative = key.split("/", 1)
    path = tape.audio(work, generation) / relative
    if path.resolve() != path.absolute():
        raise ValueError(f"Redirected WAV {path}")
    return path


def inspect(tape, work, info):
    """Read F journals only. A snapshot never authorizes using unverified D bytes."""
    info.update(cached={}, cold=[])
    for stage in GENERATIONS:
        if marker(tape, stage).is_file():
            files = saved(tape, stage, info["channels"])["files"]
            info["cached"][stage] = sum(v["size"] for v in files.values())
            if stage in RELEASE.values() and any(not local_path(tape, work, k).is_file() for k in files):
                info["cold"].append(stage)


def verify(path, item):
    stamp = identity(path)
    if stamp[2] != item["size"] or digest(path) != item["sha256"] or identity(path) != stamp:
        raise ValueError(f"Scratch checksum mismatch at {path}")
    return stamp


def copy_one(src, dst, item):
    before = identity(src)
    if dst.exists():
        verify(src, item)
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_name(dst.name + "." + item["sha256"] + ".part")
        if tmp.exists():
            identity(tmp)
            tmp.unlink()
        with src.open("rb") as reader, tmp.open("xb") as writer:
            shutil.copyfileobj(reader, writer, 8 << 20)
            writer.flush()
            os.fsync(writer.fileno())
        verify(tmp, item)
        shutil.copystat(src, tmp)
        tmp.rename(dst)
        if identity(src) != before:
            raise ValueError(f"Changed during transfer {src}")
        return
    verify(dst, item)


def transfer(tape, work, store, task, reserve, status=None):
    action, stage = task.split("-", 1)
    if (stage not in GENERATIONS or action not in ("save", "fetch")
            or action == "fetch" and stage not in RELEASE.values()
            or tape.base.name == "Apollo_15" or (tape.path / "channels.tsv").exists()):
        raise ValueError("Expected an undelivered intermediate generation")
    channels = sorted(int(re.search(r"_CH(\d+)_", r["archived_wav"])[1])
                      for r in rows(tape.path / "originals.tsv"))
    cold = store / tape.name
    path = marker(tape, stage)
    fetch = action == "fetch"
    if fetch or path.exists():
        rec = saved(tape, stage, channels)
    else:
        selected = selection(tape, stage, channels)
        files = {}
        for index, (name, item) in enumerate(selected.items()):
            if status:
                status.progress(index, len(selected), "Check " + name)
            wav = local_path(tape, work, name)
            stamp = identity(wav)
            sha = item["expected"]
            if stage == "retime":
                from quindar_retime import verify_audio

                if verify_audio(wav)["decoded_float32_sha256"] != sha:
                    raise ValueError(f"Changed retime {wav}")
                sha = digest(wav)
            if identity(wav) != stamp:
                raise ValueError(f"Changed WAV {wav}")
            files[name] = dict(size=stamp[2], sha256=sha, mtime_ns=stamp[3])
        rec = dict(tape=tape.name, stage=stage, selection=selected, files=files)
    pairs = []
    for name, item in rec["files"].items():
        local, remote = local_path(tape, work, name), checked(cold, name)
        pairs.append((remote, local, item) if fetch else (local, remote, item))
    need = sum(item["size"] for _, dst, item in pairs if not dst.exists()) + reserve
    free = shutil.disk_usage(work if fetch else store.parent).free
    if need > free:
        raise ValueError(f"Scratch transfer requires {need} bytes, available {free} bytes")
    if status:
        status.stage("Restore to F" if fetch else "Copy to D and verify")
    for index, (src, dst, item) in enumerate(pairs):
        if status:
            status.progress(index, len(pairs), dst.parent.name)
        fresh = not dst.exists()
        copy_one(src, dst, item)
        if fetch and fresh:
            os.utime(dst, ns=(dst.stat().st_atime_ns, item["mtime_ns"]))
    if fetch:
        return
    if selection(tape, stage, channels) != rec["selection"]:
        raise ValueError("Receipts changed during transfer")
    # Keep 05b on F for all cross-tape comparisons. 03 is needed again for
    # 05 preflight. Channel identification uses timed TSVs, not 07b audio.
    if stage in RELEASE:
        victim = RELEASE[stage]
        prior = rec if victim == stage else saved(tape, victim, channels)
        remove = {}
        if status:
            status.stage("Verify before releasing F copies")
        for index, (name, item) in enumerate(prior["files"].items()):
            if status:
                status.progress(index, len(prior["files"]), name)
            wav = local_path(tape, work, name)
            if wav.exists():
                verify(checked(cold, name), item)
                remove[wav] = verify(wav, item)
        put(path, encoded(rec))
        for wav, stamp in remove.items():
            if identity(wav) != stamp:
                raise ValueError(f"Changed before release {wav}")
            wav.unlink()
    else:
        put(path, encoded(rec))


def main():
    import one_tape
    from pipeline_status import Job

    task, name, reserve = sys.argv[1:]
    if os.environ.get("AIRT_MISSION_STAGE") != task:
        raise ValueError("Scratch transfers require the mission scheduler")
    tape = Tape(ROOT, name)
    with ExitStack() as locks:
        for key in (name, name + "-census"):
            locks.enter_context(planning_lock(tape.processing / "jobs" / key))
        locks.enter_context(planning_lock(tape.processing.parent / "parking-drive"))
        status = Job(tape.processing, name, task)
        with status.monitor(task):
            transfer(tape, tape.default_work(one_tape.WORK_ROOT), STORE, task, int(reserve), status)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as error:
        raise SystemExit(f"HOLD {error}")
