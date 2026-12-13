"""Rolling mission scheduler. Stage subprocesses retain one_tape locking and recovery."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

import companions as pair
from tape_metadata import Tape, ROOT, read, digest, encoded, put, rows

GIB = 1 << 30


def budget(items, free, slots):
    # Each item is (missing originals, full PCM size). Include the retained
    # originals of both surveys and up to five generations per active tape.
    reserve = sum(missing for missing, size in items)
    reserve += sum(sorted((12 * size for missing, size in items), reverse=True)[:slots])
    reserve += slots * 2 * GIB
    if free < reserve:
        raise ValueError(f"Need {reserve / GIB:.1f} GiB, available {free / GIB:.1f}")
    return reserve


def inspect(tape, complete=False):
    import nara_irig
    import irig_timing
    import one_tape
    import re

    folder = tape.path / "irig/original"
    decoder = digest(Path(nara_irig.__file__))
    originals = {
        int(re.search(r"_CH(\d+)_", r["archived_wav"])[1]): r["sha256"]
        for r in rows(tape.path / "originals.tsv")
    }
    scans = {}
    spans = []
    registered = tape.path / "flutter/plan.json"
    inv = read(registered)["inventory"] if registered.exists() else {}
    origins = {r["channel"]: r["start_seconds"] for r in inv.get("channels", [])}
    duration = inv.get("duration_seconds", 0.0)
    uncertain = False
    status = "unknown"
    for ch, sha in originals.items():
        path = folder / f"CH{ch:02}.json"
        if (folder / decoder / path.name).exists():
            path = folder / decoder / path.name
        if not path.exists():
            continue
        rec = read(path)
        if (
            rec["channel"] != ch
            or rec["sha256"] != sha
            or rec["strict"] != len(rec["frames"])
        ):
            raise ValueError("Stale original survey")
        if rec.get("decoder_sha256", decoder) != decoder:
            continue
        scans[path.relative_to(folder).as_posix()] = digest(path)
        frames = [[f["t"], f["clock"], f["quality"]] for f in rec["frames"]]
        origin = origins.get(ch, 0.0)
        duration = max(duration, origin + rec["decoded_s"])
        kind = one_tape.irig_coverage(dict(rec, frames=frames), 0, rec["decoded_s"])
        if kind in ("inconsistent", "discontinuous"):
            uncertain = True
        if kind in ("continuous", "partial", "gap", "uncovered"):
            curve = irig_timing.IrigCurve(
                [f[0] for f in frames], [f[1] for f in frames]
            )
            spans.extend(
                (origin + a, origin + b)
                for s in curve.segments
                for a, b in s["covered"]
            )
            if status != "detected":
                status = "detected" if kind == "continuous" else "partial"
    total = cursor = 0.0
    for a, b in sorted(spans):
        total += max(0.0, b - max(cursor, a))
        cursor = max(cursor, b)
    coverage = total / duration if duration else 0.0
    if (
        complete
        and not uncertain
        and status == "unknown"
        and scans
        and len(scans) == len(originals)
    ):
        status = "missing"
    return dict(
        survey=status, coverage=round(100 * coverage, 3) if scans else None, scans=scans
    )


def snapshot(tape, record, archive=None):
    data = encoded(record)
    folder = tape.base / "companions"
    key = sha256(data).hexdigest()
    put(folder / "history" / tape.name / (key + ".json"), data)
    put(folder / (tape.name + ".json"), data, replace=True)
    if archive and archive.is_dir():
        dest = archive / "metadata" / tape.base.name / "companions"
        path = dest / "history" / tape.name / (key + ".json")
        put(path, data)
        if digest(path) != key:
            raise ValueError("Archive decision verification failed")
        put(dest / (tape.name + ".json"), data, replace=True)


def bounds(base, start, stop):
    zero = read(base / "shared/range-zero.json")
    if not zero.get("utc"):
        return dict(get=f"{start:.4f} to {stop:.4f}")
    utc = datetime.fromisoformat(zero["utc"])
    return dict(
        get=f"{start:.4f} to {stop:.4f}",
        utc=" to ".join(
            (utc + timedelta(seconds=t)).isoformat(timespec="milliseconds")
            for t in (start, stop)
        ),
    )


def run(args):
    import one_tape as runner
    import master_catalog
    from flutter_plan_store import planning_lock
    from tape_finalize import journal
    from importlib import import_module
    import companion_fit as fit

    if not args.tape_id or bool(args.sg_reference) != bool(
        getattr(args, "prior", None)
    ):
        raise ValueError(
            "Supply a mission number and pair --sg-reference with a --prior directory"
        )
    number = int(args.tape_id)
    if number == 15 and args.execute:
        raise ValueError("Historical Apollo 15 is protected")
    archive = master_catalog.ARCHIVE
    book = archive / "tape_channel_key.xlsx"
    records = pair.catalog_rows(book, number)
    graph = pair.discover(records)
    if not args.execute:
        for k, edges in graph.items():
            print(k, edges)
        return
    tapes = {k: Tape(ROOT, k) for k in records}
    active = next(iter(tapes.values()))
    work = active.default_work(runner.WORK_ROOT)
    dest = archive / (active.base.name + "_30-Track")
    states, clocks, failures, finished = {}, {}, {}, set()

    from threading import Lock

    remote_slot = Lock()
    genus_workers = getattr(args, "genus_workers", None)

    def stage(k, name, *extra, capacity=None):
        slots = genus_workers if capacity is None else capacity
        command = [
            sys.executable,
            str(Path(runner.__file__)),
            name,
            k,
            "--workers",
            str(slots if name == "genus-census" else args.workers),
            "--backend",
            args.backend,
            *extra,
        ]
        if slots and name in (
            "irig-scan",
            "denoise",
            "crosstalk",
            "flutter",
            "irig-rows",
            "retime",
            "deliver",
        ):
            command.extend(["--genus-workers", str(slots)])
        subprocess.run(command, check=True)

    def size(k):
        tape = tapes[k]
        original = tape.audio(work, "orig_concatenated")
        if original.is_dir():
            return 0, sum(p.stat().st_size for p in original.glob("*.wav"))
        source = runner.INCOMING / f"Hansen-Audio-{k}.zip"
        if not source.is_file():
            return None
        with zipfile.ZipFile(source) as z:
            gaps = []
            groups, _ = import_module("01_hansen_zip").inventory(z, k, gaps)
            total = sum(i.file_size for group in groups.values() for i in group) + sum(
                g["frames"] * 2 for g in gaps
            )
            return total, total

    checked = set()

    def cross_check(k, p):
        key = tuple(sorted((k, p)))
        if key in checked or not {k, p} <= finished or not {k, p} <= clocks.keys():
            return
        checked.add(key)
        try:
            check = fit.cross_check(tapes[k], tapes[p], archive)
            for side, (source, peer) in enumerate(((k, p), (p, k))):
                info = fit.agreement(check, side)
                states[source].setdefault("checks", {})[peer] = dict(
                    evidence=check, agreement=info
                )
                summary = states[source]["summary"]
                summary.update(
                    anchors=info["anchors"],
                    residual=str(info["residual"]),
                    confidence="verified" if info["verified"] else "review",
                )
                if info["companion_intervals"]:
                    summary.update(
                        reference=peer, authority="native + companion on checked edges"
                    )
                if not info["verified"]:
                    summary["review"] = f"Insufficient clock agreement with {peer}"
        except (OSError, ValueError, KeyError) as exc:
            for source in (k, p):
                states[source]["summary"]["review"] = f"Clock comparison pending {exc}"

    def save(k):
        tape = tapes[k]
        state = states[k]
        edges = graph[k]
        summary = state["summary"]
        summary.update(
            candidates=", ".join(edges),
            estimated=", ".join(f"{p} {e['seconds']}" for p, e in edges.items()),
            review=failures.get(k, summary.get("review", "")),
        )
        state["routes"] = {p: pair.route(status(k), status(p)) for p in edges}
        if k in clocks:
            c = clocks[k]
            summary.update(
                verification="verified",
                authority="native + companion on checked edges"
                if summary.get("reference")
                else "native",
                **bounds(tape.base, c["start"], c["stop"]),
            )
            overlaps = {
                p: min(c["stop"], clocks[p]["stop"])
                - max(c["start"], clocks[p]["start"])
                for p in edges
                if p in clocks
            }
            summary.update(
                confirmed=", ".join(p for p, v in overlaps.items() if v > 0),
                measured=", ".join(f"{p} {v}" for p, v in overlaps.items() if v > 0),
            )
            if any(v <= 0 for v in overlaps.values()):
                summary["review"] = "Native clocks do not overlap"
            for peer in edges:
                other = states.get(peer, {}).get("summary", {})
                if k in other.get("confirmed", "").split(", ") and peer not in clocks:
                    summary["confirmed"] = ", ".join(
                        filter(None, [summary["confirmed"], peer])
                    )
                    summary["measured"] = ", ".join(
                        filter(
                            None,
                            [summary["measured"], f"{peer} {other.get('measured')}"],
                        )
                    )
            state["clock"] = c
        summary["dependencies"] = ", ".join(
            peer
            for peer in edges
            if peer not in clocks
            and peer not in summary.get("confirmed", "").split(", ")
        )
        snapshot(Tape(ROOT, k), state, dest)

    def status(k):
        return (
            "verified"
            if k in clocks
            else states.get(k, {}).get("summary", {}).get("survey", "unknown")
        )

    def survey(k):
        if k in states:
            return
        tape = tapes[k]
        state = states[k] = dict(
            tape=k,
            catalog={
                field: records[k].get(field)
                for field in (
                    "Head",
                    "Possible companion",
                    "Label date",
                    "Label start",
                    "Label stop",
                    "GET start (s)",
                    "GET stop (s)",
                    "UTC start",
                    "UTC stop",
                    "First IRIG (UTC)",
                    "Last IRIG (UTC)",
                )
            },
            edges=graph[k],
            summary=dict(
                survey="unknown", authority="tape-relative", verification="unverified"
            ),
        )
        try:
            if journal(tape).exists() and any(
                tape.audio(work, s).exists()
                for s in (
                    "orig_concatenated",
                    "denoised",
                    "crosstalk_removed",
                    "defluttered_shared",
                    "retimed",
                    "final",
                )
            ):
                stage(k, "finalize")
            archived = Tape(dest / "metadata", k)
            if not tape.path.exists() and (archived.path / "archive.json").exists():
                tape = tapes[k] = archived
            clock = pair.native(tape)
            if clock:
                clocks[k] = clock
            if (tape.path / "channels.tsv").exists():
                if not (archived.path / "archive.json").exists():
                    stage(k, "finalize")
                finished.add(k)
            if k not in finished:
                item = size(k)
                if not item:
                    state["summary"]["survey"] = "unavailable"
                    return
                budget([item], shutil.disk_usage(runner.WORK_ROOT).free, 1)
                source = runner.INCOMING / f"Hansen-Audio-{k}.zip"
                if source.is_file():
                    command = [
                        sys.executable,
                        str(Path(runner.__file__)),
                        "ingest",
                        "--zip",
                        str(source),
                    ]
                    subprocess.run(command, check=True)
                try:
                    stage(k, "irig-scan")
                except subprocess.CalledProcessError:
                    evidence = inspect(tape)
                    state["scans"] = evidence.pop("scans")
                    state["summary"].update(evidence)
                    state["incomplete_survey"] = True
                    raise
            evidence = inspect(tape, True)
            state["scans"] = evidence.pop("scans")
            state["summary"].update(evidence)
            if status(k) == "unknown" and k not in finished:
                failures[k] = "Original survey is incomplete or ambiguous"
            if (tape.path / "timing/plan.json").exists() and not clock:
                plan, _ = tape.timing()
                state["summary"]["authority"] = plan["method"]
                if plan["method"] == "companion_speech_v1":
                    state["summary"]["reference"] = ", ".join(
                        r["clock"]["tape"]
                        for r in [
                            plan["evidence"],
                            *plan["evidence"].get("additional", []),
                        ]
                    )
                    solution = read(tape.path / "timing/curve.json")["validation"]
                    state["summary"].update(
                        confirmed=state["summary"]["reference"],
                        authority="companion",
                        confidence="validated",
                        anchors=solution["anchors"],
                        measured=solution["coverage_s"],
                        residual=str(solution["residual_ms"]),
                        **bounds(
                            tape.base,
                            solution["groups"][0][0][1],
                            solution["groups"][-1][-1][1],
                        ),
                    )
        except (
            ValueError,
            OSError,
            KeyError,
            subprocess.CalledProcessError,
            zipfile.BadZipFile,
        ) as exc:
            failures[k] = str(exc)
        finally:
            save(k)

    def remote_census(k, slots):
        # One remote transfer and worker pool even with two local tape jobs.
        with remote_slot:
            stage(k, "genus-census", capacity=slots)

    def restore(k):
        slots = allocation[k]
        try:
            stage(k, "align")
            if (
                slots
                and status(k) == "missing"
                and not (tapes[k].path / "flutter/plan.json").exists()
            ):
                with ThreadPoolExecutor(1) as pool:
                    census_slots = max(1, slots // 3)
                    survey_job = pool.submit(remote_census, k, census_slots)
                    for name in ("denoise", "crosstalk"):
                        stage(
                            k,
                            name,
                            capacity=slots
                            if survey_job.done()
                            else slots - census_slots,
                        )
                    # The Genus coordinator verifies and publishes every block.
                    # Never start the local assessment against a partial transfer.
                    survey_job.result()
            else:
                stage(k, "denoise", capacity=slots)
                stage(k, "crosstalk", capacity=slots)
            stage(k, "flutter", capacity=slots)
            if status(k) in ("partial", "detected", "verified"):
                stage(k, "timing", capacity=slots)
                clock = pair.native(tapes[k])
                if not clock:
                    raise ValueError("No independently verified clock")
                clocks[k] = clock
            if k in clocks:
                stage(k, "transcribe")
                stage(k, "irig-rows", capacity=slots)
                clocks[k] = pair.native(tapes[k])
        except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as exc:
            failures[k] = str(exc)

    def complete(k):
        if k in failures or k in finished or status(k) in ("unknown", "unavailable"):
            return
        tape = tapes[k]
        summary = states[k]["summary"]
        try:
            if k not in clocks:
                stage(k, "transcribe")
            if k not in clocks and not (tape.path / "timing").exists():
                if any(
                    status(p) == "unknown" or states[p].get("incomplete_survey")
                    for p in graph[k]
                ):
                    raise ValueError("Awaiting original companion survey")
                candidates = [p for p in graph[k] if p in clocks]
                best = None
                verified = []
                for p in candidates:
                    try:
                        result, binding, heads, channels = fit.align(
                            tape, work, tapes[p], archive, args.workers, args.head_rows
                        )
                        states[k].setdefault("alignments", {})[p] = dict(
                            result=result, binding=binding
                        )
                        if result["validated"]:
                            verified.append((result, binding, heads, channels))
                        if not best or (result["validated"], result["coverage_s"]) > (
                            best[0]["validated"],
                            best[0]["coverage_s"],
                        ):
                            best = result, binding, heads, channels
                    except (OSError, KeyError, ValueError) as exc:
                        states[k].setdefault("holds", {})[p] = str(exc)
                if states[k].get("holds"):
                    summary["review"] = str(states[k]["holds"])
                if verified:
                    best = fit.combine(verified)
                if best:
                    result, binding, heads, channels = best
                    p = binding["clock"]["tape"]
                    summary.update(
                        reference=", ".join(s[1]["clock"]["tape"] for s in verified)
                        or p,
                        confidence="validated" if result["validated"] else "review",
                        anchors=result["anchors"],
                        residual=str(result["residual_ms"]),
                        measured=result["coverage_s"],
                    )
                    if result["validated"]:
                        summary["confirmed"] = summary["reference"]
                        if not args.select_companion:
                            raise ValueError(
                                "Experimental solution retained for validation"
                            )
                        with planning_lock(tape.processing / "jobs" / k):
                            runner.mission_reference(
                                tape, tapes[p].base / "shared/range-zero.json"
                            )
                            fit.solution(tape, *best)
                        a, b = result["groups"][0][0][1], result["groups"][-1][-1][1]
                        summary.update(authority="companion", **bounds(tape.base, a, b))
                if not (tape.path / "timing").exists():
                    options = []
                    if args.sg_reference and args.prior:
                        options = [
                            "--sg-reference",
                            str(args.sg_reference),
                            "--prior",
                            str(args.prior / f"{k}.json"),
                        ]
                    stage(k, "timing", *options)
                    summary["authority"] = tape.timing()[0]["method"]
            save(k)
            for command in ("retime", "mapping", "deliver"):
                stage(k, command)
            finished.add(k)
        except (
            ValueError,
            OSError,
            KeyError,
            RuntimeError,
            subprocess.CalledProcessError,
        ) as exc:
            failures[k] = str(exc)
        save(k)

    with planning_lock(active.processing / "jobs" / "mission-queue"):
        restored = set()
        for k, edges in graph.items():
            group = [
                k,
                *sorted(
                    edges,
                    key=lambda p: (
                        not edges[p]["assigned"],
                        -(edges[p]["seconds"] or 0),
                    ),
                ),
            ]
            for p in group:
                survey(p)
            pending = [
                p
                for p in group
                if p not in restored | finished
                and p not in failures
                and status(p) not in ("unknown", "unavailable")
            ]
            # In serial mode finish a potential clock before starting the
            # recipient. In parallel only restoration can run ahead.
            rank = {"verified": 0, "detected": 1, "partial": 2, "missing": 3}
            pending.sort(key=lambda p: rank[status(p)])
            for i in range(0, len(pending), args.jobs):
                batch = pending[i : i + args.jobs]
                try:
                    budget(
                        [size(p) for p in batch],
                        shutil.disk_usage(runner.WORK_ROOT).free,
                        len(batch),
                    )
                    allocation = {
                        p: len(range(j, genus_workers or 0, len(batch)))
                        for j, p in enumerate(batch)
                    }
                    with ThreadPoolExecutor(len(batch)) as pool:
                        list(pool.map(restore, batch))
                except (OSError, ValueError) as exc:
                    for p in batch:
                        failures[p] = str(exc)
                restored.update(batch)
                for p in batch:
                    if p in clocks and p not in finished:
                        complete(p)
            if k not in clocks:
                complete(k)
            for p in edges:
                cross_check(k, p)
            for p in group:
                save(p)
        for k in states:
            save(k)
        try:
            master_catalog.publish()
        except PermissionError:
            failures["catalog"] = (
                "Close the master workbook and run one_tape.py master-catalog"
            )
    if failures:
        raise ValueError(f"Mission holds {failures}")
