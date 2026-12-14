"""Read-only progress enrichment shared by the scheduler and detached monitor."""
from functools import lru_cache
import json
from pathlib import Path
import re

from tape_metadata import generation, read, shared_reader


@lru_cache(maxsize=64)
def scan_cursor(path, modified, size):
    # The writer may be midway through a long JSON line. Only read the tail.
    with open(path, "rb", opener=shared_reader) as stream:
        stream.seek(max(0, size - 256 * 1024))
        lines = stream.read(256 * 1024).split(b"\n")
    for line in reversed(lines[:-1]):
        try:
            # Each block reads two hops but only advances one 30 s hop.
            return json.loads(line)["start_frame"] + 30 * 8000
        except (ValueError, KeyError, TypeError):
            continue
    return 0


def render_cursor(work, job, stem, frames):
    # Windows can reject replacement of an open destination even with
    # FILE_SHARE_DELETE. Never open the live checkpoint from either poller.
    if job.get("audio_root"):
        stage = generation(Path(job["audio_root"]), ".denoise-staging", job["tape"]) / stem
        try:
            size = (stage / "unity.wav").stat().st_size
        except FileNotFoundError:
            pass
        else:
            # Frozen wav_header: mono float32 with RIFF or RF64 header.
            header = 92 if frames * 4 + 48 >= 0xffffffff else 56
            return max(0, (size - header) // 4)
    return read(work / "checkpoints" / job["tape"] / stem / "checkpoint.json")["cursor"]


def denoise_progress(work, job):
    """Keep the frequency scan separate from estimated rendered frames."""
    assigned = job.get("assigned", {})
    hosts = job.get("channel_hosts", {})
    if not assigned and len(hosts) == 1:
        # Serial workers started before frame counts were published.
        stem = next(iter(hosts))
        receipt = work / "receipts/orig_concatenated" / job["tape"] / "ingest.json"
        if receipt.is_file():
            for name, source in read(receipt)["outputs"].items():
                match = re.search(r"_CH(\d+)_", name)
                if match and f"CH{int(match[1]):02}" == stem:
                    assigned = {stem: sum(s["frames"] for s in source["sources"])}
                    break
    scans, renders = {}, {}
    for stem, frames in assigned.items():
        if frames <= 0 or hosts.get(stem) == "Genus":
            continue
        try:
            cursor = render_cursor(work, job, stem, frames)
        except (OSError, ValueError, KeyError):
            partial = work / "hints" / job["tape"] / stem / "cleanup.partial"
            try:
                stat = partial.stat()
                if stat.st_mtime >= job["since"]:
                    scans[stem] = min(frames, scan_cursor(partial, stat.st_mtime_ns, stat.st_size)) / frames
            except OSError:
                pass
            continue
        if 0 < cursor <= frames:
            job["done"] += cursor / frames
            renders[stem] = cursor / frames
    job["done"] = round(job["done"], 4)
    job["scans"] = scans
    job["renders"] = renders
    if len(assigned) == 1 and (scans or renders):
        stem = next(iter(assigned))
        phase = "scan" if scans else "render"
        job["detail"] = f"{stem} {phase} {(scans or renders)[stem]:.1%}"
    elif scans or renders:
        parts = [f"{name} {sum(values.values()) / len(values):.1%} ({len(values)})"
                 for name, values in (("scan", scans), ("render", renders)) if values]
        job["detail"] = "  ".join([*parts, job.get("detail", "")])


@lru_cache(maxsize=16)
def latest(path, modified, size):
    # The final line may still be in flight. Never rescan an unchanged session.
    group = {}
    with open(path, "rb", opener=shared_reader) as stream:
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
