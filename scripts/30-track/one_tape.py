"""Run a selected tape locally. Resume by repeating the same command and inputs.

Standard run and resume archive and reclaim verified audio after delivery.
Use --local-only to retain the local delivery for review. Use mapping
alone to identify from existing timed transcripts without rendering audio.
Automatic identification requires a qualified catalog track sheet.
Catalog refreshes the mission workbook and summaries from completed delivery records.
"""

import argparse
import zipfile
import subprocess
import json
import tempfile
import os
import multiprocessing
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
from contextlib import nullcontext
from importlib import import_module
from pathlib import Path

from _bootstrap import install

install()
import genus_jobs
from mission_process import DRAINED, Drained, check_drain, draining
from pipeline_status import Job
from processing_files import bind_peak_date, replay_peak_date
from tape_metadata import ROOT, Tape, digest, encoded, generation_root, protect_history, put, read, rows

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


_publication = nullcontext()
_cpu = nullcontext()


def _init_worker(lock, cpu, permits=None):
    genus_jobs.compute_permits = permits
    global _publication, _cpu
    _publication = lock
    _cpu = cpu


def _channel(function, row, context, remote):
    # Genus helpers transfer and validate files here. When their task needs
    # local DSP (especially repeat validation), it must share the same permits.
    if remote:
        return function(row, *context, remote=True)
    with _cpu:
        return function(row, *context)


def worker_grant(path, current, maximum):
    try:
        target = read(Path(path))
    except (OSError, ValueError):
        return current
    return target if type(target) is int and current < target <= maximum else current


def channels(function, context, rows, status, workers):
    """Run independent channel work with bounded dispatch and one metadata writer."""
    rows = list(rows)
    extra = genus_jobs.slots
    ctx = multiprocessing.get_context("spawn")
    pending = {}
    baseline = 0
    grant = os.getenv("AIRT_GENUS_GRANT") if function is _denoise else None
    local_grant = os.getenv("AIRT_LOCAL_GRANT") if function is _denoise else None
    local_max = int(os.environ["AIRT_LOCAL_LIMIT"]) if local_grant else workers
    maximum = int(os.environ["AIRT_GENUS_LIMIT"]) if grant else extra
    live = bool(os.getenv("AIRT_BATCH_LIMITS"))
    if live:
        from mission_controls import targets
        local_max = maximum = 16
        if function is _denoise:
            workers, extra = targets(workers, extra, allow_idle=True)
    eligible = set()
    if function is _denoise:
        tape, work = context[:2]
        for row in rows:
            stem = f"CH{row['channel']:02}"
            if (tape.audio(work, "denoised") / stem / "denoised.json").exists():
                baseline += 1
            else:
                path = tape.audio(work, ".denoise-staging") / stem / "checkpoint.json"
                if not path.parent.exists() and not (tape.audio(work, "denoised") / stem).exists():
                    eligible.add(row["channel"])
                if path.exists():
                    baseline += read(path)["cursor"] / row["frames"]
    from collections import deque
    from contextlib import ExitStack
    if grant or live and function is _denoise:
        rows.sort(key=lambda row: row["channel"] in eligible)
    queue = deque(rows)
    if local_max == 1 and not maximum:
        if status:
            rows = status.track(rows, lambda row: f"CH{row['channel']:02}",
                                denoise=function is _denoise, baseline=baseline)
        for row in rows:
            check_drain()
            function(row, *context)
        return
    with ExitStack() as stack:
        lock = ctx.Lock()
        cpu = ctx.Semaphore(workers) if local_grant or live else ctx.BoundedSemaphore(workers)
        permits_local = workers
        pools = {}
        permits = ctx.Semaphore(extra) if grant else None
        for host, limit in ((status.host if status else "local", local_max), ("Genus", maximum + bool(grant))):
            if limit:
                pool = stack.enter_context(ProcessPoolExecutor(max_workers=limit, mp_context=ctx,
                             initializer=_init_worker, initargs=(lock, cpu, permits)))
                pools[host] = (pool,limit)
        done = 0
        completed = []
        owners = {}
        while done < len(rows):
            if live and not draining():
                workers, extra = targets(workers, extra, allow_idle=function is _denoise)
                while permits_local > workers and cpu.acquire(False):
                    permits_local -= 1
                while permits_local < workers:
                    cpu.release()
                    permits_local += 1
            hosts = {}
            for host,(pool,limit) in pools.items():
                active = list(owners.values()).count(host)
                remote = host == "Genus"
                if not remote:
                    limit = workers
                if remote and (grant or live):
                    limit = extra
                # One additional upload can wait for a compute permit on Genus.
                depth = limit + int(bool(remote and grant and limit))
                while queue and active < depth and not draining():
                    if remote and (grant or live and function is _denoise) and queue[-1]["channel"] not in eligible:
                        break
                    row = queue.pop() if remote else queue.popleft()
                    task = pool.submit(_channel, function, row, context, remote)
                    owners[task] = host
                    pending[task] = row
                    active += 1
                hosts[host] = dict(active=active if live else min(active, limit), limit=limit)
            if not pending and (not live or function is not _denoise or draining()):
                if status:
                    status.publish(done=done, completed_channels=completed)
                check_drain()
                raise RuntimeError("No worker available for pending channels")
            available = sum(row["channel"] in eligible for row in queue) if not draining() else 0
            if status:
                status.publish(done=done, total=len(rows),
                               hosts=hosts,
                               # Include every undispatched row, even local-only
                               # recoveries that are invisible to remote_queue.
                               genus_bound=available + sum(h == "Genus" for h in owners.values()),
                               local_bound=len(queue) + sum(h != "Genus" for h in owners.values()),
                               **(dict(remote_queue=available, remote_limit=extra) if grant else {}),
                               baseline=baseline,
                               channel_hosts={f"CH{r['channel']:02}": owners[t] for t, r in pending.items()},
                               completed_channels=list(completed),
                               assigned={f"CH{r['channel']:02}": r["frames"] for r in pending.values() if function is _denoise},
                               detail=" ".join(f"{r['channel']:02}" for r in pending.values()))
            if not pending:
                # Only local recovery rows remain, or live limits are draining.
                time.sleep(1)
                continue
            while True:
                growing = grant and available and extra < maximum
                local_growth = local_grant and queue and workers < local_max
                ready, _ = wait(pending, timeout=2 if live or growing or local_growth else None, return_when=FIRST_COMPLETED)
                if live:
                    break
                if local_growth and not draining():
                    target = worker_grant(local_grant, workers, local_max)
                    if target > workers:
                        for _ in range(target - workers):
                            cpu.release()
                        workers = target
                        break
                if growing and not draining():
                    target = worker_grant(grant, extra, maximum)
                    if target > extra:
                        for _ in range(target - extra):
                            permits.release()
                        extra = target
                        break
                if ready:
                    break
            for future in ready:
                try:
                    future.result()
                except Drained:
                    # A prefetched Genus upload never started computation.
                    del owners[future], pending[future]
                    continue
                completed.append(f"CH{pending[future]['channel']:02}")
                del owners[future], pending[future]
                done += 1
        if status:
            status.publish(done=done, total=len(rows), hosts={}, assigned={}, detail="verified",
                           completed_channels=completed, channel_hosts={})


def retry_publication(write, path, value):
    """Retry only the final Windows rename while the channel lock is held."""
    try:
        return write(path, value)
    except OSError as error:
        pending = path.with_suffix(path.suffix + ".partial")
        if (os.name != "nt" or path.name not in ("checkpoint.json", "denoised.json")
                or getattr(error, "winerror", None) not in (5, 32, 33)
                or error.filename != str(pending) or error.filename2 != str(path)):
            raise
    for attempt in range(7):
        time.sleep(.025 * 2**attempt)
        try:
            pending.replace(path)
            return
        except OSError as error:
            if attempt == 6 or getattr(error, "winerror", None) not in (5, 32, 33):
                raise


def protect_publication(writer):
    # Each local worker runs one channel at a time. The reference module is
    # reused, whereas private_writer loads a new isolated module per channel.
    if os.name == "nt" and not getattr(writer, "_retry_publication", False):
        original = writer.atomic_json
        writer.atomic_json = lambda path, value: retry_publication(original, path, value)
        writer._retry_publication = True


