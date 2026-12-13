"""Admission control shared by the read-only planner and the live dispatcher."""

from collections import Counter

GIB = 1 << 30
GENERATIONS = ("denoise", "crosstalk", "flutter", "retime", "deliver")
REMOTE = {*GENERATIONS, "irig-scan", "irig-rows"}
PARALLEL = {*GENERATIONS, "irig-rows", "mapping", "companion"}
IO = {"ingest", "archive", "finalize"}
HEAVY = {*GENERATIONS, *IO, "genus-census", "companion", "cross-check", "park"}
LABELS = {
    "local": "Proprius workers", "genus": "Genus workers", "disk": "disk operations",
    "gpu": "GPU transcription", "ingest": "ingest", "archive": "archive",
    "hgx": "HGX requests", "network": "source/archive network", "parking": "D transfer",
}


def capacity(args):
    return dict(local=args.workers, genus=args.genus_workers or 0,
                gpu=args.transcriptions, hgx=args.hgx_requests, ingest=args.max_ingests,
                disk=args.disk_operations, archive=1, network=args.max_ingests + 1,
                transfers=args.genus_transfers, parking=1)


def remaining(info):
    """Conservative high water mark, in addition to bytes already on disk.

    PCM16 -> five float generations with 5% growth, plus metadata, maps,
    sidecars, transfer and render scratch. Partial generations get no credit.
    """
    done = set(info["done"])
    if info["delivered"] or "deliver" in done:
        return 0
    size = info["size"]
    if not size and not info["source"] and not info["started"]:
        return 0
    return (size * ("ingest" not in done) + size * 21 * len(set(GENERATIONS) - done) // 10
            + size * 3 // 2 + 2 * GIB)


def minimum(stage):
    demand = Counter()
    if stage in HEAVY:
        demand["disk"] = 1
    if stage == "park":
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
        if stage == "mapping":
            demand["hgx"] = 1
        if stage == "cross-check":
            demand["archive"] = demand["network"] = 1
    return demand


def compatible(a, b):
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


def distribute(selected, free, info):
    # Reserve one slot for each runnable stage first. Grow those assignments
    # round-robin, without disturbing work already running in a process pool.
    for host in ("local", "genus"):
        while free[host] > 0:
            before = free[host]
            for job in selected:
                stage, resources = job["stage"], job["resources"]
                if not free[host]:
                    break
                if host == "local":
                    if stage not in PARALLEL:
                        continue
                    if stage == "retime" and not info[job["tape"]].get("native", False):
                        continue
                    if stage == "mapping":
                        if resources["hgx"] == 2 or not free["hgx"]:
                            continue
                        resources["hgx"] += 1
                        free["hgx"] -= 1
                elif stage not in REMOTE and stage != "genus-census":
                    continue
                inventory = info[job["tape"]].get("channels")
                if inventory and stage in GENERATIONS and resources["local"] + resources["genus"] >= len(inventory):
                    continue
                resources[host] += 1
                free[host] -= 1
            if free[host] == before:
                break


def identity(job):
    return job["tape"], job["stage"], job.get("peer")


class Allocator:
    def __init__(self, args):
        self.args = args
        self.limits = capacity(args)
        self.since = {}

    def plan(self, decisions, active, info, disk, now, *, remote=True):
        args = self.args
        free = Counter(self.limits)
        live = {j["tape"] for j in active}
        busy = {identity(j) for j in active}
        for job in active:
            free.subtract(job["resources"])
        if not remote:
            free["genus"] = 0
        queue = []
        for d in decisions:
            if identity(d) in busy:
                continue
            job = dict(d)
            if job["stage"] == "genus-census" and (job["tape"], "flutter", None) in busy:
                continue
            if job["stage"] == "genus-census" and not free["genus"]:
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
        for job in [*active, *queue]:
            if job["stage"] == "park":
                needs[job["tape"]] = 0
        # Reserve the entire downstream path for work in flight, including
        # intervals between stages. Held data already reduces measured free.
        eligible = {k for k, _, _ in pending}
        committed = live.copy()
        reserved = sum(needs[k] for k in committed)
        pressure = disk.free - floor - reserved < max(needs.values(), default=0)
        for job in queue:
            key = identity(job)
            if key in pending:
                if pressure and job["stage"] in ("archive", "finalize", "deliver"):
                    job["priority"] = 1
                elif job["priority"] > 1:
                    # A continuously eligible stage moves up one tier per hour.
                    job["priority"] = max(2, job["priority"] - int((now - self.since[key]) / 3600))
        queue.sort(key=lambda d: (d["state"] != "ready", d["priority"],
                                  d.get("rank", 0), self.since.get(identity(d), now)))
        # Give already-started tapes first claim on headroom before admitting
        # speculative originals even if their compute resource is currently busy.
        for job in queue:
            k = job["tape"]
            if (k not in committed and k in eligible and info[k]["started"]
                    and reserved + needs[k] <= disk.free - floor):
                committed.add(k)
                reserved += needs[k]
        lookahead = {k for k in eligible | live if info[k]["started"]
                     and "denoise" not in info[k]["done"]}
        for job in active:
            if job["stage"] == "ingest":
                lookahead.add(job["tape"])
            elif job["stage"] == "denoise":
                lookahead.discard(job["tape"])
        selected = []
        for job in queue:
            if job["state"] != "ready":
                continue
            k, stage = job["tape"], job["stage"]
            need = minimum(stage)
            extra = 0 if k in committed else needs[k]
            deficit = reserved + extra + floor - disk.free
            conflict = next((j for j in [*active, *selected] if not compatible(j, job)), None)
            short = [LABELS[r] for r in need if need[r] > free[r]]
            if conflict:
                reason = f"{conflict['tape']} {conflict['stage']} using shared evidence"
            elif deficit > 0 and (extra or (needs[k] and k not in live)):
                reason = f"disk space, need {deficit / GIB:.1f} GiB more"
            elif k not in live and len(live) >= args.max_active_tapes:
                reason = f"active tape limit {args.max_active_tapes}"
            elif (stage == "ingest" and not info[k]["started"] and job["priority"] > 2
                  and len(lookahead) >= args.ingest_lookahead):
                reason = f"ingest lookahead {args.ingest_lookahead}"
            elif short:
                reason = ", ".join(short) + " capacity"
            else:
                job["resources"] = need
                free.subtract(need)
                selected.append(job)
                committed.add(k)
                reserved += extra
                live.add(k)
                if stage == "ingest":
                    lookahead.add(k)
                if stage == "denoise":
                    lookahead.discard(k)
                continue
            job.update(state="waiting", reason=f"{reason} · {job['reason']}", resource_wait=True)
        distribute(selected, free, info)
        # A parallel blind survey receives a third of a new remote pool
        # alongside channel work. A lone census can still use every slot.
        for census in selected:
            if census["stage"] == "genus-census":
                for peer in selected:
                    if (peer["tape"] == census["tape"] and peer["stage"] in GENERATIONS):
                        a, b = census["resources"], peer["resources"]
                        total = a["genus"] + b["genus"]
                        limit = len(info[peer["tape"]].get("channels", [])) or total + b["local"]
                        shift = min(a["genus"] - max(1, total // 3), limit - b["local"] - b["genus"])
                        if shift > 0:
                            a["genus"] -= shift
                            b["genus"] += shift
        storage = dict(total=disk.total, free=disk.free, minimum=floor, reserved=reserved,
                       uncommitted=disk.free - reserved - floor,
                       required=sum(needs[k] for k in eligible | live),
                       reservations={k: needs[k] for k in committed})
        return selected, queue, storage
