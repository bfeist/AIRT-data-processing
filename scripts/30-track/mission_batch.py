"""Stage barriers over the normal evidence graph, with shared denoise pools and one scratch transfer."""
from batch_scratch import GENERATIONS


PASSES = ("ingest", "irig-scan", "align", "denoise", "crosstalk", "flutter",
          "transcribe", "correct", "timing", "retime", "mapping", "deliver", "all")
TRANSFERS = {"save-" + stage for stage in GENERATIONS} | {"fetch-denoise", "fetch-retime"}


def phase(job, info):
    stage = job["stage"]
    if stage == "timing" and "transcribe" not in info["done"]:
        return "transcribe"  # Native clock verification must precede ASR.
    if stage.startswith("save-"):
        return stage[5:]
    if stage == "fetch-denoise":
        return job["for_stage"]
    return {"genus-census": "flutter", "companion": "timing", "irig-rows": "timing",
            "archive": "deliver", "finalize": "deliver", "fetch-retime": "deliver",
            "cross-check": "all"}.get(stage, stage)


def prepare(row, info):
    stage = row["stage"]
    if stage in ("archive", "finalize", "cross-check") or row["state"] != "ready":
        return
    done = info["done"]
    for generation in GENERATIONS:
        if generation in ("denoise", "crosstalk") and "flutter" in done:
            continue  # Previously reclaimed by the standard 05b journal.
        if generation in done and generation not in info.get("cached", {}):
            row.update(stage="save-" + generation, reason=f"Verify {generation} copy on D")
            return
    for generation, consumers in (("denoise", ("crosstalk", "genus-census", "flutter")), ("retime", ("deliver",))):
        if stage in consumers and generation in info.get("cold", ()):
            row.update(stage="fetch-" + generation, for_stage="flutter" if stage == "genus-census" else stage,
                       reason=f"Restore and verify {generation} on F")
            return


def constrain(limit, decisions, active, records):
    """Keep later rows visible, but never use a waiting tape to advance the barrier."""
    ceiling = PASSES.index(limit)
    running = [j for j in active if j["stage"] not in TRANSFERS]
    transferring = [j for j in active if j["stage"] in TRANSFERS]
    ready = []
    for row in decisions:
        info = records[row["tape"]]
        prepare(row, info)
        if row["state"] != "ready":
            continue
        step = phase(row, info)
        if PASSES.index(step) > ceiling and row["stage"] not in ("archive", "finalize"):
            row.update(state="complete", reason=f"Batch through {limit} finished. Next {step}")
        else:
            ready.append(row)
    def order(job):
        return PASSES.index(phase(job, records[job["tape"]]))
    barrier = min(map(order, [*active, *ready]), default=ceiling)
    # Publish and verify each local delivery before normalizing another tape.
    urgent = next((j for j in ready if j["stage"] in ("archive", "finalize")), None)
    for row in ready:
        if order(row) != barrier:
            row.update(state="waiting", reason="Next pass after " + PASSES[barrier])
        elif urgent and row is not urgent and order(urgent) == barrier:
            row.update(state="waiting", reason="Verifying delivery on O")
    # Only one prefetched tape may wait for its consumer. This also bounds F
    # usage when delivery or flutter is slower than the drive.
    warm = {j["tape"] for j in ready if j["stage"] in ("genus-census", "flutter", "deliver")
            and j["state"] == "ready" and not any(a["tape"] == j["tape"] for a in active)}
    taken = {False: bool(running), True: bool(transferring)}
    for row in ready:
        if row["state"] != "ready":
            continue
        if row["stage"] == "denoise":
            continue  # The allocator shares this pass across tapes.
        transfer = row["stage"] in TRANSFERS
        if taken[transfer] or (row["stage"].startswith("fetch-") and warm):
            row.update(state="waiting", reason="Waiting for " + ("scratch transfer slot" if transfer else "current tape"))
        else:
            taken[transfer] = True
    return PASSES[barrier]