def qualified_writer(backend, machine="windows"):
    """Bind the archived fused implementation without opening a historical cluster job."""
    import denoise_v2_production as production

    if backend == "reference":
        protect_publication(production)
        return production.write_channel
    import denoise_v2_accelerated as adapter

    runtime = Path(__file__).parent / "03_denoise/runtime"
    evidence = Path(__file__).resolve().parents[2] / "research/benchmarks/denoise_fused_20261114"
    execution = read(evidence / "execution.json")
    identity = execution["identity"]
    execution_id = "numba-" + adapter.cluster.digest_json(identity)[:24]
    if (adapter.cluster.digest_json(execution) != "69830d37738be21657aa496cdc0eaf9d9cd9d74dfa11a001414dc89e641ce805"
            or adapter.environment() != identity["environments"][machine]
            or backend != "numba"):
        raise ValueError("Denoise backend differs from the qualified execution")
    for host, sha in identity["qualification_sha256"].items():
        report = evidence / f"{host}_qualification.json"
        if digest(report) != sha or not read(report)["passed"]:
            raise ValueError(f"Invalid denoise qualification {report}")
    manifest = runtime / "source_manifest.json"
    if digest(manifest) != "218908857b0760c5c890edb29d039518218744ace5d4577f78c47d47ca443ef3":
        raise ValueError("Changed denoise source manifest")
    for name, sha in (read(manifest) | identity["implementation_sha256"]).items():
        if digest(runtime / name) != sha:
            raise ValueError(f"Changed denoise source {name}")
    callback = adapter.private_writer(execution_id, execution, backend)
    if os.name == "nt":
        protect_publication(sys.modules["_apollo15_accelerated_writer"])
    return callback


def denoise(tape, work, inv, job_status=None, workers=1, backend="reference"):
    from denoise_archive import ALL_NUMBERED, CHANNEL_WAV, MARKER
    from denoise_v2 import ALGORITHM, configuration
    from denoise_v2_gain import configuration as gain

    root = generation_root(work, "denoised")
    settings = {
        "run_id": "production-v2",
        "algorithm": ALGORITHM,
        "channel_policy": ALL_NUMBERED,
        "settings": configuration(),
        "normalization": gain(),
        "audio_naming": CHANNEL_WAV,
    }
    from processing_files import denoise_marker

    marker = encoded({"cleanup_version": "v2", "run_id": settings["run_id"], "frozen": settings})
    with denoise_marker(tape, root / MARKER, marker):
        channels(_denoise, (tape, work, settings, Path(inv["input"]).parent, backend),
                 inv["channels"], job_status, workers)


def frequency_hints(row, tape, work):
    from channel_review import cleanup_results

    hint = tape.processing / "hints" / tape.name / f"CH{row['channel']:02d}" / "cleanup.jsonl"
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
    return hint, source_hash


def denoise_job(row,name,hint_sha):
    return {
        "tape": name,
        "channel": row["channel"],
        "source": row,
        "action": "denoise_v2",
        "source_frame_interval": [0, row["frames"]],
        "hints": {"available": True, "sha256": hint_sha},
    }


def _denoise(row, tape, work, settings, originals, backend, remote=False):
    from denoise_v2_production import verify_completed

    root = generation_root(work, "denoised")
    hints = tape.processing / "hints"
    ch = row["channel"]
    key = Path(tape.name) / f"CH{ch:02d}"
    if remote and not (root/key).exists() and not (generation_root(work,".denoise-staging")/key).exists():
        from denoise_archive import denoised_audio_path
        from denoise_v2_production import validate_source
        source, _ = validate_source(denoise_job(row,tape.name,None), originals)
        hint = hints/key/"cleanup.jsonl"
        source_hash = digest(source)
        put(hint.with_suffix(".source"), (source_hash + "\n").encode())
        inputs = {f"{tape.name}/{source.name}": source}
        if hint.exists():
            inputs["hint"] = hint
        with genus_jobs.run(root,"denoise",inputs,name=tape.name,row=row,filename=source.name,
                            settings=settings,backend=backend) as folder:
            put(hint, (folder/"hint").read_bytes())
            (folder/"hint").unlink()
            job = denoise_job(row,tape.name,digest(hint))
            record = read(folder/"denoised.json")
            for item in (record["source"],record["signature"]["source"]):
                if not item["path"].endswith("/in/"+tape.name+"/"+source.name):
                    raise ValueError("Wrong Genus source")
                item["path"] = row["path"]
            record["hint_provenance"]["relative_path"] = str(key/"cleanup.jsonl")
            record["audio"]["mtime_ns"] = denoised_audio_path(folder,record).stat().st_mtime_ns
            put(folder/"denoised.json",json.dumps(record,indent=2,allow_nan=False).encode(),replace=True)
            result = verify_completed(folder,job,settings,full=True)
            (root/key).parent.mkdir(parents=True,exist_ok=True)
            folder.rename(root/key)
        with _publication:
            tape.channel(ch, "denoised", dict(result,original_sha256=source_hash))
        return
    if remote:
        # A checkpoint must resume locally, even when the remote queue found it.
        with _cpu:
            return _denoise(row, tape, work, settings, originals, backend)
    hint, source_hash = frequency_hints(row, tape, work)
    job = denoise_job(row,tape.name,digest(hint))
    write_channel = qualified_writer(backend)
    write_channel(
        job,
        settings,
        root,
        generation_root(work, ".denoise-staging"),
        hints,
        LIMITS,
        resume=True,
        originals=originals,
    )
    result = verify_completed(root / key, job, settings, full=True)
    with _publication:
        tape.channel(ch, "denoised", dict(result, original_sha256=source_hash))


def crosstalk(tape, work, inv, aligned, job_status=None, workers=1):
    from crosstalk_stage import denoised_source
    from shared_tape import bound

    roots = generation_root(work, "denoised")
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
    channels(_cross, (tape, work, inv, spec, paths, entries, hashes), inv["channels"], job_status, workers)


def _cross(row, tape, work, inv, spec, paths, entries, hashes, remote=False):
    import numpy as np
    from crosstalk_stage import prepared_crosstalk, render_channel, tape_key
    from repeat_catalog import direction_for, selected_reviews, write_catalog
    from repeat_scan import scan
    from repeat_validate import validate

    ch = row["channel"]
    source = paths[ch]
    roots = generation_root(work, "denoised")
    shifts, alignment = spec["clock_shift_frames"], spec["alignment"]
    stem = f"CH{ch:02d}"
    output = tape.audio(work, "crosstalk_removed") / stem
    catalog = tape.processing / "catalog" / tape.name / stem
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
        with tempfile.TemporaryDirectory(dir=tape.processing) as tmp:
            file = Path(tmp) / "hits.npy"
            if remote:
                from repeat_scan import DTYPE
                with genus_jobs.run(Path(tmp),"scan",{"audio.wav":source}) as result:
                    hits = np.load(result/"hits.npy",allow_pickle=False)
                    if hits.dtype != DTYPE or hits.ndim != 1 or digest(source) != hashes[str(ch)]:
                        raise ValueError("Changed Genus repeat scan")
                    np.save(file,hits,allow_pickle=False)
            else:
                np.save(file, scan(source), allow_pickle=False)
            with (_cpu if remote else nullcontext()):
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
        with _publication, tape.update():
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
        with (_cpu if remote else nullcontext()):
            render_channel(inv, ch, roots, output, catalog,
                           prepare_header=replay_peak_date(tape, ch, "crosstalk"))
    path, record = prepared_crosstalk(entries[ch]["row"], output, catalog=catalog)
    if digest(path) != record["audio"]["sha256"] or record["direction"] != (chosen or {}).get("remove"):
        raise ValueError("Inconsistent stage 04 output")
    with _publication:
        tape.channel(ch, "crosstalk", record)
        bind_peak_date(tape, ch, path)


def flutter(tape, work, aligned, qualification, job_status=None, workers=1):
    from shared_tape import build_tape_plan

    if not (tape.path / "flutter").exists():
        if not qualification:
            raise ValueError("Need the stage 05 qualified census for this tape")
        plan = tape.processing / "deflutter_maps" / tape.name
        recover(plan, "plan.json")
        if not (plan / "plan.json").exists():
            build_tape_plan(None, None, plan, qualification_root=qualification, inventory=aligned)
        tape.publish_flutter(plan)
    loaded = tape.flutter(aligned)
    if job_status:
        job_status.stage("05b render")
    if loaded[1].get("qualification_method") in ("irig-b-waveform-v3", "irig-tone-v1"):
        # Native kernels release the GIL. Share the checked, read-only map and
        # serialize just the portable metadata commits on this thread.
        def submit(pool, row, remote):
            return pool.submit(_render, row, tape, work, aligned, loaded, remote)

        items = aligned["channels"]
        tasks = genus_jobs.distribute(items, workers, submit, status=job_status)
        for done, (_, record, active, pending) in enumerate(tasks, 1):
            tape.channel(record["channel"], "flutter", record)
            bind_peak_date(tape, record["channel"], tape.audio(work, "defluttered_shared")
                           / f"CH{record['channel']:02d}/deflutter.wav")
            if job_status:
                job_status.publish(done=done, total=len(items), detail=f"CH{record['channel']:02} verified",
                                   hosts=host_counts(job_status,workers,active,pending))
        return
    channels(_render, (tape, work, aligned, loaded if workers == 1 else None), aligned["channels"], job_status, workers)


def host_counts(status,workers,active,pending):
    remote = genus_jobs.slots
    if os.getenv("AIRT_BATCH_LIMITS"):
        from mission_controls import targets
        workers, remote = targets(workers, remote)
    hosts = {status.host: dict(active=pending-active,limit=workers)}
    if remote or active:
        hosts["Genus"] = dict(active=active,limit=remote)
    return hosts


