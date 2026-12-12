"""One-time, restartable migration of the Hansen Apollo 7 pilot. Run plan before apply."""
import argparse
from functools import cache
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts/30-track"))
import one_tape
from flutter_plan_store import planning_lock
from processing_files import PATTERNS, sidecars
from tape_metadata import ROOT, Tape, digest, put, read

WORK = Path("F:/Apollo_7_30-Track")
TAPE = Tape(ROOT, "A7_T121")
STATE = TAPE.processing
MIG = ROOT / "_migration"
PLAN = MIG / "Apollo_07-files.json"
BEFORE = MIG / "Apollo_07-audio-before.json"
DEV = Path("F:/30-track-development/Apollo_07/pilot")
PHOTOS = REPO / "MISSION_DATA/7/sources/A7_T121"
OLD = {"catalog", "census", "checkpoints", "deflutter_alignment", "hints", "irig_frame_maps_v2",
       "irig_waveform_v3", "irig-survey", "jobs", "retiming"}
TAPES = ("A7_T119", "A7_T121")


def inventory():
    for folder in sorted(WORK.iterdir()):
        if folder.name == "_to_delete":
            continue
        if folder.name not in OLD | PATTERNS.keys() or folder.is_symlink() or folder.is_junction():
            raise ValueError(f"Unrecognized workspace entry {folder}")
        for file in sorted(folder.rglob("*")):
            if file.is_symlink() or file.is_junction() or not file.resolve().is_relative_to(WORK):
                raise ValueError(f"Unexpected link {file}")
            if file.is_file():
                yield file


@cache
def known_files(stage, tape):
    return set(sidecars(WORK / stage / tape, stage))


def destination(src):
    rel = src.relative_to(WORK)
    stage, *parts = rel.parts
    if stage in PATTERNS:
        if rel.as_posix() == "denoised/.denoise_root.json":
            return STATE / "denoise_marker" / src.name
        if parts[0] not in TAPES or src not in known_files(stage, parts[0]):
            raise ValueError(f"Unknown adjacent file {rel}")
        return STATE / "receipts" / rel
    if stage == "retiming" and parts[0] == "waveform":
        return STATE / stage / parts[0] / parts[1][:20] / parts[2][:20] / Path(*parts[3:])
    if stage == "irig-survey":
        return TAPE.path / "irig/original" / src.name
    if src.suffix == ".lock":
        return STATE / "history" / rel
    if stage == "jobs":
        if src.suffix.lower() == ".heic":
            return PHOTOS / src.name
        if src.suffix in (".py", ".jpg", ".tar", ".npy") or "waveform-placement" in parts:
            return DEV / rel
        if src.name == "status.json" and parts[0] not in TAPES:
            return STATE / "history" / rel
        if src.name != "status.json" and parts[0] != ".planning_locks":
            return STATE / "history" / rel
    if stage == "census":
        return STATE / "history" / rel
    return STATE / rel


def serialize(data):
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode()


def audio_snapshot(files):
    with ThreadPoolExecutor(5) as pool:
        return {p.relative_to(WORK).as_posix(): [p.stat().st_size, p.stat().st_mtime_ns, sha]
                for p, sha in zip(files, pool.map(digest, files))}


def plan():
    files = list(inventory())
    audio = [p for p in files if p.suffix.lower() == ".wav"]
    if not BEFORE.exists():
        put(BEFORE, serialize(audio_snapshot(audio)))
    check_audio(audio, full=False)
    entries = {}
    for src in files:
        if src in audio:
            continue
        dst = destination(src)
        sha = digest(src)
        if dst.exists() and digest(dst) != sha:
            raise ValueError(f"Destination conflict {dst}")
        entries[str(src.relative_to(WORK))] = dict(to=str(dst), size=src.stat().st_size, sha256=sha)
    if len({item["to"] for item in entries.values()}) != len(entries):
        raise ValueError("Ambiguous destinations")
    if entries:
        put(PLAN, serialize(entries))
    print(f"{len(entries)} metadata files to relocate, {len(audio)} WAVs stay in place. Inventory: {PLAN}")


def check_audio(files, full):
    before = read(BEFORE)
    current = {p.relative_to(WORK).as_posix(): [p.stat().st_size, p.stat().st_mtime_ns] for p in files}
    if current != {k: v[:2] for k, v in before.items()}:
        raise ValueError("Audio inventory changed")
    if full and audio_snapshot(files) != before:
        raise ValueError("WAV checksum changed")
    print(f"Verified {len(files)} audio identities" + (" and SHA-256 hashes" if full else ""))


