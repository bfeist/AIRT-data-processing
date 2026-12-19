"""Private, single-channel Genus scratch. Only the coordinator publishes results."""

import hashlib
import io
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from contextlib import ExitStack, contextmanager, redirect_stdout

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "research/benchmarks/denoise_fused_20261114"
slots = 0
compute_permits = None
SCRATCH_RESERVE = 32 << 30  # Shared headroom for concurrent channel jobs.


def worker_files(scripts):
    """Ship the shared adapters and 30-track runtime, independent of SG edits."""
    return [*scripts.glob("*.py"), *(scripts / "30-track").rglob("*.py"), scripts / "layout.json"]


class TransferStream:
    """Count tar bytes without changing buffering or the underlying SSH stream."""

    def __init__(self, stream, path, record):
        self.stream = stream
        self.path = path
        self.record = record
        self.last = time.monotonic()
        self.size = 0

    def count(self, size):
        self.size += size
        now = time.monotonic()
        if now - self.last >= 1:
            self.last = now
            transfer_status(self.path, dict(self.record, bytes=self.size))

    def write(self, data):
        size = self.stream.write(data)
        self.count(size)
        return size

    def read(self, size):
        data = self.stream.read(size)
        self.count(len(data))
        return data


def transfer_status(path, record=None):
    from tape_metadata import put, encoded

    try:
        if record is None:
            path.unlink(missing_ok=True)
        else:
            put(path, encoded(record), replace=True)
    except OSError:
        pass


@contextmanager
def transfer_slot(direction, name, stream=None):
    """Lease a wire slot across stage subprocesses, not during remote compute.

    OS locks survive telemetry failure and are released on process death. The
    JSON is only a display hint, never a condition for admission or recovery.
    """
    root = os.environ.get("AIRT_MISSION_JOBS")
    if not root:
        yield stream
        return
    from flutter_plan_store import planning_lock

    limit = int(os.environ.get("AIRT_GENUS_TRANSFERS", 2))
    if limit < 1:
        raise ValueError("Need a positive Genus transfer limit")
    waiting = Path(root) / "transfers/queue" / f"{os.getpid()}-{threading.get_ident()}.json"
    record = dict(tape=os.environ["AIRT_MISSION_TAPE"], stage=os.environ["AIRT_MISSION_STAGE"],
                  direction=direction, file=Path(name).name, since=time.time(), pid=os.getpid())
    with ExitStack() as stack:
        queued = False
        while True:
            for index in range(limit):
                path = Path(root) / "transfers" / f"{index}.json"
                try:
                    # resolve() on a replaced telemetry file can land in NTFS
                    # $Deleted. Use a stable slot name independent of the JSON.
                    stack.enter_context(planning_lock(path.with_suffix(".slot")))
                except ValueError as exc:
                    if not str(exc).startswith("Another planner"):
                        raise
                else:
                    break
            else:
                if not queued:
                    transfer_status(waiting, record)
                    stack.callback(transfer_status, waiting)
                    queued = True
                time.sleep(0.2)
                continue
            break
        if queued:
            transfer_status(waiting)
        now = time.time()
        record.update(wait_seconds=now - record["since"], since=now, bytes=0)
        transfer_status(path, record)
        stack.callback(transfer_status, path)
        yield TransferStream(stream, path, record) if stream is not None else None


def active_transfers(processing, *, queued=False):
    from mission_store import pid_alive
    from tape_metadata import read

    active = []
    folder = Path(processing) / "jobs/transfers"
    for path in (folder / "queue" if queued else folder).glob("*.json"):
        try:
            record = read(path)
            if pid_alive(record["pid"]):
                active.append(record)
        except (OSError, ValueError, KeyError):
            continue
    return active


@contextmanager
def renew(stream, *, interval=15):
    """Bound remote compute lifetime even if a lost network never delivers EOF."""
    stop = threading.Event()

    def heartbeat():
        while not stop.wait(interval):
            try:
                # SSH may already have exited while a completed result waits
                # for a download slot. A buffered write can leave a failed
                # heartbeat pending and raise EINVAL again on Popen.__exit__.
                # The upload is flushed before renew starts.
                os.write(stream.fileno(), b".")
            except (OSError, ValueError):
                break

    sender = threading.Thread(target=heartbeat, daemon=True)
    sender.start()
    try:
        yield
    finally:
        stop.set()
        sender.join(timeout=1)


