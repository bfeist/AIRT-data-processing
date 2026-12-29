"""Admission control shared by the read-only planner and the live dispatcher."""

from collections import Counter
from mission_batch import TRANSFERS

GIB = 1 << 30
GENERATIONS = ("denoise", "crosstalk", "flutter", "retime", "deliver")
SURVEYS = {"align", "irig-scan", "genus-census"}
REMOTE = {*GENERATIONS, "irig-scan", "irig-rows"}
# Apollo 15 measured the denoise and census pools. The other starting
# limits follow the production configurations in docs/rolling_missions.md.
GENUS_DEFAULTS = {"denoise": 6, "crosstalk": 6, "genus-census": 8, "flutter": 10,
                  "retime": 12, "deliver": 12}


def genus_limits(args):
    host = args.genus_workers or 0
    caps = GENUS_DEFAULTS | dict(getattr(args, "genus_stage_limit", ()))
    return {stage: min(host, caps.get(stage, host)) for stage in sorted(REMOTE | {"genus-census"})}


PARALLEL = {*GENERATIONS, "irig-rows", "mapping", "companion"}
IO = {"ingest", "archive", "finalize"}
# Only reserve a whole-stage slot for bulk file movement or verification.
# DSP and surveys use worker pools and separately bounded Genus transfers.
BULK_IO = {*IO, "park", "restore", *TRANSFERS}
LABELS = {
    "local": "Proprius workers", "genus": "Genus workers", "disk": "disk operations",
    "gpu": "GPU transcription", "ingest": "ingest", "archive": "archive",
    "hgx": "model requests", "network": "source/archive network", "parking": "D transfer",
}


def capacity(args):
    return dict(local=args.workers, genus=args.genus_workers or 0,
                gpu=args.transcriptions, hgx=min(16, args.hgx_requests), ingest=args.max_ingests,
                disk=args.disk_operations, archive=1, network=args.max_ingests + 1,
                transfers=args.genus_transfers, parking=1)


def disk_wait(used, limit):
    return f"Queued for disk I/O ({used}/{limit} slots busy)"


def scratch(info):
    return info["size"] * 3 // 2 + 2 * GIB


def remaining(info):
    """Conservative high water mark, in addition to bytes already on disk.

    PCM16 -> overlapping float generations with 5% growth, plus metadata, maps,
    sidecars, transfer and render scratch. Partial generations get no credit.
    """
    done = set(info["done"])
    if info["delivered"] or "deliver" in done:
        return 0
    size = info["size"]
    if not size and not info["source"] and not info["started"]:
        return 0
    # Successful 05b retires 03 and 04 before 07b and delivery start.
    # Existing files already reduce measured free space, including leftovers
    # from an interrupted cleanup. Never add projected deletions to free.
    peak = max(len(set(GENERATIONS[:3]) - done), len(set(GENERATIONS[3:]) - done))
    return (size * ("ingest" not in done) + size * 21 * peak // 10
            + scratch(info))


def minimum(stage):
    demand = Counter()
    if stage in BULK_IO:
        demand["disk"] = 1
    if stage in ("park", "restore") or stage in TRANSFERS:
        demand["parking"] = 1
    elif stage in IO:
        demand["archive" if stage != "ingest" else "ingest"] = 1
        demand["network"] = 1
    elif stage == "genus-census":
        demand["genus"] = 1
    elif stage == "transcribe":
        demand["gpu"] = 1
    else:
        demand["local"] = 1
        if stage in ("mapping", "correct"):
            demand["hgx"] = 1
        if stage == "cross-check":
            demand["archive"] = demand["network"] = 1
    return demand


def compatible(a, b):
    if {a["stage"], b["stage"]} == {"transcribe", "mapping"}:
        return False  # Whisper and the Strata model share the workstation GPU.
    # Each normal stage materializes receipts in its tape's audio tree. The
    # separately locked census is the only same-tape read-only exception.
    if a["tape"] == b["tape"]:
        stages = {a["stage"], b["stage"]}
        return stages in ({"genus-census", "denoise"}, {"genus-census", "crosstalk"})
    for reader, writer in ((a, b), (b, a)):
        if writer["stage"] in ("archive", "finalize") and writer["tape"] in reader.get("references", ()):
            return False
        if reader.get("peer") == writer["tape"] and writer["stage"] == "cross-check":
            return False
    return True


