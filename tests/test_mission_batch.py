"""Stage order, live limits and scratch recovery on synthetic audio only."""
from concurrent.futures import Future
import threading
import time

import pytest

from test_rolling_queue import FixtureMission, options, offer, worker
from test_tape_metadata import pilot, synthetic_map
import batch_scratch as cache
import genus_jobs
import mission_batch as batch
import mission_controls as controls
import mission_queue as scheduler
import one_tape
from mission_evidence import channel_receipts
from tape_metadata import digest, read, rows, put


def test_dashboard_batch_commands_and_matrix():
    from test_rolling_dashboard import sample, render, Navigation

    data = sample()
    data.update(batch="all", phase="denoise", control_session="a" * 32)
    for view in range(1, 9):
        nav = Navigation()
        nav.tab = view
        display = render(data, 120, 36, nav)
        assert "PASS  03 Denoise" in display and "S Drain" in display
        assert "Q Detach" in display


def test_batches_use_barriers_and_leave_holds_visible(tmp_path, worker):
    paths = {k: ["irig-scan", "align", "denoise"] for k in ("A7_T1", "A7_T2", "A7_T3")}
    evidence = FixtureMission(tmp_path, paths)
    runner = scheduler.Dispatcher(options(batch="align", plain=True), evidence, tmp_path / "processing")
    with pytest.raises(ValueError, match="isolated fixture failure"):
        runner.run()
    frame = read(runner.path)
    assert [h["stage"] for h in frame["history"]] == ["irig-scan"] * 3 + ["align"] * 2
    assert frame["tapes"]["A7_T3"]["state"] == "failed"
    assert frame["tapes"]["A7_T1"]["state"] == "complete"
    assert not frame["tapes"]["A7_T1"]["delivered"]
    assert not frame["control_session"]


def test_next_pass_waits_for_scratch_and_only_one_can_prefetch():
    records = {k: dict(done=["denoise", "crosstalk"], cached={"denoise": 12, "crosstalk": 12},
                       cold=["denoise"]) for k in "abc"}
    del records["a"]["cached"]["crosstalk"]
    choices = [offer(k, "flutter") for k in records]
    assert batch.constrain("all", choices, [], records) == "crosstalk"
    assert [r["stage"] for r in choices if r["state"] == "ready"] == ["save-crosstalk"]
    records["a"].update(cached=records["b"]["cached"], cold=[])
    choices = [offer(k, "flutter") for k in records]
    assert batch.constrain("all", choices, [offer("a", "flutter")], records) == "flutter"
    assert [r["stage"] for r in choices if r["state"] == "ready"] == ["fetch-denoise"]
    choices = [offer(k, "flutter") for k in records]
    batch.constrain("all", choices, [], records)
    assert [r["stage"] for r in choices if r["state"] == "ready"] == ["flutter"]


def test_full_batch_finishes_archive_before_new_delivery():
    records = {k: dict(done=[]) for k in "ab"}
    for stage in ("archive", "finalize"):
        choices = [offer("a", "deliver"), offer("b", stage)]
        assert batch.constrain("all", choices, [], records) == "deliver"
        assert [r["stage"] for r in choices if r["state"] == "ready"] == [stage]