def supervised(command, *, gated=False):
    """Use SSH stdin as a lifetime lease on the remote process group.

    SSH sessions without a PTY can leave Python grandchildren running after
    disconnection. Keep stdin open after the tar end markers and kill only
    this session's process group when SSH closes the other end of the pipe
    or the coordinator misses two minutes of renewals.
    """
    watcher = """
import os, select, signal, subprocess, sys, time
def disconnect(*args):
    raise SystemExit('Genus coordinator disconnected')
signal.signal(signal.SIGHUP, disconnect)
signal.signal(signal.SIGTERM, disconnect)
if sys.argv[2:] == ['prefetch']:
    # Stay under the heartbeat lease while waiting for a compute permit.
    while True:
        if not select.select([0], [], [], 120)[0]:
            disconnect()
        data = os.read(0, 65536)
        if not data:
            disconnect()
        if b'!' in data:
            break
p = subprocess.Popen(sys.argv[1], shell=True, stdin=subprocess.DEVNULL, start_new_session=True)
try:
    last = time.monotonic()
    while p.poll() is None:
        if select.select([0], [], [], 1)[0]:
            if not os.read(0, 65536):
                disconnect()
            last = time.monotonic()
        elif time.monotonic() - last > 120:
            disconnect()
finally:
    if p.poll() is None:
        os.killpg(p.pid, signal.SIGKILL)
        p.wait()
sys.exit(p.returncode)
"""
    return shlex.join(["python3", "-c", watcher, command] + (["prefetch"] if gated else []))


def distribute(items, workers, submit, *, processes=False, status=None):
    """Let the next available host take a job, with independent concurrency caps."""
    from concurrent.futures import (
        ThreadPoolExecutor,
        ProcessPoolExecutor,
        wait,
        FIRST_COMPLETED,
    )
    from collections import deque

    from mission_process import Drained, draining

    queue = deque(items)
    pending = {}
    live = bool(os.getenv("AIRT_BATCH_LIMITS"))
    pools = {}
    if live:
        from mission_controls import targets

    with ExitStack() as stack:
        for remote, limit in ((False, workers), (True, slots)):
            if not live and (not limit or not queue):
                continue
            executor = ProcessPoolExecutor if processes else ThreadPoolExecutor
            pools[remote] = stack.enter_context(executor(max_workers=16 if live else limit))
        completed = []
        limits = workers, slots

        def assign():
            nonlocal limits
            if live:
                limits = targets(*limits)
            for remote, pool in pools.items():
                room = limits[remote] - sum(r == remote for _, _, r in pending.values())
                for _ in range(min(room, len(queue))):
                    if draining():
                        return
                    item = queue.pop() if remote else queue.popleft()
                    pending[submit(pool, item, remote)] = (pool, item, remote)

        def report():
            if status:
                status.publish(channel_hosts={f"CH{row['channel']:02}": "Genus" if remote else status.host
                                              for _, row, remote in pending.values()},
                               completed_channels=list(completed))

        assign()
        report()
        while pending:
            ready = wait(pending, timeout=2 if live else None, return_when=FIRST_COMPLETED)[0]
            if not ready:
                assign()
                report()
            for task in ready:
                pool, item, remote = pending.pop(task)
                result = task.result()
                assign()
                if status:
                    completed.append(f"CH{item['channel']:02}")
                    report()
                yield item, result, sum(r for _, _, r in pending.values()), len(pending)
        if queue:
            raise Drained()


def irig_probe(parent, row):
    with run(
        parent,
        "irig",
        {"audio.wav": Path(row["path"])},
        channel=row["channel"],
        rate=row["sample_rate"],
    ) as result:
        return json.loads((result / "irig.json").read_bytes())


def irig_prefix(parent, row, seconds):
    """Send only the first samples of an original WAV. Keep its exact PCM representation."""
    import soundfile as sf

    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        excerpt = Path(tmp) / "prefix.wav"
        with sf.SoundFile(row["path"]) as source:
            if source.channels != 1 or source.samplerate != row["sample_rate"]:
                raise ValueError("Changed original IRIG input")
            dtype = {"PCM_16": "int16", "PCM_24": "int32", "PCM_32": "int32",
                     "FLOAT": "float32", "DOUBLE": "float64"}[source.subtype]
            frames = int(seconds * source.samplerate)
            with sf.SoundFile(excerpt, "w", source.samplerate, 1, subtype=source.subtype) as out:
                while frames:
                    block = source.read(min(frames, 1 << 18), dtype=dtype)
                    if not len(block):
                        raise ValueError("Incomplete original IRIG excerpt")
                    out.write(block)
                    frames -= len(block)
        record = irig_probe(parent, dict(row, path=str(excerpt)))
        if record["sha256"] != sha(excerpt):
            raise ValueError("Changed Genus IRIG excerpt")
        return record