def _render(row, tape, work, aligned, loaded, remote=False):
    from shared_render import render_shared_channel

    if loaded is None:
        loaded = tape.flutter(aligned)
    ch = row["channel"]
    key = Path(tape.name) / f"CH{ch:02d}"
    source = tape.audio(work, "crosstalk_removed") / key.name
    output = tape.audio(work, "defluttered_shared") / key.name
    recover(output, "review.json")
    waveform = loaded[1].get("qualification_method") in ("irig-b-waveform-v3", "irig-tone-v1")
    fresh = not output.exists()
    if fresh and remote:
        from shared_tape import verify_bindings
        summary = render_shared_channel(loaded[0],ch,source,output,loaded_plan=loaded,dry_run=True,
                                        catalog=tape.processing/"catalog"/key)
        inputs = {"audio.wav":source/"crosstalk.wav","map.npy":Path(summary["shared_map"])}
        with genus_jobs.run(output.parent,"flutter",inputs,summary=summary,seconds=30 if waveform else 5) as folder:
            record = read(folder/"review.json")
            verify_bindings(summary["input_bindings"])
            audio = folder/"deflutter.wav"
            if (record.get("status") != "complete" or any(record.get(k)!=v for k,v in summary.items() if k!="status")
                    or digest(audio)!=record["audio"]["deflutter"]["sha256"]
                    or digest(inputs["map.npy"])!=summary["map_sha256"]
                    or digest(inputs["audio.wav"])!=summary["source_audio_sha256"]):
                raise ValueError("Changed Genus flutter render")
            prepare = replay_peak_date(tape,ch,"deflutter")
            if prepare:
                prepare(audio)
                sha = digest(audio)
                record["audio"]["deflutter"]["sha256"] = record["files"]["deflutter.wav"]["sha256"] = sha
                put(folder/"review.json",json.dumps(record,indent=2,allow_nan=False).encode(),replace=True)
            folder.rename(output)
    elif fresh:
        render_shared_channel(loaded[0], ch, source, output, loaded_plan=loaded,
                              block_seconds=30 if waveform else 5, catalog=tape.processing / "catalog" / key,
                              prepare_header=replay_peak_date(tape, ch, "deflutter"))
    record = read(output / "review.json")
    if (
        record["source"] != row
        or record["map_sha256"] != loaded[1]["map"]["sha256"]
        or record["status"] != "complete"
        or not record["crosstalk_removed"]
        or ((not fresh or not waveform) and record["source_audio_sha256"] != digest(source / "crosstalk.wav"))
        or ((not fresh or not waveform) and record["audio"]["deflutter"]["sha256"] != digest(output / "deflutter.wav"))
    ):
        raise ValueError("Changed flutter inputs or render")
    if waveform:
        from irig_samples import interval
        first, stop = interval(loaded[2], loaded[1]["map"], row)
        if (record.get("samples_sha256") != loaded[1]["samples_sha256"]
                or record.get("irig_first_tick") != first or record["frames"] != stop-first
                or record["start_seconds"] != first/row["sample_rate"]
                or record.get("irig_frame_anchored") != (loaded[1]["qualification_method"] == "irig-b-waveform-v3")
                or record["plan_sha256"] != digest(loaded[0])):
            raise ValueError("Waveform renderer differs from selected edition")
        return record
    with _publication:
        tape.channel(ch, "flutter", record)
        bind_peak_date(tape, ch, output / "deflutter.wav")


def qualify(tape, work, original, job_status=None, workers=1, *, aligned=None):
    import flutter_analysis as analysis
    import flutter_detection as detection
    import flutter_followup as followup
    import flutter_qualification as qualification

    folder, config = tape.census(original)
    result = detection.coordinate(
        detection.Session(folder, config), [original], local_workers=workers, genus_workers=0, tape_limit=1,
        on_status=job_status.census if job_status else None,
    )
    if result:
        raise ValueError("Census unfinished")
    if job_status:
        job_status.stage("05 assessment")
    bundle = analysis.assess(folder, root=tape.processing / "analysis", originals=original.parent, progress=print)
    analysis_dir = bundle["dir"]

    def followup_progress(message):
        print(message, flush=True)
        if not job_status:
            return
        if message.startswith("Follow-up:"):
            parts = message.split()
            total, pending = int(parts[1]), int(parts[4])
            done = total - pending
            job_status.stage("05 follow-up")
            job_status.publish(baseline=done)
        else:
            done, total = map(int, message.split()[0].split("/"))
        job_status.publish(done=done, total=total, unit="regions",
                           hosts={job_status.host: dict(active=min(workers, total-done), limit=workers)})

    if (
        not (analysis_dir / "qualification/summary.json").exists()
        and not followup.run_followup(analysis_dir, workers=min(workers, 6), progress=followup_progress)["complete"]
    ):
        raise ValueError("Flutter follow-up unfinished")
    if job_status:
        job_status.stage("05 qualification")
    qualification.qualify(analysis_dir, progress=print)
    report = qualification.validate(analysis_dir)
    # The archive's train/validation split cannot require an entire validation
    # mission for a single tape. Retain its actual held-out measurements.
    with tape.update():
        put(tape.path / "flutter-validation.json", encoded(report))
    if not report["qualification_complete"]:
        raise ValueError("Incomplete flutter qualification")
    failed = []
    for partition in report["partitions"].values():
        checks = partition["checks"]
        if not checks["no_leaks"] or checks["enough_events"] and not partition["passed"]:
            failed.append({key for key, passed in checks.items() if not passed})
    if failed:
        if aligned is None or failed != [{"degradation"}]:
            raise ValueError(f"Flutter validation requires review: {failed}")
        import flutter_burst_validation

        if job_status:
            job_status.stage("05 verify original check-tone durations")
        confirmation = flutter_burst_validation.validate(
            analysis_dir, report, aligned, tape.path / "originals.tsv")
        with tape.update():
            put(tape.path / "flutter-burst-validation.json", encoded(confirmation))
        if not confirmation["passed"]:
            raise ValueError("Flutter validation requires review after check-tone confirmation")
    return analysis_dir


