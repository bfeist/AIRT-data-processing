"""Rich monitor for missions and standalone jobs, with controls for live stage batches."""

import argparse
import os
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

from tape_metadata import ROOT, TAPE, mission, read, rows, processing_root


from dashboard_progress import enrich_progress, measure
from dashboard_stats import DenoiseRates, Health, clock, stage_stats
from dashboard_telemetry import DiskRates, Samples, capacity, details, genus, gpu, worker_details
from dashboard_view import Frame, Navigation
from mission_resources import disk_wait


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
                    enrich_progress(root, job)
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

    def display(self, width=120, height=45, legacy=False):
        if not legacy:
            state = self.mission()
            if state:
                state["alerts"] = Health().alerts(state, time.time())
                return Frame(state, Navigation(), width, height, time.time()).render()
        return self.standalone(width)

    def mission(self, number=None):
        root = processing_root(self.metadata)
        files = [root / f"Apollo_{number:02}/mission.json"] if number else root.glob("*/mission.json")
        if number and not files[0].exists():
            return None
        paths = sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)
        for path in paths:
            state = read(path)
            if self.work and Path(state["paths"]["work"]) not in self.work:
                continue
            # A partially copied or incompatible snapshot should leave the previous frame visible.
            for key in ("mission", "paths", "tapes", "state", "storage", "limits", "used", "history",
                        "events", "queue", "started", "updated", "performance", "active"):
                if key not in state:
                    raise ValueError(f"Missing {key} in {path}")
            # A new monitor can follow a still-draining older dispatcher.
            if "disk" in state["limits"] and "disk" in state["used"]:
                for item in [*state["tapes"].values(), *state["queue"]]:
                    if item.get("state") != "waiting":
                        continue
                    prefix, sep, detail = item.get("reason", "").partition(" · ")
                    if prefix.startswith("disk operations") and prefix.endswith(" capacity"):
                        other = prefix.removeprefix("disk operations").removesuffix(" capacity")
                        wait = disk_wait(state["used"]["disk"], state["limits"]["disk"])
                        item["reason"] = wait + (other + " busy" if other else "") + sep + detail
            for job in state["active"]:
                progress = job.get("progress") or {}
                if job["stage"] == "denoise" and "renders" not in progress and progress.get("status") == "running":
                    try:
                        raw = read(path.parent / "jobs" / job["tape"] / "stages/denoise.json")
                        if raw["started"] == progress["started"]:
                            enrich_progress(path.parent, raw)
                            job["progress"] = raw
                    except (OSError, KeyError, ValueError):
                        pass
            return state
        return None

    def standalone(self, width):
        now = time.time()
        jobs, inventory, warnings = self.snapshot(now)
        table = Table(box=box.SIMPLE_HEAD, expand=True, header_style="bold cyan", padding=(0, 1 if width >= 95 else 0))
        wide = width >= 105
        for col in ["Tape", "Stage", "State", "Progress", "Rate", "ETA"] + (["Elapsed", "Activity"] if wide else []):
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
                          stage_stats(dict(started=job["since"], progress=job), now)[2], clock(eta),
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
        body = [Text("Standalone stage reports    " + summary, style="bold"), Text("Busy workers   " + hosts, style="cyan"),
                Text("    ".join(disks)), table if jobs else Text("Waiting for jobs", style="dim")]
        for name, count, delivered, gaps in inventory:
            body.append(Text(f"{name}    {count} tracked    {delivered} delivered    {gaps} replacement request{'' if gaps == 1 else 's'}"))
        evidence = Table(box=None, expand=True, header_style="bold cyan")
        for label in ("Tape", "Survey", "Verification", "Authority", "Candidates", "Decision"):
            evidence.add_column(label, no_wrap=True, ratio=1 if label == "Decision" else None,
                                max_width=16 if label != "Decision" else None)
        for path in sorted(self.metadata.glob("Apollo_*/companions/*.json")):
            try:
                state = read(path)["summary"]
            except (ValueError, OSError, KeyError):
                warnings.append(f"Unreadable companion record {path}")
                continue
            if state.get("review") or state.get("candidates") or state.get("survey"):
                evidence.add_row(path.stem, *(Text(str(state.get(k) or "-"))
                                  for k in ("survey", "verification", "authority", "candidates")),
                                 Text(state.get("review") or state.get("confidence") or "-"))
        if evidence.row_count:
            body.append(evidence)
        if self.archive.tapes:
            totals = "    ".join(f"{name} {len(tapes)}" for name, tapes in sorted(self.archive.tapes.items()))
            body.append(Text(f"Archived finals    {totals}", style="green"))
        body.extend(Text(warning, style="yellow") for warning in warnings)
        return Panel(Group(*body), title="30-track processing   " + time.strftime("%H:%M:%S"),
                     subtitle="Stage ETA  |  Ctrl+C closes monitor only", border_style="blue")


