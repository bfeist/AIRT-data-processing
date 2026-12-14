"""Live job telemetry in the mission processing directory, outside portable selections."""

import json
import os
import socket
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from mission_process import Drained, draining
from tape_metadata import put


class Job:
    def __init__(self, work, tape, command=None):
        directory = Path(work) / "jobs" / tape
        self.path = directory / "stages" / f"{command}.json" if command else directory / "status.json"
        self.host = socket.gethostname()
        self.state = dict(tape=tape, host=self.host, status="running", started=time.time(),
                          pid=os.getpid(), command=command)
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
        self.publish(stage=name, since=time.time(), done=0, total=0, unit="ch", detail="", hosts=None,
                     baseline=0, assigned={}, channel_hosts={}, completed_channels=[],
                     request_count=0, latency_seconds=None)

    def progress(self, done, total, detail="", unit="ch"):
        self.publish(done=done, total=total, detail=detail, unit=unit)

    def census(self, record):
        counts = record["counts"]
        reused = sum(bool(j.get("reused")) for j in record["jobs"].values())
        self.publish(baseline=reused, done=counts["complete"], total=sum(counts.values()), unit="blocks",
                     hosts=record["hosts"], detail=f"{len(record['failures'])} failures")

    def track(self, items, label, *, denoise=False, baseline=0):
        items = list(items)
        completed = []
        for i, item in enumerate(items):
            if draining():
                self.publish(done=i, completed_channels=completed)
                raise Drained()
            channel = label(item)
            self.publish(done=i, total=len(items), detail=channel, channel_hosts={channel: self.host},
                         assigned={channel: item["frames"]} if denoise else {}, baseline=baseline,
                         completed_channels=list(completed))
            yield item
            completed.append(channel)
        self.publish(done=len(items), total=len(items), detail="verifying", channel_hosts={}, assigned={},
                     completed_channels=completed)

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
        except Drained:
            self.publish(status="interrupted", detail="Drained", channel_hosts={}, hosts={}, assigned={})
            raise
        except BaseException as error:
            self.publish(status="held", detail=str(error) or type(error).__name__, channel_hosts={}, hosts={})
            raise
        else:
            self.publish(status="complete", done=self.state["total"], detail="", channel_hosts={}, hosts={})
        finally:
            stop.set()
            thread.join()