def retime_stream(source, output, *arrays, progress):
    from tape_metadata import read

    import numpy as np

    inputs = {"audio.wav": source, "map.npz": output.parent / "timing_map.npz"}
    with np.load(inputs["map.npz"], allow_pickle=False) as saved:
        for key, value in zip(
            ("input_seconds", "output_seconds", "recorded_speed_ratio"),
            arrays,
            strict=True,
        ):
            if not np.array_equal(saved[key], value):
                raise ValueError("Changed retime map")
    with run(output.parent, "retime", inputs) as folder:
        record = read(folder / "render.json")
        (folder / "audio.wav").rename(output)
        return record


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def send_json(archive, obj):
    data = json.dumps(obj, allow_nan=False).encode()
    item = tarfile.TarInfo("request.json")
    item.size = len(data)
    archive.addfile(item, io.BytesIO(data))


@contextmanager
def run(parent, task, inputs, **args):
    try:
        with transfer(parent, task, inputs, **args) as folder:
            yield folder
    except tarfile.TarError as exc:
        raise ValueError(f"Incomplete Genus {task} transfer") from exc


def start_prefetched(stack, stream):
    """Only release an uploaded channel to Genus while still admitting work."""
    from mission_process import check_drain

    check_drain()
    stack.enter_context(compute_permits)
    check_drain()
    stream.write(b"!")
    stream.flush()


@contextmanager
def transfer(parent, task, inputs, **args):
    from flutter_detection import GENUS

    python = json.loads((EVIDENCE / "execution.json").read_bytes())["identity"][
        "remote_python"
    ]
    cmd = shlex.join(
        [
            GENUS["uv"],
            "run",
            "--no-project",
            "--python",
            python,
            "python",
            "scripts/30-track/genus_jobs.py",
        ]
    )
    gated = task == "denoise" and compute_permits is not None
    script = (
        f"""set -eu
umask 077
mkdir -p ~/.local/share/airt
if [ "$(df -B1 --output=avail ~/.local/share/airt | tail -1)" -lt {SCRATCH_RESERVE} ]; then
    echo 'Genus scratch space low'
    exit 1
fi
d=$(mktemp -d ~/.local/share/airt/job.XXXXXXXXXX)
trap 'rm -rf -- "$d"' EXIT
cd "$d"
echo ready
# Python tarfile pads the stream to whole 10 KiB records. Read those records
# without waiting for EOF, leaving the SSH input open for the watchdog.
tar -B -b 20 -xf -
export AIRT_PORTABLE_TAPE=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
"""
        + supervised(cmd, gated=gated)
    )
    files = {
        name: dict(sha=sha(path), mtime=path.stat().st_mtime_ns)
        for name, path in inputs.items()
    }
    command = [
        "ssh",
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=15",
        "-o",
        "ServerAliveInterval=20",
        GENUS["ssh"],
        script,
    ]
    scripts = ROOT / "scripts"
    code = [
        *worker_files(scripts),
        scripts / json.loads((scripts / "layout.json").read_bytes())["nara_irig.py"],
        scripts / "30-track/03_denoise/runtime/source_manifest.json",
        *(
            EVIDENCE / name
            for name in (
                "execution.json",
                "windows_qualification.json",
                "genus_qualification.json",
            )
        ),
    ]
    parent.mkdir(parents=True, exist_ok=True)
    print("Genus", task, next(iter(inputs.values())), flush=True)
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        folder = Path(tmp) / "received"
        folder.mkdir()
        with subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE
        ) as proc, ExitStack() as lease:
            # Check admission before writing a tar stream to a closed SSH pipe.
            reply = proc.stdout.readline(128)
            if reply == b"Genus scratch space low\n":
                raise RuntimeError("Genus scratch space low")
            if reply != b"ready\n":
                raise RuntimeError(f"Genus {task} failed before upload")
            with (
                transfer_slot("upload", next(iter(inputs.values())), proc.stdin) as wire,
                tarfile.open(fileobj=wire, mode="w|", bufsize=1 << 20) as upload,
            ):
                for path in code:
                    upload.add(path, path.relative_to(ROOT).as_posix())
                send_json(upload, dict(task=task, files=files, args=args))
                for name, path in inputs.items():
                    upload.add(path, "in/" + name)
            proc.stdin.flush()
            lease.enter_context(renew(proc.stdin))
            # Wait for the first result bytes without tying up a transfer slot.
            with ExitStack() as compute:
                if gated:
                    start_prefetched(compute, proc.stdin)
                if not proc.stdout.peek(1):
                    raise RuntimeError(f"Genus {task} returned no output")
            with (
                transfer_slot("download", next(iter(inputs.values())), proc.stdout) as wire,
                tarfile.open(fileobj=wire, mode="r|", bufsize=1 << 20) as download,
            ):
                for member in download:
                    if (
                        not member.isfile()
                        or Path(member.name).name != member.name
                        or ":" in member.name
                    ):
                        raise ValueError("Invalid Genus result name")
                    download.extract(member, folder, filter="data")
                # The tar reader can stop at its first end marker. Drain any
                # remaining padding before waiting for SSH: on Windows the
                # writer can otherwise be blocked by a 4 KiB stdout pipe.
                while padding := proc.stdout.read(65536):
                    if padding.strip(b"\0"):
                        raise ValueError("Unexpected bytes after Genus result archive")
            if proc.wait():
                raise RuntimeError(f"Genus {task} failed")
        receipt = folder / "_hashes.json"
        expected = json.loads(receipt.read_bytes())
        receipt.unlink()
        if not expected or {p.name: sha(p) for p in folder.iterdir()} != expected:
            raise ValueError("Changed Genus transfer")
        yield folder


