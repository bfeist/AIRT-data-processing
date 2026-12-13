"""Read-only progress enrichment shared by the scheduler and detached monitor."""
from functools import lru_cache
import json

from tape_metadata import generation, read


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


@lru_cache(maxsize=16)
def latest(path, modified, size):
    # The final line may still be in flight. Never rescan an unchanged session.
    group = {}
    with path.open("rb") as stream:
        for line in stream:
            if line.endswith(b"\n"):
                row = json.loads(line)
                if "done_hours" in row:
                    group = row
    return group


def asr(work, job):
    for path in sorted((work / "asr_sessions/sessions").glob("*/session.json"), reverse=True):
        session = read(path)
        if session["started_ns"] / 1e9 < job["since"]:
            break
        if job["tape"] not in session["scope"].get("tape", []):
            continue
        job.update(unit="ch-h", total=session["pending_channel_hours"], detail="GPU preparation")
        progress = path.with_name("progress.jsonl")
        if progress.exists():
            info = progress.stat()
            group = latest(progress, info.st_mtime_ns, info.st_size)
            if group:
                channels = sorted({row[0].split("/")[-1] for row in group.get("ledger", [])})
                job.update(done=group["done_hours"],
                           detail=f"GPU group {group['group'] + 1} complete " + " ".join(channels))
        break


def enrich_progress(work, job):
    """Apply once to a fresh status record. Never gate processing on telemetry."""
    if job.get("status") != "running":
        return
    try:
        if job.get("stage") == "06 ASR":
            asr(work, job)
        elif job.get("stage", "").startswith("03 "):
            denoise_progress(work, job)
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        job["detail"] = "Detailed progress unavailable"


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
