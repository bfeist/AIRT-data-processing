"""Stage a portable stage-05 survey over SSH, independent of historical SMB mounts."""

import argparse
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tarfile
import tempfile
from concurrent.futures import ProcessPoolExecutor, as_completed

from _bootstrap import install

install()
import flutter_detection as detection
from genus_jobs import SCRATCH_RESERVE, renew, supervised, transfer_slot, worker_files
from flutter_plan_store import planning_lock
from tape_metadata import digest, read, rows, mission


def compute(folder, job):
    config = detection.load_run(folder)
    detection.check_code(config)
    output = folder / job["tape"] / "blocks" / job["block"]
    if not output.exists():
        # The coordinator's Windows timestamps are not transportable. Only use
        # the local copies after checking their complete ingest hashes below.
        detection.compute_block(
            folder, config, job, output, host="genus", staged=str(folder / "staged"),
            mapping=[(config["identity"]["originals"], str(folder / "staged"))],
        )
    record, sha = detection.verify_block(output, job, config)
    return dict(block=job["block"], sha=sha, execution=record["execution"])


def worker(folder, tape, workers):
    mission(tape)
    folder = folder.resolve()
    with planning_lock(folder / tape):
        config = detection.load_run(folder)
        detection.check_code(config)
        request = read(folder / "request.json")
        if request["versions"] != detection.versions():
            raise ValueError("Genus detector environment differs from coordinator")
        record = read(folder / tape / "inventory.json")
        if (record["inventory_sha256"] != request["inventory"] or record["run_id"] != folder.name
                or record["tape"] != tape
                or detection.digest(detection.source_identity(record["inventory"])) != request["inventory"]
                or set(request["sources"]) != {f"CH{r['channel']:02}.wav" for r in record["inventory"]["channels"]}):
            raise ValueError("Genus inventory binding changed")
        for stem, sha in request["sources"].items():
            if digest(folder / "staged" / stem) != sha:
                raise ValueError(f"Genus original differs for {stem}")
        jobs = [detection.block_job(record, block) for block in record["blocks"]
                if block["block"] in request["pending"]]
        print(json.dumps(dict(verified=len(request["sources"]))), flush=True)
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for future in as_completed([pool.submit(compute, folder, job) for job in jobs]):
                print(json.dumps(future.result()), flush=True)


def coordinate(tape, work, status, workers):
    """Only transfer missing input hashes. Verify and publish each result on Windows."""
    original = tape.audio(work, "orig_concatenated")
    folder, config = tape.census(original)
    session = detection.Session(folder, config)
    with planning_lock(session.cluster):
        record = detection.prepare_tape(folder, config, original)
        tape.verify_sources(record["inventory"])
        if record["duplicate_audit"]["distinct"] == 1 and len(record["inventory"]["channels"]) > 1:
            raise ValueError("Duplicate-feed tape needs review")
        pending = {}
        for block in record["blocks"]:
            job = detection.block_job(record, block)
            if session.published(job).exists():
                _, sha = detection.verify_block(session.published(job), job, config)
                if session.ack(job).exists() and read(session.ack(job))["result_sha256"] != sha:
                    raise ValueError("Published Genus block changed")
            else:
                pending[job["block"]] = job
        transferred = bool(pending)
        if transferred:
            transfer(tape, session, record, pending, status, workers)
        status.stage("05 verify census")
        if not (folder / tape.name / "evidence.json").exists():
            detection.finalize_tape(folder, config, record)
        detection.load_census(folder, tape.name)
        if transferred:
            # Keep interrupted uploads for retries. Once verified locally, only
            # the small remote results and provenance need to survive.
            remote = remote_directory(tape, folder)
            inputs = [f"staged/CH{row['channel']:02}.wav" for row in record["inventory"]["channels"]]
            cleanup = shlex.join(["flock", "-n", "census.lock", "rm", "-f", "--", *inputs])
            try:
                subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15",
                                detection.GENUS["ssh"], f"cd {shlex.quote(remote)} && {cleanup}"],
                               check=True, timeout=60)
            except (OSError, subprocess.SubprocessError) as exc:
                print(f"Genus staged input cleanup failed at {remote}: {exc}", flush=True)


def remote_directory(tape, folder):
    return f".local/share/airt/{tape.name}/{folder.name}"