def post_channels(tape, work):
    import re

    expected = {int(re.search(r"_CH(\d+)_", r["archived_wav"])[1]) for r in rows(tape.path / "originals.tsv")}
    audio_root = tape.audio(work, "defluttered_shared")
    saved = tape.receipts("defluttered_shared")
    paths = []
    for folder in sorted(audio_root.glob("CH[0-9][0-9]")):
        current = folder / "review.json"
        receipt = saved / folder.name / "review.json"
        if receipt.is_file() and current.is_file() and digest(receipt) != digest(current):
            raise ValueError(f"Conflicting stage 05b review {current}")
        paths.append(receipt if receipt.is_file() else current)
    if not expected or {int(path.parent.name[2:]) for path in paths} != expected:
        raise ValueError("Stage 05b channel coverage differs from verified originals")
    for path in paths:
        review = read(path)
        audio = audio_root / path.parent.name / "deflutter.wav"
        if (
            review["channel"] != int(path.parent.name[2:])
            or review["status"] != "complete"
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


def transcribe(tape, work, job_status=None):
    from sg_inputs import TranscriptStore
    from timed_transcript import transcript_identity
    from transcript_read import identity_chunks, identity_rows, identity_state

    storage = tape.transcription(work)
    root, evidence = storage["transcript-root"], storage["evidence-root"]
    channels = list(post_channels(tape, work))
    if not channels:
        raise ValueError("No verified stage 05b channels")
    pending = []
    for c in channels:
        selected = tape.path / f"channels/CH{c['channel']:02d}/transcript.json"
        if not selected.exists():
            pending.append(c)
            continue
        saved = read(selected)
        identity, state = saved["identity"], saved["state"]
        review = read(Path(c["review_path"]))
        if (identity["content_sha256"] != review["audio"]["deflutter"]["sha256"]
                or identity["canonical_origin_s"] != c["origin_s"]
                or identity["map_sha256"] != review["map_sha256"]
                or identity["key"] != f"tape/{tape.name}/CH{c['channel']:02d}"
                or not state["chunks"] or state["chunks"] != state["aligned_chunks"]):
            raise ValueError(f"Changed or incomplete selected transcript {selected}")
    if not pending:
        return
    from strata_gpu import gpu

    cmd = import_module("06_transcribe")
    with gpu(tape, job_status, load=False):
        if job_status:
            job_status.stage("06 ASR")
        result = cmd.main(
            [
                "run",
                "--tape",
                tape.name,
                *(["--prep-workers", "1"] if os.environ.get("AIRT_MISSION_STAGE") else []),
                *(arg for key, path in storage.items() for arg in ("--" + key, str(path))),
                *(arg for c in pending for arg in ("--channel", str(c["channel"]))),
            ]
        )
    if job_status:
        job_status.stage("06 publish")
        pending = job_status.track(pending, lambda row: f"CH{row['channel']:02}")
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


def irig_order(items):
    priority = {ch: rank for rank, ch in enumerate((30, 1, 2, 3, 29, 28))}
    return sorted(items, key=lambda row: (priority.get(row["channel"], 6), row["channel"]))


def _decode(row, name, root):
    import irig_timing as irig

    path = irig.decode_path(name, row["channel"], root)
    rec = irig.decode_current(path, row) or irig._decode_job((name, row, path))
    if abs(rec["decoded_s"] - row["duration_s"]) > 0.001 or rec["channel"] != row["channel"]:
        raise ValueError(f"Incomplete IRIG decode {path}")
    print(f"{path.stem} IRIG {rec['strict']} strict / {rec['candidates']} candidates", flush=True)
    return rec


def irig_coverage(rec, start, end):
    """Apply the fitter's chain rejection and bridge tolerance, including tape edges."""
    import irig_timing as irig

    if rec["strict"] < irig.MIN_STRICT:
        return "absent"
    t, clock, _ = zip(*rec["frames"])
    try:
        curve = irig.IrigCurve(t, clock)
    except ValueError:
        return "inconsistent"
    spans = [span for segment in curve.segments for span in segment["covered"]]
    if len(curve.segments) > 1:
        return "discontinuous"
    if len(spans) > 1:
        return "gap"
    if not spans:
        return "inconsistent"
    # T121 has 78 and 68 seconds of uncoded leader/trailer. Longer
    # extrapolations need review even when the central chain is good.
    if max(spans[0][0] - start, end - spans[0][1]) > 2 * irig.BRIDGE_S:
        return "uncovered"
    return ("continuous" if len(spans) == 1 and spans[0][0] - start <= irig.BRIDGE_S
            and end - spans[0][1] <= irig.BRIDGE_S else "partial")


def original_irig(tape, work, aligned, status):
    """Survey original PCM once. Keep the strict frames for phase and clock checks."""
    import nara_irig

    # Import legacy evidence byte for byte. Bind new plans to the portable copy.
    legacy = work / "irig-survey/original" / tape.name
    folder = tape.path / "irig/original"
    items = [dict(r, origin_s=r["start_seconds"], duration_s=r["frames"]/r["sample_rate"])
             for r in aligned["channels"]]
    paths = {}
    probes = {}
    version = digest(Path(nara_irig.__file__))

    def locations(ch):
        saved = folder / f"CH{ch:02}.json"
        old = legacy / saved.name
        path = old if old.is_file() else saved
        if path.exists() and read(path).get("decoder_sha256", version) != version:
            saved = folder / version / saved.name
            old = legacy / version / saved.name
            path = old if old.is_file() else saved
        return saved, path

    files = {r["channel"]: locations(r["channel"]) for r in items}
    available = {ch: path for ch, (_, path) in files.items() if path.is_file()}

    def prefetch(pending):
        # Only the last-resort pass may send entire untested WAVs to Genus.
        if pool and not probes:
            for candidate in pending[:genus_jobs.slots]:
                if draining():
                    break
                n = candidate["channel"]
                probes[n] = pool.submit(genus_jobs.irig_probe, tape.processing, candidate)

    def decode(row, _name, _root):
        ch = row["channel"]
        saved, path = files[ch]
        wav = Path(row["path"])
        sha = digest(wav)
        if not path.exists() and ch in probes:
            rec = probes.pop(ch).result()
            if status:
                status.publish(hosts=host_counts(status,1,len(probes),1+len(probes)))
        elif not path.exists():
            if status and probes:
                status.publish(hosts=host_counts(status,1,len(probes),1+len(probes)))
            frames, duration = nara_irig.decode_stream(wav, None, row["sample_rate"])
            if abs(duration-row["duration_s"]) > .001:
                raise ValueError(f"Incomplete IRIG scan of {wav}")
            strict = [f.row() for f in frames if f.strict]
            rec = dict(channel=ch, sha256=sha, decoded_s=duration, candidates=len(frames),
                       strict=len(strict), frames=strict, decoder_sha256=version)
        else:
            rec = read(path)
        if (rec.get("decoder_sha256", version) != version
                or any(not f["strict"] for f in rec["frames"])
                or rec["channel"] != ch or rec["sha256"] != sha or rec["strict"] != len(rec["frames"])
                or abs(rec["decoded_s"]-row["duration_s"]) > .001):
            raise ValueError(f"Stale original IRIG survey {path}")
        if not saved.exists():
            with tape.update():
                put(saved, path.read_bytes() if path != saved else encoded(rec))
        elif path != saved and digest(saved) != digest(path):
            raise ValueError(f"Working survey differs from permanent evidence {saved}")
        paths[ch] = saved
        print(f"CH{ch:02} original IRIG {rec['strict']} strict", flush=True)
        return dict(rec, frames=[[f["t"]+row["origin_s"], f["clock"], f["quality"]] for f in rec["frames"]])

    from concurrent.futures import ThreadPoolExecutor
    with (ThreadPoolExecutor(genus_jobs.slots) if genus_jobs.slots else nullcontext()) as pool:
        try:
            results = scan_irig(tape, work, items, status, decode, available=available,
                                pool=pool, prefetch=prefetch)
        except Drained:
            # Publish full remote scans already in flight before releasing the pool.
            for row in items:
                if row["channel"] in probes:
                    decode(row, tape.name, work)
            raise
    return select_survey(results, paths)


def select_survey(results, paths):
    """The same acceptance checks apply to live and recovered surveys."""
    if "discontinuous" in results.values():
        raise ValueError("IRIG clock discontinuity. Review recorder segments separately from bad labels.")
    if "continuous" not in results.values() and {"gap", "uncovered"} & set(results.values()):
        hits = [ch for ch, kind in results.items() if kind in ("partial", "gap", "uncovered")]
        if len(hits) != 1 or "inconsistent" in results.values():
            raise ValueError("Multiple partial or inconsistent IRIG channels need handoff review")
        return paths[hits[0]]
    for result in ("continuous", "partial"):
        hits = [ch for ch, value in results.items() if value == result]
        if result == "partial" and len(hits) > 1:
            raise ValueError("Multiple partial IRIG channels need a drift handoff review")
        if hits:
            return paths[hits[0]]
    if "inconsistent" in results.values():
        raise ValueError("Review inconsistent IRIG chains before choosing restoration")
    return None


IRIG_PREVIEW_S = 30 * 60


def irig_preview(tape, row, original, remote=False):
    """A provisional lead only. Never publish a prefix as an original or corrected decode."""
    import irig_timing as irig
    import nara_irig

    ch = row["channel"]
    wav = Path(row["path"] if original else row["wav"])
    rate = row["sample_rate"] if original else irig.SAMPLE_RATE
    version = digest(Path(nara_irig.__file__))
    key = dict(channel=ch, decoder=version, duration_s=IRIG_PREVIEW_S, rate=rate,
               review=row.get("review_sha256"), source=irig.wav_identity(wav))
    cache = (tape.processing / "irig-previews" / tape.name /
             ("original" if original else "rendered") / f"CH{ch:02}.json")
    if cache.is_file():
        cached = read(cache)
        if cached["key"] == key:
            return cached["strict"]

    if remote:
        rec = genus_jobs.irig_prefix(tape.processing, row, IRIG_PREVIEW_S)
        if (rec["channel"] != ch or rec["decoder_sha256"] != version
                or rec["strict"] != len(rec["frames"]) or any(not f["strict"] for f in rec["frames"])):
            raise ValueError(f"Invalid Genus IRIG preview for {wav}")
        strict, duration = rec["strict"], rec["decoded_s"]
    else:
        frames, duration = nara_irig.decode_stream(wav, None, rate, duration_s=IRIG_PREVIEW_S)
        strict = sum(1 for f in frames if f.strict)
    if abs(duration - IRIG_PREVIEW_S) > .001 or key["source"] != irig.wav_identity(wav):
        raise ValueError(f"Incomplete or changed IRIG preview for {wav}")
    data = json.dumps(dict(key=key, strict=strict), allow_nan=False) + "\n"
    put(cache, data.encode(), replace=True)
    return strict


def scan_irig(tape, work, items, status=None, decoder=None, *, available=None, replay=False,
              pool=None, prefetch=None):
    """Screen first, confirm leads in full and defer blind full scans until all short checks miss."""
    import irig_timing as irig

    original = decoder is not None
    root = tape.processing / "retiming/irig"
    label = "01 IRIG originals" if original else "07i IRIG"
    start = min(r["origin_s"] for r in items)
    end = max(r["origin_s"] + r["duration_s"] for r in items)
    pending = irig_order(items)
    if not original:
        available = {r["channel"]: path for r in pending
                     if irig.decode_current(path := irig.decode_path(tape.name, r["channel"], root), r)}
    # Reuse full evidence from older search orders, especially a selected waveform edition.
    available = available or {}
    plan = tape.path / "flutter/plan.json"
    selected = read(plan).get("irig_survey_sha256") if original and plan.is_file() else None
    bound = {ch for ch, path in available.items() if selected and digest(path) == selected}
    pending.sort(key=lambda r: (r["channel"] not in bound, r["channel"] not in available))
    checked, remote = {}, {}
    deferred = []
    found = None

    def needs_preview(row):
        return (not replay and row["channel"] not in available
                and row["duration_s"] > IRIG_PREVIEW_S)

    for fallback in (False, True):
        if fallback:
            pending = deferred
        if not pending:
            break
        phase = "full fallback" if fallback else "first 30 min"
        if status:
            status.stage(f"{label} · {phase}")
        count = 0
        while pending:
            check_drain()
            row = pending.pop(0)
            ch = row["channel"]
            if not fallback and needs_preview(row):
                # Try CH30 first. After three misses use only bounded PCM excerpts
                # for speculative work, and consume results in the same priority order.
                if pool and count >= 3 and not remote:
                    candidates = [r for r in pending if needs_preview(r)]
                    for other in candidates[:genus_jobs.slots]:
                        if draining():
                            break
                        remote[other["channel"]] = pool.submit(irig_preview, tape, other, True, True)
                if status:
                    status.progress(count, count + 1 + len(pending), f"CH{ch:02} first 30 min")
                    if pool:
                        status.publish(hosts=host_counts(status, 1, len(remote), len(remote) + 1))
                strict = remote.pop(ch).result() if ch in remote else irig_preview(tape, row, original)
                print(f"CH{ch:02} first 30 min IRIG {strict} strict", flush=True)
                if strict < irig.MIN_STRICT:
                    deferred.append(row)
                    count += 1
                    continue
            if fallback and prefetch:
                prefetch(pending)
            if status:
                activity = "reuse" if ch in available else "full fallback" if fallback else "verify full"
                status.progress(count, count + 1 + len(pending), f"CH{ch:02} {activity}")
            rec = (decoder or _decode)(row, tape.name, root)
            result = irig_coverage(rec, start, end)
            checked[ch] = result
            count += 1
            if result == "continuous":
                break
            if found is None and result in ("partial", "gap", "uncovered", "discontinuous"):
                found = ch

                def neighbors(rows):
                    return sorted((r for r in rows if abs(r["channel"] - ch) <= 2),
                                  key=lambda r: abs(r["channel"] - ch))

                pending = neighbors(pending)
                if not fallback:
                    deferred = neighbors(deferred)
        if status:
            status.progress(count, count, "search complete" if fallback or not deferred else "preview complete")
        if "continuous" in checked.values():
            break
    return checked


def mission_reference(tape, calibration):
    import math

    reference = read(calibration)
    if (
        reference.get("mission") != tape.base.name
        or not reference.get("source")
        or type(reference.get("range_zero_s")) not in (int, float)
        or not math.isfinite(reference["range_zero_s"])
        or not 0 <= reference["range_zero_s"] < 366 * 86400
    ):
        raise ValueError("Expected documented mission range zero in seconds since Jan 1 UTC")
    with tape.update():
        put(tape.base / "shared/range-zero.json", encoded(reference))
    return reference


def fit_irig(tape, work, calibration, channels, anchors, status=None):
    import irig_timing as irig

    reference = mission_reference(tape, calibration)
    root = tape.processing / "retiming"
    scan_irig(tape, work, channels, status)
    if status:
        status.stage("07i fit")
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


def refresh_master(tape, args):
    if (tape.base.parent != ROOT or not tape.base.name.startswith("Apollo_")
            or getattr(args, "local_only", False) or args.final or tape.default_work(WORK_ROOT) != args.work):
        return
    import master_catalog

    if getattr(args, "archive_root", None) not in (None, master_catalog.ARCHIVE):
        return
    try:
        master_catalog.publish()
    except (OSError, ValueError) as exc:
        print(f"Cross-mission catalog pending. Retry one_tape.py master-catalog. {exc}", flush=True)


def refresh_clock_catalog(tape, work, args):
    # Update the clock inventory even when the operator stops before ASR.
    import mission_catalog

    if mission_catalog.labels_for(tape.base):
        try:
            mission_catalog.publish(tape, generation_root(work, "final", args.final), workbook_only=True)
        except PermissionError as exc:
            print(f"Clock retained. Close the workbook and rerun catalog for {tape.name}. {exc}", flush=True)
        refresh_master(tape, args)


def timing(tape, work, args, status=None):
    import head_rows
    import verified_irig

    root = tape.processing / "retiming"
    selected = tape.path / "timing"
    primary = verified_irig.selected(tape)
    if primary:
        channels = list(post_channels(tape, work))
        root, report = verified_irig.verify(tape, work, channels, _decode, status)
        calibration = args.calibration or tape.base / "shared/range-zero.json"
        if not calibration.is_file():
            refresh_clock_catalog(tape, work, args)
            raise ValueError(f"Verified IRIG restoration retained. GET unresolved. Need documented "
                             f"--calibration (range zero for {tape.base.name}).")
        reference = mission_reference(tape, calibration)
        if not selected.exists():
            import irig_timing

            solution = irig_timing.fit_tape(tape.name, root, use_sg=False, channels=channels,
                                            launch=reference["range_zero_s"])
            tape.publish_timing(solution.parent, None, None, root / "irig" / tape.name / "decode")
        verified_irig.validate_selection(tape, report, reference)
    elif not selected.exists():
        import tape_sg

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
                    tape, work, args.calibration, channels, anchors if stage else None, status
                )
            if not solution and stage and anchors:
                solution = tape_sg.fit(stage, tape, root, anchors)
            if not solution:
                raise ValueError(
                    "Tape-relative processing retained. Need qualified IRIG or SG evidence for GET."
                )
        tape.publish_timing(solution, None, anchors, timecode)
    plan, _ = tape.timing()
    if not primary and args.solution and digest(args.solution / "timing_map.npz") != plan["artifacts"]["timing_map.npz"]:
        raise ValueError("Another timing solution is already selected")
    if plan.get("method", "").startswith("irig_timecode"):
        refresh_clock_catalog(tape, work, args)
    if args.head_rows:
        if read(args.head_rows).get("method") == "irig-speech-v1":
            raise ValueError("Use automatic measurement to select generated IRIG rows")
        tape.attach_rows(args.head_rows)
    elif primary:
        if plan["artifacts"].get("head_rows.json"):
            heads = read(selected / "head_rows.json")
            if heads.get("method") == "irig-speech-v1":
                import irig_rows

                evidence = tape.path / "irig/rows" / heads["anchors"][:20]
                if (irig_rows.key(irig_rows.inventory(tape, channels)) != heads["inputs"]
                        or irig_rows.key(read(evidence / "decisions.json")) != heads["anchors"]):
                    raise ValueError("Changed IRIG head-row edition")
        elif args.stage == "deliver":
            raise ValueError("Run retime to measure and apply head rows before delivery")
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
            maps_root=args.maps or tape.processing / "maps",
            selected_anchors=anchors,
        )
        path = root / tape.name / "head_rows.json"
        put(path, encoded(measured))
        tape.attach_rows(path)