def test_scratch_restoration_hashes_and_edition(tmp_path, monkeypatch):
    tape, inv = pilot(tmp_path, "A8_T42")
    work, store = tmp_path / "work", tmp_path / "scratch"
    aligned = tape.aligned(inv)
    one_tape.denoise(tape, work, inv)
    den = tape.audio(work, "denoised") / "CH02/CH02.wav"
    stamp, sha = den.stat().st_mtime_ns, digest(den)
    def transfer(task):
        cache.transfer(tape, work, store, task, 0)
    with monkeypatch.context() as m:
        m.setattr(cache.shutil, "copyfileobj", lambda *args: (_ for _ in ()).throw(InterruptedError()))
        with pytest.raises(InterruptedError):
            transfer("save-denoise")
    assert den.exists() and not cache.marker(tape, "denoise").exists()
    transfer("save-denoise")
    assert den.exists()
    one_tape.crosstalk(tape, work, inv, aligned)
    transfer("save-crosstalk")
    assert not den.exists()
    info = dict(channels=[2])
    cache.inspect(tape, work, info)
    assert info["cold"] == ["denoise"]
    orig = {r["archived_wav"]: r for r in rows(tape.path / "originals.tsv")}
    assert channel_receipts(tape, work, [2], orig, {}, cold=info["cold"]) == {"denoise": [2], "crosstalk": [2]}
    copy = store / tape.name / "denoised/CH02/CH02.wav"
    contents = copy.read_bytes()
    copy.write_bytes(contents[::-1])
    with pytest.raises(ValueError, match="checksum"):
        transfer("fetch-denoise")
    assert not den.exists()
    copy.write_bytes(contents)
    copy.touch()
    transfer("fetch-denoise")
    assert digest(den) == sha and copy.exists() and den.stat().st_mtime_ns == stamp
    synthetic_map(work / "plan", aligned)
    tape.publish_flutter(work / "plan")
    one_tape.flutter(tape, work, aligned, None)
    transfer("save-flutter")
    with pytest.raises(ValueError):
        transfer("save-final")
    assert not (store / tape.name / "final").exists()
    receipt = tape.path / "channels/CH02/denoised.json"
    receipt.write_bytes(receipt.read_bytes() + b" ")
    with pytest.raises(ValueError, match="edition"):
        transfer("fetch-denoise")


def test_limits_are_session_scoped_and_drain_is_explicit(tmp_path):
    root = tmp_path / "_processing/Apollo_08"
    runner = scheduler.Dispatcher(options(batch="all", workers=1, genus_workers=1), None, root)
    state = dict(mission=root.name, updated=time.time(), control_session=runner.session, state="running")
    for key in "[]]-":
        assert controls.request(tmp_path, state, key)
    assert not list(controls.commands(root, "another"))
    runner.controls()
    assert runner.resources.limits["local"] == 3 and runner.resources.limits["genus"] == 0
    assert not runner.interrupts
    assert not controls.request(tmp_path, dict(state, updated=0), "s")
    assert controls.request(tmp_path, state, "s")
    runner.controls()
    assert runner.interrupts == 1


def test_resize_during_channel_dispatch(tmp_path, monkeypatch):
    path = tmp_path / "limits"
    monkeypatch.setenv("AIRT_BATCH_LIMITS", str(path))
    monkeypatch.setattr(genus_jobs, "slots", 0)
    sizes = []
    class Pool:
        def __init__(self, **kw):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *a):
            pass
        def submit(self, *a):
            return Future()
    def wait(pending, **kw):
        sizes.append(len(pending))
        if len(sizes) == 1:
            put(path, b'{"local":3, "genus":1}')
            return set(), set(pending)
        put(path, b'{"local":1, "genus":0}', replace=True)
        first = next(iter(pending))
        first.set_result(None)
        return {first}, set(pending) - {first}
    monkeypatch.setattr(one_tape, "ProcessPoolExecutor", Pool)
    monkeypatch.setattr(one_tape, "wait", wait)
    one_tape.channels(one_tape._cross, (), [dict(channel=i) for i in range(2, 10)], None, 1)
    # The original Genus channel finishes alongside the one remaining local slot.
    assert sizes == [1, 4, 3, 2, 2, 1, 1, 1, 1]


def test_running_render_can_expand_then_drain(tmp_path, monkeypatch):
    path = tmp_path / "limits"
    monkeypatch.setenv("AIRT_BATCH_LIMITS", str(path))
    monkeypatch.setattr(genus_jobs, "slots", 0)
    release = threading.Event()
    submitted = []
    def submit(pool, name, remote):
        submitted.append((name, remote))
        if len(submitted) == 1:
            put(path, b'{"local":2, "genus":1}')
        if len(submitted) == 3:
            put(path, b'{"local":1, "genus":0}', replace=True)
            release.set()
        return pool.submit(release.wait, 6)
    result = list(genus_jobs.distribute(range(6), 1, submit))
    assert submitted[:3] == [(0, False), (1, False), (5, True)]
    assert all(not remote for _, remote in submitted[3:])
    assert len(result) == 6 and all(r[1] for r in result)