def transfer(tape, session, record, pending, status, workers):
    cfg = detection.GENUS
    folder = session.run_dir
    remote = remote_directory(tape, folder)
    options = ["-o", "ConnectTimeout=15", "-o", "ServerAliveInterval=20"]
    ssh = ["ssh", "-o", "BatchMode=yes", *options, cfg["ssh"]]
    scp = ["scp", "-q", "-B", *options]
    status.stage("05 Genus transfer")
    scripts = Path(__file__).resolve().parents[1]
    files = worker_files(scripts)
    bundle_bytes = sum(path.stat().st_size + 2048 for path in files) + (2 << 20)
    results = sum(row["bytes"] for row in record["inventory"]["channels"]) // 16
    available = shutil.disk_usage(folder).free
    if bundle_bytes + results > available:
        raise ValueError(f"05 Genus transfer {folder} requires {bundle_bytes + results} bytes, available {available} bytes")
    sources = {r["archived_wav"]: r["sha256"] for r in rows(tape.path / "originals.tsv")}
    paths = {f"CH{row['channel']:02}.wav": Path(row["path"]) for row in record["inventory"]["channels"]}
    hashes = {stem: sources[path.name] for stem, path in paths.items()}
    probe = subprocess.check_output(ssh + [
        f"mkdir -p {remote}/staged {remote}/repo {remote}/{tape.name} && cd {remote}/staged && "
        "df -B1 --output=avail . | tail -1 && find . -maxdepth 1 -type f -name 'CH??.wav' -exec sha256sum {} +"
    ], text=True)
    available, *listing = probe.splitlines()
    existing = {Path(name).name: sha for sha, name in (line.split() for line in listing)}
    uploads = [path.stat().st_size for stem, path in paths.items() if existing.get(stem) != hashes[stem]]
    # Retain staged inputs and allow for the tar, extracted scripts and results.
    required = sum(uploads) + 2 * bundle_bytes + results + SCRATCH_RESERVE
    if required > int(available):
        raise ValueError(f"Genus scratch space low at {remote}, need {required} bytes including reserve, "
                         f"available {available.strip()} bytes")
    target = cfg["ssh"] + ":" + remote
    for i, (stem, path) in enumerate(paths.items()):
        status.progress(i, len(paths), stem)
        if existing.get(stem) != hashes[stem]:
            with transfer_slot("upload", path):
                subprocess.run(scp + [str(path), target + "/staged/" + stem + ".partial"], check=True)
                subprocess.run(ssh + [f"cd {remote} && flock -n census.lock mv staged/{stem}.partial staged/{stem}"],
                               check=True)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        request = Path(tmp) / "request.json"
        request.write_bytes(json.dumps(dict(versions=detection.versions(), sources=hashes,
            pending=list(pending), inventory=record["inventory_sha256"])).encode())
        bundle = Path(tmp) / "worker.tar"
        with tarfile.open(bundle, "w") as archive:
            for path in files:
                archive.add(path, arcname="repo/scripts/" + path.relative_to(scripts).as_posix())
            for path in (folder / "config.json", folder / tape.name / "inventory.json"):
                archive.add(path, arcname=path.relative_to(folder).as_posix())
            archive.add(request, arcname=request.name)
        with transfer_slot("upload", bundle):
            subprocess.run(scp + [str(bundle), target + "/worker.tar.partial"], check=True)
    command = shlex.join([cfg["uv"], "run", "--no-project", "--python", cfg["python"], "python",
                          "-u", "repo/scripts/30-track/genus_census.py", tape.name, str(workers)])
    env = "AIRT_PORTABLE_TAPE=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1"
    total = len(pending)
    # Lock extraction as well as computation. A retry must never overwrite
    # the code or request of a previous worker still unwinding on Genus.
    script = f"mv worker.tar.partial worker.tar && tar -xf worker.tar && exec env {env} {command}"
    lease = supervised("exec flock -n census.lock sh -c " + shlex.quote(script))
    with subprocess.Popen(ssh + [f"cd {remote} && exec {lease}"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as proc, renew(proc.stdin):
        for line in proc.stdout:
            result = json.loads(line)
            if "verified" in result:
                status.stage("05 Genus census")
            else:
                block = result["block"]
                job = pending.pop(block)
                inbox = session.inbox(job)
                if not inbox.exists():
                    inbox.parent.mkdir(parents=True, exist_ok=True)
                    with tempfile.TemporaryDirectory(dir=inbox.parent) as tmp:
                        staged = Path(tmp) / block
                        staged.mkdir()
                        with transfer_slot("download", block):
                            subprocess.run(scp + [f"{target}/{tape.name}/blocks/{block}/*", str(staged)], check=True)
                        if detection.verify_block(staged, job, session.config)[1] != result["sha"]:
                            raise ValueError("Genus block transfer changed")
                        staged.rename(inbox)
                elif detection.verify_block(inbox, job, session.config)[1] != result["sha"]:
                    raise ValueError(f"Conflicting Genus inbox {inbox}")
                detection.publish(session, job)
            status.publish(done=total-len(pending), total=total, unit="blocks",
                           hosts={"Genus": dict(active=min(workers, len(pending)), limit=workers)})
        if proc.wait() or pending:
            raise ValueError("Incomplete Genus survey. Resume after checking the SSH log.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("tape")
    parser.add_argument("workers", type=int, choices=range(1, 17))
    args = parser.parse_args()
    worker(Path.cwd(), args.tape, args.workers)
