"""The same admission and process loop used by mission --execute, on isolated fixtures."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
import one_tape
import master_catalog
import mission_queue as q
from mission_resources import Allocator, GIB, identity, remaining
from mission_process import Stage


def options(**limits):
    parser = argparse.ArgumentParser()
    q.add_options(parser)
    args = parser.parse_args([])
    vars(args).update(execute=True, workers=6, genus_workers=6, backend="numba",
                      tape_id="7", sg_reference=None, prior=None, select_companion=False)
    vars(args).update(limits)
    return args


def offer(tape, stage, priority=4, **extra):
    return dict(tape=tape, stage=stage, state="ready", priority=priority, reason="Eligible", **extra)


def test_denoise_tail_releases_local_slots_and_next_pool_can_grow(tmp_path):
    dispatcher = q.Dispatcher(options(workers=10, genus_workers=16), None, tmp_path)
    tail = offer("a", "denoise", resources=Counter(local=10, genus=6),
                 progress=dict(status="running", local_bound=3))
    dispatcher.rebalance_local([tail])
    starts, _, _ = dispatcher.resources.plan([offer("b", "denoise")], [tail],
                                              {"a": info(), "b": info()}, disk(), 1)
    assert tail["resources"] == Counter(local=3, genus=6)
    assert starts[0]["resources"] == Counter(local=7)
    other = starts[0]
    other.update(log=str(tmp_path / "b.log"), progress=dict(status="running", local_bound=20))
    tail["progress"]["local_bound"] = 0
    for _ in range(2):
        dispatcher.rebalance_local([tail, other])
        assert q.read(tmp_path / "b.local-grant") == 10
        assert tail["resources"] == Counter(genus=6)
        assert other["resources"] == Counter(local=10)


def info(started=True):
    return dict(done=["ingest"] if started else [], size=10 * GIB, source=True,
                started=started, delivered=False, disk={}, channels=list(range(2, 31)))


def disk(free=1500):
    return SimpleNamespace(free=free * GIB, total=2000 * GIB)


def test_disk_slots_queue_then_release():
    planner = Allocator(options(disk_operations=1))
    records = {"a": info(), "b": info()}
    jobs = [offer("a", "archive"), offer("b", "park")]
    active, queue, _ = planner.plan(jobs, [], records, disk(), 0)
    assert len(active) == 1
    assert queue[1]["reason"] == "Queued for disk I/O (1/1 slots busy) · Eligible"
    assert planner.plan(jobs[1:], active, records, disk(), 1)[0] == []
    assert planner.plan(jobs[1:], [], records, disk(), 2)[0][0]["stage"] == "park"


def test_compute_and_parking_can_overlap_with_one_disk_slot():
    planner = Allocator(options(workers=10, genus_workers=6, disk_operations=1))
    records = {k: info() for k in "abcd"}
    jobs = [offer("a", "genus-census"), offer("a", "denoise"), offer("b", "denoise"),
            offer("c", "park"), offer("d", "genus-census"), offer("d", "denoise")]
    starts, _, _ = planner.plan(jobs, [], records, disk(), 0)
    assert [(j["tape"], j["stage"]) for j in starts] == [
        ("a", "genus-census"), ("a", "denoise"), ("c", "park")]
    assert starts[0]["resources"]["genus"] == 2
    assert starts[1]["resources"] == Counter(local=10, genus=4)
    assert [j["stage"] for j in starts if j["resources"]["disk"]] == ["park"]
    used = sum((j["resources"] for j in starts), Counter())
    assert used == Counter(local=10, genus=6, disk=1, parking=1)


@pytest.mark.parametrize("stage, local", [("transcribe", 0), ("timing", 1), ("mapping", 2)])
def test_lead_tape_releases_spare_workers(stage, local):
    planner = Allocator(options(workers=10, genus_workers=6))
    records = {k: info() for k in "abcd"}
    jobs = [offer(k, "denoise") for k in records]
    starts, _, _ = planner.plan(jobs, [], records, disk(), 0)
    assert [j["tape"] for j in starts] == ["a"]
    assert starts[0]["resources"] == Counter(local=10, genus=6)
    # The waiting tapes age to discovery priority during the long denoise.
    jobs[0] = offer("a", "crosstalk")
    starts, _, _ = planner.plan(jobs, [], records, disk(), 12000)
    assert [j["tape"] for j in starts] == ["a"]
    assert starts[0]["resources"] == Counter(local=10, genus=6)
    jobs[0] = offer("a", stage)
    starts, _, _ = planner.plan(jobs, [], records, disk(), 15000)
    assert [j["tape"] for j in starts] == ["a", "b"]
    assert starts[0]["resources"]["local"] == local
    assert starts[1]["resources"] == Counter(local=10 - local, genus=6)


def test_simulation():
    """Event-driven schedule. Each new decision uses only unallocated resources."""
    planner = Allocator(options(disk_operations=4))
    paths = {
        "A7_T1": [("denoise", 8), ("crosstalk", 5)],
        "A7_T2": [("denoise", 3), ("crosstalk", 4)],
        "A7_T3": [("transcribe", 2), ("irig-rows", 3)],
        "A7_T4": [("ingest", 1), ("irig-scan", 2)],
        "A7_T5": [("transcribe", 4)],
        "A7_T6": [("mapping", 2), ("deliver", 5)],
    }
    records = {k: info(k != "A7_T4") for k in paths}
    for k in ("A7_T3", "A7_T5", "A7_T6"):
        records[k]["done"].extend(["irig-scan", "align", "denoise", "crosstalk", "flutter"])
    running, timeline = [], []
    t = 0
    while any(paths.values()):
        for j in list(running):
            if j["end"] == t:
                running.remove(j)
                k = j["tape"]
                records[k]["done"].append(paths[k].pop(0)[0])
                records[k]["started"] = True
        decisions = [offer(k, path[0][0]) for k, path in paths.items() if path]
        starts, _, _ = planner.plan(decisions, running, records, disk(), t)
        for j in starts:
            j["end"] = t + paths[j["tape"]][0][1]
            running.append(j)
        assert len(set(map(identity, running))) == len(running)
        used = sum((j["resources"] for j in running), Counter())
        assert used <= Counter(planner.limits)
        # No further eligible stage fits until a resource is released.
        assert not planner.plan(decisions, running, records, disk(), t)[0]
        timeline.append((t, [(j["tape"], j["stage"]) for j in starts], used))
        print(t, " ".join(j["tape"] + "/" + j["stage"] for j in starts), dict(used))
        if running:
            t = min(j["end"] for j in running)
        else:
            assert not any(paths.values())
    assert timeline[0][2]["genus"] == timeline[0][2]["local"] == 6
    assert timeline[0][1] == [("A7_T1", "denoise"), ("A7_T3", "transcribe")]
    assert ("A7_T5", "transcribe") in next(row for t, row, _ in timeline if t == 2)
    assert next(row for t, row, _ in timeline if t == 8) == [("A7_T1", "crosstalk")]
    assert ("A7_T2", "denoise") in next(row for t, row, _ in timeline if t == 13)


def test_same_tape_budget_reallocation_and_recovery():
    scheduler = Allocator(options())
    records = {"a": info(), "b": info()}
    census, render = offer("a", "genus-census"), offer("a", "denoise")
    starts, _, _ = scheduler.plan([census, render], [], records, disk(), 0)
    assert starts[0]["resources"]["genus"] + starts[1]["resources"]["genus"] == 6
    assert starts[1]["resources"]["local"] == 6
    assert not scheduler.plan([offer("a", "flutter")], starts[:1], records, disk(), 1)[0]
    starts, _, _ = scheduler.plan([offer("b", "denoise")], starts[:1], records, disk(), 2)
    assert 0 < starts[0]["resources"]["genus"] < 6
    starts, _, _ = scheduler.plan([offer("b", "denoise")], [], records, disk(), 3)
    assert starts[0]["resources"]["genus"] == 6


@pytest.mark.parametrize("stage", ["align", "irig-scan", "genus-census"])
def test_survey_fits_with_only_scratch_available(stage):
    planner = Allocator(options())
    records = {"a": info(), "b": info()}
    # 64 GiB floor + 80 GiB for audio + 17 GiB for survey scratch.
    jobs = [offer("a", stage), offer("b", "denoise")]
    starts, _, stats = planner.plan(jobs, [], records, disk(161), 0)
    assert len(starts) == 2
    assert stats["reservations"] == {"a": 17 * GIB, "b": 80 * GIB}
    assert stats["uncommitted"] == 0
    starts, waits, _ = planner.plan(jobs, [], records, disk(160), 1)
    assert [j["tape"] for j in starts] == ["b"]
    assert "disk space" in waits[0]["reason"]


def test_running_census_cannot_admit_audio_on_scratch_alone():
    planner = Allocator(options())
    records = {"a": info()}
    active, _, _ = planner.plan([offer("a", "genus-census")], [], records, disk(90), 0)
    jobs = [offer("a", "denoise")]
    starts, waits, stats = planner.plan(jobs, active, records, disk(90), 1)
    assert not starts and "disk space" in waits[0]["reason"]
    assert stats["reserved"] == 17 * GIB
    starts, _, stats = planner.plan(jobs, active, records, disk(144), 2)
    assert len(starts) == 1
    assert stats["reserved"] == remaining(records["a"])


def test_restart_reserves_four_tapes_even_when_workers_are_busy():
    scheduler = Allocator(options(workers=1))
    records = {k: info() for k in "abcde"}
    records["new"] = info(False)
    fresh = offer("new", "ingest", 2)
    jobs = [fresh, *(offer(k, "denoise") for k in "abcde")]
    starts, queue, storage = scheduler.plan(jobs, [], records, disk(), 0)
    assert [j["tape"] for j in starts] == ["a"]
    assert set(storage["reservations"]) == set("abcd")
    assert {j["tape"] for j in queue if "active tape limit 4" in j["reason"]} == {"e", "new"}
    # A stage change and an aged backlog must not rotate in another tape.
    records["a"]["done"].append("denoise")
    jobs[1] = offer("a", "transcribe")
    starts, _, _ = scheduler.plan(jobs, [], records, disk(), 14400)
    assert {j["tape"] for j in starts} == {"a", "b"}
    assert scheduler.window == set("abcd")
    # Completion admits the remaining partial tape before even a promoted ZIP.
    scheduler.plan([fresh, *jobs[2:]], [], records, disk(), 14401)
    assert scheduler.window == set("bcde")
    starts, _, _ = scheduler.plan([fresh, *jobs[3:]], [], records, disk(), 14402)
    assert [j["tape"] for j in starts] == ["c", "new"]


@pytest.mark.parametrize("state", ["held", "failed", "waiting"])
def test_blocked_tape_releases_slot_for_discovery(state):
    scheduler = Allocator(options(max_active_tapes=1))
    records = {"a": info(), "b": info(False)}
    jobs = [offer("b", "ingest", 2), offer("a", "align")]
    assert scheduler.plan(jobs, [], records, disk(), 0)[0][0]["tape"] == "a"
    jobs[1]["state"] = state
    assert scheduler.plan(jobs, [], records, disk(), 1)[0][0]["tape"] == "b"


def test_ingest_pressure_lookahead_and_recovery():
    records = {"a": info(), "b": info(False), "c": info(False)}
    scheduler = Allocator(options(max_ingests=2, ingest_lookahead=2))
    jobs = [offer("b", "ingest", 5), offer("a", "irig-scan"), offer("c", "ingest", 5)]
    starts, waits, stats = scheduler.plan(jobs, [], records, disk(220), 0)
    assert [j["tape"] for j in starts] == ["a"]
    assert stats["reserved"] == remaining(records["a"])
    assert "disk space" in waits[1]["reason"]
    starts, waits, _ = scheduler.plan(jobs, starts, records, disk(), 2)
    assert [j["tape"] for j in starts] == ["b"]
    assert "lookahead" in waits[-1]["reason"]
    # Discovery bypasses speculative lookahead, never the actual space budget.
    jobs[2]["priority"] = 2
    assert [j["tape"] for j in scheduler.plan(jobs, starts, records, disk(), 3)[0]] == ["a", "c"]
    records["a"]["delivered"] = True
    assert scheduler.plan([offer("a", "finalize")], [], records, disk(2), 4)[0]


def test_fit_pins_reference_and_catalog_age():
    scheduler = Allocator(options(workers=1))
    records = {"a": info(), "b": info()}
    active = [dict(offer("a", "companion", references=["b"]), resources=Counter(local=1))]
    assert not scheduler.plan([offer("b", "finalize")], active, records, disk(), 0)[0]
    scheduler.plan([offer("b", "align")], active, records, disk(), 1)
    starts, _, _ = scheduler.plan([offer("a", "align", 3), offer("b", "align")], [], records, disk(), 7500)
    assert starts[0]["tape"] == "b"


def test_duplicate_runner_and_standalone_detection(tmp_path):
    from flutter_plan_store import planning_lock

    with q.owner(tmp_path, ["A7_T1"]):
        with pytest.raises(ValueError, match="Another planner"):
            with q.owner(tmp_path, []):
                pytest.fail("duplicate owner")
    with planning_lock(tmp_path / "jobs/A7_T1-census"):
        with pytest.raises(ValueError, match="Another planner"):
            with q.owner(tmp_path, ["A7_T1"]):
                pytest.fail("concurrent standalone")


def test_archive_hold_preserves_local_delivery(tmp_path, monkeypatch):
    evidence = FixtureMission(tmp_path, {"A7_T1": ["archive"]})
    item = evidence.info["A7_T1"]
    item["done"].append("deliver")
    item["disk"]["orig_concatenated"] = item["size"]
    scheduler = q.Dispatcher(options(), evidence, tmp_path / "processing")
    scheduler.holds["A7_T1"] = "archive held"
    selected, queue, _ = scheduler.plan(1)
    assert not selected
    assert queue[0]["stage"] == "archive"


def test_named_restore_overlaps_other_work_and_reserves_space(tmp_path, monkeypatch):
    first, second, other = "A7_T1", "A7_T2", "A7_T3"
    evidence = FixtureMission(tmp_path, {first: ["ingest"], second: ["ingest"], other: ["denoise"]})
    for k in (first, second):
        evidence.info[k].update(parking="parked", parked_bytes=20*GIB, hold="Parked on D")
    def decisions(failures):
        return [dict(offer(k, "ingest"), state="held") for k in (first, second)] + [offer(other, "denoise")]
    evidence.decisions = decisions
    monkeypatch.setattr(q, "storage", lambda _: disk())
    runner = q.Dispatcher(options(retry_parked=[second, first]), evidence, tmp_path / "processing")
    selected, queue, storage = runner.plan(1)
    assert [(j["tape"], j["stage"]) for j in selected] == [(second, "restore"), (other, "denoise")]
    job = selected[0]
    assert job["resources"] == Counter(disk=1, parking=1)
    assert storage["reservations"][second] == 20*GIB
    assert any(row["tape"] == first and row["state"] == "waiting" and row["stage"] == "restore"
               for row in queue)
    runner.active[identity(job)] = job, None
    assert not any(j["stage"] == "restore" for j in runner.plan(2)[0])
    runner.active.clear()
    monkeypatch.setattr(q, "storage", lambda _: disk(70))
    assert not any(j["stage"] == "restore" for j in runner.plan(3)[0])


def test_rolling_restart_resumes_interrupted_restore_only(tmp_path, worker):
    first, second = "A7_T1", "A7_T2"
    evidence = FixtureMission(tmp_path, {first: ["align"], second: ["align"]})
    evidence.info[first].update(parking="restore", parked_bytes=90*GIB, restore_bytes=10*GIB)
    evidence.info[second].update(parking="parked", parked_bytes=90*GIB)
    evidence.decisions = lambda blocked: [dict(offer(k, "ingest"), state="held") for k in evidence.records]
    runner = q.Dispatcher(options(), evidence, tmp_path / "processing")
    selected, queue, storage = runner.plan(1)
    assert [(j["tape"], j["stage"]) for j in selected] == [(first, "restore")]
    assert storage["reservations"][first] == 10*GIB
    assert second not in runner.restores


def test_waiting_restore_survives_restart_only_for_same_park(tmp_path, worker):
    first, second = "A7_T1", "A7_T2"
    e = FixtureMission(tmp_path, {first: ["align"], second: ["align"]})
    for k in e.records:
        e.info[k].update(parking="parked", parking_token="a"*32, parked_bytes=20*GIB, hold="Parked on D")
    e.decisions = lambda blocked: [dict(offer(k, "ingest"), state="held") for k in e.records]
    runner = q.Dispatcher(options(), e, tmp_path / "Apollo_07")
    runner.restores[first] = True
    _, queue, storage = runner.plan(time.time())
    runner.interrupt()
    frame = runner.publish(queue, storage, time.time())
    assert q.Dispatcher(options(), e, runner.processing).restores == {first: True}
    e.info[first]["parking_token"] = "b"*32
    assert not q.Dispatcher(options(), e, runner.processing).restores
    # Migrate a queue written before snapshots included the journal token.
    del frame["tapes"][first]["parking_token"]
    q.put(runner.path, q.local_json(frame), replace=True)
    marker = runner.processing / "parking" / (first + ".json")
    q.put(marker, b"{}")
    stamp = frame["updated"] - 60
    os.utime(marker, (stamp, stamp))
    assert q.Dispatcher(options(), e, runner.processing).restores == {first: True}
    os.utime(marker, (stamp + 120, stamp + 120))
    assert not q.Dispatcher(options(), e, runner.processing).restores


def test_named_restore_rechecks_interruption_then_releases_next_tape(tmp_path, worker, monkeypatch):
    first, second = "A7_T1", "A7_T2"
    evidence = FixtureMission(tmp_path, {first: ["align"], second: ["align"]})
    for k in (first, second):
        evidence.info[k].update(parking="restore", parked_bytes=20*GIB, hold="Interrupted restore")
    runner = q.Dispatcher(options(retry_parked=[first, second]), evidence, tmp_path / "processing")
    monkeypatch.setattr(q, "RETRY_DELAYS", (30,))
    log = tmp_path / "restore.log"
    log.write_bytes(b"HOLD [WinError 32] Another process is using the file")
    job = dict(offer(first, "restore"), started=time.time(), log=str(log), resources={"parking": 1})
    runner.finish(job, 2)
    assert first in runner.retry_at and not runner.holds
    assert not runner.plan(time.time())[0]
    retry, = runner.plan(time.time() + 32)[0]
    assert (retry["stage"], retry["tape"]) == ("restore", first)
    evidence.info[first].update(hold="", parking=None, done=["ingest"])
    runner.finish(job, 0)
    assert first not in runner.restores and not runner.failures
    next_jobs = runner.plan(time.time() + 33)[0]
    assert {(v["tape"], v["stage"]) for v in next_jobs} == {(second, "restore"), (first, "align")}
    log.write_bytes(b"HOLD Destination mismatch")
    runner.finish(dict(job, tape=second), 2)
    assert second in runner.holds and not runner.retry_at


def test_held_parking_serialized_even_under_pressure(tmp_path, monkeypatch):
    evidence = FixtureMission(tmp_path, {"A7_T1": ["align"], "A7_T2": ["align"]})
    monkeypatch.setattr(q, "storage", lambda _: disk(40))
    scheduler = q.Dispatcher(options(), evidence, tmp_path / "processing")
    for k, item in evidence.info.items():
        item["disk"]["orig_concatenated"] = item["size"]
        item.update(hold="Capture alignment needs review", alignment_review=True)
        scheduler.holds[k] = "align held"
    selected, _, storage = scheduler.plan(1)
    assert len(selected) == 1 and selected[0]["stage"] == "park"
    assert storage["reserved"] == 0
    job = selected[0]
    scheduler.active[identity(job)] = job, None
    assert not scheduler.plan(2)[0]
    scheduler.active.clear()
    scheduler.args.no_parking = True
    assert not scheduler.plan(3)[0]


class FixtureMission:
    def __init__(self, root, paths):
        self.work = root
        self.archive = self.dest = root / "archive"
        self.paths = paths
        self.records = list(paths)
        self.tapes = {k: q.Tape(root / "meta", k) for k in paths}
        self.states = {k: dict(summary=dict(survey="missing", authority="tape-relative")) for k in paths}
        self.info = {k: info() for k in paths}

    def decisions(self, failures):
        return [offer(k, path[0]) for k, path in self.paths.items() if path and k not in failures]

    def refresh(self, k, *, retry_alignment=False):
        stage = self.paths[k][0]
        if (self.work / f"{k}-{stage}.done").is_file():
            self.info[k]["done"].append(self.paths[k].pop(0))
            if not self.paths[k]:
                self.info[k]["delivered"] = True


@pytest.fixture
def worker(tmp_path, monkeypatch):
    monkeypatch.setattr(q, "ROOT", tmp_path / "meta")
    monkeypatch.setattr(master_catalog, "publish", lambda: None)
    monkeypatch.setattr(q, "storage", lambda _: disk())
    script = tmp_path / "stage.py"
    script.write_text("""
