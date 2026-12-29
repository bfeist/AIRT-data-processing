"""Stage order, live limits and scratch recovery on synthetic audio only."""
from collections import Counter
from concurrent.futures import Future
import threading
import time

import pytest

from test_rolling_queue import FixtureMission, disk, info, options, offer, worker
from test_tape_metadata import pilot, synthetic_map
import batch_scratch as cache
import genus_jobs
import mission_batch as batch
import mission_controls as controls
import mission_queue as scheduler
import one_tape
from mission_evidence import channel_receipts
from tape_metadata import digest, read, rows, put


def test_interval_retime_keeps_local_slots_and_remote_cap(tmp_path):
    args = options(batch="all", workers=8, genus_workers=12, genus_stage_limit=[("retime", 2)])
    runner = scheduler.Dispatcher(args, None, tmp_path)
    records = {"a": dict(info(), native=False, channels=list(range(2, 31)))}
    starts, _, _ = runner.resources.plan([offer("a", "retime")], [], records, disk(), 0)
    job, = starts
    assert job["resources"] == Counter(local=8, genus=2)
    job.update(log=str(tmp_path / "a.log"))
    runner.active["a"] = job, None
    runner.controls()
    assert read(tmp_path / "a.limits") == dict(local=8, genus=2)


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


def test_batch_retries_strata_when_no_other_work_remains(tmp_path, worker, monkeypatch):
    evidence = FixtureMission(tmp_path, {"A7_T1": ["mapping"]})
    runner = scheduler.Dispatcher(options(batch="all", plain=True), evidence, tmp_path / "processing")
    monkeypatch.setattr(scheduler, "RETRY_DELAYS", (.1,))
    attempts = []

    def launch(args, e, job):
        attempts.append(job["stage"])
        if len(attempts) == 1:
            from pathlib import Path
            from types import SimpleNamespace

            path = Path(job["log"])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"HOLD Strata load failed for app-1. Start the Strata Desktop profile app-1\n")
            return SimpleNamespace(poll=lambda: 2)
        return worker(args, e, job)

    monkeypatch.setattr(scheduler, "launch", launch)
    runner.run()
    assert attempts == ["mapping", "mapping"]
    assert [h["status"] for h in runner.history] == ["waiting", "complete"]
    assert not runner.holds and not runner.retry_at


@pytest.mark.parametrize("batch", ["all", None])
def test_temporary_failure_is_bounded_and_does_not_override_validation(tmp_path, worker, monkeypatch, batch):
    evidence = FixtureMission(tmp_path, {"A7_T1": ["deliver"], "A7_T2": ["deliver"]})
    runner = scheduler.Dispatcher(options(batch=batch, plain=True), evidence, tmp_path / "processing")
    monkeypatch.setattr(scheduler, "RETRY_DELAYS", (60,))
    log = tmp_path / "job.log"
    log.write_bytes(b"HOLD [WinError 32] The process cannot access the file")
    job = dict(offer("A7_T1", "deliver"), started=time.time(), resources={}, log=str(log))
    runner.finish(job, 2)
    assert runner.plan(time.time())[0][0]["tape"] == "A7_T2"
    runner.plan(time.time() + 61)
    runner.finish(job, 2)
    assert "A7_T1" in runner.holds and not runner.retry_at
    for error in ("Changed automatic identification inputs or selection", "Changed WAV hash",
                  "Strata load failed for app-1. Strata instance or model changed"):
        assert not scheduler.temporary_failure("mapping", "HOLD " + error)


@pytest.mark.parametrize("batch", ["all", None])
def test_reopens_only_untried_verified_peers(tmp_path, worker, batch):
    from mission_evidence import Evidence

    key, peer = "A7_T1", "A7_T2"
    e = FixtureMission(tmp_path, {key: ["companion"], peer: []})
    e.graph = {key: {peer: {}}}
    e.new_reference = lambda k: Evidence.new_reference(e, k)
    e._reference = lambda k: False
    runner = scheduler.Dispatcher(options(batch=batch), e, tmp_path / "processing")
    reason = scheduler.TIMING_REVIEWS[2] + " See prior fit"
    runner.holds[key] = reason
    assert not runner.plan(1)[0]
    e._reference = lambda k: k == peer
    assert runner.plan(2)[0][0]["stage"] == "companion"
    assert not runner.holds
    e.states[key]["companion_attempted"] = [peer]
    runner.holds[key] = reason
    assert not runner.plan(3)[0]
    e.states[key].pop("companion_attempted")
    runner.holds[key] = "timing held - changed evidence"
    assert not runner.plan(4)[0]


