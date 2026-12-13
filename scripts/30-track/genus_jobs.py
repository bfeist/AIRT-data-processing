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
from contextlib import contextmanager, redirect_stdout

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "research/benchmarks/denoise_fused_20261114"
slots = 0


def distribute(items, workers, submit, *, processes=False):
    """Let the next available host take a job, with independent concurrency caps."""
    from concurrent.futures import (
        ThreadPoolExecutor,
        ProcessPoolExecutor,
        wait,
        FIRST_COMPLETED,
    )
    from contextlib import ExitStack
    from collections import deque

    queue = deque(items)
    pending = {}
    with ExitStack() as stack:
        for remote, limit in ((False, workers), (True, slots)):
            if not limit or not queue:
                continue
            executor = ProcessPoolExecutor if processes else ThreadPoolExecutor
            pool = stack.enter_context(executor(max_workers=limit))
            for _ in range(min(limit, len(queue))):
                item = queue.pop() if remote else queue.popleft()
                pending[submit(pool, item, remote)] = (pool, item, remote)
        while pending:
            for task in wait(pending, return_when=FIRST_COMPLETED)[0]:
                pool, item, remote = pending.pop(task)
                result = task.result()
                if queue:
                    next_item = queue.pop() if remote else queue.popleft()
                    pending[submit(pool, next_item, remote)] = (pool, next_item, remote)
                yield item, result, sum(r for _, _, r in pending.values()), len(pending)


def irig_probe(parent, row):
    with run(
        parent,
        "irig",
        {"audio.wav": Path(row["path"])},
        channel=row["channel"],
        rate=row["sample_rate"],
    ) as result:
        return json.loads((result / "irig.json").read_bytes())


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
    script = (
        """set -eu
umask 077
mkdir -p ~/.local/share/airt
d=$(mktemp -d ~/.local/share/airt/job.XXXXXXXXXX)
trap 'rm -rf -- "$d"' EXIT
cd "$d"
tar xf -
export AIRT_PORTABLE_TAPE=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
"""
        + cmd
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
        *scripts.rglob("*.py"),
        scripts / "layout.json",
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
        ) as proc:
            with (
                proc.stdin,
                tarfile.open(fileobj=proc.stdin, mode="w|", bufsize=1 << 20) as upload,
            ):
                for path in code:
                    upload.add(path, path.relative_to(ROOT).as_posix())
                send_json(upload, dict(task=task, files=files, args=args))
                for name, path in inputs.items():
                    upload.add(path, "in/" + name)
            with tarfile.open(
                fileobj=proc.stdout, mode="r|", bufsize=1 << 20
            ) as download:
                for member in download:
                    if (
                        not member.isfile()
                        or Path(member.name).name != member.name
                        or ":" in member.name
                    ):
                        raise ValueError("Invalid Genus result name")
                    download.extract(member, folder, filter="data")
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
