"""Measured throughput, bottlenecks and monitor-only health checks."""
from collections import Counter, defaultdict
from statistics import median
import time

from dashboard_progress import measure
from dashboard_telemetry import GIB


def clock(seconds):
    if seconds is None:
        return "-"
    minutes, seconds = divmod(max(0, round(seconds)), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{seconds:02}"


def local(timestamp, fmt="%H:%M:%S"):
    return time.strftime(fmt, time.localtime(timestamp)) if timestamp else "-"


def stage_stats(job, now):
    progress = job.get("progress") or {}
    started = job["started"]
    rec = dict(since=started, updated=started, done=0, total=0, unit="", status="running") | progress
    state, _, rate, eta = measure(rec, now)
    unit = rec["unit"]
    if not rate or state != "running":
        speed = "-"
    elif unit == "ch-h":
        speed = f"{rate:.1f}x audio"
    elif unit in ("blocks", "regions"):
        speed = f"{rate/60:.1f} {'blk' if unit == 'blocks' else 'reg'}/min"
    elif unit in ("files", "bytes"):
        speed = f"{rate/3.6e9:.1f} MB/s" if unit == "bytes" else (
            f"{rate/3600:.1f} files/s" if rate >= 3600 else f"{rate/60:.1f} files/m")
    else:
        speed = f"{rate:.1f} {unit}/h"
    return rec, state, speed, eta


class Health:
    """Follow units, separately from the 5 s worker heartbeat."""

    def __init__(self):
        self.samples = {}
        self.idle = None

    def alerts(self, data, now):
        warnings = data.get("warnings", [])
        alerts = list(warnings.values() if isinstance(warnings, dict) else warnings)
        retries = Counter(e["tape"] for e in data["events"] if "retry" in e["message"].lower()
                          and now - e["time"] < 86400)
        for tape, count in retries.items():
            if count >= 3 and data["tapes"].get(tape, {}).get("state") != "complete":
                alerts.append(f"{tape} {count} retries in 24 h")
        for key, item in data.get("telemetry", {}).items():
            if item.get("offline") or item.get("stale"):
                alerts.append(key + (" unavailable" if item.get("offline") else " stale"))
        for tape, item in data["tapes"].items():
            if item["state"] in ("failed", "held") or item.get("summary", {}).get("review"):
                alerts.append(f"{tape} {item['state']}  " +
                              (item.get("summary", {}).get("review") or item["reason"]))
        if now - data["updated"] > 45 and not data["state"].startswith("completed"):
            return ["Scheduler heartbeat stale since " + local(data["updated"])] + alerts
        storage = data["storage"]
        if storage.get("uncommitted", 1) <= 0 or any(
            "disk space" in q["reason"].lower() for q in data["queue"]
        ):
            alerts.append("Working space constrained")
        keys = set()
        for job in data["active"]:
            rec, state, _, _ = stage_stats(job, now)
            stage = job["stage"]
            key = (job["tape"], stage, job["started"], rec["since"])
            keys.add(key)
            label = f"{job['tape']} {stage}"
            if state in ("stale", "failed", "held") and rec.get("detail") != "Preflight":
                alerts.append(label + "  " + state + " " + rec.get("detail", ""))
            # A stage without counters is not stalled simply because it is long.
            if rec["total"]:
                done, changed = self.samples.get(key, (None, now))
                if done != rec["done"]:
                    changed = now
                self.samples[key] = (rec["done"], changed)
                threshold = {"denoise": 7200, "crosstalk": 7200, "ingest": 1800,
                             "mapping": 1800, "transcribe": 3600}.get(stage, 5400)
                if now - changed > threshold and done < rec["total"]:
                    alerts.append(f"{label} unchanged for {clock(now - changed)}")
        self.samples = {k: v for k, v in self.samples.items() if k in keys}
        ready = any(q["state"] == "ready" for q in data["queue"])
        idle = any(data["used"].get(k, 0) < data["limits"].get(k, 0) for k in ("local", "gpu", "genus"))
        if ready and idle and data["state"] != "draining":
            self.idle = self.idle or now
            if now - self.idle > 60:
                alerts.append("Ready work and idle capacity for " + clock(now - self.idle))
        else:
            self.idle = None
        return alerts


def forecast(data, history, now):
    """Estimate remaining wall time from resource-seconds of similar completed work.

    Scale by PCM bytes (duration times registered track count). For each pool,
    divide aggregate demand by capacity. Also bound by the slowest tape chain.
    No forecast for unobserved paths, holds, or a missing workload estimate.
    """
    tapes = data["tapes"]
    remaining = [k for k, t in tapes.items() if not t["delivered"]]
    if any(t["state"] in ("held", "failed") or t.get("summary", {}).get("review")
           for t in tapes.values()):
        return "Blocked by holds or failures"
    if not remaining:
        return "All deliveries verified"
    learning = "Learning  /  insufficient comparable history"
    samples = defaultdict(list)
    for item in history:
        tape = tapes.get(item["tape"], {})
        size = tape.get("size")
        elapsed = item["ended"] - item["started"]
        if size and elapsed > 0:
            stage = item["stage"]
            native = tape.get("summary", {}).get("survey") in ("detected", "partial", "verified")
            samples[stage, native if stage in ("flutter", "timing", "retime") else None].append(
                (elapsed / size, item["resources"]))
    loads = Counter()
    longest = 0
    for tape in remaining:
        item = tapes[tape]
        size = item.get("size")
        if not size:
            return learning
        route = item.get("summary", {}).get("survey")
        stages = ["ingest", "irig-scan", "align", "denoise", "crosstalk", "flutter", "transcribe",
                  "timing", "retime", "mapping", "deliver", "archive"]
        if route in ("detected", "partial", "verified"):
            stages.append("irig-rows")
        elif route in ("missing", "mixed"):
            if route == "mixed":
                stages.append("irig-rows")
            if data["limits"].get("genus"):
                stages.append("genus-census")
            if item["summary"].get("candidates"):
                stages.append("companion")
        else:
            return learning
        chain = 0
        for stage in set(stages) - set(item["done"]) - set(item.get("bypass", [])):
            records = samples[stage, route not in ("missing", "mixed") if stage in ("flutter", "timing", "retime") else None]
            if not records:
                return learning
            seconds = median(t for t, _ in records) * size
            for job in data["active"]:
                if job["tape"] == tape and job["stage"] == stage:
                    _, _, _, eta = stage_stats(job, now)
                    seconds = eta if eta is not None else max(seconds * .1, seconds - now + job["started"])
            if stage != "genus-census":
                chain += seconds
            for pool, capacity in data["limits"].items():
                if capacity:
                    loads[pool] += seconds * median(r.get(pool, 0) for _, r in records) / capacity
        longest = max(longest, chain)
    eta = max(longest, max(loads.values(), default=0))
    return f"~{clock(eta)}  /  {local(now+eta, '%b %d %H:%M')} local  /  low confidence" if eta else learning


def performance(data, now):
    perf, limits = data["performance"], data["limits"]
    uptime = max(1, data["updated"] - data["started"])
    history = [h for h in data["history"] if h["status"] in ("complete", "completed")]
    starts = {h["tape"]: h["started"] for h in reversed(history) if h["stage"] == "ingest"}
    archives = {h["tape"]: h["ended"] for h in history if h["stage"] == "archive"}
    spans = [end - starts[k] for k, end in archives.items() if k in starts and end > starts[k]]
    avg = clock(sum(spans) / len(spans)) if spans else "Learning"
    delivered = perf.get("delivered", 0)
    last_day = sum(now - end <= 86400 for end in archives.values())
    durations = [data["tapes"][k].get("source_hours") for k, end in archives.items()
                 if end >= data["started"] and k in data["tapes"]]
    source = f"{sum(durations):.1f} ch-h" if durations and all(durations) else "-"
    bottleneck = Counter(q["reason"].partition(" · ")[0] for q in data["queue"] if q["state"] == "waiting")
    constraint = bottleneck.most_common(1)[0][0] if bottleneck else "No queued waits"

    def usage(name):
        if limits.get(name) and name + "_seconds" in perf:
            return f"{perf[name + '_seconds'] / uptime / limits[name]:.0%}"
        return "-"

    return [
        f"Session  {delivered} delivered    Last 24 h  {last_day} recorded    Mean tape  {avg}",
        f"Source  {source}    Throughput  {delivered * 86400 / uptime:.1f} tapes/day",
        f"Mean allocation    Proprius {usage('local')}    Genus {usage('genus')}    GPU {usage('gpu')}",
        f"Archived  {perf.get('archived', 0)/GIB:.1f} GiB    Reclaimed  {perf.get('reclaimed', 0)/GIB:.1f} GiB",
        "Top wait  " + constraint,
        "Mission ETA  " + forecast(data, history, now),
    ]
