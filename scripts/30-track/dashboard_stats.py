"""Measured throughput, bottlenecks and monitor-only health checks."""
from collections import Counter, defaultdict, deque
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
    if state == "running" and "audio_rate" in rec:
        speed = f"{rec['audio_rate']:.1f}x audio" if rec["audio_rate"] else "warming up"
        if not rec.get("renders") and rec.get("scan_rate"):
            speed = f"{rec['scan_rate']:.1f}x scan"
        eta = rec["audio_eta"]
    return rec, state, speed, eta


class DenoiseRates:
    """Follow each cursor independently so resumed work never counts as new audio."""

    def __init__(self):
        self.samples = defaultdict(deque)
        self.speeds = {}

    def update(self, data, now):
        remote = data["telemetry"].get("genus", {})
        live = set()
        for job in data["active"]:
            rec = job.get("progress") or {}
            if job["stage"] != "denoise" or not rec.get("assigned") or rec.get("status") != "running":
                continue
            run = job["tape"], job["started"]
            live.add(run)
            # A cached scheduler snapshot may be displayed more than once.
            rec = job["progress"] = rec.copy()
            scans = rec["scans"] = rec.get("scans", {}).copy()
            renders = rec["renders"] = rec.get("renders", {}).copy()
            hosts = rec["channel_hosts"]
            frames = rec["assigned"]
            if not remote.get("stale") and now - remote.get("updated", 0) <= 30:
                for ch, size in frames.items():
                    point = remote.get("denoise", {}).get(f"{job['tape']}/{ch}")
                    if hosts.get(ch) == "Genus" and point and point[0] >= rec["since"] and size:
                        fraction = min(1, point[2] / size)
                        if point[1] == "scan":
                            scans[ch] = fraction
                        else:
                            renders[ch] = fraction
                            rec["done"] += fraction
            parts = []
            rec["worker_rates"] = {}
            rec["audio_rate"] = 0
            for phase, values in (("scan", scans), ("render", renders)):
                if not values:
                    continue
                rate = 0
                for ch, fraction in values.items():
                    stamp = remote["updated"] if hosts[ch] == "Genus" else rec["updated"]
                    key = run, ch, phase
                    history = self.samples[key]
                    seconds = fraction * frames[ch] / 8000
                    if history and seconds < history[-1][1]:
                        history.clear()
                    if not history or stamp > history[-1][0]:
                        history.append((stamp, seconds))
                    while len(history) > 1 and history[1][0] <= stamp - 300:
                        history.popleft()
                    elapsed = stamp - history[0][0]
                    if elapsed >= 45:
                        speed = (seconds - history[0][1]) / elapsed
                        rec["worker_rates"][ch] = speed
                        rate += speed
                        if speed:
                            self.speeds[key] = speed
                text = f"{phase} {sum(values.values()) / len(values):.0%} ({len(values)})"
                if phase == "scan":
                    rec["scan_rate"] = rate
                    if renders and rate:
                        text += f" {rate:.1f}x"
                if phase == "render":
                    rec["audio_rate"] = rate
                parts.append(text)
            rec["detail"] = "  ".join([*parts, " ".join(ch[2:] for ch in frames)])
            rec["audio_eta"] = self.estimate(run, rec) if rec["audio_rate"] else None
        for cache in (self.samples, self.speeds):
            for key in list(cache):
                if key[0] not in live:
                    del cache[key]

    def estimate(self, run, rec):
        # Model the two passes separately. A prefetched channel waits for
        # a free Genus slot and cannot shorten the last worker's finish time.
        typical = {}
        for phase in ("scan", "render"):
            rates = [v for (r, _, p), v in self.speeds.items() if r == run and p == phase]
            if rates:
                typical[phase] = median(rates)
        frames = rec["assigned"]
        waiting = rec["total"] - len(rec.get("completed_channels", [])) - len(frames)
        unseen = frames.keys() - rec["scans"].keys() - rec["renders"].keys()
        if "render" not in typical or ((waiting or unseen or rec["scans"]) and "scan" not in typical):
            return None
        loads = defaultdict(list)
        for ch, size in frames.items():
            if ch in unseen:
                continue
            cost = 0
            for phase, fraction in (("scan", rec["scans"].get(ch, 1)), ("render", rec["renders"].get(ch, 0))):
                if fraction < 1:
                    cost += size / 8000 * (1 - fraction) / self.speeds.get((run, ch, phase), typical[phase])
            loads[rec["channel_hosts"][ch]].append(cost)
        for ch in unseen:
            host = rec["channel_hosts"][ch]
            pool = loads[host]
            if not pool or len(pool) < (rec.get("hosts") or {}).get(host, {}).get("active", 1):
                return None  # missing telemetry, not a known prefetch
            pool[pool.index(min(pool))] += frames[ch] / 8000 * sum(1 / v for v in typical.values())
        workers = [t for pool in loads.values() for t in pool]
        for _ in range(waiting):
            workers[workers.index(min(workers))] += median(frames.values()) / 8000 * sum(1 / v for v in typical.values())
        return max(workers, default=None)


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
                sample = (rec["done"], rec.get("scans"))
                if done != sample:
                    changed = now
                self.samples[key] = (sample, changed)
                threshold = {"denoise": 7200, "crosstalk": 7200, "ingest": 1800,
                             "mapping": 1800, "transcribe": 3600}.get(stage, 5400)
                if now - changed > threshold and rec["done"] < rec["total"]:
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
        stages = ["ingest", "irig-scan", "align", "denoise", "crosstalk", "flutter", "transcribe", "correct",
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
                # Older history charged DSP and surveys for their entire runtime.
                if pool == "disk" and "disk_stages" in data and stage not in data["disk_stages"]:
                    continue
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
