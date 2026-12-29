"""Cell-bounded Rich frames for the detached mission monitor."""
from collections import Counter
from dataclasses import dataclass
from itertools import zip_longest
import re

from rich.cells import cell_len, chop_cells
from rich.text import Text

from dashboard_stats import clock, local, performance, stage_stats
from dashboard_telemetry import GIB


# CLI operation, long title and matrix labels. The stage subprocess can report
# finer substeps such as waveform planning or corrected-clock verification.
STAGES = {
    "ingest": ("01 Ingest", "Ingest", "ZIP"),
    "irig-scan": ("01 IRIG survey", "Survey", "IRIG"),
    "align": ("02 Alignment", "Align", "Aln"),
    "denoise": ("03 Denoise", "Denoise", "Dns"),
    "crosstalk": ("04 Crosstalk", "Xtalk", "Xtk"),
    "genus-census": ("05 Tone census", "Census", "Cen"),
    "flutter": ("05 Flutter", "Flutter", "Fltr"),
    "transcribe": ("06 Transcribe", "ASR", "ASR"),
    "correct": ("06b Correct", "Fix", "Fix"),
    "companion": ("07 Companion", "Match", "Fit"),
    "timing": ("07 Timing", "Timing", "Time"),
    "irig-rows": ("07 Head rows", "Rows", "Row"),
    "retime": ("07b Retime", "Retime", "Rtm"),
    "mapping": ("10 Channel ID/map", "ID/map", "Map"),
    "deliver": ("08 Delivery", "Final", "WAV"),
    "archive": ("Archive + verify", "Archive", "Arch"),
    "finalize": ("Cleanup", "Clean", "Cln"),
    "cross-check": ("Cross-check", "Check", "Chk"),
}

GOOD = "bold #65e5a0"
LIVE = "bold #57e6ff"
HEAD = "bold #8ab8ff"
MUTED = "#8996ae"
HOLD = "bold #ffac52"
ALARM = "bold #ff7180"
WHITE = "bold #f2f5ff"
COLORS = dict(active=LIVE, ready="#64d1ee", waiting="#f6d879", held=HOLD, failed=ALARM,
              complete=GOOD, bypass=MUTED, pending=MUTED, unknown="#f6d879")
MARKS = dict(zip(COLORS, "◆►◷!×✓–·?"))
ASCII = str.maketrans("◆►◷×✓–·█░─…↑↓", "*>~Xv-.#-.-^v")
TABS = ["Overview", "Operations", "Pipeline", "Resources", "Timing", "Events", "Queue"]


def title(stage):
    return STAGES[stage][0] if stage in STAGES else stage


def busy_slots(job, key):
    allocated = job["resources"].get(key, 0)
    rec = job.get("progress") or {}
    if (job["stage"] == "denoise" or job.get("target")) and rec.get("hosts") and key in ("local", "genus"):
        host = "Genus" if key == "genus" else rec.get("host", "Proprius")
        return rec["hosts"].get(host, {}).get("active", 0)
    return allocated


def phase_text(operation, rec):
    """The queue owns the operation number. Workers report individual steps."""
    phase = rec.get("stage", "")
    detail = rec.get("detail", "")
    if phase.lower() in (operation, title(operation).lower()):
        phase = ""
    elif phase == "02 align":
        # Older workers used this for both measurement and saved-offset checks.
        phase = "Checking capture offsets"
    else:
        phase = re.sub(r"^\d{2}[a-z]? +", "", phase)
        if phase.startswith(("IRIG originals · ", "IRIG · ")) and detail.startswith("CH"):
            # Channel text distinguishes preview, reuse and full verification.
            phase = "" if operation == "irig-scan" else phase.split(" · ")[0]
    return "  ".join(filter(None, (phase, detail))) or ("Running" if rec.get("stage") else "Starting")


def percent(done, total):
    # Fractional frame progress can round up before the last channel finishes.
    return "100%" if done >= total else f"{min(99, round(100 * done / total))}%"


def line(*items):
    out = Text(no_wrap=True, overflow="crop")
    for item in items:
        if isinstance(item, tuple):
            out.append(str(item[0]), item[1])
        elif isinstance(item, Text):
            out.append_text(item)
        else:
            out.append(str(item))
    return out


def fit(value, width, align="left"):
    result = line(value)
    result.truncate(max(0, width), overflow="ellipsis")
    result.align(align, max(0, width))
    return result


def row(widths, fields, style=None):
    result = Text(" ").join(fit(value, width) for width, value in zip(widths, fields))
    if style:
        result.stylize(style)
    return result


def bar(fraction, width, style=LIVE):
    if fraction is None:
        return line(("░" * width, MUTED))
    n = width if fraction >= 1 else max(0, min(width - 1, round(fraction * width)))
    return line(("█" * n, style), ("░" * (width - n), MUTED))


def section(name, width):
    return line((name + " ", HEAD), ("─" * max(0, width - cell_len(name) - 1), MUTED))


def pair(left, right, width):
    half = (width - 3) // 2
    return [line(fit(a, half), "   ", fit(b, width - 3 - half))
            for a, b in zip_longest(left, right, fillvalue="")]


