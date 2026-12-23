"""Bridge WAV-adjacent files required by the legacy stage APIs.

The durable working copies live in mission metadata. Only materialize known
sidecars inside an existing tape, never treat a missing audio tree as a render.
The final audio tree retains timed text and the channel key.
"""
import os
import re
import shutil
import zipfile
from importlib import import_module
from contextlib import contextmanager
from pathlib import Path
from hashlib import sha256

from tape_metadata import put, shared_write_lock, protect_history, generation_root, rows


STAGES = {
    "orig_concatenated": {"ingest", "align", "denoise", "crosstalk", "flutter", "irig-plan",
                          "irig-render", "irig-scan"},
    ".denoise-staging": {"denoise"},
    "denoised": {"denoise", "crosstalk", "flutter", "irig-render"},
    "crosstalk_removed": {"crosstalk", "flutter", "irig-render"},
    "defluttered_shared": {"flutter", "irig-render", "transcribe", "irig", "timing",
                           "retime", "deliver", "mapping"},
    "retimed": {"retime", "deliver"},
    "final": {"deliver", "archive"},
}
PATTERNS = {
    "orig_concatenated": ("ingest.json", ".timerange-*"),
    ".denoise-staging": ("checkpoint.json", "denoised.json", "cleanup.jsonl", "checkpoint.json.partial",
                         "denoised.json.partial", ".planning_locks/CH[0-9][0-9].lock"),
    "denoised": ("denoised.json", "checkpoint.json", "cleanup.jsonl", "*.before-numba-*.json"),
    "crosstalk_removed": ("crosstalk.json", "evidence.json", "removed_*.npy"),
    "defluttered_shared": ("review.json",),
    "final": ("normalization.json", "source_retime.json", "source_review.json", "source_denoised.json",
              "timed_transcript.json", "transcript_times.json", "markers.csv", ".planning_locks/CH[0-9][0-9].lock"),
    "retimed": ("retime.json", "head_rows.json", "curve.json", "timing_map.npz", "anchors.csv",
                "markers.csv", "candidates.json", "index.html", "timed_transcript.tsv", "timed_transcript.json",
                "transcript_times.tsv", "transcript_times.json", ".planning_locks/CH[0-9][0-9].lock"),
}


def sidecars(folder, stage):
    for pattern in PATTERNS[stage]:
        channel = stage in {".denoise-staging", "denoised", "crosstalk_removed", "defluttered_shared", "retimed", "final"}
        prefix = "CH[0-9][0-9]/" if channel and pattern != "head_rows.json" and not pattern.startswith(".planning_locks/") else ""
        for path in folder.glob(prefix + pattern):
            if path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(folder.resolve()):
                yield path


def save_working(path, target, tape):
    data = path.read_bytes()
    if target.exists() and target.read_bytes() != data:
        old = target.read_bytes()
        put(tape.processing / "previous" / sha256(old).hexdigest(), old)
    put(target, data, replace=True)
    if path.read_bytes() != target.read_bytes():
        raise ValueError(f"Receipt changed during collection {path}")
    path.unlink()


def remove_empty(folder):
    try:
        folder.rmdir()
    except OSError:
        pass


AUDIO = {"denoised": "{ch}.wav", "crosstalk_removed": "crosstalk.wav",
         "defluttered_shared": "deflutter.wav", "retimed": "retimed.wav"}


