"""Rolling mission scheduler. Stage subprocesses retain one_tape locking and recovery."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
from collections import Counter
from contextlib import contextmanager
from copy import deepcopy
from importlib import import_module
from uuid import uuid4
import argparse
import json
import os
import re
import shutil
import signal
import sys
import time
import zipfile

from mission_process import DRAINED, Stage
from mission_batch import PASSES, TRANSFERS, constrain
from mission_resources import Allocator, BULK_IO, GIB, REMOTE, genus_limits, identity, remaining
from tape_metadata import Tape, ROOT, read, digest, encoded, put, rows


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


def portable_decision(record):
    """Keep diagnostic paths in local logs. Never alter scientific bindings."""
    def diagnostic(value):
        return re.sub(r"(?:[a-zA-Z]:[\\/]|\\\\|//).*$", "[local path]", value, flags=re.S)

    record = dict(record)
    for name in ("holds", "unavailable"):
        if name in record:
            record[name] = {k: diagnostic(v) for k, v in record[name].items()}
    summary = record.get("summary", {})
    if summary.get("review"):
        record["summary"] = dict(summary, review=diagnostic(summary["review"]))
    return record


def snapshot(tape, record, archive=None):
    data = encoded(portable_decision(record))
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


def genus_stage_limit(value):
    stage, _, count = value.partition("=")
    if stage not in REMOTE | {"genus-census"} or count not in {str(i) for i in range(1, 17)}:
        raise argparse.ArgumentTypeError("Expected a Genus stage and 1-16 workers, e.g. denoise=6")
    return stage, int(count)


def add_options(parser):
    group = parser.add_argument_group("mission-wide limits")
    group.add_argument("--batch", nargs="?", const="all", choices=PASSES,
                       help="stage passes with overlapping denoise tapes, optionally stop after this pass")
    group.add_argument("--plain", action="store_true", help="use line logs instead of the batch dashboard")
    group.add_argument("--retry-reviews", action="store_true",
                       help="repeat batch timing searches even when the same inputs already need review")
    group.add_argument("--genus-stage-limit", type=genus_stage_limit, action="append", default=[],
                       metavar="STAGE=N", help="mission-wide Genus stage cap, repeat for multiple stages")
    group.add_argument("--no-parking", action="store_true", help="leave held working WAVs on F")
    group.add_argument("--resume-tapes", nargs="+", metavar="TAPE",
                       help="ask the running rolling mission to recheck held or failed tapes without restarting")
    group.add_argument("--retry-parked", nargs="+", default=[], metavar="TAPE",
                       help="restore named parked tapes and retry from verified receipts (mission --execute only)")
    for option, default, help_text in (
        ("max-active-tapes", 4, "unfinished tapes including worker waits (--jobs is an alias)"),
        ("max-ingests", 1, "concurrent ZIP extractions"),
        ("ingest-lookahead", 3, "speculative tapes ahead of denoise"),
        ("min-free-gib", 64, "protected working-drive headroom"),
        ("disk-operations", 3, "concurrent bulk file operations (ingest, archive, finalize, park)"),
        ("transcriptions", 1, "concurrent ASR sessions on the GPU"),
        ("hgx-requests", 2, "concurrent HGX or Strata requests"),
        ("genus-transfers", 2, "concurrent Genus transfers"),
    ):
        alias = ["--jobs"] if option == "max-active-tapes" else []
        if option == "hgx-requests":
            alias = ["--strata-requests"]
        group.add_argument("--" + option, *alias, type=int, default=default,
                           help=f"{help_text} (default {default})")


def size(tape, work):
    """Read only the central directory of a new ZIP, no sample extraction."""
    import one_tape

    original = tape.audio(work, "orig_concatenated")
    if original.is_dir():
        return 0, sum(p.stat().st_size for p in original.glob("*.wav"))
    source = one_tape.source_zip(tape)
    if not source.is_file():
        return None
    with zipfile.ZipFile(source) as archive:
        gaps = []
        groups, _ = import_module("01_hansen_zip").inventory(archive, tape.name, gaps)
        total = sum(i.file_size for group in groups.values() for i in group)
        total += sum(g["frames"] * 2 for g in gaps)
        return total, total


def local_json(record):
    # These records intentionally include local paths, unlike portable evidence.
    return (json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n").encode()


def storage(work):
    while not work.exists() and work != work.parent:
        work = work.parent
    return shutil.disk_usage(work)


def command(args, job):
    import one_tape

    stage = job["stage"]
    resources = job["resources"]
    workers = resources.get("genus" if stage == "genus-census" else "local") or 1
    cmd = [str(Path(one_tape.__file__)), stage, job["tape"], "--workers", str(workers),
           "--backend", args.backend]
    if stage != "genus-census" and resources.get("genus"):
        cmd.extend(["--genus-workers", str(resources["genus"])])
    if stage == "deliver":
        cmd.append("--local-only")
    if stage == "timing" and args.sg_reference:
        cmd.extend(["--sg-reference", str(args.sg_reference), "--prior",
                    str(args.prior / (job["tape"] + ".json"))])
    return cmd


def launch(args, evidence, job):
    stage, k = job["stage"], job["tape"]
    log = Path(job["log"])
    if stage in TRANSFERS:
        cmd = [str(Path(__file__).with_name("batch_scratch.py")), stage, k, str(args.min_free_gib * GIB)]
    elif stage in ("park", "restore"):
        cmd = [str(Path(__file__).with_name("tape_parking.py")), stage, k, "--reason", job["reason"]]
    elif stage in ("cross-check", "companion"):
        request = log.with_suffix(".request")
        refs = [job["peer"]] if stage == "cross-check" else job["references"]
        config = dict(tape=k, stage=stage, processing=str(Tape(ROOT, k).processing),
                      metadata=str(evidence.tapes[k].base.parent),
                      work=str(evidence.work), archive=str(evidence.archive),
                      roots={p: str(evidence.tapes[p].base.parent) for p in refs},
                      workers=job["resources"]["local"], select=args.select_companion,
                      sg_reference=str(args.sg_reference) if args.sg_reference else None,
                      prior=str(args.prior / (k + ".json")) if args.prior else None)
        put(request, local_json(config))
        cmd = [str(Path(__file__).with_name("mission_match.py")), str(request)]
    else:
        cmd = command(args, job)
        if stage == "ingest" and evidence.info[k]["source"]:
            cmd[2:3] = ["--zip", evidence.info[k]["source_path"]]
    env = dict(os.environ, AIRT_MISSION_STAGE=stage, AIRT_GENUS_TRANSFERS=str(args.genus_transfers),
               AIRT_RECLAIM_AFTER_FLUTTER="1" if stage == "flutter" else "0",
               PYTHONUTF8="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    if stage == "restore":
        env["AIRT_PARKING_RESERVE"] = str(int(args.min_free_gib * GIB))
    if getattr(args, "batch", None) and stage in ("denoise", "crosstalk", "flutter", "retime", "deliver"):
        env["AIRT_BATCH_LIMITS"] = str(log.with_suffix(".limits"))
        if stage == "denoise":
            job["target"] = {h: job["resources"].get(h, 0) for h in ("local", "genus")}
            put(log.with_suffix(".limits"), local_json(job["target"]))
        return Stage(cmd, env, log)
    if stage == "denoise":
        env.update(AIRT_LOCAL_GRANT=str(log.with_suffix(".local-grant")),
                   AIRT_LOCAL_LIMIT=str(args.workers))
    if stage == "denoise" and args.genus_workers:
        env.update(AIRT_GENUS_GRANT=str(log.with_suffix(".grant")),
                   AIRT_GENUS_LIMIT=str(genus_limits(args)["denoise"]))
    return Stage(cmd, env, log)


def apply_match(evidence, job):
    k = job["tape"]
    result = read(Path(job["log"]).with_suffix(".result"))
    if job["stage"] == "companion":
        state = evidence.states[k]
        state["summary"].update(result.pop("summary"))
        hold = result.pop("hold", None)
        state.update(result, companion_attempted=job["references"])
        return hold
    p = job["peer"]
    for (source, peer), info in zip([(k, p), (p, k)], result["agreement"], strict=True):
        state = evidence.states[source]
        state.setdefault("checks", {})[peer] = dict(evidence=result["check"], agreement=info)
        summary = state["summary"]
        summary.update(anchors=info["anchors"], residual=str(info["residual"]),
                       confidence="verified" if info["verified"] else "review")
        if info["companion_intervals"]:
            summary.update(reference=peer, authority="native + companion on checked edges")
        if not info["verified"]:
            summary["review"] = f"Insufficient clock agreement with {peer}"


def current_progress(processing, job):
    from dashboard_progress import enrich_progress

    path = processing / "jobs" / job["tape"] / "stages" / (job["stage"] + ".json")
    try:
        data = read(path)
        if data["started"] >= job["started"]:
            enrich_progress(processing, data)
            return data
    except (OSError, ValueError, KeyError):
        pass
    return job.get("progress") or dict(tape=job["tape"], stage=job["stage"],
                                       updated=job["started"], since=job["started"], done=0,
                                       total=0, status="running", unit="", detail="Preflight")


def last_error(job, code):
    try:
        with Path(job["log"]).open("rb") as f:
            f.seek(max(0, f.seek(0, 2) - 4096))
            text = f.read().decode("utf8", "replace").strip().splitlines()
            if text:
                return text[-1][:500]
    except OSError:
        pass
    return f"Unexpected worker exit {code}"


RETRY_DELAYS = (30, 120, 300)


def temporary_failure(stage, message):
    """Allow only explicit unavailability. Evidence and identity failures stay held."""
    message = message.removeprefix("HOLD ")
    if re.match(r"^(?:(?:OSError|PermissionError): )?\[WinError (32|33|53|64|121|1231)\]", message):
        return True
    if stage not in ("mapping", "transcribe", "deliver"):
        return False
    return bool(re.fullmatch(
        r"Strata (?:un)?load (?:timed out\. Check the local runtime|failed for [\w-]+\. "
        r"(?:Start the Strata Desktop profile [\w-]+|Strata is busy\. Its pending requests were left intact))"
        r"|Strata endpoint \S+ unreachable: .+", message))


TIMING_REVIEWS = ("timing held · HOLD Tape-relative processing retained.",
                   "timing held · HOLD Interval timing retained for review.",
                   "companion held · Interval timing retained for review.")


def source_folders(evidence):
    """Count selected ZIPs, independent of later processing holds."""
    import one_tape

    counts = Counter(Path(d["source_path"]).parent for d in evidence.info.values()
                     if d["source"] and d.get("source_path"))
    originals = evidence.dest / "originals"
    return {path: counts[path] for path in (originals, one_tape.INCOMING)}


def mission_problems(problems):
    """Summarize missing inputs separately from failures that need investigation."""
    missing, review, other = [], [], []
    for k, reason in problems.items():
        if reason.startswith("Source ZIP unavailable "):
            missing.append(k)
        elif reason.startswith(("Timing review unchanged", "Recipient head rows unresolved",
                                "Tape-relative processing retained.", *TIMING_REVIEWS)):
            review.append(k)
        else:
            other.append(f"{k} {reason}")
    lines = ["Mission holds", *other]
    if missing:
        lines.append("Missing ZIPs · " + ", ".join(missing))
    if review:
        lines.append("Timing evidence needed · " + ", ".join(review))
    if not other:
        lines.append("No restart needed until new evidence or sources arrive.")
    return "\n".join(lines)


def transport_failure(job):
    # Only explicit connection or remote capacity failures allow a local retry. Do not silently
    # bypass qualification errors, provenance conflicts or failed hash checks.
    try:
        with Path(job["log"]).open("rb") as f:
            f.seek(max(0, f.seek(0, 2) - 16384))
            tail = f.read().lower()
            # Local channels may keep logging progress long after SSH exits.
            # Never infer a capacity failure from an empty result alone.
            f.seek(0)
            if any(b"Genus scratch space low" in line for line in f):
                return True
    except OSError:
        return False
    return any(marker in tail for marker in (
        b"ssh: connect to host", b"ssh: could not resolve hostname",
        b"connection reset by peer", b"connection timed out", b"broken pipe",
        b"closed by remote host", b"kex_exchange_identification: read:",
        b"banner exchange: connection to ",
    ))


def check_owners(processing, keys):
    from flutter_plan_store import planning_lock

    for k in keys:
        for suffix in ("", "-census"):
            with planning_lock(processing / "jobs" / (k + suffix)):
                pass


@contextmanager
def owner(processing, keys):
    from flutter_plan_store import planning_lock

    with planning_lock(processing / "jobs/mission-queue"):
        check_owners(processing, keys)
        yield


class Dispatcher:
    """One writer owns all scheduling decisions. Children own their stage receipts."""

    def __init__(self, args, evidence, processing):
        self.args = args
        self.evidence = evidence
        self.processing = processing
        self.path = processing / "mission.json"
        self.started = time.time()
        self.telemetry_warning_at = float("-inf")
        self.resources = Allocator(args)
        self.batch = getattr(args, "batch", None)
        self.phase = self.batch
        self.session = uuid4().hex
        self.panel = None
        self.retried = set()
        self.retry_counts = Counter()
        self.retry_at = {}
        self.errors = Counter()
        self.active = {}
        self.failures = {}
        self.holds = {}
        self.parking_attempts = set()
        self.restores = {}
        self.watched = {}
        if not self.batch and args.execute and evidence is not None:
            # Resume an explicitly started transfer after a drain or restart.
            # A completed park still needs an operator-selected retry.
            self.restores.update(dict.fromkeys(k for k, v in evidence.info.items() if v.get("parking") == "restore"))
            self.restores.update(dict.fromkeys(getattr(args, "retry_parked", ()) or ()))
        self.interrupts = 0
        self.events, self.history = [], []
        self.accounted = self.started
        self.performance = dict(local_seconds=0, genus_seconds=0, gpu_seconds=0,
                                reclaimed=0, archived=0, delivered=0)
        self.previous = {}
        self.saved = {}
        self.promoted = set()
        self.warnings = {}
        self.pending_saves = []
        self.remote_retry = 0
        self.shortages = {}
        self.next_probe = self.started + 60
        self.probe = None
        if args.execute and self.path.is_file():
            try:
                old = read(self.path)
                self.events = old["events"][-2000:]
                self.history = old["history"][-2000:]
                self.previous = old["tapes"]
                if not self.batch and evidence is not None and old.get("mission") == processing.name:
                    self.recover_restore_requests(old)
            except (ValueError, KeyError, OSError):
                self.event("", "Previous telemetry unreadable, recovering from receipts")

    def recover_restore_requests(self, old):
        """Recover queue intent only. The parking journal still controls every transfer."""
        if old.get("batch"):
            return
        for job in old.get("queue", []):
            if job.get("stage") != "restore" or job.get("state") not in ("ready", "waiting"):
                continue
            k = job["tape"]
            current = self.evidence.info.get(k, {})
            prior = self.previous.get(k, {})
            if current.get("parking") != "parked" or prior.get("parking") != "parked":
                continue
            if "parking_token" in prior:
                if not prior["parking_token"] or prior["parking_token"] != current.get("parking_token"):
                    continue
            else:
                # Older schedulers published the pending row without a token.
                # Never replay it against a later parking of the same tape.
                marker = self.processing / "parking" / (k + ".json")
                if (not marker.is_file() or marker.stat().st_mtime > old["updated"]
                        or prior.get("parked_bytes") != current.get("parked_bytes")
                        or prior.get("hold") != current.get("hold")):
                    continue
            self.restores[k] = job.get("retry_alignment", False)
            self.event(k, "Recovered queued restore from previous run")

    def interrupt(self, *_):
        self.interrupts += 1

    def event(self, tape, message):
        now = time.time()
        self.events.append(dict(time=now, tape=tape, message=message))
        del self.events[:-2000]
        if not self.panel:
            print(time.strftime("%H:%M:%S", time.localtime(now)), tape, message, flush=True)

    def share_denoise(self):
        """Older tapes get first claim. Undispatched rows can only decrease."""
        free = dict(local=self.args.workers, genus=self.resources.genus_limits["denoise"])
        jobs = [job for job, _ in self.active.values() if job["stage"] == "denoise"]
        # During a resize, younger pools may still hold their previous grants.
        spare = {h: free[h] - sum(j["resources"].get(h, 0) for j in jobs) for h in free}
        for job in jobs:
            progress = job.get("progress") or {}
            slots = job["resources"]
            limits = {}
            for host in free:
                bound = progress.get(host + "_bound", 16)
                if host == "genus" and (self.remote_retry or (job["tape"], "denoise") in self.retried):
                    bound = 0
                held = slots.get(host, 0)
                limits[host] = min(free[host], bound, held + max(0, spare[host]))
            if limits != job.get("target"):
                try:
                    put(Path(job["log"]).with_suffix(".limits"), local_json(limits), replace=True)
                except OSError as error:
                    self.event(job["tape"], f"Retrying worker limit change: {error}")
                else:
                    job["target"] = limits
                    job["remote_used"] = bool(job.get("remote_used") or slots.get("genus") or limits["genus"])
                    job["resize_time"] = time.time()
            # A reduced target does not cancel running channels. Keep their
            # reservations until the pool reports its new limits and usage.
            for host in free:
                target = job["target"][host]
                previous = slots.get(host, 0)
                if progress.get("updated", 0) > job.get("resize_time", 0):
                    for name, pool in (progress.get("hosts") or {}).items():
                        if (name == "Genus") == (host == "genus") and pool["limit"] == target:
                            previous = pool["active"]
                spare[host] += slots.get(host, 0)
                slots[host] = min(progress.get(host + "_bound", 16), max(previous, target))
                spare[host] -= slots[host]
                free[host] = max(0, free[host] - slots[host])

    def controls(self):
        if not self.batch or self.interrupts:
            return
        from mission_controls import commands

        for key in commands(self.processing, self.session):
            if key == "s":
                self.interrupt()
                break
            local = key in "[]"
            attr, minimum = ("workers", 1) if local else ("genus_workers", 0)
            target = (getattr(self.args, attr) or 0) + (1 if key in "]+=" else -1)
            if minimum <= target <= 16:
                setattr(self.args, attr, target)
                self.resources.limits["local" if local else "genus"] = target
                self.resources.genus_limits = genus_limits(self.args)
                self.event("", f"{'Local' if local else 'Genus'} worker limit now {target}")
        self.share_denoise()
        for job, _ in self.active.values():
            stage = job["stage"]
            if stage not in ("crosstalk", "flutter", "retime", "deliver"):
                continue
            limits = dict(local=self.args.workers, genus=self.resources.genus_limits[stage])
            if self.remote_retry or (job["tape"], stage) in self.retried:
                limits["genus"] = 0
            if job.get("target") != limits:
                try:
                    put(Path(job["log"]).with_suffix(".limits"), local_json(limits), replace=True)
                    job["target"] = limits
                    job["remote_used"] = bool(job.get("remote_used") or job["resources"].get("genus") or limits["genus"])
                    for host, count in limits.items():
                        job["resources"][host] = count
                except OSError as error:
                    self.event(job["tape"], f"Retrying worker limit change: {error}")

    def resume_tapes(self):
        """Only the live owner can remove transient holds or admit a restore."""
        if self.interrupts or self.batch:
            return
        from mission_controls import resume_requests

        manual = dict.fromkeys(resume_requests(self.processing, self.session))
        requested = dict.fromkeys(manual, "Resume requested")
        for k, previous in list(self.watched.items()):
            current = self.review_inputs(k)
            if current is None:
                continue
            self.watched[k] = current
            if any(value != previous.get(path) for path, value in current.items()):
                requested.setdefault(k, "Review evidence changed")
        e = self.evidence
        for k, cause in requested.items():
            if (k not in e.info or self.previous.get(k, {}).get("state") not in ("held", "failed")
                    or any(job["tape"] == k for job, _ in self.active.values())):
                self.event(k, "Resume skipped · no longer held or failed")
                continue
            e.states[k].pop("companion_attempted", None)
            e.refresh(k, retry_alignment=k in manual)
            self.saved.pop(k, None)
            self.holds.pop(k, None)
            self.failures.pop(k, None)
            self.shortages.pop(k, None)
            self.parking_attempts.discard(k)
            if e.info[k].get("parking") in ("parked", "restore"):
                # The original evidence is readable only after the copy back.
                self.restores[k] = k in manual
            self.event(k, cause + " · rechecked receipts · " + (e.info[k].get("hold") or "replanning"))

    def review_inputs(self, k):
        import reviewed_intervals

        tape = self.evidence.tapes[k]
        folder = reviewed_intervals.record(tape).parent
        paths = (tape.path / "capture-offsets.json", tape.path / "timing/plan.json",
                 folder / "intervals.json", folder / "reference.json", folder / "markers.json",
                 folder / "motion_gap.json")
        try:
            return {p: digest(p) for p in paths if p.is_file()}
        except OSError:
            return None  # Retry a concurrent publication on the next heartbeat.

    def check_storage(self, pool, now):
        import one_tape

        # The stage preflights remain authoritative. Revisit disconnected
        # shares while other work runs, without polling the NAS on each tick.
        e = self.evidence
        if self.probe and self.probe.done():
            found, ready = self.probe.result()
            for k in ready:
                self.shortages.pop(k, None)
                self.event(k, "Archive capacity recovered")
            for k in found:
                if not any(j[0] == k for j in self.active):
                    e.refresh(k)
                    self.event(k, "Storage reconnected · evidence refreshed")
                    self.saved.pop(k, None)
            self.probe = None
        if self.probe or now < self.next_probe or self.interrupts:
            return
        self.next_probe = now + 60
        offline = [k for k, d in e.info.items() if not d.get("archive_online", True)]
        missing = {k: Path(d["source_path"]) for k, d in e.info.items()
                   if not d["source"] and not d["delivered"] and not d.get("parking") and d.get("source_path")}

        archive_waits = {k: wait["bytes"] for k, wait in self.shortages.items() if wait["archive"]}

        def connected():
            try:
                found = set(offline) if offline and e.archive.is_dir() else set()
                ready = set()
                if archive_waits:
                    free = shutil.disk_usage(e.archive).free
                    ready = {k for k, size in archive_waits.items() if size <= free}
                for k, path in missing.items():
                    if (e.dest / "originals" / path.name).is_file() or (one_tape.INCOMING / path.name).is_file():
                        found.add(k)
                return found, ready
            except OSError:
                return set(), set()

        if offline or missing or archive_waits:
            self.probe = pool.submit(connected)

    def rebalance_local(self, active):
        """Return unused tail slots and let running denoises grow before new admissions."""
        jobs = [j for j in active if j["stage"] == "denoise"
                and (j.get("progress") or {}).get("status") == "running"
                and "local_bound" in j["progress"]]
        for job in jobs:
            slots = job["resources"]
            # This upper bound only falls, even while grants are in transit.
            slots["local"] = min(slots["local"], job["progress"]["local_bound"])
        free = self.resources.limits["local"] - sum(j["resources"].get("local", 0) for j in active)
        for job in jobs:
            if self.interrupts or free <= 0:
                break
            current = job["resources"]["local"]
            extra = min(free, job["progress"]["local_bound"] - current)
            if extra <= 0:
                continue
            try:
                put(Path(job["log"]).with_suffix(".local-grant"), local_json(current + extra), replace=True)
            except OSError:
                continue
            job["resources"]["local"] += extra
            free -= extra
            self.event(job["tape"], f"Denoise expanded to {current + extra} Proprius workers")

    def rebalance_genus(self, active):
        """Grow running pools before admitting another tape. Never revoke live work."""
        jobs = [j for j in active if j["stage"] == "denoise"
                and (j.get("progress") or {}).get("status") == "running"
                and "remote_queue" in j["progress"]]
        for job in jobs:
            progress = job["progress"]
            if not progress["remote_queue"]:
                # The worker's queue only shrinks. No further dispatch is possible.
                outstanding = list(progress["channel_hosts"].values()).count("Genus")
                job["resources"]["genus"] = min(outstanding, job["resources"].get("genus", 0))
        if self.remote_retry or self.interrupts:
            return
        free = self.resources.limits["genus"] - sum(j["resources"].get("genus", 0) for j in active)
        denoise_used = sum(j["resources"].get("genus", 0) for j in active if j["stage"] == "denoise")
        free = min(free, self.resources.genus_limits["denoise"] - denoise_used)
        for job in jobs:
            if free <= 0:
                break
            progress = job["progress"]
            if not progress["remote_queue"]:
                continue
            current = job["resources"].get("genus", 0)
            # Allow for grants still in transit to the stage.
            demand = progress["remote_queue"] + progress["remote_limit"] - current
            extra = min(free, demand)
            if extra <= 0:
                continue
            try:
                put(Path(job["log"]).with_suffix(".grant"), local_json(current + extra), replace=True)
            except OSError:
                continue  # Atomic publication failed. Retry on the next heartbeat.
            job["resources"]["genus"] = current + extra
            free -= extra
            self.event(job["tape"], f"Denoise expanded to {current + extra} Genus workers")

    def plan(self, now):
        evidence = self.evidence
        disk = storage(evidence.work)
        for k, (stage, when) in list(self.retry_at.items()):
            if now >= when and not self.interrupts:
                del self.retry_at[k]
                evidence.refresh(k)
                self.event(k, f"{stage} retry · rechecked receipts")
        for k, wait in list(self.shortages.items()):
            if not wait["archive"] and disk.free >= wait["bytes"]:
                del self.shortages[k]
                self.event(k, "Working capacity recovered")
        for k, reason in list(self.holds.items()):
            if reason.startswith(TIMING_REVIEWS) and evidence.new_reference(k):
                del self.holds[k]
                self.event(k, "New verified companion available · reopening timing")
        blocked = self.failures | self.holds
        decisions = [j for j in evidence.decisions(blocked) if j["tape"] not in blocked]
        for k, reason in blocked.items():
            decisions.append(dict(tape=k, stage=reason.partition(" ")[0], priority=9,
                                  reason=reason, state="failed" if k in self.failures else "held"))
        # A single restore at a time, with normal disk reservations and
        # tape locks. Other slots can keep working during a long D: read.
        restore = next((k for k in self.restores if k not in blocked
                        and evidence.info[k].get("parking") in ("parked", "restore")), None)
        for row in decisions:
            k = row["tape"]
            if k == restore:
                row.update(stage="restore", state="ready", priority=1, reason="Restore and verify parked WAVs")
            elif k in self.restores and k not in blocked and evidence.info[k].get("parking") in ("parked", "restore"):
                row.update(stage="restore", state="waiting", priority=1, reason=f"Waiting to restore after {restore}")
            if row["stage"] == "restore" and self.restores.get(k):
                row["retry_alignment"] = True
            if row["tape"] in self.retry_at:
                stage, when = self.retry_at[row["tape"]]
                row.update(state="waiting", resource_wait=True,
                           reason=f"Automatic {stage} retry in {max(0, int(when-now))}s")
                continue
            wait = self.shortages.get(row["tape"])
            if wait and row["state"] == "ready":
                row.update(state="waiting", reason=wait["reason"], resource_wait=True)
            if row["priority"] == 2 and row["state"] == "ready":
                key = identity(row)
                if key not in self.promoted and self.args.execute:
                    self.event(row["tape"], f"Promoted {row['stage']} · {row['reason']}")
                    self.promoted.add(key)
        active = [j for j, _ in self.active.values()]
        if self.batch:
            self.phase = constrain(self.batch, decisions, active, evidence.info)
        elif not self.args.no_parking and self.args.tape_id != "15":
            for row in decisions:
                k = row["tape"]
                info = evidence.info[k]
                if (row["state"] == "held" and k not in self.parking_attempts
                        and not info["delivered"] and "deliver" not in info["done"]
                        and k not in getattr(evidence, "clocks", {})
                        and not info.get("interval_clock")
                        and (info.get("parking") == "park" or (
                            not info.get("parking") and "ingest" in info["done"]
                            and (not info.get("hold") or info.get("alignment_review"))
                            and info["disk"].get("orig_concatenated")))):
                    row.update(stage="park", state="ready", priority=1)
        if self.remote_retry and now >= self.remote_retry:
            self.remote_retry = 0
            self.event("", "Genus retry window open")
        if self.args.execute and not self.batch:
            self.rebalance_local(active)
            if self.resources.limits["genus"]:
                self.rebalance_genus(active)
        local_retry = any((d["tape"], d["stage"]) in self.retried and d["state"] == "ready"
                          for d in decisions)
        return self.resources.plan(decisions, active, evidence.info, disk, now,
                                   remote=not (self.remote_retry or local_retry))

    def start(self, row):
        now = time.time()
        k, stage = row["tape"], row["stage"]
        if stage == "park":
            self.parking_attempts.add(k)
        path = self.processing / "jobs" / k / "logs" / f"{time.time_ns()}-{stage}.log"
        job = dict(row, started=now, log=str(path))
        try:
            process = launch(self.args, self.evidence, job)
        except (OSError, ValueError) as error:
            self.failures[k] = f"{stage} launch failed: {error}"
            self.event(k, self.failures[k])
            return
        self.active[identity(job)] = job, process
        self.resources.since.pop(identity(job), None)
        slots = ", ".join(f"{v} {r}" for r, v in job["resources"].items() if v)
        source = self.evidence.info[k].get("source_path") if stage == "ingest" else None
        self.event(k, f"{stage} started · {slots}" + (f" · {source}" if source else ""))

    def finish(self, job, code):
        k, stage = job["tape"], job["stage"]
        e = self.evidence
        before = e.info[k]
        drained = code == DRAINED and self.interrupts and Path(job["log"]).with_suffix(".drain").exists()
        problem = last_error(job, code) if code and not drained else None
        hold = False
        try:
            if not code and not job.get("stopped") and stage in ("companion", "cross-check"):
                problem = apply_match(e, job)
                hold = bool(problem)
            if stage == "restore" and not code and self.restores.get(k):
                e.refresh(k, retry_alignment=True)
            elif stage != "cross-check" and (stage != "companion" or self.args.select_companion):
                e.refresh(k)
            after = e.info[k]
            if stage in TRANSFERS and not code:
                action, name = stage.split("-", 1)
                if (after.get("hold") or name not in after.get("cached", {})
                        or action == "fetch" and name in after["cold"]):
                    raise ValueError(after.get("hold") or "Incomplete scratch transfer")
            elif stage == "restore" and not code:
                self.restores.pop(k, None)
                if after.get("parking") or "ingest" not in after["done"]:
                    raise ValueError(after.get("hold") or "Incomplete restoration from parking")
            elif stage == "park" and not code:
                if after.get("parking") != "parked":
                    raise ValueError("Missing parked inventory")
                self.holds[k] = after["hold"]
            else:
                if problem and code and problem.startswith("HOLD "):
                    hold = True
                if not problem and after.get("hold"):
                    hold, problem = True, after["hold"]
                if not drained and not problem and stage not in ("companion", "cross-check") and stage not in after["done"]:
                    problem = "Stage exited without complete verified receipts"
        except (ValueError, RuntimeError, OSError, KeyError, TypeError) as exc:
            problem = f"Evidence refresh failed: {exc}"
        after = e.info[k]
        amount = 0
        if stage == "park" and not problem:
            amount = after["parked_bytes"]
        progress = current_progress(self.processing, job)
        if not before["delivered"] and after["delivered"]:
            self.performance["delivered"] += 1
        if stage == "archive":
            amount = progress.get("written", 0)
            self.performance["archived"] += amount
        if stage in ("flutter", "finalize"):
            amount = progress.get("reclaimed", 0)
            self.performance["reclaimed"] += amount
        status = "complete"
        deficit = re.search(r"requires (\d+) bytes, available (\d+) bytes", problem or "")
        if job.get("stopped"):
            status = "interrupted"
            self.event(k, f"{stage} interrupted by fast stop")
        elif drained and not problem:
            status = "interrupted"
            self.event(k, f"{stage} drained · resume from verified receipts")
        elif code and deficit and stage not in TRANSFERS and int(deficit[1]) > int(deficit[2]):
            self.shortages[k] = dict(bytes=int(deficit[1]), archive=problem.startswith("HOLD archive "),
                                     reason=f"Waiting for disk space · {problem}")
            self.event(k, self.shortages[k]["reason"])
            status = "waiting"
        elif (code and (job["resources"].get("genus") or job.get("remote_used"))
              and transport_failure(job) and not self.interrupts and (k, stage) not in self.retried):
            self.retried.add((k, stage))
            self.remote_retry = time.time() + 600
            self.event(k, f"{stage} lost Genus · retrying from receipts locally, remote paused for 10 min")
            status = "interrupted"
        elif (code and problem and not self.interrupts
              and (not after.get("hold") or stage == "restore" and after.get("parking") in ("parked", "restore"))
              and temporary_failure(stage, problem) and self.retry_counts[k, stage] < len(RETRY_DELAYS)):
            delay = RETRY_DELAYS[self.retry_counts[k, stage]]
            self.retry_counts[k, stage] += 1
            self.retry_at[k] = (stage, time.time() + delay)
            self.event(k, f"{stage} unavailable · retry in {delay}s · {problem}")
            status = "waiting"
        elif problem:
            status = "held" if hold else "failed"
            reason = f"{stage} {status} · {problem}"
            (self.holds if hold else self.failures)[k] = reason
            self.event(k, reason)
            if self.batch and (not hold or stage in TRANSFERS):
                self.errors[reason] += 1
                if self.errors[reason] >= 2:
                    self.event("", "Repeated batch failure. Draining for inspection.")
                    self.interrupt()
        else:
            detail = ""
            if stage == "park":
                detail = f" · {amount / GIB:.2f} GiB on D · {job['reason']}"
            if stage in ("archive", "finalize") or (stage == "flutter" and amount):
                detail = f" · {amount / GIB:.2f} GiB " + ("written and verified" if stage == "archive" else "reclaimed")
            if stage in ("irig-scan", "timing", "companion", "cross-check"):
                s = e.states[k]["summary"]
                detail = " · " + str(s.get("review") or s.get("confidence") or
                                     s.get("authority" if stage == "timing" else "survey"))
            self.event(k, f"{stage} complete{detail}")
        self.history.append(dict(tape=k, stage=stage, started=job["started"], ended=time.time(),
                                 status=status, resources=job["resources"], bytes=amount, log=job["log"]))
        del self.history[:-2000]

    def save_decisions(self, writer):
        e = self.evidence
        for k, state in e.states.items():
            if e.info[k].get("parking"):
                continue
            # Persist each distinct decision once, in order, outside tape trees.
            record = dict(state, summary=state["summary"].copy())
            if k in self.holds or k in self.failures:
                record["summary"]["review"] = self.holds.get(k) or self.failures[k]
            if self.saved.get(k) == record:
                continue
            record = self.saved[k] = deepcopy(record)
            self.pending_saves.append((k, writer.submit(snapshot, Tape(ROOT, k), record, e.dest)))
        self.collect_saves()

    def collect_saves(self):
        pending = []
        for k, future in self.pending_saves:
            if not future.done():
                pending.append((k, future))
            elif future.exception():
                message = f"Companion metadata pending: {future.exception()}"
                self.warnings[k] = message
                self.event(k, message)
            elif k in self.warnings:
                self.warnings.pop(k)
                self.event(k, "Companion metadata recovered")
        self.pending_saves = pending

    def frame(self, queue, disk, now):
        import genus_jobs

        e = self.evidence
        folders = source_folders(e)
        used = Counter()
        active = []
        for job, _ in self.active.values():
            used.update(job["resources"])
            job["progress"] = current_progress(self.processing, job)
            active.append(job)
        transfers = genus_jobs.active_transfers(self.processing)
        used["transfers"] = len(transfers)
        records = {}
        for k, info in e.info.items():
            jobs = [j["stage"] for j in active if j["tape"] == k]
            next_job = next((d for d in queue if d["tape"] == k), None)
            if jobs:
                state, reason = "active", " + ".join(jobs)
            elif next_job:
                state, reason = next_job["state"], next_job["reason"]
            elif info["delivered"]:
                state, reason = "complete", "Verified archive"
            else:
                state, reason = "held", info.get("hold") or "No eligible stage"
            summary = e.states[k]["summary"]
            if state == "complete" and summary.get("review"):
                state, reason = "held", summary["review"]
            records[k] = dict(info, state=state, reason=reason, summary=summary)
            if not self.batch and state in ("held", "failed") and info["started"] and not info["delivered"]:
                if k not in self.watched:
                    baseline = self.review_inputs(k)
                    if baseline is not None:
                        self.watched[k] = baseline
            else:
                self.watched.pop(k, None)
            previous = self.previous.get(k, {})
            if state != previous.get("state"):
                if state in ("held", "failed") and k not in self.holds | self.failures:
                    self.event(k, reason)
                if state == "active" and previous.get("state") in ("held", "failed"):
                    self.event(k, "Retrying from checked receipts")
        self.previous = records
        status = "running"
        if self.interrupts:
            status = "draining" if active else "idle"
        elif not active:
            if any(q.get("resource_wait") for q in queue):
                status = "waiting for resources"
            elif any(q["state"] == "waiting" for q in queue):
                status = "waiting for dependencies"
            elif self.warnings or any(r["state"] != "complete" for r in records.values()):
                status = "completed with holds"
            else:
                status = "completed"
        return dict(mission=self.processing.name, started=self.started, updated=now, pid=os.getpid(),
                    resume_session=self.session if not self.batch and (active or self.retry_at) and not self.interrupts else None,
                    batch=self.batch, phase=self.phase, control_session=self.session if self.batch and (active or self.retry_at) and not self.interrupts else None,
                    state=status, active=active, tapes=records, order=list(e.records), queue=queue,
                    disk_stages=sorted(BULK_IO),
                    storage=disk, limits=self.resources.limits, used=dict.fromkeys(self.resources.limits, 0) | dict(used),
                    genus_limits=self.resources.genus_limits,
                    transfer_queue=genus_jobs.active_transfers(self.processing, queued=True),
                    transfers=transfers, performance=self.performance, events=self.events, history=self.history,
                    warnings=self.warnings | ({"genus": "Genus transport unavailable. Retrying locally"}
                                              if self.remote_retry else {}),
                    paths=dict(work=str(e.work), archive=str(e.archive),
                               source=str(max(folders, key=folders.get)), metadata=str(ROOT)))

    def publish(self, queue, disk, now):
        frame = self.frame(queue, disk, now)
        data = local_json(frame)
        for delay in (.025, .050, .100, 0):
            try:
                put(self.path, data, replace=True)
            except OSError as error:
                # A Windows reader can briefly prevent replacement of the live snapshot.
                if delay and getattr(error, "winerror", None) in (5, 32):
                    time.sleep(delay)
                    continue
                if now - self.telemetry_warning_at >= 30:
                    print(f"Scheduler telemetry pending: {error}", file=sys.stderr)
                    self.telemetry_warning_at = now
            break
        return frame

    def run(self):
        import master_catalog

        if self.batch and not self.args.plain and sys.stdout.isatty() and sys.stdin.isatty() and os.name == "nt":
            from mission_controls import Panel
            self.panel = Panel(int(self.args.tape_id))
        self.event("", "Mission scheduler started")
        for folder, count in source_folders(self.evidence).items():
            self.event("", f"{count} source ZIPs selected from {folder}")
        handler = signal.signal(signal.SIGINT, self.interrupt)
        try:
            with ThreadPoolExecutor(1) as writer:
                frame = self.loop(writer)
            self.collect_saves()
            if not self.interrupts:
                try:
                    master_catalog.publish()
                except (OSError, ValueError, RuntimeError) as exc:
                    self.warnings["catalog"] = f"Retry one_tape.py master-catalog: {exc}"
                    self.event("", self.warnings["catalog"])
            self.event("", "Scheduler stopped" if self.interrupts else "Scheduling finished")
            frame = self.publish(frame["queue"], frame["storage"], time.time())
        finally:
            if self.panel:
                self.panel.close()
            for _, process in self.active.values():
                process.stop()
            signal.signal(signal.SIGINT, handler)
        if self.interrupts:
            raise SystemExit(130)
        problems = {k: d["reason"] for k, d in frame["tapes"].items() if d["state"] != "complete"}
        problems.update(self.warnings)
        if problems:
            raise ValueError(mission_problems(problems))

    def loop(self, writer):
        last_interrupt = 0
        while True:
            self.controls()
            self.resume_tapes()
            now = time.time()
            for job, _ in self.active.values():
                for host in ("local", "genus", "gpu"):
                    self.performance[host + "_seconds"] += (
                        job["resources"].get(host, 0) * (now - max(self.accounted, job["started"])))
            self.accounted = now
            if self.interrupts != last_interrupt:
                last_interrupt = self.interrupts
                if last_interrupt == 1:
                    self.event("", "Draining current channels and active non-channel work. Press Ctrl+C again to stop worker trees.")
                else:
                    self.event("", "Fast stop requested. Recheck receipts on restart.")
                    for job, process in self.active.values():
                        if process.poll() is None:
                            job["stopped"] = True
                            process.stop()
            # Notify every pool before a finished stage can trigger a slow evidence refresh.
            if self.interrupts == 1:
                for job, process in self.active.values():
                    try:
                        process.drain()
                    except OSError as error:
                        print(f"Retrying drain request for {job['tape']}: {error}", file=sys.stderr)
            for key, (job, process) in list(self.active.items()):
                code = process.poll()
                if code is not None:
                    del self.active[key]
                    self.finish(job, code)
            self.check_storage(writer, time.time())
            selected, queue, disk = self.plan(time.time())
            self.save_decisions(writer)
            for row in selected:
                if self.interrupts:
                    break
                self.start(row)
                queue.remove(row)
            frame = self.publish(queue, disk, time.time())
            self.draw(True)
            if not self.active:
                if self.interrupts or (not selected and not self.retry_at):
                    return frame
                if selected:
                    continue
            # Wait for any child or a heartbeat. No join on a batch of stages.
            for _ in range(10):
                self.draw(False)
                if last_interrupt != self.interrupts or any(p.poll() is not None for _, p in self.active.values()):
                    break
                time.sleep(.15)

    def draw(self, refresh):
        if self.panel:
            try:
                if self.panel.draw(refresh):
                    return
            except Exception as exc:
                self.warnings["display"] = str(exc)
            self.panel.close()
            self.panel = None
            self.event("", "Dashboard detached. Processing continues.")


def preview(dispatcher):
    evidence = dispatcher.evidence
    selected, queue, disk = dispatcher.plan(time.time())
    print(f"{dispatcher.processing.name} · read-only plan after exclusive takeover")
    if dispatcher.batch:
        storage = "" if dispatcher.processing.name == "Apollo_15" else " · D scratch and final WAVs · O final ZIPs"
        print(f"Stage batches through {dispatcher.batch} · current pass {dispatcher.phase}{storage}")
    now = time.time()
    files = [*dispatcher.processing.glob("jobs/*/status.json"),
             *dispatcher.processing.glob("jobs/*/stages/*.json")]
    for path in files:
        try:
            record = read(path)
            if record["status"] == "running" and now - record["updated"] < 45:
                print(f"Live work observed: {record['tape']} {record['stage']} · "
                      "replan after it stops, before execution")
        except (ValueError, KeyError, OSError):
            continue
    print(f"{len(evidence.info)} known, {sum(i['source'] for i in evidence.info.values())} available ZIPs, "
          f"{sum(i['delivered'] for i in evidence.info.values())} verified archives")
    for folder, count in source_folders(evidence).items():
        print(f"{count} source ZIPs selected from {folder}")
    print("Limits", dispatcher.resources.limits)
    if dispatcher.resources.limits["genus"]:
        print("Genus stage limits", dispatcher.resources.genus_limits)
    print("Work GiB", {k: round(v / GIB, 2) for k, v in disk.items() if isinstance(v, int)})
    for k, info in evidence.info.items():
        summary = evidence.states[k]["summary"]
        print(f"{k} ZIP {'yes' if info['source'] else 'no'} · reuse {', '.join(info['done']) or 'none'} · "
              f"{remaining(info) / GIB:.1f} GiB remaining · {summary['survey']} · {summary['authority']} · "
              f"candidates {', '.join(evidence.graph[k]) or 'none'}")
    for row in queue:
        allocation = dict(row.get("resources", {}))
        print(f"{row['priority']} {row['tape']} {row['stage']} {row['state']} {row['reason']}",
              allocation or "")
    print("Proposed first dispatch", ", ".join(f"{r['tape']} {r['stage']}" for r in selected) or "none")


def restore_parked(evidence, names, reserve):
    """Called under the mission lock, before starting any workers."""
    from flutter_plan_store import planning_lock
    from tape_parking import STORE, marker, transfer

    pending = []
    for name in dict.fromkeys(names):
        if name not in evidence.records:
            raise ValueError(f"Unknown tape for this mission: {name}")
        tape = evidence.tapes[name]
        if not marker(tape).exists():
            print(f"{name} already outside parking, skipping restore", flush=True)
            continue
        if evidence.info[name].get("parking") not in ("parked", "restore"):
            raise ValueError(f"Check parking record before restoring {name}")
        pending.append(tape)
    for tape in pending:
        jobs = tape.processing / "jobs"
        print(f"Restoring and verifying {tape.name} from D to F", flush=True)
        with (planning_lock(jobs / tape.name), planning_lock(jobs / (tape.name + "-census")),
              planning_lock(tape.processing.parent / "parking-drive")):
            transfer(tape, evidence.work, STORE, "restore", reserve=reserve)
        evidence.refresh(tape.name)


def run(args):
    from mission_evidence import Evidence

    if not args.tape_id or bool(args.sg_reference) != bool(args.prior):
        raise ValueError("Supply a mission number and pair --sg-reference with a --prior directory")
    number = int(args.tape_id)
    if number == 15 and args.execute:
        raise ValueError("Historical Apollo 15 is protected")
    if args.min_free_gib < 0 or min(args.max_active_tapes, args.max_ingests, args.disk_operations,
                                    args.transcriptions, args.hgx_requests, args.genus_transfers,
                                    args.ingest_lookahead) < 1:
        raise ValueError("Use positive resource limits and a nonnegative disk reserve")
    processing = Tape(ROOT, f"A{number}_T0").processing
    if getattr(args, "resume_tapes", None):
        from mission_controls import request_resume
        return request_resume(processing, args.resume_tapes)
    if not args.execute:
        return preview(Dispatcher(args, Evidence(args), processing))
    with owner(processing, ()):
        evidence = Evidence(args)
        check_owners(processing, evidence.records)
        if getattr(args, "retry_parked", None):
            for key in args.retry_parked:
                if key not in evidence.records:
                    raise ValueError(f"Unknown tape for this mission: {key}")
            if args.batch:
                restore_parked(evidence, args.retry_parked, args.min_free_gib * GIB)
            else:
                args.retry_parked = [k for k in args.retry_parked
                                     if evidence.info[k].get("parking") in ("parked", "restore")]
        return Dispatcher(args, evidence, processing).run()