def retime(tape, work, job_status=None, *, workers=1):
    from shutil import copyfile

    from quindar_retime import retime as render
    from timed_transcript import write_timed_transcript

    plan, _ = tape.timing()
    timing = tape.path / "timing"
    if plan["method"] == "companion_speech_v1":
        from companion_fit import guard
        from companions import native
        evidence = plan["evidence"]
        if read(timing / "curve.json")["binding"] != evidence:
            raise ValueError("Changed companion provenance")
        for entry in [evidence, *evidence.get("additional", [])]:
            clock = entry["clock"]
            guard(tape, clock)
            reference = Tape(tape.base.parent, clock["tape"])
            if not reference.path.exists():
                reference = Tape(Path("O:/30-track-audio") / (tape.base.name + "_30-Track") / "metadata", clock["tape"])
            import interval_timing
            if (interval_timing.reference(reference) or native(reference)) != clock:
                raise ValueError("Stale companion selection")
    if "head_rows.json" not in plan["artifacts"]:
        raise ValueError("Timing retained. Missing measured --head-rows for 07b")
    heads = read(timing / "head_rows.json")
    output = tape.audio(work, "retimed")
    put(output / "head_rows.json", encoded(heads))
    # Rebind only the current audio identities. The selected map, GET segments
    # and measured shifts stay unchanged. Historical reference audio is optional.
    local = tape.processing / "selected_timing" / tape.name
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
    primary = plan["method"] == "irig_timecode_frame_anchored"

    def arguments(c):
        ch = c["channel"]
        folder = f"CH{ch:02d}"
        knots = heads["channels"][str(ch)]["knots"]
        recover(output / folder, "retime.json")
        return dict(source=Path(c["wav"]), destination=output / folder, shared_plan=path, row_shift=knots)

    def publish(c, record):
        ch = c["channel"]
        folder = f"CH{ch:02d}"
        tape.channel(ch, "retime", record)
        transcript = tape.path / "channels" / folder / "transcript.json"
        if transcript.exists() or not primary:
            write_timed_transcript(output / folder, Path(c["wav"]), selected=transcript, compare=not primary)

    # Workers only read the frozen shared plan. Publish receipts and timed
    # transcripts in the parent for both full and interval placements.
    if workers > 1 or genus_jobs.slots or os.getenv("AIRT_BATCH_LIMITS"):
        slots = min(workers, len(channels))
        def submit(pool,c,remote):
            options = arguments(c)
            if remote:
                options["stream_renderer"] = genus_jobs.retime_stream
            return pool.submit(render,**options)

        tasks = genus_jobs.distribute(channels, slots, submit, processes=True, status=job_status)
        for done,(c,record,active,pending) in enumerate(tasks,1):
            publish(c,record)
            if job_status:
                job_status.publish(done=done,total=len(channels),detail=f"verified CH{c['channel']:02}",
                                   hosts=host_counts(job_status,slots,active,pending))
    else:
        if job_status:
            channels = job_status.track(channels, lambda row: f"CH{row['channel']:02}")
        for c in channels:
            check_drain()
            publish(c, render(**arguments(c)))