@pytest.mark.parametrize("incoming", [False, True])
def test_live_batch_sees_zip_added_to_either_folder(tmp_path, worker, monkeypatch, incoming):
    from concurrent.futures import ThreadPoolExecutor

    key = "A7_T1"
    e = FixtureMission(tmp_path, {key: ["ingest"]})
    filename = f"Hansen-Audio-{key}.zip"
    monkeypatch.setattr(one_tape, "INCOMING", tmp_path / "incoming")
    stored = e.dest / "originals" / filename
    e.info[key].update(source=False, source_path=str(stored))
    put(one_tape.INCOMING / filename if incoming else stored, b"new")
    refreshed = []
    monkeypatch.setattr(e, "refresh", refreshed.append)
    runner = scheduler.Dispatcher(options(batch="all"), e, tmp_path / "processing")
    now = runner.next_probe
    with ThreadPoolExecutor(1) as pool:
        runner.check_storage(pool, now)
        runner.probe.result()
        runner.check_storage(pool, now + 1)
    assert refreshed == [key]


def test_batch_summary_keeps_operational_failures_actionable():
    problems = {"A7_T1": "Source ZIP unavailable F:/a", "A7_T2": "Timing review unchanged"}
    assert "No restart needed" in scheduler.mission_problems(problems)
    problems["A7_T3"] = "archive held - invalid checksum"
    message = scheduler.mission_problems(problems)
    assert "No restart needed" not in message
    assert "invalid checksum" in message and all(k in message for k in problems)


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

@pytest.mark.parametrize("local,remote", [(6, 2), (12, 2), (6, 6), (12, 6)])
def test_batch_denoise_shares_tail_and_grows_next_pool(tmp_path, local, remote):
    runner = scheduler.Dispatcher(options(batch="all", workers=12, genus_workers=12), None, tmp_path)
    records = {k: info() for k in "abc"}
    rows = [offer("a", "denoise"), offer("b", "denoise"), offer("c", "crosstalk")]
    tail = dict(rows[0], resources=Counter(local=12, genus=6), target=dict(local=12, genus=6),
                log=str(tmp_path / "a.log"),
                progress=dict(local_bound=local, genus_bound=remote))
    runner.active["a"] = tail, None
    runner.controls()
    assert batch.constrain("all", rows, [tail], records) == "denoise"
    assert rows[2]["state"] == "waiting"
    starts, _, _ = runner.resources.plan(rows, [tail], records, disk(), 1)
    if (local, remote) == (12, 6):
        assert not starts
        return
    second, = starts
    assert second["tape"] == "b"
    assert second["resources"] == Counter(local=12-local, genus=6-remote)
    second.update(log=str(tmp_path / "b.log"), target=dict(second["resources"]))
    runner.active["b"] = second, None
    runner.controls()
    assert second["resources"] + tail["resources"] == Counter(local=12, genus=6)
    del runner.active["a"]
    runner.controls()
    assert read(tmp_path / "b.limits") == dict(local=12, genus=6)


def test_batch_remote_start_waits_for_local_recovery(tmp_path, monkeypatch):
    path = tmp_path / "limits"
    monkeypatch.setenv("AIRT_BATCH_LIMITS", str(path))
    put(path, b'{"local":0, "genus":1}')
    monkeypatch.setattr(genus_jobs, "slots", 1)
    class Tape:
        def audio(self, work, folder):
            return work / folder
    (tmp_path / ".denoise-staging/CH01").mkdir(parents=True)
    seen = []
    class Pool:
        def __init__(self, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def submit(self, fn, function, row, context, remote):
            seen.append((row["channel"], remote))
            task = Future()
            task.set_result(None)
            return task
    def grow(_):
        assert seen == [(2, True)]
        put(path, b'{"local":1, "genus":1}', replace=True)
    monkeypatch.setattr(one_tape, "ProcessPoolExecutor", Pool)
    monkeypatch.setattr(one_tape.time, "sleep", grow)
    one_tape.channels(one_tape._denoise, (Tape(), tmp_path), [dict(channel=i) for i in (1, 2)], None, 1)
    assert seen == [(2, True), (1, False)]
