"""GPU handoff tests without a production runtime or actual model."""
import sys
from pathlib import Path
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
import one_tape
import mission_resources
import strata_gpu
import tape_metadata
from flutter_plan_store import planning_lock


class Runtime:
    def __init__(self):
        self.loaded = True
        self.model = "fixture"
        self.in_flight = 0
        self.actions = []
        self.ignore = False
        self.race = False

    def __call__(self, method, route, body=None):
        if route == "/v1/telemetry":
            return dict(instance=dict(id="mine"), model=dict(id=self.model, loaded=self.loaded))
        if route == "/v1/status":
            return dict(service="strata", model=self.model, auto_load=True,
                        activity=dict(in_flight=self.in_flight))
        assert method == "POST" and body == {"model": "fixture"}
        if self.race:
            self.race = False
            raise BlockingIOError
        self.actions.append(route)
        if not self.ignore:
            self.loaded = route == "/v1/load"

    def set(self, load):
        return strata_gpu.transition(self, "mine", "fixture", load, deadline=time.monotonic() + 2)


def test_one_unload_per_transcription_pass(monkeypatch):
    server = Runtime()
    server.race = True
    monkeypatch.setattr(strata_gpu.time, "sleep", lambda _: None)
    for load in (False, False, False, True, True):
        server.set(load)
        assert server.loaded == load
    assert server.actions == ["/v1/unload", "/v1/load"]


def test_never_interrupt_busy_or_unrelated_model():
    server = Runtime()
    server.in_flight = 1
    with pytest.raises(strata_gpu.HandoffError, match="busy"):
        strata_gpu.transition(server, "mine", "fixture", False, deadline=0)
    server.model = "different"
    with pytest.raises(strata_gpu.HandoffError, match="changed"):
        server.set(False)
    assert not server.actions
    server.model, server.in_flight, server.ignore = "fixture", 0, True
    with pytest.raises(strata_gpu.HandoffError, match="did not confirm"):
        server.set(False)


def test_whisper_fails_closed_and_releases_lock(tmp_path, monkeypatch):
    monkeypatch.setattr(tape_metadata, "ROOT", tmp_path)
    tape = tape_metadata.Tape(tmp_path, "A8_T194")
    calls = []
    def change(load):
        calls.append(load)
        if len(calls) == 1:
            raise RuntimeError("unavailable")
    def recognize(args):
        with pytest.raises(ValueError, match="Another planner"):
            with planning_lock(tape.processing.parent / "strata-whisper-gpu"):
                pytest.fail("missing GPU lock")
        calls.append("recognize")
        raise InterruptedError
    monkeypatch.setattr(strata_gpu, "switch", change)
    monkeypatch.setattr(one_tape, "post_channels", lambda *a: [dict(channel=2)])
    monkeypatch.setattr(one_tape.import_module("06_transcribe"), "main", recognize)
    with pytest.raises(RuntimeError, match="unavailable"):
        one_tape.transcribe(tape, tmp_path)
    with pytest.raises(InterruptedError):
        one_tape.transcribe(tape, tmp_path)
    with strata_gpu.gpu(tape, None, load=True):
        pass
    assert calls == [False, False, "recognize", True]
    a, b = dict(tape="a", stage="transcribe"), dict(tape="b", stage="mapping")
    assert not mission_resources.compatible(a, b)
    assert not mission_resources.compatible(b, a)
