"""Monitor one_tape jobs and optional 03/05 cluster coordinators without starting work."""

import argparse
import os
import json
import shutil
import time
import sys
import zipfile
from collections import Counter
from pathlib import Path

from rich import box
from rich.console import Console, Group
from rich.panel import Panel
from rich.progress_bar import ProgressBar
from rich.table import Table
from rich.text import Text

from tape_metadata import ROOT, TAPE, mission, read, rows, processing_root, generation


def clock(seconds):
    if seconds is None:
        return "-"
    minutes, seconds = divmod(max(0, round(seconds)), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{seconds:02}"


def denoise_progress(work, job):
    """Count committed frames on assigned channels, excluding resumed work."""
    for stem, frames in job.get("assigned", {}).items():
        path = work / "checkpoints" / job["tape"] / stem / "checkpoint.json"
        if job.get("audio_root"):
            active = generation(job["audio_root"], ".denoise-staging", job["tape"]) / stem / "checkpoint.json"
            if active.exists():
                path = active
        try:
            cursor = read(path)["cursor"]
        except (OSError, ValueError, KeyError):
            continue
        if 0 < cursor <= frames:
            job["done"] += cursor / frames
    job["done"] = round(job["done"], 4)


def asr(work, job):
    # Match the current tape and invocation. Old sessions may share this work tree.
    for path in sorted((work / "asr_sessions/sessions").glob("*/session.json"), reverse=True):
        session = read(path)
        if session["started_ns"] / 1e9 < job["since"]:
            break
        if job["tape"] not in session["scope"].get("tape", []):
            continue
        job.update(unit="ch-h", total=session["pending_channel_hours"], detail="GPU preparation")
        progress = path.with_name("progress.jsonl")
        if progress.exists():
            with progress.open("rb") as stream:
                for line in stream:
                    if line.endswith(b"\n"):
                        group = json.loads(line)
                        if "done_hours" in group:
                            job.update(done=group["done_hours"], detail=f"GPU group {group['group'] + 1}")
        break


def cluster_job(record, path):
    jobs = record["jobs"]
    if "hosts" in record:
        stage = "05 census"
        hosts = record["hosts"]
        done = record["counts"]["complete"]
        unit = "blocks"
    else:
        stage = "03 denoise"
        busy = Counter(j.get("host") for j in jobs.values() if j["status"] == "running")
        hosts = {name: dict(active=busy[name], limit=limit) for name, limit in record["limits"].items()}
        done = record["complete"]
        unit = "ch"
    active = sorted({k.split("/")[0] for k, j in jobs.items() if j["status"] == "running"})
    errors = sum(j["status"] in ("failed", "interrupted") for j in jobs.values())
    detail = f"{errors} failed or interrupted" if errors else record.get("stop_reason") or ""
    state = "held" if errors and not active else "running"
    return dict(stage=stage, tape=", ".join(active) or path.parent.name,
                updated=record["updated"], since=record["updated"] - record.get("elapsed_seconds", 0),
                status="complete" if done == len(jobs) else state, detail=detail,
                unit=unit, done=done, total=len(jobs), hosts=hosts, baseline=0)


def measure(job, now):
    state = job["status"]
    if state == "running" and now - job["updated"] > 45:
        state = "stale"
    end = now if state == "running" else job["updated"]
    elapsed = max(0, end - job["since"])
    done = job["done"] - job.get("baseline", 0)
    rate = done * 3600 / elapsed if elapsed and done > 0 else 0
    remaining = job["total"] - job["done"]
    eta = remaining * 3600 / rate if rate and remaining > 0 and state == "running" else None
    return state, elapsed, rate, eta


class FinalArchive:
    """Recognize delivered channel folders and historical ZIPs without reading PCM."""

    def __init__(self, root):
        self.root = root
        self.cache = {}
        self.tapes = {}
        self.warnings = []
        self.checked = None

    def scan(self, now):
        if self.checked is not None and now - self.checked < 30:
            return
        self.checked = now
        self.warnings = []
        found = {}
        try:
            for folder in self.root.iterdir():
                if not folder.name.endswith("_30-Track") or not folder.is_dir():
                    continue
                name = folder.name.removesuffix("_30-Track")
                try:
                    paths = list((folder / "final").iterdir())
                except FileNotFoundError:
                    continue
                for path in paths:
                    tape = path.stem.upper()
                    if not TAPE.fullmatch(tape) or mission(tape) != name:
                        continue
                    if path.name == tape and path.is_dir():
                        key = path / "channels.tsv"
                        items = rows(key)
                        if items and all(self.has_wav(path, item) for item in items):
                            found.setdefault(name, set()).add(tape)
                        elif key.is_file():
                            self.warnings.append(f"Incomplete final delivery  {path.name}")
                        continue
                    if path.suffix.lower() != ".zip":
                        continue
                    stat = path.stat()
                    key = (stat.st_size, stat.st_mtime_ns)
                    if self.cache.get(path) != key:
                        try:
                            with zipfile.ZipFile(path) as archive:
                                if not any(i.filename.startswith(tape + "/") and i.filename.lower().endswith(".wav")
                                           and i.file_size > 44 for i in archive.infolist()):
                                    raise zipfile.BadZipFile("no tape audio")
                        except zipfile.BadZipFile:
                            self.warnings.append(f"Unfinished or invalid final ZIP  {path.name}")
                            continue
                        self.cache[path] = key
                    found.setdefault(name, set()).add(tape)
            self.tapes = found
        except OSError as error:
            self.tapes = None
            self.warnings.append(f"Delivery status unknown  {self.root}  {error}")

    @staticmethod
    def has_wav(folder, item):
        relative = Path(item.get("final_wav") or "")
        if (relative.anchor or len(relative.parts) != 3 or relative.parts[0] != folder.name
                or relative.parts[1] == ".." or relative.suffix.lower() != ".wav"):
            return False
        path = folder.parent / relative
        return path.is_file() and path.stat().st_size > 44


class Monitor:
    def __init__(self, work, clusters, metadata, archive_root=Path("O:/30-track-audio")):
        self.archive = FinalArchive(archive_root)
        self.work, self.clusters, self.metadata = work, clusters, metadata
        self.baselines = {}

    def snapshot(self, now):
        jobs, warnings = [], []
        # Discover running missions on every refresh, including offline audio drives.
        roots = sorted(processing_root(self.metadata).glob("*"))
        selected = {p.resolve() for p in self.work}
        seen = set()
        for root in [*roots, *self.work]:
            if not root.is_dir():
                warnings.append(f"Work directory unavailable  {root}")
            for path in root.glob("jobs/*/status.json"):
                try:
                    job = read(path)
                    if selected and job.get("audio_root") and Path(job["audio_root"]).resolve() not in selected:
                        continue
                    if job["tape"] in seen:
                        continue
                    seen.add(job["tape"])
                    if job["stage"] == "06 ASR" and job["status"] == "running":
                        asr(root, job)
                    if job["stage"].startswith("03 ") and job["status"] == "running":
                        denoise_progress(root, job)
                    jobs.append(job)
                except (OSError, KeyError, ValueError) as error:
                    warnings.append(f"{path}  {error}")
        for path in self.clusters:
            try:
                record = read(path)
                job = cluster_job(record, path)
                # Cluster snapshots include reused work. Measure only new completions.
                key = (path, record["run_id"])
                if key not in self.baselines or self.baselines[key][1] > job["done"]:
                    self.baselines[key] = (now, job["done"])
                job["since"], job["baseline"] = self.baselines[key]
                jobs.append(job)
            except (OSError, KeyError, ValueError) as error:
                warnings.append(f"{path}  {error}")
        self.archive.scan(now)
        warnings.extend(self.archive.warnings)
        inventory = []
        if not self.metadata.is_dir():
            warnings.append(f"Metadata directory unavailable  {self.metadata}")
        tracked = {}
        for job in jobs:
            for tape in job["tape"].split(", "):
                if TAPE.fullmatch(tape):
                    tracked.setdefault(mission(tape), set()).add(tape)
        for name, tapes in sorted(tracked.items()):
            base = self.metadata / name
            try:
                finals = self.archive.tapes
                delivered = len(tapes & finals.get(name, set())) if finals is not None else "?"
                requests = sum(len(rows(base / "tapes" / tape / "hansen-replacements.tsv"))
                               for tape in tapes)
                inventory.append((name, len(tapes), delivered, requests))
            except (OSError, KeyError, ValueError) as error:
                warnings.append(f"{base}  {error}")
        return jobs, inventory, warnings

    def display(self, width=120):
        now = time.time()
        jobs, inventory, warnings = self.snapshot(now)
        table = Table(box=box.SIMPLE_HEAD, expand=True, header_style="bold cyan", padding=(0, 1 if width >= 95 else 0))
        wide = width >= 105
        for col in ["Tape", "Stage", "State", "Progress", "Rate/h", "ETA"] + (["Elapsed", "Activity"] if wide else []):
            table.add_column(col, no_wrap=True, overflow="ellipsis", ratio=1 if col == "Activity" else None)
        workers, limits, speeds = Counter(), Counter(), Counter()
        states = Counter()
        jobs.sort(key=lambda j: (j["status"] != "running", -j["updated"]))
        for job in jobs:
            state, elapsed, rate, eta = measure(job, now)
            states[state] += 1
            if state == "running":
                hosts = job.get("hosts")
                if hosts is None:
                    workers[job["host"]] += 1
                    limits[job["host"]] += 1
                else:
                    for name, host in hosts.items():
                        workers[name] += host["active"]
                        limits[name] += host["limit"]
                        speeds[name] += host.get("tape_hours_per_wall_hour", 0)
            color = {"running": "cyan", "complete": "green", "held": "red", "stale": "yellow"}[state]
            total, done, unit = job["total"], job["done"], job["unit"]
            progress = f"{round(done, 2):g}/{total:g} {unit}" if total else "-"
            if wide and total:
                progress = Group(Text(progress), ProgressBar(total=total, completed=done, width=15))
            activity = job["detail"]
            if state in ("held", "stale") or "failed or interrupted" in activity:
                warnings.append(f"{job['tape']}  {state}  {activity}")
            table.add_row(Text(job["tape"]), job["stage"], Text(state, color), progress,
                          f"{rate:.1f}" if rate else "-", clock(eta),
                          *([clock(elapsed), Text(activity)] if wide else []))
        summary = "    ".join(f"{states[k]} {k}" for k in ("running", "held", "stale", "complete"))
        hosts = "    ".join(f"{k} {v}" + (f"/{limits[k]}" if k in limits else "")
                            + (f" ({speeds[k]:.1f} tape h/h)" if speeds[k] else "")
                            for k, v in sorted(workers.items())) or "none reporting"
        disks = []
        seen_devices = set()
        locations = [self.metadata, *self.work]
        locations.extend(Path(job["audio_root"]) for job in jobs if job.get("audio_root"))
        for path in dict.fromkeys(locations):
            try:
                device = path.stat().st_dev
                if device not in seen_devices:
                    disks.append(f"{path.drive or path} {shutil.disk_usage(path).free / 2**30:,.0f} GiB free")
                    seen_devices.add(device)
            except OSError:
                continue  # Job metadata remains available during an audio outage.
        body = [Text("Stages    " + summary, style="bold"), Text("Busy workers   " + hosts, style="cyan"),
                Text("    ".join(disks)), table if jobs else Text("Waiting for jobs", style="dim")]
        for name, count, delivered, gaps in inventory:
            body.append(Text(f"{name}    {count} tracked    {delivered} delivered    {gaps} replacement request{'' if gaps == 1 else 's'}"))
        for path in sorted(self.metadata.glob("Apollo_*/companions/*.json")):
            try:
                state = json.loads(path.read_bytes())["summary"]
            except (ValueError, OSError, KeyError):
                warnings.append(f"Unreadable companion record {path}")
                continue
            if state.get("review") or state.get("candidates") or state.get("survey"):
                body.append(Text(path.stem+"  "+"   ".join(f"{k} {v}" for k,v in state.items()
                                                          if v is not None and v!="")))
        if self.archive.tapes:
            totals = "    ".join(f"{name} {len(tapes)}" for name, tapes in sorted(self.archive.tapes.items()))
            body.append(Text(f"Archived finals    {totals}", style="green"))
        body.extend(Text(warning, style="yellow") for warning in warnings)
        return Panel(Group(*body), title="30-track processing   " + time.strftime("%H:%M:%S"),
                     subtitle="Stage ETA  |  Ctrl+C closes monitor only", border_style="blue")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--work", type=Path, action="append", help="repeat for each mission or shared worker directory")
    p.add_argument("--cluster", type=Path, action="append", default=[], help="03 or 05 coordinator status.json")
    p.add_argument("--metadata-root", type=Path, default=ROOT)
    p.add_argument("--archive-root", type=Path, default=Path("O:/30-track-audio"))
    p.add_argument("--once", action="store_true")
    args = p.parse_args()
    work = args.work or []
    if not work and not processing_root(args.metadata_root).is_dir():
        work = [jobs.parent for drive in ("F:/", "D:/")
                for pattern in ("*_30-Track/jobs", "30-track-work/*/jobs")
                for jobs in Path(drive).glob(pattern) if jobs.is_dir()]
    monitor = Monitor(work, args.cluster, args.metadata_root, args.archive_root)
    # A desktop launcher can inherit TERM=dumb and NO_COLOR from a background
    # task. Only override these for a real interactive Windows console.
    if os.name == "nt" and sys.stdout.isatty() and not args.once:
        if os.environ.get("TERM") == "dumb":
            os.environ["TERM"] = "xterm-256color"
        for key in ("COLUMNS", "LINES"):
            os.environ.pop(key, None)
    console = Console()
    if args.once or not console.is_terminal:
        console.print(monitor.display(console.width))
        return
    try:
        console.set_window_title("AiRT | 30-track dashboard")
        while True:
            width, height = os.get_terminal_size(sys.stdout.fileno())
            console.width = max(20, width - 1)
            frame = monitor.display(console.width)
            with console.capture() as output:
                console.print(frame)
            lines = output.get().splitlines()
            if len(lines) >= height:
                lines = lines[:max(1, height - 2)] + ["More rows available with --once"]
            # Overwrite in place, erasing old lines when the job list shrinks.
            sys.stdout.write("\033[H" + "\033[K\n".join(lines) + "\033[J")
            sys.stdout.flush()
            time.sleep(2)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