def _deliver(row, final, remote=False):
    import final_cleanup
    import final_delivery
    from speech_normalization import Settings

    source = row["source"]
    dest = final / source.parent.name
    options = dict(settings=Settings(), hum_db=final_cleanup.HUM_DB,
                   presence_db=final_cleanup.PRESENCE_DB, timing_only=row["clock"],
                   output_name=row["name"])
    if not (source.parent / "timed_transcript.json").exists():
        raise ValueError("Missing timed transcript")
    if not final_delivery.matching(dest, source, options):
        if not remote or dest.exists():
            with (_cpu if remote else nullcontext()):
                final_delivery.finalize(source, dest, **options)
            return
        key = source.parent.name
        inputs = {key+"/"+name: source.parent/name for name in final_delivery.metadata(source)}
        inputs[key+"/retimed.wav"] = source
        clock = row["clock"] or final_delivery.timing_channel(source,final_delivery.metadata(source))
        with genus_jobs.run(final,"deliver",inputs,channel=key,name=row["name"],clock=clock) as folder:
            path = folder/final_delivery.MANIFEST
            record = read(path)
            record["input"]["path"] = str(source.resolve())
            if clock:
                record["analysis"]["source"]["path"] = str(source.resolve())
            put(path,json.dumps(record,indent=2,allow_nan=False).encode(),replace=True)
            if not final_delivery.matching(folder,source,options):
                raise ValueError("Incomplete Genus delivery")
            folder.rename(dest)


def deliver(tape, work, final, job_status=None, workers=1):
    from final_channel_key import delivery_name, load_tape_map

    mapping = load_tape_map(tape.name, tape.base / "tapes")
    items = []
    for source in sorted(tape.audio(work, "retimed").glob("CH[0-9][0-9]/retimed.wav")):
        folder = source.parent.name
        d = int(folder[2:])
        items.append(dict(channel=d, source=source, name=delivery_name(mapping, folder),
                          clock="automatic" in mapping and mapping["irig"]["channel"] == d))
    channels(_deliver, (final / tape.name,), items, job_status, workers)
    tape.delivery(final)
    # Per-tape key travels with the audio even on an isolated worker.
    put(final / tape.name / "channels.tsv", (tape.path / "channels.tsv").read_bytes())
    catalog(tape, final, job_status)


def catalog(tape, final, status):
    import mission_catalog

    if status:
        status.stage("Mission catalog")
    tapes, count = mission_catalog.publish(tape, final)
    if status:
        status.progress(tapes, tapes, f"{count} channels", unit="tapes")
    labels = len(mission_catalog.labels_for(tape.base))
    print(f"Mission catalog for {tape.base.name} includes {labels} reel labels, "
          f"{tapes} completed deliveries and {count} channels")


def run(args, status):
    hansen = import_module("01_hansen_zip")
    if args.stage == "resume":
        args.stage = "run"
    work = args.work.resolve()
    if args.zip:
        match = hansen.ARCHIVE.fullmatch(args.zip.name)
        if not match:
            raise ValueError("Expected Hansen-Audio-<tape>.zip")
        args.tape = match[1].upper()
    tape = Tape(args.metadata_root.resolve(), args.tape)
    if work == tape.base or work in tape.base.parents or tape.base in work.parents:
        raise ValueError("Choose separate working and metadata folders")
    protect_history(tape.base)
    protect_history(generation_root(work, "final", args.final))
    if args.stage == "catalog":
        catalog(tape, generation_root(work, "final", args.final), status)
        return refresh_master(tape, args)
    if args.stage in ("archive", "finalize"):
        publish_delivery(args, status, tape, work)
        return refresh_master(tape, args)
    original = tape.audio(work, "orig_concatenated")
    from processing_files import stage_receipts

    if args.maps and args.assessments:
        raise ValueError("Choose --maps or --assessments")
    command = "restore" if args.stage == "run" else args.stage
    if command == "correct":
        return correct_transcripts(tape, args.workers, status, args.watch_hgx)
    if command in ("retime", "deliver", "transcribe", "irig", "timing", "mapping", "irig-rows"):
        return finish(args, status, tape, work)
    with stage_receipts(tape, work, command, args.final):
        process(args, status, tape, work, original)
    if args.stage == "run" and getattr(args, "through", None) != "flutter":
        finish(args, status, tape, work)


def publish_delivery(args, status, tape, work):
    from copy import copy
    from flutter_plan_store import planning_lock
    from processing_files import preflight
    from tape_finalize import finalize, journal
    from tape_metadata import shared_write_lock

    options = copy(args)
    options.stage = "archive"
    if not journal(tape).exists() and not options.zip:
        options.zip = source_zip(tape, options.archive_root)
    if not options.archive_root:
        raise ValueError("Supply --archive-root for this edition")
    preflight(tape, options, INCOMING)
    jobs = tape.processing / "jobs"
    with (planning_lock(jobs / (tape.name + "-census")),
          shared_write_lock(jobs / tape.name / "archive")):
        finalize(tape, work, generation_root(work, "final", args.final).resolve(),
                 options.zip, options.archive_root, status, keep=args.stage == "archive")