class Operations:
    def __init__(self, monitor, number=None, remote=True):
        self.monitor, self.number, self.remote = monitor, number, remote
        self.nav, self.health = Navigation(), Health()
        self.samples, self.rates = Samples(), DiskRates()
        self.denoise = DenoiseRates()
        self.state = None
        self.updated = None

    def archive_counts(self):
        archive = self.monitor.archive
        archive.scan(time.time())
        if archive.tapes is None:
            raise OSError("Archive unavailable")
        return {k: len(v) for k, v in archive.tapes.items()}

    def refresh(self, once=False):
        samples, monitor = self.samples, self.monitor
        samples.refresh("scheduler", 0, monitor.mission, self.number)
        samples.wait(1.0 if once else .025)
        state = samples.get("scheduler")
        if not state:
            if self.state:
                self.updated = time.time()
                self.state["alerts"] = ["Snapshot unavailable. Showing last good state"]
            return
        paths = state["paths"]
        periods = dict(local=3, gpu=10, metadata=30, archive=30, source=30, work=30)
        samples.refresh("local", 3, self.rates.local, paths["work"])
        samples.refresh("gpu", 10, gpu)
        for key in ("metadata", "archive", "source", "work"):
            samples.refresh(key, periods[key], capacity, paths[key])
        if self.remote and state["limits"].get("genus") and state["state"] in ("running", "draining") and time.time() - state["updated"] < 45:
            tracking = any(j["stage"] == "denoise" and j["resources"].get("genus") for j in state["active"])
            periods["genus"] = 15 if tracking else 90
            samples.refresh("genus", periods["genus"], genus, tracking)
        samples.refresh("finals", 30, self.archive_counts)
        if self.nav.tab == 2 and not self.nav.detail:
            periods["workers"] = 15
            samples.refresh("workers", 15, worker_details, state)
        if self.nav.detail:
            samples.refresh(self.nav.detail, 15, details, paths, state["mission"], self.nav.detail)
        if once:
            # The one-shot worker table has no subsequent refresh to fill
            # in the SSH sample. Allow the bounded probe to finish.
            samples.wait(7 if "workers" in periods else 3 if "genus" in periods else 1.5)
        now = time.time()
        current = dict(state, events=state["events"] + list(samples.events),
                       archives=samples.get("finals", {}), telemetry=samples.snapshot(now, periods),
                       detail={self.nav.detail: samples.get(self.nav.detail, {})})
        current["active"] = [job.copy() for job in state["active"]]
        self.denoise.update(current, now)
        alerts = self.health.alerts(current, now)
        if "scheduler" in samples.errors:
            alerts.insert(0, "Snapshot unreadable. Showing last good state")
        if "finals" in samples.errors:
            current.update(archives={}, archive_status="unavailable")
        current["alerts"] = alerts + monitor.archive.warnings
        self.state, self.updated = current, now

    def display(self, width, height, ascii_only=False, once=False):
        if self.state:
            return Frame(self.state, self.nav, width, height, self.updated).render(ascii_only)
        if "scheduler" in self.samples.errors:
            return Text("Scheduler offline   " + self.samples.errors["scheduler"], "yellow")
        if self.number:
            return Text("Waiting for mission snapshot", "cyan")
        if once:
            return self.monitor.standalone(width)
        self.samples.refresh("standalone", 1, self.monitor.standalone, width)
        return self.samples.get("standalone", Text("Reading standalone stage reports", "cyan"))