import sys, time
from pathlib import Path
k, stage = sys.argv[1:]
root = Path(__file__).parent
def mark(ext):
    (root / f'{k}-{stage}.{ext}').write_text(str(time.time()))
mark("start")
if k == "A7_T3":
    raise RuntimeError("isolated fixture failure")
if k == "A7_T1" and stage == "denoise":
    for _ in range(100):
        if (root / "A7_T2-crosstalk.start").exists():
            break
        time.sleep(.05)
    else:
        raise RuntimeError("second tape never advanced")
time.sleep(.15)
mark("done")
""", newline="\n")

    def launch(args, evidence, job):
        return Stage([str(script), job["tape"], job["stage"]], os.environ.copy(), Path(job["log"]))

    monkeypatch.setattr(q, "launch", launch)
    return launch


def test_live_resume_during_another_stage(tmp_path, worker, monkeypatch):
    import mission_controls

    held, other = "A7_T2", "A7_T1"
    evidence = FixtureMission(tmp_path, {held: ["crosstalk"], other: ["denoise"]})
    evidence.info[other]["channel_done"] = {"denoise": list(range(2, 29))}
    processing = q.Tape(q.ROOT, held).processing
    runner = q.Dispatcher(options(), evidence, processing)
    runner.holds[held] = "crosstalk held"
    publish = runner.publish
    sent = []

    def request_while_running(*args):
        frame = publish(*args)
        if not sent:
            assert frame["tapes"][other]["state"] == "active"
            with pytest.raises(ValueError, match="held or failed"):
                mission_controls.request_resume(processing, [held, other])
            assert not list(processing.rglob("*.resume"))
            q.run(options(execute=False, resume_tapes=[held, held]))
            sent.append(True)
        return frame

    monkeypatch.setattr(runner, "publish", request_while_running)
    runner.run()
    assert sent and not runner.holds
    assert Counter(j["tape"] for j in runner.history) == {held: 1, other: 1}
    assert not q.read(runner.path)["resume_session"]
    with pytest.raises(ValueError, match="No live"):
        mission_controls.request_resume(processing, [held])


def test_live_parked_resume_and_changed_review(tmp_path, worker, monkeypatch):
    import mission_controls

    monkeypatch.setattr(one_tape, "MISSIONS", tmp_path / "catalog")
    first, second = "A7_T1", "A7_T2"
    e = FixtureMission(tmp_path, {first: ["align"], second: ["timing"]})
    e.info[first].update(parking="parked", parked_bytes=20*GIB, hold="Parked on D")
    runner = q.Dispatcher(options(), e, tmp_path / "Apollo_07")
    runner.holds[first] = "Parked on D"
    runner.failures[second] = "timing failed"
    runner.parking_attempts.add(first)
    runner.retry_at["other"] = ("ingest", time.time()+30)
    _, queue, storage = runner.plan(time.time())
    runner.publish(queue, storage, time.time())
    mission_controls.request_resume(runner.processing, [first])
    runner.resume_tapes()
    assert first not in runner.parking_attempts and second in runner.failures
    selected = runner.plan(time.time())[0]
    assert [(j["tape"], j["stage"]) for j in selected] == [(first, "restore")]
    review = one_tape.MISSIONS / "7/catalog/timing" / second / "intervals.json"
    q.put(review, b"{}")
    runner.resume_tapes()
    assert second not in runner.failures
    runner.holds[second] = "timing held"
    review.touch()
    runner.resume_tapes()
    assert second in runner.holds
    mission_controls.request_resume(runner.processing, [second])
    runner.interrupt()
    runner.resume_tapes()
    assert second in runner.holds
    assert not list(mission_controls.resume_requests(runner.processing, "0"*32))


def test_real_process_overlap_failure_isolation_and_event_recovery(tmp_path, worker):
    evidence = FixtureMission(tmp_path, {"A7_T1": ["denoise"], "A7_T2": ["denoise", "crosstalk"],
                                         "A7_T3": ["align"]})
    # Only two channels remain on the first tape, leaving capacity for T2.
    evidence.info["A7_T1"]["channel_done"] = {"denoise": list(range(2, 29))}
    scheduler = q.Dispatcher(options(), evidence, tmp_path / "processing")
    with pytest.raises(ValueError, match="isolated fixture failure"):
        scheduler.run()
    frame = q.read(scheduler.path)
    assert frame["state"] == "completed with holds"
    assert frame["tapes"]["A7_T3"]["state"] == "failed"
    assert frame["tapes"]["A7_T1"]["state"] == frame["tapes"]["A7_T2"]["state"] == "complete"
    def stamp(name):
        return float((tmp_path / name).read_text())
    assert stamp("A7_T1-denoise.start") < stamp("A7_T2-crosstalk.start") < stamp("A7_T1-denoise.done")
    assert q.Dispatcher(options(), evidence, scheduler.processing).history == frame["history"]


def test_drain_then_restart_with_new_limits(tmp_path, worker, monkeypatch):
    evidence = FixtureMission(tmp_path, {"A7_T2": ["denoise", "crosstalk"]})
    scheduler = q.Dispatcher(options(), evidence, tmp_path / "processing")
    def drain(*args):
        child = worker(*args)
        scheduler.interrupt()
        return child
    monkeypatch.setattr(q, "launch", drain)
    with pytest.raises(SystemExit, match="130"):
        scheduler.run()
    assert evidence.paths["A7_T2"] == ["crosstalk"]
    monkeypatch.setattr(q, "launch", worker)
    next_run = q.Dispatcher(options(workers=2, genus_workers=1), evidence, scheduler.processing)
    next_run.run()
    frame = json.loads(next_run.path.read_text(encoding="utf8"))
    assert frame["state"] == "completed"
    assert [r["resources"]["local"] for r in frame["history"]] == [6, 2]


def test_drain_stops_serial_worker_between_channels(tmp_path, worker, monkeypatch):
    evidence = FixtureMission(tmp_path, {"A7_T2": ["denoise"]})
    scheduler = q.Dispatcher(options(), evidence, tmp_path / "processing")
    script = tmp_path / "stage.py"
    script.write_text("""