def process(args, status, tape, work, original):
    from capture_highband import check
    from flutter_planning import inventory
    import verified_irig

    hansen = import_module("01_hansen_zip")
    if args.stage in ("run", "ingest"):
        status.stage("01 ingest")
        if not original.exists():
            if not args.zip:
                raise ValueError("Supply the source ZIP")
            hansen.inspect_zip(args.zip, original.parent, progress=status.progress)
        if args.zip:
            manifest = read(original / "ingest.json")
            if Path(manifest["zip"]).name != args.zip.name or manifest["bytes"] != args.zip.stat().st_size:
                raise ValueError("Different ZIP from the existing ingest")

            with zipfile.ZipFile(args.zip) as archive:
                unassigned = []
                grouped, _ = hansen.inventory(archive, tape.name, unassigned=unassigned)
                if [(i.filename, f"{i.CRC:08x}") for i in unassigned] != [
                    (r["member"], r["crc32"]) for r in manifest.get("unassigned", [])
                ]:
                    raise ValueError("Unassigned ZIP member order or checksums changed")
                expected = {
                    k: [(r["member"], r["crc32"]) for r in v["sources"]]
                    for k, v in manifest["outputs"].items()
                }
                if {k: [(i.filename, f"{i.CRC:08x}") for i in v] for k, v in grouped.items()} != expected:
                    raise ValueError("ZIP member order or checksums changed")
        tape.ingest(original, ([args.zip] if args.zip else []) + args.records)
        if args.stage == "ingest":
            return
    if args.stage in ("run", "align", "denoise", "crosstalk", "flutter", "irig-render", "irig-plan", "irig-scan", "genus-census"):
        if not (tape.path / "originals.tsv").is_file():
            tape.ingest(original, args.records)
        inv = inventory(original)
        survey = mixed = None
        if args.stage in ("irig-scan", "genus-census", "run", "flutter", "irig-render", "irig-plan"):
            status.stage("Checking original IRIG survey")
            survey = original_irig(tape, work, inv, status)
            if args.stage == "irig-scan":
                print(f"Selected {survey}" if survey else "No usable IRIG track")
                return
            import hybrid_motion

            mixed = survey and hybrid_motion.required(survey, inv)
            if args.stage == "genus-census" and survey and not mixed:
                status.stage("05 skipped (IRIG)")
                print(f"Skipping tone census for {survey}")
                return
        if (
            not (tape.path / "capture-offsets.json").exists()
            or read(tape.path / "capture-offsets.json")["action"] == "review"
        ):
            status.stage("02 measure capture offsets")
            store = tape.processing / "deflutter_alignment"
            _, report = check(original, store)
            if report["action"] == "review":
                from capture_recovery import recover as recover_capture

                status.stage("02 confirm capture offsets across the tape")
                previous = tape.path / "capture-offsets.json"
                report = recover_capture(inv, report, store, previous=read(previous) if previous.exists() else None)
            tape.capture(inv, report)
            if report["action"] == "review":
                raise ValueError(f"Capture timing still unresolved on channels {report['unresolved']}")
        status.stage("Verifying capture offsets")
        aligned = tape.aligned(inv)
        if args.stage == "genus-census":
            from genus_census import coordinate

            return coordinate(tape, work, status, args.workers)
        if args.stage in ("irig-render", "irig-plan") and not survey:
            raise ValueError("IRIG render requested without usable original time code")
        if args.stage in ("run", "denoise"):
            status.stage("03 denoise")
            denoise(tape, work, inv, status, args.workers, args.backend)
        if args.stage in ("run", "crosstalk"):
            status.stage("04 crosstalk")
            crosstalk(tape, work, inv, aligned, status, args.workers)
        if mixed:
            if args.irig_diagnostics:
                raise ValueError("Whole-clock diagnostics require continuous IRIG")
            plan = tape.processing / "hybrid_maps" / tape.name
            recover(plan, "plan.json")
            selected = tape.path / "flutter/plan.json"
            if not selected.exists():
                if not (plan / "plan.json").exists():
                    status.stage("05 gap tone census")
                    qualification = args.qualification or qualify(tape, work, original, status, args.workers, aligned=aligned)
                    status.stage("05 mixed IRIG and tone plan")
                    hybrid_motion.build(aligned, survey, qualification, plan, args.workers)
                saved = read(plan / "plan.json")
                if saved["inventory"] != aligned or saved["irig_survey_sha256"] != digest(survey):
                    raise ValueError("Changed mixed map registration or survey")
                if args.stage != "irig-plan":
                    tape.publish_flutter(plan)
            else:
                saved = read(selected)
            if saved.get("qualification_method") != hybrid_motion.METHOD or saved["irig_survey_sha256"] != digest(survey):
                raise ValueError("Different partial IRIG selection")
            if args.stage != "irig-plan":
                flutter(tape, work, aligned, None, status, args.workers)
        elif survey and verified_irig.selected(tape) and args.stage != "irig-plan" and not args.irig_diagnostics:
            # Portable selections survive removal of the working seed and map.
            saved = read(tape.path / "flutter/plan.json")
            if saved["irig_survey_sha256"] != digest(survey):
                raise ValueError("Selected waveform map belongs to another IRIG survey")
            flutter(tape, work, aligned, None, status, args.workers)
        elif survey:
            import irig_motion

            status.stage("05 IRIG plan")
            import irig_waveform

            seed = tape.processing / "irig_frame_maps_v2" / tape.name
            irig_motion.build(aligned, survey, seed)
            plan = tape.processing / "irig_waveform_v3" / tape.name
            recover(plan, "plan.json")
            irig_waveform.build(seed, plan, args.workers)
            if args.irig_diagnostics:
                from irig_diagnostics import generate
                generate(plan, tape.diagnostics(args.development_root))
            if args.stage == "irig-plan":
                return
            if verified_irig.selected(tape):
                selected = read(tape.path / "flutter/plan.json")
                if (selected["irig_survey_sha256"] != digest(survey)
                        or selected["map"]["sha256"] != read(plan / "plan.json")["map"]["sha256"]):
                    raise ValueError("Diagnostics disagree with selected waveform map")
            else:
                tape.publish_flutter(plan)
            flutter(tape, work, aligned, None, status, args.workers)
        elif args.stage in ("run", "flutter"):
            if verified_irig.selected(tape):
                raise ValueError("Original scan no longer supports the selected waveform map")
            qualification = args.qualification
            if not qualification and not (tape.path / "flutter").exists():
                status.stage("05 census")
                qualification = qualify(tape, work, original, status, args.workers, aligned=aligned)
            status.stage("05a plan")
            flutter(tape, work, aligned, qualification, status, args.workers)


def correct_transcripts(tape, workers, status, watch_hgx=False):
    import re
    from transcript_correction import correct, selected

    if not tape.name.startswith("A"):
        return
    channels = sorted(int(re.search(r"_CH(\d+)_", r["archived_wav"])[1])
                      for r in rows(tape.path / "originals.tsv"))
    if any((tape.path / f"channels/CH{ch:02}/retime.json").is_file()
           and not selected(tape, ch).exists() for ch in channels):
        # An existing immutable 07b must finish with its original inputs.
        print("Legacy 07b already started. Use 06b_correct/correct_final.py after delivery.")
        return
    correct(tape, channels, workers, status, watch_hgx=watch_hgx)


def finish(args, status, tape, work):
    import verified_irig
    from processing_files import stage_receipts

    primary = verified_irig.selected(tape)
    if not primary and args.stage in ("irig-rows", "timing", "run") and not args.solution:
        import interval_timing

        if interval_timing.selected(tape) and not (tape.path / "timing/plan.json").is_file():
            import reviewed_intervals

            if (args.stage == "timing" and not args.sg_reference and not args.head_rows
                    and (interval_timing.folder(tape) / "clock.json").is_file()):
                if reviewed_intervals.record(tape).is_file():
                    return reviewed_intervals.replay(tape, work, args.workers, status)
                if tape.base.name == "Apollo_08":
                    import journal_edges

                    clock = interval_timing.reference(tape)
                    heads = read(interval_timing.folder(tape) / "head_rows.json")
                    duration = max(c["knots"][-1][0] for c in heads["channels"].values())
                    if journal_edges.eligible(tape, clock, duration):
                        return journal_edges.review(tape, work, args.workers, status, clock)
            if args.stage == "run":
                status.stage("06 ASR")
                transcribe(tape, work, status)
            return interval_timing.prepare(tape, work, args, status)
    if args.stage == "irig-rows" and not primary:
        raise ValueError("Need selected IRIG waveform edition")
    if primary and args.stage in ("run", "timing", "retime", "deliver", "irig-rows"):
        status.stage("07 IRIG placement")
        timing(tape, work, args, status)
        if getattr(args, "through", None) == "timing":
            return
    elif primary and args.stage in ("transcribe", "irig"):
        verified_irig.verify(tape, work, list(post_channels(tape, work)), _decode, status)
        refresh_clock_catalog(tape, work, args)
    if args.stage in ("run", "transcribe"):
        status.stage("06 ASR")
        transcribe(tape, work, status)
    if primary and args.stage in ("run", "retime", "irig-rows"):
        if "head_rows.json" not in tape.timing()[0]["artifacts"]:
            import irig_rows

            status.stage("07 IRIG head rows")
            irig_rows.measure(tape, list(post_channels(tape, work)), args.workers, status)
    if not primary and args.stage == "irig":
        scan_irig(tape, work, list(post_channels(tape, work)), status)
    if args.maps:
        status.stage("10 mapping")
        tape.mapping(args.maps, args.label)
    if not primary and args.stage in ("run", "timing"):
        status.stage("07 timing")
        timing(tape, work, args, status)
        if getattr(args, "through", None) == "timing":
            return
    if args.assessments:
        from channelid_shared import identify_selected

        status.stage("10 identify")
        with stage_receipts(tape, work, "mapping"):
            identify_selected(tape, work, args.assessments)
    if args.stage in ("run", "retime"):
        status.stage("07b retime")
        with stage_receipts(tape, work, "retime"):
            if args.workers > 1:
                retime(tape, work, status, workers=args.workers)
            else:
                retime(tape, work, status)
    if args.stage in ("run", "deliver", "mapping") and not (args.maps or args.assessments):
        from channelid_auto import identify

        mission = str(int(tape.base.name.split("_")[1]))
        sheet = MISSIONS / mission / "catalog" / f"{tape.name}-track-sheet.json"
        identify(tape, sheet, args.workers, status, work)
    if args.stage in ("run", "deliver"):
        status.stage("08 deliver")
        if not (tape.path / "channel-map.json").exists():
            raise ValueError("Need --maps or --assessments before delivery")
        with stage_receipts(tape, work, "deliver", args.final):
            deliver(tape, work, generation_root(work, "final", args.final), status, args.workers)
        if getattr(args, "publish", False):
            publish_delivery(args, status, tape, work)
        refresh_master(tape, args)


INCOMING = Path("M:/stephen/Hansen Drive - Delivered Dec 10th 2026")
WORK_ROOT = Path("F:/")
MISSIONS = Path(__file__).resolve().parents[2] / "MISSION_DATA"


def source_zip(tape, archive_root=None):
    """Prefer a new delivery when present. Otherwise expect the archived original."""
    incoming = INCOMING / f"Hansen-Audio-{tape.name}.zip"
    if incoming.is_file() or tape.base.name == "Apollo_15":
        return incoming
    if archive_root is None:
        import master_catalog
        archive_root = master_catalog.ARCHIVE
    return archive_root / (tape.base.name + "_30-Track") / "originals" / incoming.name