def fill_tape(jobs, free, info, stage_free):
    """Give one tape its usable workers before admitting the next tape."""
    census = next((j for j in jobs if j["stage"] == "genus-census"), None)
    for job in jobs:
        stage, resources = job["stage"], job["resources"]
        if stage == "genus-census":
            continue
        local = free["local"] if stage in PARALLEL else 0
        remote = free["genus"] if stage in REMOTE else 0
        if stage == "irig-rows":
            local = min(local, 8 - resources["local"])
        if stage == "correct":
            extra = min(free["hgx"], 16 - resources["hgx"])
            resources["hgx"] += extra
            free["hgx"] -= extra
        if stage == "mapping":
            local = min(local, free["hgx"], 2 - resources["hgx"])
            resources["hgx"] += local
            free["hgx"] -= local
        if census:
            # Keep a third of this tape's Genus pool for its simultaneous survey.
            remote -= min(stage_free["genus-census"], max(0, (remote + 1) // 3 - 1))
        if remote:
            remote = min(remote, stage_free[stage])
        if stage in GENERATIONS and info.get("channels"):
            completed = info.get("channel_done", {}).get(stage, ())
            slots = max(0, len(info["channels"]) - len(completed) - resources["local"] - resources["genus"])
            local = min(local, slots)
            remote = min(remote, slots - local)
        if remote:
            stage_free[stage] -= remote
        for host, extra in (("local", local), ("genus", remote)):
            if extra:
                resources[host] += extra
                free[host] -= extra
    if census:
        extra = min(free["genus"], stage_free["genus-census"])
        census["resources"]["genus"] += extra
        free["genus"] -= extra
        stage_free["genus-census"] -= extra


def identity(job):
    return job["tape"], job["stage"], job.get("peer")


class Allocator:
    def __init__(self, args):
        self.args = args
        self.limits = capacity(args)
        self.genus_limits = genus_limits(args)
        self.since = {}
        self.window = set()
        self.cpu_order = []

    def plan(self, decisions, active, info, disk, now, *, remote=True):
        args = self.args
        free = Counter(self.limits)
        live = {j["tape"] for j in active}
        busy = {identity(j) for j in active}
        stage_free = self.genus_limits.copy()
        for job in active:
            free.subtract(job["resources"])
            if job["stage"] in stage_free:
                stage = job["stage"]
                stage_free[stage] = max(0, stage_free[stage] - job["resources"].get("genus", 0))
        if not remote:
            free["genus"] = 0
        # A live reduction drains existing work before any new admission.
        for host in ("genus", "local"):
            free[host] = max(0, free[host])
        queue = []
        for d in decisions:
            if identity(d) in busy:
                continue
            job = dict(d)
            if job["stage"] == "genus-census" and (job["tape"], "flutter", None) in busy:
                continue
            if job["stage"] == "genus-census" and not (free["genus"] and stage_free["genus-census"]):
                # With a busy or disconnected remote host, local 05 can
                # finish the same qualified survey once 04 is complete.
                if "crosstalk" in info[job["tape"]]["done"]:
                    job.update(stage="flutter", reason="Local census and flutter · Genus occupied")
                elif not remote:
                    continue
            queue.append(job)
        pending = {identity(d) for d in queue if d["state"] == "ready"}
        self.since = {key: self.since.get(key, now) for key in pending}
        floor = int(args.min_free_gib * GIB)
        needs = {k: remaining(v) for k, v in info.items()}
        if getattr(args, "batch", None):
            # Charge only the current pass. Completed generations already reduce
            # measured free space. Never count a future release as free.
            needs = dict.fromkeys(info, 0)
            for job in [*active, *queue]:
                k, stage = job["tape"], job["stage"]
                if stage.startswith("fetch-"):
                    need = info[k]["cached"][stage[6:]]
                elif stage in TRANSFERS or stage in ("archive", "finalize"):
                    need = 0
                else:
                    need = scratch(info[k])
                    if stage == "ingest":
                        need += info[k]["size"]
                    elif stage in GENERATIONS:
                        need += info[k]["size"] * 21 // 10
                needs[k] = max(needs[k], need)
        for job in [*active, *queue]:
            if job["stage"] == "park":
                needs[job["tape"]] = 0
            elif job["stage"] == "restore":
                item = info[job["tape"]]
                needs[job["tape"]] = item.get("restore_bytes", item["parked_bytes"])
        # Surveys write evidence only. A concurrent audio writer on the
        # same tape still needs the full downstream reservation.
        eligible = {k for k, _, _ in pending}

        def budget(job):
            k = job["tape"]
            if job["stage"] in SURVEYS:
                return min(needs[k], scratch(info[k]))
            return needs[k]

        committed = Counter()
        for job in active:
            k = job["tape"]
            committed[k] = max(committed[k], budget(job))
        reserved = sum(committed.values())
        pressure = disk.free - floor - reserved < max(needs.values(), default=0)
        for job in queue:
            key = identity(job)
            if key in pending:
                if pressure and job["stage"] in ("archive", "finalize", "deliver"):
                    job["priority"] = 1
                elif job["priority"] > 1:
                    # A continuously eligible stage moves up one tier per hour.
                    job["priority"] = max(2, job["priority"] - int((now - self.since[key]) / 3600))
        # Keep CPU precedence across stages even when waiting denoises
        # have aged. Storage relief still comes first.
        order = {k: i for i, k in enumerate(self.cpu_order)}
        queue.sort(key=lambda d: (d["state"] != "ready", not info[d["tape"]]["started"],
                                  d["priority"] != 1, order.get(d["tape"], len(order)),
                                  d["priority"], d.get("rank", 0), self.since.get(identity(d), now)))
        # Keep a tape across stage boundaries and worker waits. On restart
        # rebuild from receipts. Holds and dependency waits have no ready row.
        # A fresh ZIP takes a slot only when extraction actually starts.
        window = live.copy()
        for job in sorted(queue, key=lambda j: j["tape"] not in self.window):
            if len(window) >= args.max_active_tapes:
                break
            k = job["tape"]
            if (job["state"] == "ready" and info[k]["started"]
                    and (not budget(job) or budget(job) <= disk.free - floor - reserved)):
                window.add(k)
        # Give already-started tapes first claim on headroom before admitting
        # speculative originals even if their compute resource is currently busy.
        # Give writers first claim. Protect future work on survey tapes
        # before speculative ingest only when the full budget fits.
        for job in sorted([*queue, *active], key=lambda j: j["stage"] in SURVEYS):
            k = job["tape"]
            extra = needs[k] - committed[k]
            if (extra and k in window and info[k]["started"]
                    and reserved + extra <= disk.free - floor):
                committed[k] = needs[k]
                reserved += extra
        lookahead = {k for k in window if info[k]["started"]
                     and "denoise" not in info[k]["done"]}
        for job in active:
            if job["stage"] == "ingest":
                lookahead.add(job["tape"])
            elif job["stage"] == "denoise":
                lookahead.discard(job["tape"])
        self.cpu_order = [k for k in self.cpu_order if k in window]
        groups = {}
        for job in queue:
            if job["state"] == "ready":
                groups.setdefault(job["tape"], []).append(job)
        selected = []
        for k, jobs in groups.items():
            start = len(selected)
            for job in jobs:
                stage = job["stage"]
                need = minimum(stage)
                if (stage == "denoise" and getattr(args, "batch", None)
                        and not free["local"] and free["genus"] and stage_free[stage]):
                    # A live batch pool can start on Genus while local slots drain.
                    need = Counter(genus=1)
                extra = max(0, budget(job) - committed[k])
                deficit = reserved + extra + floor - disk.free
                conflict = next((j for j in [*active, *selected] if not compatible(j, job)), None)
                short = [r for r in need if need[r] > free[r]]
                if conflict:
                    reason = f"{conflict['tape']} {conflict['stage']} using shared evidence"
                elif k not in window and len(window) >= args.max_active_tapes:
                    reason = f"active tape limit {args.max_active_tapes}"
                elif (stage == "ingest" and not info[k]["started"] and job["priority"] > 2
                      and len(lookahead) >= args.ingest_lookahead):
                    reason = f"ingest lookahead {args.ingest_lookahead}"
                elif stage == "genus-census" and not stage_free[stage]:
                    reason = f"Genus census limit {self.genus_limits[stage]}"
                elif "disk" in short:
                    limit = self.limits["disk"]
                    reason = disk_wait(limit - free["disk"], limit)
                    others = [LABELS[r] for r in short if r != "disk"]
                    if others:
                        reason += " · " + ", ".join(others) + " busy"
                elif short:
                    reason = ", ".join(LABELS[r] for r in short) + " capacity"
                elif deficit > 0 and (extra or (needs[k] and k not in live)):
                    reason = f"disk space reservation, need {deficit / GIB:.1f} GiB more"
                else:
                    job["resources"] = need
                    free.subtract(need)
                    if need["genus"]:
                        stage_free[stage] -= need["genus"]
                    selected.append(job)
                    committed[k] += extra
                    reserved += extra
                    live.add(k)
                    window.add(k)
                    if stage == "ingest":
                        lookahead.add(k)
                    if stage == "denoise":
                        lookahead.discard(k)
                    continue
                job.update(state="waiting", reason=f"{reason} · {job['reason']}", resource_wait=True)
            admitted = selected[start:]
            fill_tape(admitted, free, info[k], stage_free)
            if k not in self.cpu_order and any(j["resources"]["local"] or j["resources"]["genus"]
                                               for j in admitted):
                self.cpu_order.append(k)
        self.window = window
        storage = dict(total=disk.total, free=disk.free, minimum=floor, reserved=reserved,
                       uncommitted=disk.free - reserved - floor,
                       required=sum(needs[k] for k in eligible | live),
                       reservations=dict(committed))
        return selected, queue, storage