def migrate():
    entries = read(PLAN)
    marker = MIG / "Apollo_07-applied.json"
    files = list(inventory())
    check_audio([p for p in files if p.suffix.lower() == ".wav"], full=False)
    if marker.is_file():
        if read(marker)["plan"] != digest(PLAN):
            raise ValueError("Migration plan changed")
        if any(p.suffix.lower() != ".wav" for p in files):
            raise ValueError("Unexpected metadata in audio workspace after migration")
        print("Already migrated. No changes.")
        return
    targets = []
    for name, item in entries.items():
        src = WORK / name
        dst = Path(item["to"])
        if not src.resolve().is_relative_to(WORK) or src.suffix.lower() == ".wav" or "_to_delete" in src.parts:
            raise ValueError(src)
        if not any(dst.resolve().is_relative_to(base.resolve()) for base in (STATE, TAPE.path, DEV, PHOTOS)):
            raise ValueError(dst)
        if src.exists() and (destination(src) != dst or digest(src) != item["sha256"]):
            raise ValueError(f"Changed source {src}")
        if not dst.exists():
            put(dst, src.read_bytes())
        if digest(dst) != item["sha256"]:
            raise ValueError(f"Destination conflict {dst}")
        targets.append((src, dst, item["sha256"]))
    # All originals remain until every destination has passed verification.
    for src, dst, expected in targets:
        if src.exists():
            if digest(src) != expected or digest(dst) != expected:
                raise ValueError(f"Changed during migration {src}")
            src.unlink()
    for name in OLD:
        folder = WORK / name
        if folder.is_dir():
            for sub in sorted(folder.rglob("*"), key=lambda p: len(p.parts), reverse=True):
                if sub.is_dir():
                    sub.rmdir()
            folder.rmdir()
    put(marker, serialize(dict(plan=digest(PLAN), files=len(entries))))
    print(f"Verified and relocated {len(entries)} files")


def rebind():
    """Rebase only the pilot working plans. Keep both original receipt hashes recoverable."""
    entries = read(PLAN)
    survey = TAPE.path / "irig/original/CH30.json"
    plans = []
    for stage in ("irig_frame_maps_v2", "irig_waveform_v3"):
        relative = Path(stage) / TAPE.name / "plan.json"
        current = STATE / relative
        backup = MIG / "original_plans" / relative
        source = backup if backup.exists() else current
        if digest(source) != entries[str(relative)]["sha256"]:
            raise ValueError(f"Unexpected plan {source}")
        put(backup, source.read_bytes())
        data = read(backup)
        binding = data["sources"][1]
        if digest(survey) != binding["sha256"]:
            raise ValueError("Different survey")
        binding["path"] = str(survey)
        if plans:
            if data["seed_plan_sha256"] != digest(plans[0][1]):
                raise ValueError("Different seed")
            import hashlib
            data["seed_plan_sha256"] = hashlib.sha256(plans[0][2]).hexdigest()
        updated = serialize(data)
        if current.read_bytes() not in (backup.read_bytes(), updated):
            raise ValueError(f"Changed working plan {current}")
        plans.append((current, backup, updated))
    for path, _, updated in plans:
        put(path, updated, replace=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["plan", "apply", "rebind", "verify"])
    action = parser.parse_args().action
    for path in (WORK, ROOT, MIG, STATE, PHOTOS, DEV):
        if path.resolve() != path.absolute():
            raise ValueError(f"Unexpected physical root {path}")
    with ExitStack() as locks:
        for name in TAPES:
            for suffix in ("", "-census"):
                locks.enter_context(planning_lock(STATE / "jobs" / (name + suffix)))
        for root in (WORK, STATE):
            for path in root.glob("jobs/*/status.json"):
                if read(path)["status"] == "running":
                    raise ValueError(f"Active job {path}")
        if action == "plan":
            plan()
        elif action == "apply":
            migrate()
        elif action == "rebind":
            rebind()
        else:
            files = list(inventory())
            if any(p.suffix.lower() != ".wav" for p in files):
                raise ValueError("Unexpected metadata under audio")
            check_audio(files, full=True)


if __name__ == "__main__":
    main()