def resolve_tape(args):
    """Resolve the standard Hansen layout without changing explicit work editions."""
    if args.tape_id:
        if args.tape or args.zip:
            raise ValueError("Choose a tape ID, --tape or --zip")
        args.tape = args.tape_id
    if args.zip:
        match = import_module("01_hansen_zip").ARCHIVE.fullmatch(args.zip.name)
        if not match:
            raise ValueError("Expected Hansen-Audio-<tape>.zip")
        key = match[1].upper()
    elif args.tape:
        args.tape = key = args.tape.upper()
    else:
        raise ValueError("Supply a mission-qualified tape ID such as A7_T121")

    tape = Tape(args.metadata_root, key)
    program, number = tape.base.name.split("_")
    standard = args.work is None
    if standard:
        if not WORK_ROOT.is_absolute():
            raise ValueError("Supply --work outside the Windows processing station")
        args.work = tape.default_work(WORK_ROOT)
    protect_history(args.work)
    if args.local_only and (args.stage not in ("run", "resume", "deliver") or args.archive_root):
        raise ValueError("Use --local-only with run, resume or deliver without --archive-root")
    production = standard and args.metadata_root == ROOT and not args.final
    args.publish = (args.stage in ("run", "resume", "deliver") and not args.local_only
                    and not args.through and (production or args.archive_root is not None))
    if args.publish or args.stage in ("archive", "finalize"):
        from tape_finalize import journal

        if not args.archive_root:
            if not production:
                raise ValueError("Supply --archive-root for alternate editions")
            args.archive_root = Path("O:/30-track-audio")
        if journal(tape).exists() and args.publish:
            args.stage = "finalize"
    if not standard and not args.tape_id:
        return key

    original = tape.audio(args.work, "orig_concatenated")
    if not args.zip and args.stage in ("run", "resume", "ingest") and not original.exists():
        args.zip = source_zip(tape, args.archive_root)
        if not args.zip.is_file():
            raise ValueError(f"Missing {args.zip}. Supply --zip or choose an existing --work directory")
    if program == "Apollo" and args.stage in ("run", "resume", "timing", "retime", "deliver", "irig-rows", "mapping"):
        catalog = MISSIONS / str(int(number)) / "catalog"
        zero = catalog / "range-zero.json"
        heads = catalog / "timing" / key / "head_rows.json"
        if not args.calibration and not (tape.base / "shared/range-zero.json").exists() and zero.is_file():
            args.calibration = zero
        if not args.head_rows and not (tape.path / "timing/head_rows.json").exists() and heads.is_file():
            args.head_rows = heads
        if (args.stage in ("run", "resume", "deliver", "mapping") and not args.maps and not args.assessments
                and not (tape.path / "channel-map.json").exists() and (catalog / "maps" / f"{key}.json").is_file()):
            args.maps = catalog / "maps"
    return key


def main():
    import mission_queue

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "stage",
        choices=[
            "run",
            "resume",
            "ingest",
            "align",
            "denoise",
            "genus-census",
            "crosstalk",
            "flutter",
            "transcribe",
            "correct",
            "irig",
            "irig-scan",
            "irig-render",
            "irig-plan",
            "irig-rows",
            "timing",
            "retime",
            "mapping",
            "deliver",
            "catalog",
            "master-catalog",
            "mission",
            "archive",
            "finalize",
        ],
    )
    p.add_argument("tape_id", nargs="?", help="mission and tape, e.g. A7_T121")
    source = p.add_mutually_exclusive_group()
    source.add_argument("--zip", type=Path)
    source.add_argument("--tape")
    p.add_argument("--work", type=Path, help="override the mission work directory")
    p.add_argument("--metadata-root", type=Path, default=ROOT)
    p.add_argument("--archive-root", type=Path)
    p.add_argument("--local-only", action="store_true", help="stop after local delivery and keep working audio")
    p.add_argument("--records", type=Path, action="append", default=[])
    for option in (
        "qualification",
        "label",
        "solution",
        "sg-reference",
        "prior",
        "anchors",
        "timecode",
        "calibration",
        "final",
    ):
        p.add_argument("--" + option, type=Path)
    p.add_argument("--maps", type=Path, help="reviewed map directory overriding automatic stage 10")
    p.add_argument("--assessments", type=Path, help="explicit v2 assessment bundle instead of automatic stage 10")
    p.add_argument("--head-rows", type=Path, help="reviewed row override before automatic selection")
    p.add_argument("--development-root", type=Path)
    p.add_argument("--irig-diagnostics", action="store_true", help="write original-track correction and reference WAVs")
    p.add_argument("--through", choices=["flutter", "timing"], help="stop after stage 05b or verified timing")
    p.add_argument("--backend", choices=("reference", "numba"), default="reference")
    p.add_argument("--workers", type=int, choices=range(1, 17), default=1,
                   help="local CPU slots for 03, 04, 05, 05b, IRIG rows, IRIG 07b, identification (max 2 model calls) and 08")
    p.add_argument("--genus-workers", type=int, choices=range(1, 17), metavar="1-16",
                   help="additional Genus CPU slots for mission restoration and delivery")
    p.add_argument("--watch-hgx", action="store_true",
                   help="Stream HGX output for the standalone correct experiment.")
    p.add_argument("--execute", action="store_true", help="run the mission queue (default prints a read-only plan)")
    mission_queue.add_options(p)
    p.add_argument("--select-companion",action="store_true",help="allow validated companion selections after qualification")
    args = p.parse_args()
    if args.resume_tapes and (args.stage != "mission" or args.execute or args.batch or args.retry_parked):
        p.error("Use mission NUMBER --resume-tapes TAPE ... on its own to contact the running scheduler")
    if args.watch_hgx and args.stage != "correct":
        p.error("--watch-hgx is only for the standalone correct experiment")
    if (args.batch or args.plain) and args.stage != "mission":
        p.error("--batch and --plain are mission options")
    if args.retry_parked and (args.stage != "mission" or not args.execute):
        p.error("--retry-parked requires mission --execute")
    if args.genus_stage_limit and (args.stage != "mission" or not args.genus_workers):
        p.error("--genus-stage-limit requires mission with --genus-workers")
    if args.genus_workers and args.stage not in ("mission","irig-scan","denoise","crosstalk","flutter","irig-rows","retime","deliver"):
        p.error("Use --genus-workers with mission or a supported restoration stage")
    genus_jobs.slots = args.genus_workers or 0
    if args.through and args.stage not in ("run", "resume"):
        p.error("--through is for run or resume")
    scheduled = os.environ.get("AIRT_MISSION_STAGE")
    if scheduled and scheduled != args.stage:
        p.error("Mission worker stage and requested command differ")
    if args.workers > 1 or scheduled or args.stage == "mission":
        for name in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMBA_NUM_THREADS"):
            os.environ[name] = "1"
    try:
        from flutter_plan_store import planning_lock

        if args.stage == "mission":
            if (not args.tape_id or args.zip or args.tape or args.work or args.final or args.local_only
                    or args.archive_root or args.metadata_root != ROOT or args.head_rows):
                p.error("mission requires a mission number and standard locations")
            return mission_queue.run(args)
        if args.stage == "master-catalog":
            if (args.tape_id or args.tape or args.zip or args.work or args.final or args.local_only
                    or args.archive_root or args.metadata_root != ROOT):
                p.error("master-catalog uses the standard mission records and archive without a tape ID")
            import master_catalog

            return master_catalog.publish()
        # One local owner per working tape. Parallel tapes have independent locks.
        key = resolve_tape(args)
        from processing_files import preflight

        tape = Tape(args.metadata_root.resolve(), key)
        from tape_parking import marker as parking_marker
        if parking_marker(tape).exists():
            raise ValueError(f"Check {parking_marker(tape)} and finish parking or restore with tape_parking.py")
        preflight(tape, args, INCOMING)
        if args.stage == "genus-census":
            # Read-only originals, with an independent lock on the census store.
            key += "-census"
        with planning_lock(tape.processing / "jobs" / key):
            if scheduled:
                os.environ["AIRT_MISSION_JOBS"] = str(tape.processing / "jobs")
                os.environ["AIRT_MISSION_TAPE"] = tape.name
                status = Job(tape.processing, tape.name, scheduled)
            else:
                # Acquiring the tape first closes the race with the mission's
                # startup probe. Neither contender can start conflicting work.
                with planning_lock(tape.processing / "jobs/mission-queue"):
                    pass
                status = Job(tape.processing, key)
            status.audio_root = args.work.resolve()
            with status.monitor(args.stage):
                if scheduled in ("transcribe", "timing"):
                    from tape_finalize import resume_restoration_cleanup

                    resume_restoration_cleanup(tape, args.work.resolve(), status)
                run(args, status)
                if scheduled == "flutter" and os.environ.get("AIRT_RECLAIM_AFTER_FLUTTER") == "1":
                    from tape_finalize import reclaim_restoration

                    reclaim_restoration(tape, args.work.resolve(), status)
    except Drained:
        p.exit(DRAINED, "Drained at channel boundary.\n")
    except (ValueError, OSError, KeyError, RuntimeError, zipfile.BadZipFile, subprocess.CalledProcessError) as error:
        if args.stage in ("irig-scan", "irig-rows") and isinstance(error, OSError):
            traceback.print_exc()
        p.exit(2, f"HOLD {error}\n")


if __name__ == "__main__":
    main()