@contextmanager
def stage_receipts(tape, work, command, final=None):
    stages = [stage for stage, commands in STAGES.items()
              if (command == "restore" and stage not in {"retimed", "final"}) or command in commands]
    roots = []
    completed_setup = False
    try:
        for stage in stages:
            base = generation_root(work, stage, final)
            audio = tape.audio(work, stage, final)
            saved = tape.receipts(stage)
            if not audio.resolve().is_relative_to(base.resolve()) or (not (stage == "final" and final)
                    and not base.resolve().is_relative_to(work.resolve())):
                raise ValueError(f"Unexpected audio path {audio}")
            roots.append((stage, audio, saved))
            for path in sidecars(saved, stage):
                relative = path.relative_to(saved)
                target = audio / relative
                if not target.parent.is_dir() or not target.resolve().is_relative_to(audio.resolve()):
                    continue
                if (relative.parts[0] == ".planning_locks"
                        or (stage == "denoised" and path.name == "checkpoint.json")
                        or ".before-numba-" in path.name or path.suffix == ".npy"):
                    continue
                if stage == "final" and not any(target.parent.glob("*.wav")):
                    continue
                if stage in AUDIO and len(relative.parts) == 2:
                    folder = target.parent
                    if not (folder / AUDIO[stage].format(ch=folder.name)).exists() and not any(folder.iterdir()):
                        remove_empty(folder)
                        continue
                if stage == ".denoise-staging" and (target.exists() or path.name.endswith(".partial")):
                    continue  # the live checkpoint can be newer after a hard stop
                put(target, path.read_bytes())
        completed_setup = True
        yield
    finally:
        for stage, audio, saved in roots:
            for path in list(sidecars(audio, stage)):
                target = saved / path.relative_to(audio)
                if (not completed_setup and stage != ".denoise-staging" and target.exists()
                        and target.read_bytes() != path.read_bytes()):
                    continue
                save_working(path, target, tape)
            for interrupted in audio.glob(".interrupted-*"):
                if interrupted.is_symlink() or not interrupted.resolve().is_relative_to(audio.resolve()):
                    continue
                for path in list(sidecars(interrupted, stage)):
                    save_working(path, saved / path.relative_to(audio), tape)
                    remove_empty(path.parent)
                remove_empty(interrupted)
            remove_empty(audio / ".planning_locks")
            if stage == ".denoise-staging":
                remove_empty(audio)
                remove_empty(audio.parent)


@contextmanager
def denoise_marker(tape, path, data):
    """The frozen writer requires one marker shared by concurrent tape jobs."""
    root_key = sha256(str(path.resolve()).casefold().encode()).hexdigest()[:20]
    owner = tape.processing / "denoise_marker" / root_key
    lease = owner / tape.name
    with shared_write_lock(owner):
        put(owner / path.name, data)
        put(path, data)
        put(lease, b"")
    try:
        yield
    finally:
        with shared_write_lock(owner):
            lease.unlink()
            if not any(owner.glob("*_T*")) and path.read_bytes() == data:
                path.unlink()


def peak_date(wav):
    # libsndfile writes the current UNIX time into the mono FLOAT PEAK chunk.
    with wav.open("rb") as stream:
        header = stream.read(80)
    if header[48:60] == b"PEAK\x10\0\0\0\x01\0\0\0" and header[72:76] == b"data":
        return header[60:64]


def bind_peak_date(tape, channel, wav):
    stamp = peak_date(wav)
    if stamp is not None:
        put(tape.path / f"channels/CH{channel:02d}/{wav.stem}.peak-date", stamp)


def replay_peak_date(tape, channel, name):
    saved = tape.path / f"channels/CH{channel:02d}/{name}.peak-date"
    if not saved.exists():
        return None
    stamp = saved.read_bytes()

    def apply(pending):
        if len(stamp) != 4 or peak_date(pending) is None:
            raise ValueError("Changed WAV header layout")
        # Only touch newly rendered scratch before calculating the file hash.
        with pending.open("r+b") as stream:
            stream.seek(60)
            stream.write(stamp)

    return apply


def overlaps(a, b):
    return a.is_relative_to(b) or b.is_relative_to(a)


