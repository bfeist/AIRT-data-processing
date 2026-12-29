"""Detached, read-only samples. A blocked share never blocks the display thread."""
from collections import deque
import ctypes
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import threading
import time

from tape_metadata import TAPE, read, rows

GIB = 2**30


class Samples:
    """At most one daemon per probe. Only the UI thread initiates refreshes."""

    def __init__(self):
        self.last = {}
        self.running = {}
        self.values = {}
        self.errors = {}
        self.events = deque(maxlen=80)
        self.gpu_history = deque(maxlen=720)

    def refresh(self, key, seconds, func, *args):
        now = time.monotonic()
        if key in self.running or now - self.last.get(key, -seconds) < seconds:
            return

        def collect():
            old_error = self.errors.get(key)
            try:
                value = func(*args)
                self.values[key] = (time.time(), value)
                self.errors.pop(key, None)
                if key == "gpu":
                    self.gpu_history.append(value["cpu"])
                if old_error:
                    self.events.append(dict(time=time.time(), tape="", message=f"{key} telemetry recovered"))
            except Exception as exc:  # An optional probe must never close a monitor.
                self.errors[key] = str(exc) or type(exc).__name__
                if not old_error:
                    self.events.append(dict(time=time.time(), tape="", message=f"{key} unavailable"))
            finally:
                del self.running[key]

        self.last[key] = now
        thread = threading.Thread(target=collect, name="monitor-" + key, daemon=True)
        self.running[key] = thread
        thread.start()

    def wait(self, seconds):
        deadline = time.monotonic() + seconds
        for thread in list(self.running.values()):
            thread.join(max(0, deadline - time.monotonic()))

    def get(self, key, default=None):
        return self.values.get(key, (None, default))[1]

    def snapshot(self, now, periods):
        result = {}
        for key, period in periods.items():
            if key in self.values:
                updated, value = self.values[key]
                result[key] = dict(value, updated=updated,
                                   stale=key in self.errors or now - updated > 2 * period)
            elif key in self.errors:
                result[key] = {"offline": True}
        if self.gpu_history and "gpu" in result:
            samples = list(self.gpu_history)
            result["gpu"]["mean"] = sum(samples) / len(samples)
        return result


def capacity(path):
    if not Path(path).is_dir():
        raise OSError(f"Unavailable directory {path}")
    info = shutil.disk_usage(path)
    return dict(total=info.total, free=info.free)


class DiskRates:
    """Read local Windows logical-drive counters, avoiding system-wide attribution."""

    def __init__(self):
        self.queries = {}

    def sample(self, drive):
        if os.name != "nt" or not drive:
            return {}
        pdh = ctypes.windll.pdh
        if drive not in self.queries:
            query = ctypes.c_void_p()
            if pdh.PdhOpenQueryW(None, 0, ctypes.byref(query)):
                return {}
            counters = {}
            for operation in ("Read", "Write"):
                counter = ctypes.c_void_p()
                name = rf"\LogicalDisk({drive})\Disk {operation} Bytes/sec"
                if not pdh.PdhAddEnglishCounterW(query, name, 0, ctypes.byref(counter)):
                    counters[operation.lower()] = counter
            self.queries[drive] = query, counters
        query, counters = self.queries[drive]
        if pdh.PdhCollectQueryData(query):
            return {}

        class Value(ctypes.Structure):
            _fields_ = [("status", ctypes.c_uint32), ("rate", ctypes.c_double)]

        result = {}
        for label, counter in counters.items():
            value = Value()
            if not pdh.PdhGetFormattedCounterValue(counter, 0x200, None, ctypes.byref(value)):
                if value.status in (0, 1):
                    result[label] = value.rate / 1e6
        return result

    def local(self, work):
        import psutil
        mem = psutil.virtual_memory()
        result = dict(cpu=psutil.cpu_percent(interval=.25), ram=mem.total - mem.available, total=mem.total)
        return result | self.sample(Path(work).drive)