@dataclass
class Navigation:
    tab: int = 1
    selected: int = 0
    scroll: int = 0
    active_only: bool = False
    paused: bool = False
    detail: str = ""

    def keys(self, data):
        return [k for k in data.get("order", data["tapes"])
                if k in data["tapes"] and (not self.active_only or data["tapes"][k]["state"] == "active")]

    def key(self, key, data):
        keys = self.keys(data)
        if key in list("1234567") + ["h", "esc"]:
            self.tab = int(key) if key.isdigit() else 8 if key == "h" else 1
            self.scroll, self.detail = 0, ""
        elif key == "a":
            self.active_only = not self.active_only
            self.selected, self.scroll = 0, 0
        elif key == "p":
            self.paused = not self.paused
        elif key in ("enter", "d") and keys:
            self.detail = keys[min(self.selected, len(keys)-1)]
            self.scroll = 0
        elif key in ("up", "down", "prior", "next"):
            delta = {"up": -1, "down": 1, "prior": -10, "next": 10}[key]
            if self.detail or self.tab not in (1, 3, 5):
                self.scroll = max(0, self.scroll + delta)
            else:
                self.selected = max(0, min(len(keys) - 1, self.selected + delta))


def parked_progress(data):
    """Show past work without adding it to the scheduler's reusable stages."""
    completed = {k: set() for k, t in data["tapes"].items() if t.get("parking") == "parked"}
    held = {}
    if not completed:
        return completed, held
    for event in data["history"]:
        tape, stage = event["tape"], event["stage"]
        if tape not in completed or stage not in STAGES:
            continue
        if stage == "ingest":
            completed[tape].clear()
        if event["status"] in ("complete", "completed"):
            completed[tape].add(stage)
        else:
            completed[tape].discard(stage)
        if event["status"] == "held":
            held[tape] = stage
        elif stage == "ingest" or held.get(tape) == stage:
            held.pop(tape, None)
    for tape in completed:
        # The parking record outlives the bounded history and queue restarts.
        reason = data["tapes"][tape]["reason"]
        stage = reason.removeprefix("Parked on D · ").partition(" held")[0]
        if stage in STAGES:
            held[tape] = stage
            completed[tape].discard(stage)
    return completed, held


