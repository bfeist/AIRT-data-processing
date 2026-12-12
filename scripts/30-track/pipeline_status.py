"""Live job telemetry in the mission processing directory, outside portable selections."""

import json
import socket
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from tape_metadata import put


class Job:
    def __init__(self, work, tape):
        self.path = Path(work) / "jobs" / tape / "status.json"
        self.host = socket.gethostname()
        self.state = dict(tape=tape, host=self.host, status="running", started=time.time())
        self.audio_root = None
        self.lock = threading.Lock()

    def publish(self, **changes):
        with self.lock:
            if self.audio_root:
                self.state["audio_root"] = str(self.audio_root)
            self.state.update(changes, updated=time.time())
            data = (json.dumps(self.state, ensure_ascii=False) + "\n").encode()
            try:
                put(self.path, data, replace=True)
            except OSError:
                # A transient telemetry failure must not abort a render.
                pass

    def stage(self, name):
        self.publish(stage=name, since=time.time(), done=0, total=0, unit="ch", detail="", hosts=None, baseline=0, assigned={})

    def progress(self, done, total, detail="", unit="ch"):
        self.publish(done=done, total=total, detail=detail, unit=unit)

    def census(self, record):
        counts = record["counts"]
        reused = sum(bool(j.get("reused")) for j in record["jobs"].values())
        self.publish(baseline=reused, done=counts["complete"], total=sum(counts.values()), unit="blocks",
                     hosts=record["hosts"], detail=f"{len(record['failures'])} failures")

    def track(self, items, label):
        items = list(items)
        for i, item in enumerate(items):
            self.progress(i, len(items), label(item))
            yield item
        self.progress(len(items), len(items), "verifying")

    @contextmanager
    def monitor(self, stage):
        self.stage(stage)
        stop = threading.Event()

        def heartbeat():
            while not stop.wait(5):
                self.publish()

        thread = threading.Thread(target=heartbeat, daemon=True)
        thread.start()
        try:
            yield
        except BaseException as error:
            self.publish(status="held", detail=str(error) or type(error).__name__)
            raise
        else:
            self.publish(status="complete", done=self.state["total"], detail="")
        finally:
            stop.set()
            thread.join()