import sys, time
from pathlib import Path
import one_tape
from mission_process import DRAINED, Drained, draining
root = Path(__file__).parent
def process(row):
    (root / 'started').touch()
    for _ in range(200):
        if draining():
            break
        time.sleep(.05)
    (root / str(row['channel'])).touch()
try:
    one_tape.channels(process, (), [dict(channel=i) for i in range(3)], None, 1)
except Drained:
    sys.exit(DRAINED)
""", newline="\n")

    def drain(*args):
        child = worker(*args)
        for _ in range(200):
            if (tmp_path / "started").exists() or child.poll() is not None:
                break
            time.sleep(.05)
        scheduler.interrupt()
        return child

    monkeypatch.setattr(q, "launch", drain)
    with pytest.raises(SystemExit, match="130"):
        scheduler.run()
    frame = q.read(scheduler.path)
    assert frame["history"][-1]["status"] == "interrupted"
    assert not scheduler.failures and not scheduler.holds
    assert (tmp_path / "0").exists() and not (tmp_path / "1").exists()
    assert evidence.paths["A7_T2"] == ["denoise"]


def test_fast_stop_records_interruption_without_failure(tmp_path, worker, monkeypatch):
    evidence = FixtureMission(tmp_path, {"A7_T1": ["denoise"]})
    scheduler = q.Dispatcher(options(), evidence, tmp_path / "processing")

    def stop(*args):
        child = worker(*args)
        scheduler.interrupt()
        scheduler.interrupt()
        return child

    monkeypatch.setattr(q, "launch", stop)
    with pytest.raises(SystemExit, match="130"):
        scheduler.run()
    assert q.read(scheduler.path)["history"][-1]["status"] == "interrupted"
    assert not scheduler.failures and not scheduler.holds
    assert evidence.paths["A7_T1"] == ["denoise"]


def test_fast_stop_terminates_stage(tmp_path, worker):
    child = worker(None, None, dict(tape="A7_T1", stage="denoise", log=tmp_path / "run.log"))
    child.stop()
    assert child.poll() is not None
    assert not (tmp_path / "A7_T1-denoise.done").exists()


def test_readonly_mission_and_historical_protection(tmp_path, monkeypatch, capsys):
    import mission_evidence
    monkeypatch.setattr(q, "ROOT", tmp_path / "meta")
    fixture = FixtureMission(tmp_path, {"A7_T1": ["irig-scan"], "A7_T2": ["ingest"]})
    fixture.graph = {"A7_T1": {}, "A7_T2": {}}
    fixture.info["A7_T2"] = info(False)
    monkeypatch.setattr(mission_evidence, "Evidence", lambda args: fixture)
    monkeypatch.setattr(q, "storage", lambda _: disk())
    q.run(options(execute=False))
    assert "Proposed first dispatch A7_T1 irig-scan, A7_T2 ingest" in capsys.readouterr().out
    with pytest.raises(ValueError, match="protected"):
        q.run(options(tape_id="15"))
    assert not list(tmp_path.iterdir())


def test_subprocess_budget_arguments_and_local_delivery():
    jobs = [offer("b", "mapping"), offer("a", "denoise"), offer("a", "genus-census")]
    args = options(hgx_requests=1)
    jobs, _, _ = Allocator(args).plan(jobs, [], {"a": info(), "b": info()}, disk(), 0)
    local = remote = 0
    for job in jobs:
        cmd = q.command(args, job)
        workers = int(cmd[cmd.index("--workers") + 1])
        if job["stage"] == "genus-census":
            remote += workers
            assert "--genus-workers" not in cmd
        else:
            local += workers
            if job["stage"] == "mapping":
                assert workers == job["resources"]["hgx"] == 1
            else:
                remote += int(cmd[cmd.index("--genus-workers") + 1])
    assert local == remote == 6
    assert "--local-only" in q.command(args, dict(jobs[1], stage="deliver"))


def test_storage_only_wait_has_terminal_diagnostic(tmp_path, monkeypatch):
    monkeypatch.setattr(q, "ROOT", tmp_path / "meta")
    monkeypatch.setattr(master_catalog, "publish", lambda: None)
    monkeypatch.setattr(q, "storage", lambda _: disk(10))
    evidence = FixtureMission(tmp_path, {"A7_T1": ["denoise"]})
    scheduler = q.Dispatcher(options(), evidence, tmp_path / "processing")
    with pytest.raises(ValueError, match="GiB more"):
        scheduler.run()
    assert q.read(scheduler.path)["state"] == "waiting for resources"


def test_transport_retry_uses_local_census_only_after_crosstalk(tmp_path):
    log = tmp_path / "worker.log"
    log.write_text("HOLD Changed Genus transfer")
    assert not q.transport_failure(dict(log=log))
    log.write_text("HOLD Genus denoise returned no output")
    assert not q.transport_failure(dict(log=log))
    log.write_text("HOLD Genus rows failed before upload")
    assert not q.transport_failure(dict(log=log))
    log.write_text("kex_exchange_identification: read: Unknown error\n"
                   "banner exchange: Connection to 192.168.0.3 port 22: Unknown error\n"
                   "HOLD Genus rows failed before upload")
    assert q.transport_failure(dict(log=log))
    log.write_text("Genus scratch space low\n" + "local progress\n" * 2000)
    assert q.transport_failure(dict(log=log))
    log.write_text("ssh: connect to host genus port 22: Connection timed out")
    assert q.transport_failure(dict(log=log))
    scheduler = Allocator(options())
    records = {"a": info()}
    census = offer("a", "genus-census")
    jobs, _, _ = scheduler.plan([census, offer("a", "denoise")], [], records, disk(), 0, remote=False)
    assert [j["stage"] for j in jobs] == ["denoise"]
    assert jobs[0]["resources"]["genus"] == 0
    records["a"]["done"] += ["denoise", "crosstalk"]
    jobs, _, _ = scheduler.plan([census], [], records, disk(), 1, remote=False)
    assert jobs[0]["stage"] == "flutter"
    assert not jobs[0]["resources"]["genus"]
    assert not scheduler.plan([census], jobs, records, disk(), 2, remote=False)[0]

def test_preflight_shortage_waits_then_recovers(tmp_path, monkeypatch):
    evidence = FixtureMission(tmp_path, {"A7_T1": ["denoise"]})
    scheduler = q.Dispatcher(options(), evidence, tmp_path / "processing")
    log = tmp_path / "preflight.log"
    log.write_text(f"HOLD 03 denoise requires {300*GIB} bytes, available {250*GIB} bytes")
    scheduler.finish(dict(offer("A7_T1", "denoise"), resources=Counter(local=1),
                          started=time.time(), log=str(log)), 2)
    monkeypatch.setattr(q, "storage", lambda _: disk(250))
    assert scheduler.plan(1)[1][0]["state"] == "waiting"
    monkeypatch.setattr(q, "storage", lambda _: disk(400))
    assert scheduler.plan(2)[0][0]["stage"] == "denoise"


def test_stop_after_worker_spawn(tmp_path):
    from mission_store import pid_alive

    script = tmp_path / "spawn.py"
    script.write_text("""
