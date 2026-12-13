"""Isolated process, publication and recovery checks for rolling mission workers."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
import os
from pathlib import Path
import shlex
import signal
import sys
import tarfile
import threading
from types import SimpleNamespace
import zipfile

import pytest
from test_mission_catalog import delivered
from test_tape_metadata import pilot

from flutter_plan_store import planning_lock
import genus_jobs
import mission_asr
import mission_catalog
from mission_process import Stage
from mission_store import Store
import one_tape
from pipeline_status import Job
from tape_metadata import read, rows
from transcribe_run import writer


def test_scheduled_denoise_spawn_and_standalone_lock(tmp_path, monkeypatch):
    tape, _ = pilot(tmp_path)
    args = [str(Path(one_tape.__file__)), "denoise", tape.name, "--workers", "2",
            "--work", str(tmp_path / "work"), "--metadata-root", str(tmp_path / "meta")]
    jobs = tape.processing / "jobs"
    log = tmp_path / "worker.log"
    with planning_lock(jobs / "mission-queue"):
        monkeypatch.setattr(sys, "argv", args)
        with pytest.raises(SystemExit) as hold:
            one_tape.main()
        assert hold.value.code == 2
        assert not (jobs / tape.name / "status.json").exists()
        worker = Stage(args, dict(os.environ, AIRT_MISSION_STAGE="denoise"), log)
        try:
            worker.process.wait(90)
            assert worker.poll() == 0, log.read_text()
        finally:
            worker.stop()
    state = read(jobs / tape.name / "stages/denoise.json")
    assert state["status"] == "complete" and state["completed_channels"] == ["CH02"]
    assert (tape.path / "channels/CH02/denoised.json").exists()
    assert not (jobs / tape.name / "status.json").exists()


def test_status_per_concurrent_stage(tmp_path):
    cpu = Job(tmp_path, "A7_T990", "denoise")
    remote = Job(tmp_path, "A7_T990", "genus-census")
    with cpu.monitor("03 denoise"):
        with remote.monitor("05 census"):
            cpu.publish(done=2, total=4, channel_hosts={"CH02": "Genus"})
            remote.progress(14, 20, "block 15", "blocks")
            assert read(cpu.path)["channel_hosts"] == {"CH02": "Genus"}
            assert read(remote.path)["done"] == 14
        assert read(cpu.path)["status"] == "running"
        assert read(remote.path)["status"] == "complete"


def test_transfer_limit_and_recovery(tmp_path, monkeypatch):
    for key, value in dict(AIRT_MISSION_STAGE="genus-census", AIRT_MISSION_TAPE="G8_T100",
                           AIRT_MISSION_JOBS=str(tmp_path / "jobs"), AIRT_GENUS_TRANSFERS="1").items():
        monkeypatch.setenv(key, value)
    pending = threading.Event()

    def receive():
        pending.set()
        with genus_jobs.transfer_slot("download", "CH30.wav"):
            return genus_jobs.active_transfers(tmp_path)

    with ThreadPoolExecutor(1) as pool:
        with pytest.raises(InterruptedError), genus_jobs.transfer_slot("upload", "CH01.wav"):
            waiting = pool.submit(receive)
            assert pending.wait(2)
            assert not waiting.done()
            assert genus_jobs.active_transfers(tmp_path)[0]["file"] == "CH01.wav"
            raise InterruptedError("simulated transfer failure")
        [record] = waiting.result(timeout=5)
        assert record["direction"] == "download" and record["file"] == "CH30.wav"
    assert not genus_jobs.active_transfers(tmp_path)


def test_remote_transfer_drains_padding_before_wait(tmp_path, monkeypatch):
    result = b"fixture"
    payload = io.BytesIO()
    with tarfile.open(fileobj=payload, mode="w") as archive:
        receipt = json.dumps({"result": hashlib.sha256(result).hexdigest()}).encode()
        for key, value in [("result", result), ("_hashes.json", receipt)]:
            info = tarfile.TarInfo(key)
            info.size = len(value)
            archive.addfile(info, io.BytesIO(value))

    class FakeSSH:
        def __init__(self, command, **options):
            assert "coordinator disconnected" in command[-1]
            self.stdin = io.BytesIO()
            self.stdout = io.BufferedReader(io.BytesIO(payload.getvalue() + bytes(1 << 20)))

        def __enter__(self):
            return self

        def wait(self):
            assert not self.stdin.closed
            assert self.stdout.read(1) == b""
            return 0

        def __exit__(self, *args):
            self.stdin.close()
            self.stdout.close()

    monkeypatch.setattr(genus_jobs.subprocess, "Popen", FakeSSH)
    wav = tmp_path / "source.wav"
    wav.write_bytes(result)
    with genus_jobs.run(tmp_path, "irig", {"audio.wav": wav}) as folder:
        assert (folder / "result").read_bytes() == result


def test_remote_disconnect_terminates_private_process_group(monkeypatch):
    import select

    # Execute only the watcher code, with a fake Genus child and pipe EOF.
    _, _, code, command = shlex.split(genus_jobs.supervised("fixture"))
    stopped = []

    def spawn(cmd, *, shell, stdin, start_new_session):
        assert cmd == "fixture" and start_new_session
        return SimpleNamespace(pid=456, poll=lambda: None, wait=lambda: stopped.append("wait"))

    with monkeypatch.context() as m:
        m.setattr(sys, "argv", ["watch", command])
        m.setattr(genus_jobs.subprocess, "Popen", spawn)
        m.setattr(select, "select", lambda *args: ([0], [], []))
        m.setattr(os, "read", lambda *args: b"")
        m.setattr(os, "killpg", lambda pid, sig: stopped.append((pid, sig)), raising=False)
        m.setattr(signal, "SIGKILL", 9, raising=False)
        m.setattr(signal, "SIGHUP", 1, raising=False)
        m.setattr(signal, "signal", lambda *args: None)
        with pytest.raises(SystemExit, match="disconnected"):
            exec(code, {})
    assert stopped == [(456, 9), "wait"]


def test_mission_asr_limits_preparation(tmp_path, monkeypatch):
    tape, _ = pilot(tmp_path)
    seen = []

    def run(args):
        seen.extend(args)
        raise InterruptedError("before GPU")

    monkeypatch.setenv("AIRT_MISSION_STAGE", "transcribe")
    monkeypatch.setattr(one_tape, "post_channels", lambda *args: [dict(channel=2)])
    monkeypatch.setattr(one_tape.import_module("06_transcribe"), "main", run)
    with pytest.raises(InterruptedError):
        one_tape.transcribe(tape, tmp_path / "work")
    assert seen[seen.index("--prep-workers") + 1] == "1"


def test_asr_writers_recover_only_their_own_tape(tmp_path):
    store = Store(tmp_path / "transcripts", tmp_path / "sessions")
    settings = mission_asr.Settings()
    sources = [SimpleNamespace(tape=f"A7_T{n}", collection="tape") for n in (991, 992)]
    with writer(store, settings, sources[:1]) as (key, _):
        def scratch(source):
            return store.settings_dir(key) / "sources/tape" / source.tape / "CH01/.tmp-c00000"

        live, stale = map(scratch, sources)
        live.mkdir(parents=True)
        stale.mkdir(parents=True)
        with writer(store, settings, sources[1:]) as (other, removed):
            assert other == key and removed == 1 and live.exists() and not stale.exists()
            with pytest.raises(ValueError, match="Another planner"), writer(store, settings, sources):
                pytest.fail("duplicate writer")
    with writer(store, settings, sources[:1]) as (_, removed):
        assert removed == 1 and not live.exists()


def test_concurrent_workbook_and_cleanup(tmp_path):
    final = tmp_path / "final"
    tapes = [delivered(tmp_path, name, [0]) for name in ("A7_T100", "A7_T101")]
    first = tapes[0]
    key = final / first.name / "channels.tsv"
    key.parent.mkdir(parents=True)
    key.write_bytes((first.path / key.name).read_bytes())
    marker = first.processing / "jobs" / first.name / "cleanup.json"
    marker.parent.mkdir(parents=True)
    marker.write_bytes(b"{}")
    second = tapes[1]
    with planning_lock(second.processing / "jobs" / second.name / "archive"):
        mission_catalog.publish(first, final)
        assert not (second.path / "summary.md").exists()
    with ThreadPoolExecutor(2) as pool:
        calls = [pool.submit(mission_catalog.publish, tape, final) for tape in tapes]
        assert [job.result() for job in calls] == [(2, 4)] * 2
    assert not (key.parent / "summary.md").exists()
    assert not (first.path / "summary.md").exists()
    assert (second.path / "summary.md").is_file()
    assert len(rows(final / mission_catalog.KEY)) == 4
    with zipfile.ZipFile(final / mission_catalog.BOOK) as wb:
        assert wb.testzip() is None
    for name in (mission_catalog.KEY, mission_catalog.SUMMARY, mission_catalog.BOOK):
        assert (final / name).read_bytes() == (first.base / "shared" / name).read_bytes()