def output(*command):
    return subprocess.check_output(command, text=True, stderr=subprocess.DEVNULL,
                                   stdin=subprocess.DEVNULL, timeout=6,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def gpu():
    data = output("nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total",
                  "--format=csv,noheader,nounits")
    cpu, used, total = map(float, data.splitlines()[0].split(","))
    return dict(cpu=cpu, ram=used * 2**20, total=total * 2**20)


def genus(denoise=False):
    # Use the configured analysis host only. No prompts or known-hosts updates.
    from _bootstrap import install
    install()
    from flutter_detection import GENUS

    command = ("head -1 /proc/stat && sleep 0.3 && head -1 /proc/stat && "
               "grep -E '^Mem(Total|Available):' /proc/meminfo")
    if denoise:
        probe = Path(__file__).with_name("dashboard_genus.py").read_text(encoding="utf8")
        command += " && python3 -c " + shlex.quote(probe)
    data = output("ssh", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
                  "-o", "UpdateHostKeys=no", "-o", "ConnectTimeout=3", GENUS["ssh"],
                  command)
    first, last, total, available, *channels = data.strip().splitlines()
    delta = [int(b) - int(a) for a, b in zip(first.split()[1:9], last.split()[1:9])]
    cpu = 100 * (1 - sum(delta[3:5]) / sum(delta))
    ram = int(total.split()[1]) * 1024
    return dict(cpu=cpu, ram=ram - int(available.split()[1]) * 1024, total=ram,
                **(json.loads(channels[0]) if channels else {}))


def worker_details(state):
    """Best-effort local PID matches and original recording labels for Operations."""
    import psutil

    result = {}
    for job in state["active"]:
        rec = job.get("progress") or {}
        tape = job["tape"]
        hosts = rec.get("channel_hosts") or {}
        if not hosts or not TAPE.fullmatch(tape):
            continue
        key = (tape, job["started"])
        labels, pids = {}, {}
        result[key] = dict(labels=labels, pids=pids)
        folder = Path(state["paths"]["metadata"]) / state["mission"] / "tapes" / tape
        try:
            for source in rows(folder / "originals.tsv"):
                match = re.search(r"_CH(\d+)_(.*?)_\d{3}-", source.get("archived_wav", ""))
                if match:
                    labels[f"CH{int(match[1]):02}"] = match[2].replace("_", " ")
        except (OSError, ValueError):
            pass
        if not rec.get("pid") or job["stage"] != "denoise":
            continue
        try:
            children = psutil.Process(rec["pid"]).children()
        except psutil.Error:
            continue
        for child in children:
            try:
                for handle in child.open_files():
                    path = Path(handle.path)
                    ch = path.parent.name
                    if (path.parent.parent.name == tape and ch in hosts and hosts[ch] != "Genus"
                            and path.name in ("cleanup.partial", "unity.wav", "cleanup.jsonl")):
                        pids[ch] = child.pid
                        break
            except (OSError, psutil.Error):
                continue
    return dict(jobs=result)


def details(paths, mission, tape):
    """Only stat audio sizes and selected metadata for the open tape."""
    if not TAPE.fullmatch(tape):
        raise ValueError("No matching tape")
    root = Path(paths["metadata"]) / mission / "tapes" / tape
    info = {}
    source = root / "source.json"
    if source.is_file():
        info["registered"] = source.stat().st_mtime
        info["zip"] = read(source)["zip"]
        info["tracks"] = len(rows(root / "originals.tsv"))
    info["replacements"] = len(rows(root / "hansen-replacements.tsv"))
    plan = root / "flutter/plan.json"
    if plan.is_file():
        data = read(plan)
        info["flutter"] = data.get("coverage", data.get("qualification_method"))
        info["duration"] = data["inventory"].get("duration_seconds")
    info["receipts"] = {}
    for path in root.glob("channels/CH*/*.json"):
        info["receipts"].setdefault(path.stem, []).append(path.parent.name)
    work = Path(paths["work"])
    info["disk"] = {}
    for stage in ("orig_concatenated", "denoised", ".denoise-staging", "crosstalk_removed",
                  "defluttered_shared", "retimed", "final"):
        folder = work / stage / tape
        if folder.is_dir():
            info["disk"][stage] = sum(path.stat().st_size for path in folder.glob("**/*")
                                      if path.is_file())
    return info