def preflight(tape, args, incoming):
    """Validate destinations before acquiring a lock or publishing telemetry."""
    work = args.work.resolve()
    final = generation_root(work, "final", args.final).resolve()
    metadata = tape.base.parent
    roots = [work, metadata]
    if final != work / "final":
        roots.append(final)
    if args.irig_diagnostics:
        roots.append(tape.development_root(args.development_root).resolve())
    if args.stage == "archive" and args.archive_root:
        roots.append(args.archive_root.resolve())
        protect_history(roots[-1] / (tape.base.name + "_30-Track"))
    for i, path in enumerate(roots):
        if any(overlaps(path, other) for other in roots[:i]) or overlaps(path, incoming.resolve()):
            raise ValueError(f"Choose separate working and metadata folders and independent destinations: {path}")
        for source in [args.zip, *args.records]:
            if not source or not source.resolve().is_relative_to(path):
                continue
            # Only the exact read-only Hansen ZIP may share the archive root.
            # Never follow a redirected originals folder into a writable tree.
            stored = path / (tape.base.name + "_30-Track") / "originals" / f"Hansen-Audio-{tape.name}.zip"
            if (args.stage == "archive" and args.archive_root and path == args.archive_root.resolve()
                    and source is args.zip and source.resolve() == stored):
                continue
            raise ValueError(f"Source inside destination {path}")
    for path in [work, final, tape.base, tape.processing, tape.path, *roots[2:]]:
        protect_history(path)
    # The frozen writer and native WAV libraries use ordinary Windows paths.
    # Include channel names and temporary writer directories in the check.
    checks = [tape.processing / "jobs" / (tape.name + "-census") / "tmp12345678/status.json",
              tape.receipts("defluttered_shared") / "CH30/tmp12345678/review.json",
              tape.audio(work, ".denoise-staging") / "CH30/checkpoint.json.partial",
              final / tape.name / "CH30/tmp12345678/normalization.json"]
    if args.irig_diagnostics:
        checks.append(tape.diagnostics(args.development_root) / "CH30_waveform_corrected.wav")
        if tape.diagnostics(args.development_root).absolute() != tape.diagnostics(args.development_root).resolve():
            raise ValueError("Redirected diagnostics directory")
    for path in checks:
        if any(len(part) > 255 for part in path.parts) or (os.name == "nt" and len(str(path)) >= 260):
            raise ValueError(f"{args.stage} path too long for processing: {path}. Choose a shorter root.")
    for path in [tape.base, tape.processing, tape.path, tape.processing / "jobs",
                 *(tape.audio(work, stage, args.final) for stage in STAGES),
                 *(tape.receipts(stage) for stage in STAGES)]:
        if path.resolve() != path.absolute():
            raise ValueError(f"Redirected output {path}")
    estimate_space(tape, args, work, final)