from pathlib import Path
import subprocess, sys
p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(10)"])
Path(__file__).with_suffix(".pid").write_text(str(p.pid))
p.wait()
""", newline="\n")
    job = Stage([str(script)], os.environ.copy(), tmp_path / "worker.log")
    pid = script.with_suffix(".pid")
    try:
        for _ in range(100):
            if pid.exists() and pid.stat().st_size:
                break
            time.sleep(.05)
        child = int(pid.read_text())
        assert pid_alive(child)
    finally:
        job.stop()
    for _ in range(40):
        if not pid_alive(child):
            break
        time.sleep(.05)
    assert not pid_alive(child)


def test_genus_survey_handoff_and_tail_release(tmp_path):
    scheduler = q.Dispatcher(options(), None, tmp_path)

    def render(name, initial, waiting):
        return offer(name, "denoise", log=str(tmp_path / f"{name}.log"),
                     resources=Counter(local=1, genus=initial),
                     progress=dict(status="running", remote_limit=initial,
                                   remote_queue=waiting, channel_hosts={}))

    a, b = render("a", 2, 2), render("b", 0, 10)
    survey = offer("c", "genus-census", resources=Counter(genus=4))
    scheduler.rebalance_genus([a, b, survey])
    assert not list(tmp_path.glob("*.grant"))
    scheduler.remote_retry = 1
    scheduler.rebalance_genus([a, b])
    assert not list(tmp_path.glob("*.grant"))
    scheduler.remote_retry = 0
    for _ in range(2):  # two heartbeats before the child reads its grant
        scheduler.rebalance_genus([a, b])
        assert [q.read(tmp_path / f"{k}.grant") for k in "ab"] == [4, 2]
    a["progress"].update(remote_limit=4, remote_queue=0, channel_hosts={"CH03": "Genus"})
    scheduler.rebalance_genus([a, b])
    assert a["resources"]["genus"] == 1
    assert q.read(tmp_path / "b.grant") == 5
    scheduler.interrupts = 1
    a["progress"]["channel_hosts"].clear()
    scheduler.rebalance_genus([a, b])
    assert q.read(tmp_path / "b.grant") == 5


@pytest.mark.parametrize("stage, cap", [("denoise", 6), ("crosstalk", 6), ("genus-census", 8),
                                        ("flutter", 10), ("retime", 12), ("deliver", 12),
                                        ("irig-scan", 16)])
def test_genus_stage_limits(stage, cap):
    planner = Allocator(options(workers=2, genus_workers=16))
    records = {"a": info(), "b": info()}
    starts, _, _ = planner.plan([offer("a", stage)], [], records, disk(), 0)
    assert starts[0]["resources"]["genus"] == cap
    assert planner.genus_limits[stage] == cap
    if stage == "genus-census":
        later, queue, _ = planner.plan([offer("b", stage)], starts, records, disk(), 1)
        assert not later and "census limit" in queue[0]["reason"]


def test_mixed_genus_budget_and_dynamic_cap(tmp_path):
    args = options(workers=10, genus_workers=12)
    scheduler = q.Dispatcher(args, None, tmp_path)
    records = {"a": info(), "b": info()}
    jobs = [offer("a", "genus-census"), offer("a", "denoise")]
    starts, _, _ = scheduler.resources.plan(jobs, [], records, disk(), 0)
    assert [j["resources"]["genus"] for j in starts] == [6, 6]
    render = starts[1]
    render.update(log=str(tmp_path / "render.log"),
                  progress=dict(status="running", remote_limit=6, remote_queue=12))
    scheduler.rebalance_genus([render])
    assert not (tmp_path / "render.grant").exists()
    render["resources"]["genus"] = render["progress"]["remote_limit"] = 2
    scheduler.rebalance_genus([render])
    assert q.read(tmp_path / "render.grant") == 6


def test_genus_limit_override_across_tapes():
    parser = argparse.ArgumentParser()
    q.add_options(parser)
    args = parser.parse_args(["--genus-stage-limit", "denoise=10", "--genus-stage-limit", "deliver=16"])
    args.workers, args.genus_workers = 2, 12
    planner = Allocator(args)
    assert planner.genus_limits["deliver"] == 12
    active = [offer("a", "denoise", resources=Counter(local=1, genus=4))]
    starts, _, _ = planner.plan([offer("b", "denoise")], active, {"a": info(), "b": info()}, disk(), 0)
    assert starts[0]["resources"]["genus"] == 6
    for invalid in ("denoise=17", "denoise=0", "typo=6"):
        with pytest.raises(SystemExit):
            parser.parse_args(["--genus-stage-limit", invalid])