class Frame:
    def __init__(self, data, nav, width, height, now):
        self.data, self.nav, self.w, self.h, self.now = data, nav, width, height, now
        self.tapes = data["tapes"]
        self.keys = nav.keys(data)
        self.running = sorted(data["active"], key=lambda j: (j["started"], j["tape"], j["stage"]))
        self.jobs = {(j["tape"], j["stage"]): j for j in self.running}
        self.parked, self.parked_stage = parked_progress(data)
        self.queue_rows = [dict(q, stage=self.parked_stage.get(q["tape"], "Parked"))
                           if q["tape"] in self.parked and q["stage"] != "restore" else q for q in data["queue"]]
        self.queued = {(q["tape"], q["stage"]): q for q in self.queue_rows}
        self.labels = max(9, max((len(k) for k in self.tapes), default=0) + 1)
        self.large = width >= 199 and height >= 60
        self.small = width < 140 or height < 32
        self.offline = now - data["updated"] > 45 and not data["state"].startswith("completed")

    def header(self):
        data, w = self.data, self.w
        name = data["mission"].replace("_", " ").upper()
        state = "scheduler offline" if self.offline else data["state"]
        style = GOOD if state in ("running", "completed") else HOLD if "hold" in state else "#f6d879"
        if self.nav.paused:
            state, style = "monitor paused", HOLD
        tab = self.nav.detail or (TABS[self.nav.tab-1] if self.nav.tab <= 7 else "Help")
        stats = Counter(t["state"] for t in self.tapes.values())
        count = len(self.tapes)
        delivered = sum(bool(t["delivered"]) for t in self.tapes.values())
        available = sum(bool(t["source"]) for t in self.tapes.values())
        pending = sum(t["source"] and not t["started"] and not t["delivered"] and t["state"] != "active"
                      for t in self.tapes.values())
        missing = sum(t["state"] == "held" and t["reason"].startswith("Source ZIP unavailable")
                      for t in self.tapes.values())
        fraction = delivered / count if count else 0
        right = f"{local(self.now)}    Uptime {clock(data['updated'] - data['started'])}"
        mission = line((name, WHITE), ("   30-TRACK   ", HEAD), tab, "    ", (state.upper(), style))
        result = [line(fit(mission, w - len(right)), right) if w >= 95 else mission]
        if data.get("batch"):
            storage = "" if data["mission"] == "Apollo_15" else "   D WAVs   O ZIPs"
            result.append(line(("PASS  ", HEAD), title(data["phase"]), "   through ", data["batch"],
                               ("   LIMITS  ", HEAD), data["limits"]["local"], " local   ",
                               data["limits"]["genus"], " Genus", storage))
        summary = (f"{delivered}/{count} verified    {available - pending}/{available} sources started"
                   f"    {pending} unstarted")
        result.append(line(("MISSION  ", WHITE), bar(fraction, max(5, w - len(summary) - 18), GOOD),
                           (f" {fraction:5.1%}   ", GOOD), summary))
        result.append(line(*[(f"{n} {label}   ", color if n else MUTED) for n, label, color in (
            (stats["active"], "active", LIVE), (len(self.running), "stages", LIVE),
            (stats["ready"], "ready", "#64d1ee"), (stats["waiting"], "waiting", "#f6d879"),
            (stats["held"] - missing, f"held ({sum(self.tapes[k]['state']=='held' for k in self.parked)} parked)", HOLD),
            (missing, "missing ZIPs", HOLD), (stats["failed"], "failed", ALARM))],
            (" ACTIVE FILTER" if self.nav.active_only else "", HEAD)))
        alerts = data.get("alerts", [])
        if alerts:
            result.append(line((f"ATTENTION  {len(alerts)}   ", ALARM), ("   /   ".join(alerts), HOLD)))
        return result

    def allocation(self, key):
        limits, used = self.data["limits"], self.data["used"]
        if key not in limits:
            return "-"
        return f"{used.get(key, 0)}/{limits[key]}"

    def resources(self, detailed=False):
        telemetry = self.data.get("telemetry", {})
        storage = self.data["storage"]
        width = self.w
        bars = 16 if width >= 175 else 9
        result = [section("RESOURCES  /  measured load and assigned slots", width)]
        if self.offline:
            result.append(line(("Last scheduler allocations at " + local(self.data["updated"]), "#f6d879")))
        for name, key in (("Proprius", "local"), ("Genus", "genus"), ("GPU", "gpu"), ("Model", "hgx")):
            jobs = [j for j in self.running if j["resources"].get(key)]
            usage = telemetry.get(key, {})
            cpu = usage.get("cpu")
            stale = " stale" if usage.get("stale") else ""
            dist = []
            for j in jobs:
                stage = j["stage"]
                progress = j.get("progress") or {}
                if key == "gpu":
                    speed = "-" if self.offline else stage_stats(j, self.now)[2]
                    dist.append(f"{j['tape']} {self.activity(j)} {speed}")
                elif key == "hgx":
                    dist.append(f"{j['tape']} {self.activity(j)}")
                else:
                    count = busy_slots(j, key)
                    label = f"{count}/{j['resources'][key]} busy" if stage == "denoise" else str(count)
                    dist.append(f"{j['tape']} {STAGES[stage][2] if self.small and stage in STAGES else stage} {label}")
            slots = self.allocation(key)
            if key == "hgx":
                calls = sum(h["active"] for j in jobs if (j.get("progress") or {}).get("stage", "").startswith("10 assess")
                            for h in (j["progress"].get("hosts") or {}).values())
                info = line(f"Requests  {calls}/{self.data['limits'].get(key, '-')}   Allocated {slots}   ",
                            ("Assessing" if calls else "Idle", LIVE if calls else MUTED))
                for job in jobs:
                    rec = job.get("progress") or {}
                    if rec.get("stage", "").startswith("10 assess") and rec.get("request_count"):
                        per_minute = 60 * rec["request_count"] / max(1, self.now-rec["since"])
                        info.append(f"   {per_minute:.1f} req/min   Mean {rec['latency_seconds']:.1f} s")
            else:
                label = "GPU" if key == "gpu" else "CPU"
                load = f"{cpu:3.0f}%" if cpu is not None else " n/a"
                memory = "n/a"
                if usage.get("total"):
                    memory = f"{usage['ram']/GIB:.1f}/{usage['total']/GIB:.0f}"
                mark = ""
                if key == "genus":
                    mark = ("offline" if usage.get("offline") else
                            "last " + local(usage["updated"]) if usage.get("updated") else
                            "disabled" if not self.data["limits"].get(key) else "no sample")
                info = line(label, " ", bar(cpu/100 if cpu is not None else None, bars), " ", load,
                            f"   Slots {slots:<5}  {'VRAM' if key == 'gpu' else 'RAM'} {memory} GiB  ", mark, stale)
                if key == "gpu" and "mean" in usage and width >= 140:
                    info.append(f"   Monitor mean {usage['mean']:.0f}%")
            result.append(line((f"{name:<10}", WHITE), info, "   ",
                               ("   /   ".join(dist) if dist else "Idle", "#64d1ee" if dist else MUTED)))
        free = storage.get("free")
        total = storage.get("total")
        if free is not None and total:
            extra = f"   Est. need {storage['required']/GIB:,.0f} GiB" if "required" in storage else ""
            disk = telemetry.get("local", {})
            io = f"   Read {disk['read']:.1f}  Write {disk['write']:.1f} MB/s" if "read" in disk and "write" in disk else ""
            if self.small:
                io = ""
            result.append(line(("WORK      ", WHITE), bar(1 - free/total, bars, "#8ab8ff"),
                f"  Free {free/GIB:,.0f}/{total/GIB:,.0f}   Reserved {storage['reserved']/GIB:,.0f}"
                f"   Uncommitted {storage['uncommitted']/GIB:,.0f} GiB", extra, io))
        else:
            result.append(line(("WORK      ", WHITE), ("Capacity unavailable", "#f6d879")))

        def connection(key):
            sample = telemetry.get(key, {})
            return ("stale" if sample.get("stale") else "offline" if sample.get("offline") else
                    "online" if sample else "n/a")

        volumes = "   ".join(f"{k.title()} {connection(k)}" for k in ("source", "metadata", "archive"))
        disk_label = "Bulk I/O" if "disk_stages" in self.data else "Legacy I/O"
        transfers = "   ".join(f"{label} {self.allocation(k)}" for label, k in (
            ("Ingest", "ingest"), ("Archive", "archive"), ("Transfer", "transfers"), (disk_label, "disk")))
        result.append(line(("I/O       ", WHITE), transfers, "   ", volumes))
        waiting = self.data.get("transfer_queue", [])
        if waiting:
            result.append(line(("Genus     ", WHITE), f"{len(waiting)} transfers queued   oldest ",
                               clock(self.now - min(req["since"] for req in waiting))))
        if detailed:
            if self.data.get("genus_limits") and self.data["limits"].get("genus"):
                caps = "   ".join(f"{stage} {count}" for stage, count in self.data["genus_limits"].items())
                result.append(line(("Genus caps", WHITE), "   ", caps))
            for req in self.data.get("transfers", []):
                elapsed = max(0.001, self.now - req["since"])
                speed = f"{req['bytes'] / elapsed / 1e6:.1f} MB/s" if req.get("bytes") else ""
                result.append(line(("Genus     ", WHITE), req["tape"], "   ", req["stage"], "   ",
                                   req["direction"], f"   {speed}   ", clock(elapsed),
                                   "   waited ", clock(req.get("wait_seconds", 0)), "   ", req["file"]))
            for req in waiting:
                result.append(line(("Queued    ", WHITE), req["tape"], "   ", req["direction"],
                                   "   ", clock(self.now - req["since"]), "   ", req["file"]))
            for key, path in self.data.get("paths", {}).items():
                result.append(line((f"{key:<10}", HEAD), path))
            for j in self.running:
                rec = j.get("progress") or {}
                hosts = ", ".join(f"{k} {v['active']}/{v['limit']}" for k, v in (rec.get("hosts") or {}).items())
                result.append(line((j["tape"], WHITE), "   ", title(j["stage"]), "   ",
                                   f"Allocated {j['resources']}   Reporting {hosts or '-'}"))
        return result

    def activity(self, job):
        rec, state, _, _ = stage_stats(job, self.now)
        text = phase_text(job["stage"], rec)
        if state in ("held", "failed", "complete"):
            text = state.upper() + (" " + rec["detail"] if rec.get("detail") else "")
        if self.offline or (state == "stale" and rec.get("detail") != "Preflight"):
            text = "STALE " + text
        return text

    def active(self):
        bars = 27 if self.large else 15 if not self.small else 8
        columns = [self.labels, 18, 11, 6, bars + 5, 12, 13, 9, 9, 8]
        headers = ["Tape", "Operation", "Host", "Slots", "Progress", "Done", "Rate", "Elapsed", "ETA", "Finish"]
        show = range(10) if self.w >= 152 else range(9)
        if self.w < 135:
            show = [0, 1, 2, 4, 5, 6, 7, 8]
        if self.w < 110:
            show = [0, 1, 4, 5, 8]
        if self.w < 75:
            show = [0, 1, 4]
        widths = [columns[k] for k in show]
        widths.append(max(1, self.w - sum(widths) - len(widths)))
        out = [section(f"ACTIVE PROCESSING  /  {len(self.running)} stages" +
                       ("   LAST KNOWN" if self.offline else ""), self.w),
               row(widths, [headers[k] for k in show] + ["Activity"], "bold")]
        for j in self.running:
            rec, _, speed, eta = stage_stats(j, self.now)
            total, done = rec["total"], rec["done"]
            frac = min(done / total, 1) if total else None
            pct = percent(done, total) if total else "?"
            progress = line(bar(frac, bars), (f" {pct:>4}", LIVE))
            alloc = j["resources"]
            hosts = [(name, busy_slots(j, k)) for name, k in (("P", "local"), ("G", "genus"), ("GPU", "gpu"),
                                                       ("Model", "hgx")) if alloc.get(k)]
            host = "+".join(h for h, _ in hosts) or "I/O"
            slots = "+".join(str(n) for _, n in hosts) or "-"
            if self.w < 135:
                host = " ".join(f"{h}{n}" for h, n in hosts) or "I/O"
            elapsed = max(0, (self.data["updated"] if self.offline else self.now) - j["started"])
            activity = self.activity(j)
            if self.offline:
                eta, speed = None, "-"
            counts = "-"
            if total:
                if rec.get("unit") == "bytes":
                    amount, target, suffix = f"{done/GIB:.1f}", f"{total/GIB:.1f}", "G"
                else:
                    amount, target, suffix = f"{round(done, 1):g}", f"{total:g}", ""
                prefix = "<" if done < total and amount == target else ""
                counts = f"{prefix}{amount}/{target}{suffix}"
            fields = [(j["tape"], WHITE), title(j["stage"]), host, slots, progress,
                      counts, speed, clock(elapsed),
                      clock(eta), local(self.now + eta) if eta else "-"]
            out.append(row(widths, [fields[k] for k in show] + [activity]))
        if not self.running:
            out.append(line(("No stages running", MUTED)))
        return out

    def workers(self):
        """One row per channel assignment. Never substitute a tape's percentage."""
        telemetry = self.data.get("telemetry", {})
        local_info = telemetry.get("workers", {})
        remote = telemetry.get("genus", {})
        entries = []
        for job in self.running:
            rec = job.get("progress") or {}
            hosts = rec.get("channel_hosts") or {}
            tape = job["tape"]
            info = local_info.get("jobs", {}).get((tape, job["started"]), {})
            scans, renders = rec.get("scans", {}), rec.get("renders", {})
            measured = Counter(hosts[ch] for ch in scans.keys() | renders.keys() if ch in hosts)
            stale = self.offline or self.now - rec.get("updated", job["started"]) > 45
            for ch, host in hosts.items():
                pid = None
                if host == "Genus":
                    if not remote.get("stale") and remote.get("updated", 0) >= job["started"]:
                        pid = remote.get("pids", {}).get(f"{tape}/{ch}")
                elif not local_info.get("stale"):
                    pid = info.get("pids", {}).get(ch)
                fraction = renders.get(ch, scans.get(ch))
                phase, color = "Assigned", MUTED
                active = (rec.get("hosts") or {}).get(host, {}).get("active")
                if stale:
                    phase, color = "Stale", HOLD
                elif ch in renders:
                    phase, color = "Render", GOOD
                elif ch in scans:
                    phase, color = "Scan", LIVE
                elif host == "Genus" and active and measured[host] >= active and not pid:
                    phase, color = "Pending", "#f6d879"
                rate = None if stale else rec.get("worker_rates", {}).get(ch)
                duration = rec.get("assigned", {}).get(ch, 0) / 8000
                position, eta = "-", "-"
                if fraction is not None and duration:
                    position = f"{clock(duration * fraction)} / {clock(duration)}"
                    if rate:
                        eta = clock(duration * (1 - fraction) / rate)
                entries.append((host, tape, job["stage"], ch, pid, phase, color, fraction,
                                position, rate, eta, info.get("labels", {}).get(ch, "")))
        result = [section("WORKER ASSIGNMENTS  /  progress and ETA for the current phase", self.w)]
        if not entries:
            return result + [line(("No individual channel assignments reported", MUTED))]
        bars = max(5, min(38, self.w - (130 if self.w >= 140 else 110)))
        widths = [9, 7, self.labels, 6, 17, 9, bars + 6, 8, 9, 19]
        labels = ["Host", "PID", "Tape", "Chan", "Operation", "Phase", "Progress", "Speed", "Phase ETA",
                  "Position / Duration"]
        show = list(range(10 if self.w >= 140 else 9))
        for index in (4, 7, 1, 8):
            if sum(widths[i]+1 for i in show) <= self.w:
                break
            show.remove(index)
        columns = [widths[i] for i in show]
        spare = self.w - sum(columns) - len(columns)
        if spare >= 8:
            show.insert(4, len(labels))
            labels.append("Source label")
            columns.insert(4, min(25, spare))
        result.append(row(columns, [labels[i] for i in show], "bold"))
        entries.sort(key=lambda e: (e[0] == "Genus", e[0], e[1], e[2], e[5] == "Pending", e[3]))
        for host, tape, stage, ch, pid, phase, color, fraction, position, rate, eta, label in entries:
            amount = percent(fraction, 1) if fraction is not None else "-"
            progress = line(bar(fraction, bars, color), (f" {amount:>4}", color))
            fields = [(host, HEAD), str(pid or "-"), tape, (ch, WHITE), title(stage), (phase, color),
                      progress, f"{rate:.1f}x" if rate is not None else "-", eta, position, label]
            result.append(row(columns, [fields[i] for i in show]))
        return result

    def cell(self, tape, stage):
        job = self.jobs.get((tape, stage))
        item = self.tapes[tape]
        if job:
            rec = job.get("progress") or {}
            if rec.get("total"):
                return percent(rec["done"], rec["total"]), LIVE
            return MARKS["active"], LIVE
        if self.parked_stage.get(tape) == stage:
            state = "held"
        elif stage in item["done"] or stage in self.parked.get(tape, ()):
            state = "complete"
        elif tape in self.parked:
            state = "pending"
        elif (stage in item.get("bypass", []) or
              stage == "companion" and ("timing" in item["done"] or
                                        item.get("summary", {}).get("verification") == "verified") or
              stage == "cross-check" and not item.get("summary", {}).get("candidates")):
            state = "bypass"
        elif (tape, stage) in self.queued:
            state = self.queued[tape, stage]["state"]
        elif not item.get("source") and stage == "ingest":
            state = "unknown"
        else:
            state = "pending"
        return MARKS.get(state, "?"), COLORS.get(state, "#f6d879")

    def page(self, count):
        n = min(max(self.nav.selected, 0), max(len(self.keys)-1, 0))
        start = n // max(1, count) * count
        return start, self.keys[start:start + count]

    def matrix(self, budget):
        start, keys = self.page(max(0, budget - 2))
        name = f"MISSION PIPELINE  /  {start + bool(keys)}-{start + len(keys)} of {len(self.keys)}"
        out = [section(name, self.w)]
        label = 1 if self.w >= 194 else 2
        room = self.w - self.labels - (49 if self.w >= 145 else 24)
        width = max(3, min(9, room // len(STAGES)))
        labels = [fit(v[label], width, "center") for v in STAGES.values()]
        if self.w < 110:
            labels = [fit(v[0].split()[0][:3], width, "center") for v in STAGES.values()]
        out.append(line((f"{'Tape':<{self.labels}} HR  ", "bold"), *labels, ("   State / next dependency", "bold")))
        for idx, tape in enumerate(keys, start):
            item = self.tapes[tape]
            tone = COLORS.get(item["state"], "#cdd8eb")
            state = item["reason"] or item["state"]
            if item["state"] == "active":
                state = " + ".join(title(j["stage"]) for j in self.running if j["tape"] == tape) or state
            if tape in self.parked and item["state"] == "held":
                stage = self.parked_stage.get(tape)
                if stage:
                    detail = state.partition(f"{stage} held · ")[2].removeprefix("HOLD ")
                    state = f"Parked on D · {title(stage)} · {detail or state}"
            elif item["state"] in ("waiting", "ready", "held", "failed"):
                pending = next((q for (key, _), q in self.queued.items() if key == tape), None)
                if pending:
                    state = title(pending["stage"]) + "   " + state
            values = [fit(self.cell(tape, k), width, "center") for k in STAGES]
            out.append(line((f"{tape:<{self.labels}}", "reverse bold" if idx == self.nav.selected else WHITE),
                            " ", fit(item.get("recorder") or "-", 4), *values, "   ", (state, tone)))
        return out

    def queue(self, width):
        widths = [4, self.labels, 18, 8]
        widths.append(max(1, width - sum(widths) - len(widths)))
        out = [section(f"QUEUE  /  {len(self.queue_rows)}", width),
               row(widths, ["Rank", "Tape", "Stage", "State", "Requirement"], "bold")]
        for q in self.queue_rows:
            out.append(row(widths, [q.get("priority") or "-", (q["tape"], WHITE), title(q["stage"]),
                                    (q["state"], COLORS.get(q["state"], "#cdd8eb")), q["reason"]]))
        return out

    def timing(self, width, budget=None):
        if budget is not None:
            offset, keys = self.page(max(0, budget - 2))
        else:
            offset, keys = 0, list(self.keys)
            keys.sort(key=lambda k: not bool(self.tapes[k].get("summary", {}).get("candidates")))
        widths = [self.labels, 4, 11, 8, 10, 16, 15, 13, 8, 14]
        labels = ["Tape", "HR", "Orig IRIG", "Orig %", "Verified", "Authority", "Candidates", "Reference",
                  "Anchors", "Residual ms"]
        if width >= 160:
            labels.append("Overlap (s)")
            widths.append(22)
        show = list(range(len(labels))) if width >= 145 else [0, 2, 4, 5, 6]
        widths = [widths[k] for k in show]
        widths.append(max(1, width - sum(widths) - len(widths)))
        out = [section("TIMING & COMPANIONS", width), row(widths, [labels[k] for k in show] + ["Decision"], "bold")]
        for idx, tape in enumerate(keys, offset):
            t = self.tapes[tape]
            s = t.get("summary", {})
            survey = s.get("survey", "unknown")
            verified = s.get("verification") == "verified"
            span = s.get("verified_span_s")
            proof = clock(span) if span is not None else "yes" if verified else "no"
            review = s.get("review")
            decision = review or ("Native verified" if verified else s.get("confidence") or
                                  {"detected":"Potential reference", "partial":"Check coverage",
                                   "mixed":"IRIG + gap tones", "unknown":"Not surveyed", "missing":"No usable IRIG"}.get(survey, "Pending"))
            if t["state"] in ("waiting", "ready", "held", "failed"):
                decision = t["reason"] or decision
            if (tape, "companion") in self.jobs:
                decision = "Fitting shared speech"
            selected = idx == self.nav.selected and budget is not None
            residual = s.get("residual") or s.get("placement_p99_ms")
            if isinstance(residual, (float, int)):
                residual = f"{residual:.4g}"
            values = [(tape, "bold reverse" if selected else WHITE), t.get("recorder") or "-", survey,
                      s.get("coverage"), (proof, GOOD if verified else MUTED), s.get("authority"),
                      str(s.get("candidates") or "-").replace(tape.partition("_")[0]+"_", ""), s.get("reference"), s.get("anchors"),
                      residual, s.get("measured") or s.get("estimated")]
            out.append(row(widths, [values[k] if values[k] not in (None, "") else "-" for k in show] +
                           [(decision, HOLD if review else "#cdd8eb")]))
        return out

    def events(self, width, full=False):
        out = [section("EVENT HISTORY" if full else "RECENT EVENTS", width)]
        events = sorted(self.data["events"], key=lambda e: e["time"], reverse=True)
        events = events[:self.h + (self.nav.scroll if full else 0)]
        for e in events:
            message = e["message"]
            style = ALARM if re.search("fail|error|lost", message, re.I) else (
                GOOD if re.search("complete|verified|recovered", message, re.I)
                else HOLD if re.search("hold|held|review|retry", message, re.I) else "#cdd8eb")
            stamp = local(e["time"], "%m-%d %H:%M:%S" if full else "%H:%M:%S")
            out.append(line((stamp, MUTED), "  ", fit(e.get("tape") or "", self.labels), " ", (message, style)))
        return out

    def performance(self, width):
        return [section("PERFORMANCE", width), *(line(s) for s in performance(self.data, self.now))]

    def details(self):
        tape = self.nav.detail
        item = self.tapes.get(tape)
        if not item:
            return [line("Tape no longer present")]
        info = self.data.get("detail", {}).get(tape, {})
        channels = item.get("channels", [])
        tracks = (info.get("tracks") or "?") if tape in self.parked else len(channels)
        summary = item.get("summary", {})
        fraction = item.get("flutter_coverage")
        flutter = f"{fraction:.1%}" if fraction is not None else info.get("flutter", "-")
        out = [section(f"{tape}   /   {item.get('recorder') or '-'}   /   {item['state']}", self.w),
               line(item["reason"]), line("Source   ", item.get("source_path") or info.get("zip") or "-",
                     "   ", "available" if item.get("source") else "unavailable"),
               line("Registered  ", local(item.get("ingested") or info.get("registered"), "%Y-%m-%d %H:%M"),
                    "   Duration  ", clock(item.get("duration") or info.get("duration")),
                    f"   {tracks} tracks   Replacement requests  ", info.get("replacements", "-")),
               line("Verified archive  ", "yes" if item["delivered"] else "no", "   Flutter  ",
                    flutter)]
        for j in self.running:
            if j["tape"] != tape:
                continue
            rec = j.get("progress") or {}
            stage = j["stage"]
            out.extend([section(title(stage), self.w), line("Allocated   ", j["resources"], "   ", self.activity(j)),
                        line("Log  ", j.get("log", "-"))])
            completed = set(rec.get("completed_channels", []))
            completed.update(f"CH{ch:02}" for ch in item.get("channel_done", {}).get(stage, []))
            receipt = {"transcribe": "transcript", "deliver": "normalization", "denoise": "denoised"}.get(stage, stage)
            completed.update(info.get("receipts", {}).get(receipt, []))
            hosts = rec.get("channel_hosts", {})
            for i in range(0, len(channels), 10):
                values = []
                for ch in channels[i:i+10]:
                    stem = f"CH{ch:02}"
                    host = hosts.get(stem)
                    symbol = ({"genus":"G", "hgx":"HGX", "strata":"Strata", "gpu":"GPU"}.get(host.lower(), "P"), LIVE) if host else (
                        ("✓", GOOD) if stem in completed else ("·", MUTED))
                    values.extend([stem + " ", symbol, "    "])
                out.append(line(*values))
            if channels:
                out.append(line(("✓ receipt   P Proprius   G Genus   · no channel report", MUTED)))
        if channels and not any(j["tape"] == tape for j in self.running):
            out.append(line("Registered   ", " ".join(f"{ch:02}" for ch in channels)))
        out.append(section("TIMING DECISION", self.w))
        for field, value in summary.items():
            if value not in ("", None):
                out.append(line((f"{field:<20}", "#64d1ee"), value))
        for q in self.queue_rows:
            if q["tape"] == tape:
                out.append(line((title(q["stage"]) + "   ", HEAD), q["state"], "   ", q["reason"]))
        out.append(section("WORKING GENERATIONS", self.w))
        if tape in self.parked:
            out.append(line(f"Parked on D             {item.get('parked_bytes', 0)/GIB:8.2f} GiB"))
        for stage, size in item.get("cached", {}).items():
            out.append(line(f"D scratch  {stage:<14} {size/GIB:8.2f} GiB  last verified copy"))
        disk = info.get("disk", item.get("disk", {}))
        out.extend(line(f"{name:<24}  {size/GIB:8.2f} GiB") for name, size in disk.items())
        if tape in self.parked:
            completed = "  ".join(s for s in STAGES if s in self.parked[tape])
            out.append(section("HISTORY   /   completed before parking  " + completed, self.w))
        else:
            out.append(section("HISTORY   /   selected or reused  " + "  ".join(item["done"]), self.w))
        for h in self.data["history"]:
            if h["tape"] == tape:
                out.append(line(local(h["started"], "%m-%d %H:%M"), "   ", fit(title(h["stage"]), 22),
                                clock(h["ended"]-h["started"]), "  ", h["status"], "  ", h.get("log", "")))
        out.extend(line(local(e["time"]), "   ", e["message"]) for e in reversed(self.data["events"])
                   if e.get("tape") == tape and re.search("fail|held|error|retry", e["message"], re.I))
        return out

    def footer(self):
        totals = self.data.get("archives", {})
        names = "    ".join(f"{k.replace('_', ' ')}  {v}" for k, v in sorted(totals.items()))
        status = "ARCHIVED FINALS   " + (names or self.data.get("archive_status", "n/a"))
        controls = "1-7 Views   2 Workers   ↑↓ Select   Enter Detail   H Help   Q Quit"
        if self.w >= 150:
            controls = "Updated " + local(self.data["updated"]) + "    2s    " + controls
        if self.w < 100:
            controls = "H Help   Q Quit"
        if self.data.get("control_session") and not self.offline:
            controls = "[ ] Local   - + Genus   S Drain   1-7 Views   H Help   Q Detach"
        return line(fit((status, GOOD if totals else MUTED), self.w - cell_len(controls)), (controls, "#64d1ee"))

    def overview(self, room):
        result = self.resources()
        active = self.active()
        result += active[:max(3, room - len(result) - 4)]
        remaining = room - len(result)
        if self.large:
            bottom = max(7, min(16, (remaining-4)//3))
            middle = min(max(5, (remaining-bottom)//3), max(7, len(self.data["queue"])+2))
            if remaining - bottom - middle > len(self.keys) + 2:
                middle = min(len(self.keys)+2, remaining-bottom-len(self.keys)-2)
            matrix = self.matrix(remaining - bottom - middle)
            result += matrix
            left = (self.w - 3) // 2
            result += pair(self.queue(left), self.timing(self.w-3-left), self.w)[:middle]
            result += pair(self.events(left), self.performance(self.w-3-left), self.w)[:room - len(result)]
        else:
            event_count = 2 if self.small else max(4, remaining // 5)
            queue_count = min(max(3, remaining // 4), 7)
            if remaining >= event_count + queue_count + 3:
                result += self.matrix(remaining - event_count - queue_count)
            result += self.queue(self.w)[:queue_count]
            result += self.events(self.w)[:max(0, room - len(result))]
        return result

    def help(self):
        live = self.data.get("control_session") and not self.offline
        return [section("BATCH CONTROLS" if live else "MONITOR KEYS   /   read-only", self.w),
                *([line("[ / ]  Local down/up    - / +  Genus down/up    S  Drain processing"),
                   line("Active channels finish. Fixed-size operations use new limits at next launch.")] if live else []),
                *[line((f"{i}   ", LIVE), label) for i, label in enumerate(TABS, 1)],
                line("↑ ↓  Select tape or scroll     PgUp / PgDn  Ten rows"),
                line("Enter or D  Tape detail   Esc  Overview   A  Active tapes only"),
                line("R  Refresh   P  Freeze monitor only   Q  Detach"),
                line("P = Proprius   G = Genus   HGX / Strata = model requests   ASR = transcription"),
                line("Original IRIG % is provisional. Verified span requires an independently checked clock."),
                line("ETA covers the reporting substep. Elapsed covers the full scheduled operation."),
                line("Disk headroom excludes reservations and the safety floor. Worker slots are allocations."),
                line("Mission progress counts verified deliveries. Footer counts independently inventoried finals."),
                line("Parked rows show recorded completions before parking. Missing ZIPs are counted separately."),
                line("   ".join(f"{mark} {s}" for s, mark in MARKS.items()))]

    def body(self, room):
        nav = self.nav
        if not nav.detail:
            if nav.tab == 1:
                return self.overview(room)
            if nav.tab == 3:
                return self.matrix(room)
            if nav.tab == 5:
                return self.timing(self.w, room)
        if nav.detail:
            content = []
            for detail in self.details():
                if detail.cell_len > self.w:
                    content.extend(line(text) for text in chop_cells(detail.plain, max(1, self.w)))
                else:
                    content.append(detail)
        elif nav.tab == 2:
            content = self.active()
            content.extend(self.workers())
            content.append(section("STAGE LOGS", self.w))
            content.extend(line((j["tape"], WHITE), "   ", j.get("log", "-")) for j in self.running)
        elif nav.tab == 4:
            content = self.resources(True) + self.performance(self.w)
        elif nav.tab == 6:
            content = [line((s, HOLD)) for s in self.data.get("alerts", [])] + self.events(self.w, True)
        elif nav.tab == 7:
            content = self.queue(self.w)
        else:
            content = self.help()
        nav.scroll = min(nav.scroll, max(0, len(content) - room))
        return content[nav.scroll:nav.scroll+room]

    def render(self, ascii_only=False):
        result = self.header()
        room = max(0, self.h - len(result) - 1)
        result.extend(self.body(room)[:room])
        result.extend([Text()] * max(0, self.h - len(result) - 1))
        result.append(self.footer())
        for text in result:
            # Avoid embedded record newlines changing frame height. ANSI text
            # from subprocesses must not be interpreted as terminal control.
            text.plain = re.sub(r"[\x00-\x1f\x7f]", " ", text.plain)
            text.truncate(self.w, overflow="ellipsis")
            text.rstrip()
            if ascii_only:
                text.plain = text.plain.translate(ASCII).encode("ascii", "replace").decode()
        output = Text("\n").join(result[:self.h])
        output.no_wrap = True
        output.overflow = "crop"
        return output