def estimate_space(tape, args, work, final):
    """Budget retained generations plus concurrent scratch on each filesystem."""
    volumes = {}
    stage = args.stage
    full = stage in ("run", "resume")
    mib = 1 << 20

    def reserve(label, root, amount):
        try:
            parent = root
            while not parent.exists() and parent != parent.parent:
                parent = parent.parent
            if not parent.is_dir() or not os.access(parent, os.W_OK):
                raise OSError(f"Unavailable directory {parent}")
            device = parent.stat().st_dev
            if device not in volumes:
                volumes[device] = [shutil.disk_usage(parent).free, 0, []]
        except OSError as exc:
            raise ValueError(f"{label} {root} requires {amount} bytes, available unknown: {exc}") from exc
        budget = volumes[device]
        budget[1] += amount
        budget[2].append(f"{label} {root}")

    original = tape.audio(work, "orig_concatenated")
    metadata = 2 * mib
    # Later stages may run with only the needed generation mounted.
    sizes = {item["archived_wav"]: int(item["bytes"]) for item in rows(tape.path / "originals.tsv")}
    sizes.update({path.name: path.stat().st_size for path in original.glob("*.wav")})
    if not original.exists() and args.zip and (full or stage == "ingest"):
        with zipfile.ZipFile(args.zip) as archive:
            gaps = []
            groups, _ = import_module("01_hansen_zip").inventory(archive, tape.name, gaps)
            silence = {gap["member"]: gap["frames"] * 2 for gap in gaps}
            sizes = {name: sum(i.file_size + silence.get(i.filename, 0) for i in members)
                     for name, members in groups.items()}
        reserve("01 ingest", original, sum(sizes.values()))
    # Hansen PCM16 -> mono float32. Allow for headers and variable-rate ends.
    channels = {}
    for name, size in sizes.items():
        match = re.search(r"_CH([0-9]+)_", name, re.I)
        if match:
            channels[f"CH{int(match[1]):02}"] = size * 21 // 10 + 4096
    largest = max(channels.values(), default=0)
    scratch = 0
    if full or stage == "ingest":
        for source in [*args.records, *([args.zip] if args.zip else [])]:
            with zipfile.ZipFile(source) as archive:
                metadata += sum(i.file_size for i in archive.infolist()
                                if Path(i.filename).suffix.lower() not in (".wav", ".mp3", ".flac", ".zip")
                                and tape.name in i.filename)
    for label, command, generation, receipt in (
        ("03", "denoise", "denoised", "denoised.json"),
        ("04", "crosstalk", "crosstalk_removed", "crosstalk.json"),
        ("05b", "flutter", "defluttered_shared", "review.json"),
        ("07b", "retime", "retimed", "retime.json"),
        ("08", "deliver", "final", "normalization.json"),
    ):
        if not (full or stage == command or (command == "flutter" and stage == "irig-render")):
            continue
        if command in ("retime", "deliver") and args.through:
            continue
        folder = tape.audio(work, generation, final)
        missing = []
        for stem, size in channels.items():
            channel = folder / stem
            wav = (any(channel.glob("*.wav")) if generation == "final" else
                   (channel / AUDIO[generation].format(ch=stem)).is_file())
            if not wav or not ((tape.receipts(generation) / stem / receipt).is_file()
                               or (channel / receipt).is_file()):
                missing.append(size)
        extra = sum(sorted(missing, reverse=True)[:args.workers])
        if command == "deliver":
            reserve("08 scratch", final, extra)
        else:
            scratch = max(scratch, extra)
        reserve(label + " " + command, folder, sum(missing))
        metadata += sum(missing) // 32
    if stage == "archive" and args.archive_root and args.zip:
        from final_storage import working_root

        dest = args.archive_root / (tape.base.name + "_30-Track")
        working = working_root(dest)
        delivery = sum(p.stat().st_size for directory in (final / tape.name, tape.receipts("final"))
                       for p in directory.rglob("*") if p.is_file()
                       and not (dest / "final" / tape.name / p.relative_to(directory)).exists())
        archived = dest / "metadata" / tape.base.name
        records = sum(p.stat().st_size for root in (tape.path, tape.base / "shared")
                      for p in root.rglob("*") if p.is_file() and not (archived / p.relative_to(tape.base)).exists())
        reserve("archive", dest, delivery + records + mib)
        if working:
            reserve("working delivery", working, delivery + mib)
    if args.irig_diagnostics:
        dest = tape.diagnostics(args.development_root)
        reserve("05 diagnostics", dest, 0 if (dest / "diagnostics.json").exists() else largest * 2)
    if full or stage in ("flutter", "irig-render", "irig-plan"):
        rebuild = args.irig_diagnostics or stage == "irig-plan"
        plan = (tape.processing / "irig_waveform_v3" / tape.name if rebuild else tape.path / "flutter")
        if not (plan / "plan.json").exists():
            metadata += largest * 2
    if (full and args.through != "flutter") or stage == "transcribe":
        metadata += sum(size // 16 for stem, size in channels.items()
                        if not (tape.path / "channels" / stem / "transcript.json").exists())
    # Budget temporary materialization of saved receipts on the audio volume.
    command = "restore" if full else stage
    for generation, commands in STAGES.items():
        if not ((full and (generation not in ("retimed", "final") or not args.through)) or command in commands):
            continue
        saved = tape.receipts(generation)
        folder = tape.audio(work, generation, final)
        adjacent = sum(path.stat().st_size for path in sidecars(saved, generation)
                       if path.suffix not in (".npy", ".lock") and not (folder / path.relative_to(saved)).exists())
        if adjacent:
            reserve(f"{stage} receipts", folder, adjacent)
    reserve(stage + " metadata", tape.processing, metadata)
    reserve(stage + " scratch", work, scratch + mib)
    for free, required, locations in volumes.values():
        if required > free:
            raise ValueError(f"{', '.join(locations)} requires {required} bytes, available {free} bytes")