def compute(task, files, args):
    import numpy as np
    from types import SimpleNamespace
    from tape_metadata import encoded

    src = Path("in").resolve()
    output = Path("result")
    output.mkdir()
    for name, info in files.items():
        p = src / name
        if sha(p) != info["sha"]:
            raise ValueError("Changed Genus input")
        os.utime(p, ns=(info["mtime"],) * 2)
    if task == "irig":
        import nara_irig

        frames, duration = nara_irig.decode_stream(
            src / "audio.wav", None, args["rate"]
        )
        strict = [f.row() for f in frames if f.strict]
        record = dict(
            channel=args["channel"],
            sha256=files["audio.wav"]["sha"],
            decoded_s=duration,
            candidates=len(frames),
            strict=len(strict),
            frames=strict,
            decoder_sha256=sha(Path(nara_irig.__file__)),
        )
        (output / "irig.json").write_bytes(encoded(record))
    elif task == "scan":
        import repeat_scan

        np.save(
            output / "hits.npy", repeat_scan.scan(src / "audio.wav"), allow_pickle=False
        )
    elif task == "rows":
        from irig_rows import block_peaks

        rows = block_peaks(np.load(src / "samples.npy", allow_pickle=False), **args)
        (output / "rows.json").write_bytes(encoded(rows))
    elif task == "denoise":
        import one_tape as runner
        from denoise_archive import MARKER
        from denoise_v2_production import verify_completed

        tape = SimpleNamespace(name=args["name"], processing=Path.cwd())
        row = args["row"]
        row["path"] = str(src / tape.name / Path(args["filename"]).name)
        settings = args["settings"]
        root = Path.cwd() / "ready"
        root.mkdir()
        (root / MARKER).write_bytes(
            encoded(
                dict(cleanup_version="v2", run_id=settings["run_id"], frozen=settings)
            )
        )
        job = runner.denoise_job(row, tape.name, None)
        key = Path(tape.name) / f"CH{row['channel']:02}"
        hint = Path.cwd() / "hints" / key / "cleanup.jsonl"
        if (src / "hint").exists():
            hint.parent.mkdir(parents=True)
            (src / "hint").rename(hint)
        else:
            runner.frequency_hints(row, tape, None)
        job["hints"]["sha256"] = sha(hint)
        runner.qualified_writer(args["backend"], "genus")(
            job,
            settings,
            root,
            Path.cwd() / "work",
            Path.cwd() / "hints",
            runner.LIMITS,
            originals=src,
        )
        verify_completed(root / key, job, settings, full=True)
        for p in (root / key).iterdir():
            if p.is_file():
                p.rename(output / p.name)
        hint.rename(output / "hint")
    elif task == "flutter":
        from shared_render import render_audio

        output.rmdir()
        render_audio(
            args["summary"],
            src / "audio.wav",
            src / "map.npy",
            np.load(src / "map.npy", allow_pickle=False, mmap_mode="r"),
            output,
            args["seconds"],
            print,
            lambda: None,
        )
    elif task == "retime":
        from quindar_retime import render_stream

        with np.load(src / "map.npz", allow_pickle=False) as z:
            record = render_stream(
                src / "audio.wav",
                output / "audio.wav",
                z["input_seconds"],
                z["output_seconds"],
                z["recorded_speed_ratio"],
            )
        (output / "render.json").write_bytes(encoded(record))
    elif task == "deliver":
        import one_tape as runner

        source = src / args["channel"] / "retimed.wav"
        runner._deliver(
            dict(source=source, name=args["name"], clock=args["clock"]), output
        )
        output = output / source.parent.name
    else:
        raise ValueError(task)
    return output


if __name__ == "__main__":
    with redirect_stdout(sys.stderr):
        from _bootstrap import install

        install()
        result = compute(**json.loads(Path("request.json").read_bytes()))
        hashes = {p.name: sha(p) for p in result.iterdir()}
        (result / "_hashes.json").write_text(json.dumps(hashes))
    with tarfile.open(fileobj=sys.stdout.buffer, mode="w|", bufsize=1 << 20) as archive:
        for p in result.iterdir():
            archive.add(p, p.name)