def keystroke():
    if os.name != "nt":
        return ""
    import msvcrt
    if not msvcrt.kbhit():
        return ""
    key = msvcrt.getwch()
    if key in ("\x00", "\xe0"):
        return {"H": "up", "P": "down", "I": "prior", "Q": "next"}.get(msvcrt.getwch(), "")
    return {"\r": "enter", "\x1b": "esc"}.get(key, key.lower())


def write_frame(stream, lines):
    # Capturing Rich output bypasses its Windows console write limit. Keep
    # each write small and position rows independently of terminal wrapping.
    for row, line in enumerate(lines, 1):
        stream.write(f"\033[{row};1H{line}\033[K")
    stream.write("\033[J")
    stream.flush()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--work", type=Path, action="append", help="filter mission or standalone working roots")
    p.add_argument("--cluster", type=Path, action="append", default=[], help="03 or 05 coordinator status.json")
    p.add_argument("--metadata-root", type=Path, default=ROOT)
    p.add_argument("--archive-root", type=Path, default=Path("O:/30-track-audio"))
    p.add_argument("--mission", type=int, help="Apollo mission number (default most recently updated)")
    p.add_argument("--standalone", action="store_true", help="show legacy and standalone stage reports")
    p.add_argument("--no-remote", action="store_true", help="disable periodic Genus hardware samples")
    p.add_argument("--ascii", action="store_true")
    p.add_argument("--view", type=int, default=1, choices=range(1, 8))
    p.add_argument("--once", action="store_true")
    args = p.parse_args()
    work = args.work or []
    if not work and not processing_root(args.metadata_root).is_dir() and args.metadata_root == ROOT:
        work = [jobs.parent for drive in ("F:/", "D:/")
                for pattern in ("*_30-Track/jobs", "30-track-work/*/jobs")
                for jobs in Path(drive).glob(pattern) if jobs.is_dir()]
    monitor = Monitor(work, args.cluster, args.metadata_root, args.archive_root)
    ops = Operations(monitor, args.mission, not args.no_remote)
    ops.nav.tab = args.view
    standalone = args.standalone or args.cluster
    if os.name == "nt" and sys.stdout.isatty() and not args.once:
        if os.environ.get("TERM") == "dumb":
            os.environ["TERM"] = "xterm-256color"
        for key in ("COLUMNS", "LINES"):
            os.environ.pop(key, None)
    console = Console(legacy_windows=False if args.once or os.getenv("WT_SESSION") else None)
    fallback = args.ascii or "utf" not in (sys.stdout.encoding or "").lower()
    if args.once or not console.is_terminal:
        if not standalone:
            ops.refresh(once=True)
        console.print(ops.display(console.width, console.height, fallback, once=True))
        return
    try:
        console.set_window_title("AiRT | 30-track dashboard")
        console.show_cursor(False)
        due, previous = 0, None
        while True:
            key = keystroke()
            if key == "q":
                break
            if key and ops.state:
                from mission_controls import request

                if not request(args.metadata_root, ops.state, key):
                    ops.nav.key(key, ops.state)
            size = os.get_terminal_size(sys.stdout.fileno())
            refresh = key in ("r", "d", "enter") or (not ops.nav.paused and time.monotonic() >= due)
            if refresh or key or size != previous:
                if refresh and not standalone:
                    ops.refresh()
                if refresh:
                    due = time.monotonic() + 2
                previous = size
                console.width = max(1, size.columns - 1)
                frame = ops.display(console.width, size.lines, fallback)
                with console.capture() as output:
                    console.print(frame)
                lines = output.get().splitlines()[:size.lines]
                write_frame(sys.stdout, lines)
            time.sleep(.08)
    except KeyboardInterrupt:
        pass
    finally:
        console.show_cursor(True)


if __name__ == "__main__":
    main()
